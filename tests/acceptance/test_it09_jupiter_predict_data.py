"""IT-09 (lot 4, CA-6) : données Jupiter Prediction, et trading en papier.

- `venues.jupiter_predict.markets` (des `marketId`) devient deux options binaires par marché,
  `<marketId>-YES.JUPPRED` et `<marketId>-NO.JUPPRED`, en USDC, à 6 décimales.
- Cotations : prix de `GET /markets/{id}` (`pricing`, micro-USD), tailles du carnet
  `GET /orderbook/{id}` (`yes_dollars`, `no_dollars`) ; sans carnet, une taille nominale de 1 000.
- La clé d'API part dans l'en-tête `x-api-key`, en papier comme en live ; sans clé, la plateforme est
  exclue avec sa raison. Un 429 est attendu (`Retry-After`), sans rafale.
- En papier : achat en USD au prix demandé, vente au prix offert, rien n'est signé ni envoyé.
- `brotrading markets jupiter-predict <recherche>` liste les marchés avec leurs prix et leur config.

Doublure : `tests/fixtures/jupiter_predict/jupiter_predict_double.py` (formes de la spec
`jup-ag/docs`), branchée par `brotrading.net.TRANSPORT`. Aucun appel réseau réel, aucune vraie clé.
"""

from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "jupiter_predict"
sys.path.insert(0, str(FIXTURES))

from jupiter_predict_double import EVENT_ID, MARKET_ID, JupiterPredictDouble, read_journal  # noqa: E402

YES = f"{MARKET_ID}-YES.JUPPRED"
NO = f"{MARKET_ID}-NO.JUPPRED"


def _config(tmp_path: Path, body: str, name: str = "brotrading.yaml") -> str:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return str(path)


def _price(fill_line: str) -> float:
    match = re.search(r" à ([0-9]+(?:\.[0-9]+)?)", fill_line)
    return float(match.group(1)) if match else float("nan")


def _api_key() -> str:
    return "jup-doublure-" + os.urandom(12).hex()


def _scenario(journal: Path, plan: dict, argv: list[str]) -> str:
    return (
        "import sys\n"
        f"sys.path.insert(0, {str(FIXTURES)!r})\n"
        "from jupiter_predict_double import install\n"
        f"install({str(journal)!r}, {plan!r})\n"
        "from brotrading.cli import main\n"
        f"sys.exit(main({argv!r}))\n"
    )


def _venue(markets: str = f"[{MARKET_ID}]", extra: str = "") -> str:
    return (
        "venues:\n  jupiter_predict:\n    enabled: true\n"
        f"    markets: {markets}\n    poll_secs: 0.5\n    max_requests_per_sec: 20\n{extra}"
    )


COTES_STRATEGY = """\
from brotrading.strategies import BroStrategy


class Cotes(BroStrategy):
    name = "cotes"

    def on_start(self):
        self.watch("{yes}")
        self.watch("{no}")
        self._shown = set()

    def on_quote(self, quote):
        iid = str(quote.instrument_id)
        print("COTE", iid, float(quote.bid_price), float(quote.ask_price),
              float(quote.bid_size), float(quote.ask_size), flush=True)
        if iid not in self._shown:
            self._shown.add(iid)
            inst = self.cache.instrument(quote.instrument_id)
            print("INSTR", iid, type(inst).__name__, inst.quote_currency.code, inst.price_precision,
                  inst.size_precision, inst.activation_ns // 10**9, inst.expiration_ns // 10**9, flush=True)
"""


def _quotes(text: str) -> dict[str, tuple[float, float, float, float]]:
    found: dict[str, tuple[float, float, float, float]] = {}
    for line in text.splitlines():
        if line.startswith("COTE "):
            _, iid, bid, ask, bid_size, ask_size = line.split()
            found[iid] = (float(bid), float(ask), float(bid_size), float(ask_size))
    return found


@pytest.fixture
def paper_run(bro_home, run_py, tmp_path):
    def _run(
        plan: dict | None = None,
        strategy: str = "cotes",
        venue: str | None = None,
        strategies: str = "",
        duration: int = 6,
    ):
        if strategy == "cotes":
            (tmp_path / "strategies").mkdir(exist_ok=True)
            (tmp_path / "strategies" / "cotes.py").write_text(
                COTES_STRATEGY.format(yes=YES, no=NO), encoding="utf-8"
            )
        cfg = _config(
            tmp_path,
            f"mode: paper\nstrategy: {strategy}\n{strategies}risk:\n  max_order_usd: 10\n{venue or _venue()}",
        )
        journal = tmp_path / "predict.jsonl"
        api_key = _api_key()
        argv = ["run", "--config", cfg, "--duration", str(duration)]
        result = run_py(
            _scenario(journal, plan or {}, argv), env={"BROTRADING_JUPITER_API_KEY": api_key}, timeout=150
        )
        return result, read_journal(journal), api_key

    return _run


# --- configuration et prérequis --------------------------------------------------------------------


@pytest.mark.parametrize(
    "section, expected",
    [
        ("    markets: ['POLY 601826']\n", "POLY 601826"),
        ("    markets: ['POLY/601826']\n", "POLY/601826"),
        (f"    markets: [{MARKET_ID}, {MARKET_ID}]\n", "doublon"),
        (f"    markets: [{MARKET_ID}]\n    fill_timeout_secs: 0\n", "fill_timeout_secs"),
    ],
)
def test_bad_prediction_markets_are_refused(bro_home, cli, tmp_path, section, expected):
    cfg = _config(
        tmp_path, f"mode: paper\nstrategy: demo\nvenues:\n  jupiter_predict:\n    enabled: true\n{section}"
    )
    result = cli("config", "check", "--config", cfg)
    assert result.code != 0
    assert expected in result.text
    assert "Traceback" not in result.text


def test_prediction_needs_the_api_key_markets_and_a_wallet_in_live(bro_home, monkeypatch):
    from brotrading.config import BroConfig
    from brotrading.secrets import SecretStore
    from brotrading.venues import VENUES, VenueContext, preflight

    cfg = BroConfig.model_validate(
        {"strategy": "demo", "venues": {"jupiter_predict": {"enabled": True, "markets": [MARKET_ID]}}}
    )
    ready, excluded = preflight(VenueContext(cfg, "paper", bro_home, SecretStore()))
    assert ready == [] and excluded and excluded[0][0] == "jupiter_predict"
    assert "BROTRADING_JUPITER_API_KEY" in excluded[0][1]

    monkeypatch.setenv("BROTRADING_JUPITER_API_KEY", _api_key())
    ctx = VenueContext(cfg, "paper", bro_home, SecretStore())
    ready, excluded = preflight(ctx)
    assert [spec.name for spec in ready] == ["jupiter_predict"], excluded
    assert sorted(VENUES["jupiter_predict"].known_instruments(ctx)) == sorted([YES, NO])

    ready, excluded = preflight(VenueContext(cfg, "live", bro_home, SecretStore()))
    assert ready == [] and excluded[0][0] == "jupiter_predict"
    assert "wallet import" in excluded[0][1]

    empty = BroConfig.model_validate(
        {"strategy": "demo", "venues": {"jupiter_predict": {"enabled": True, "markets": []}}}
    )
    ready, excluded = preflight(VenueContext(empty, "paper", bro_home, SecretStore()))
    assert ready == [] and excluded[0][0] == "jupiter_predict"
    assert "markets" in excluded[0][1]


# --- cotations de bout en bout, en papier ----------------------------------------------------------


def test_quotes_come_from_pricing_and_sizes_from_the_orderbook(paper_run):
    result, entries, api_key = paper_run()
    assert result.code == 0, result.text[-4000:]
    quotes = _quotes(result.text)
    assert set(quotes) == {YES, NO}, result.text[-4000:]
    # OUI : offre = sellYes 0,62 (taille : meilleure offre OUI, 1 200), demande = buyYes 0,65
    # (taille : meilleure offre NON, 800) ; NON : 0,35 (800) / 0,38 (1 200).
    assert quotes[YES] == pytest.approx((0.62, 0.65, 1200, 800))
    assert quotes[NO] == pytest.approx((0.35, 0.38, 800, 1200))

    instruments = {
        line.split()[1]: line.split()[2:] for line in result.text.splitlines() if line.startswith("INSTR ")
    }
    assert set(instruments) == {YES, NO}
    now = time.time()
    for kind, currency, price_prec, size_prec, activation, expiration in instruments.values():
        assert kind == "BinaryOption"
        assert currency == "USDC"
        assert (price_prec, size_prec) == ("6", "6")
        assert abs(int(activation) - (now - 86_400)) < 600  # `openTime` du marché
        assert abs(int(expiration) - (now + 30 * 86_400)) < 600  # `closeTime` du marché

    jupiter = [e for e in entries if e["host"] == "api.jup.ag"]
    assert {e["kind"] for e in jupiter} >= {"market", "orderbook"}
    assert all(e["path"].startswith("/prediction/v1/") for e in jupiter)
    assert all(e["api_key"] == api_key for e in jupiter)  # l'API exige la clé partout
    assert api_key not in result.text


def test_missing_orderbook_gives_a_nominal_size_and_missing_market_is_skipped(paper_run):
    venue = _venue(markets=f"[{MARKET_ID}, POLY-000404]")
    result, entries, _ = paper_run({"books": ["404"] * 500}, venue=venue)
    assert result.code == 0, result.text[-4000:]
    quotes = _quotes(result.text)
    assert set(quotes) == {YES, NO}, result.text[-4000:]
    assert quotes[YES] == pytest.approx((0.62, 0.65, 1000, 1000))
    warns = [line for line in result.text.splitlines() if "POLY-000404" in line]
    assert warns and any("WARN" in line.upper() for line in warns), result.text[-4000:]
    assert "Traceback" not in result.text


def test_429_retry_after_is_honoured_without_burst(paper_run):
    result, entries, _ = paper_run({"markets": ["429:2"]})
    assert result.code == 0, result.text[-4000:]
    assert _quotes(result.text), result.text[-4000:]
    markets = [e for e in entries if e["kind"] == "market"]
    assert markets[0]["outcome"] == "429:2" and len(markets) >= 2
    jupiter = [e for e in entries if e["host"] == "api.jup.ag"]
    after = [e for e in jupiter if e["t"] > markets[0]["t"]]
    assert after and after[0]["t"] - markets[0]["t"] >= 2 * 0.95  # rien avant `Retry-After: 2`
    gaps = [b["t"] - a["t"] for a, b in zip(jupiter, jupiter[1:], strict=False)]
    assert min(gaps) >= (1 / 20) * 0.8  # 20 requêtes/s au plus


def test_paper_demo_buys_in_usd_at_the_ask_and_sells_at_the_bid(paper_run):
    strategies = f"strategies:\n  demo:\n    instrument: {YES}\n    amount_usd: 6\n    interval_secs: 1\n"
    result, entries, api_key = paper_run(strategy="demo", strategies=strategies, duration=7)
    assert result.code == 0, result.text[-4000:]
    low = result.text.lower()
    for marker in ("mode papier", "ordre simulé", "ordre rempli", "arrêt propre"):
        assert marker in low, marker
    fills = [line for line in result.text.splitlines() if "ordre rempli" in line and YES in line]
    assert any("BUY" in line and abs(_price(line) - 0.65) < 1e-6 for line in fills), fills
    assert any("SELL" in line and abs(_price(line) - 0.62) < 1e-6 for line in fills), fills
    assert not [e for e in entries if e["kind"] in ("create_order", "close_position", "execute")]
    assert api_key not in result.text


def test_paper_buy_under_five_dollars_is_refused(paper_run):
    strategies = f"strategies:\n  demo:\n    instrument: {YES}\n    amount_usd: 4\n    interval_secs: 1\n"
    result, entries, _ = paper_run(strategy="demo", strategies=strategies, duration=5)
    assert result.code == 0, result.text[-4000:]
    assert "ordre refusé" in result.text.lower()
    assert "5 USD" in result.text
    assert not [line for line in result.text.splitlines() if "ordre rempli" in line and YES in line]


# --- recherche de marchés --------------------------------------------------------------------------


def test_markets_search_lists_markets_prices_and_config(bro_home, cli, tmp_path, monkeypatch):
    import brotrading.net as net

    journal = tmp_path / "search.jsonl"
    monkeypatch.setattr(net, "TRANSPORT", JupiterPredictDouble(journal).transport())
    api_key = _api_key()
    monkeypatch.setenv("BROTRADING_JUPITER_API_KEY", api_key)
    result = cli("markets", "jupiter-predict", "bitcoin")
    assert result.code == 0, result.text
    lines = [line for line in result.text.splitlines() if MARKET_ID in line]
    assert lines, result.text
    assert any("0.65" in line and "0.62" in line for line in lines), lines  # achat / vente du OUI
    assert YES in result.text
    assert "jupiter_predict" in result.text and "markets" in result.text  # extrait de config
    assert api_key not in result.text
    entries = read_journal(journal)
    searches = [e for e in entries if e["kind"] == "events_search"]
    assert searches and searches[0]["params"]["query"] == "bitcoin"
    assert any(e["kind"] == "event_markets" and e["event_id"] == EVENT_ID for e in entries)
    assert all(e["api_key"] == api_key for e in entries)


def test_markets_search_without_key_says_how_and_calls_nothing(bro_home, cli, tmp_path, monkeypatch):
    import brotrading.net as net

    journal = tmp_path / "search.jsonl"
    monkeypatch.setattr(net, "TRANSPORT", JupiterPredictDouble(journal).transport())
    result = cli("markets", "jupiter-predict", "bitcoin")
    assert result.code != 0
    assert "BROTRADING_JUPITER_API_KEY" in result.text
    assert "Traceback" not in result.text
    assert read_journal(journal) == []
