"""IT-07 (lot 3, CA-3) : données Jupiter Swap.

- Les paires déclarées par mint et décimales deviennent des instruments `<BASE>/<QUOTE>.JUPITER`,
  cotés par `GET /swap/v2/order` sans taker.
- Sur un 429, le client attend (`Retry-After`, sinon recul exponentiel borné) sans jamais faire de
  rafale ; il reprend après une erreur réseau.
- `brotrading markets jupiter <recherche>` (Tokens V2 `/search`) affiche symbole, mint et décimales.

Doublure : `tests/fixtures/jupiter/jupiter_double.py` (formes de la spec `jup-ag/docs`), branchée
par `brotrading.net.TRANSPORT`. Aucun appel réseau réel.
"""

from __future__ import annotations

import asyncio
import re
import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "jupiter"
sys.path.insert(0, str(FIXTURES))

from jupiter_double import BONK_MINT, SOL_MINT, USDC_MINT, JupiterDouble, read_journal  # noqa: E402

JUPITER = "venues:\n  jupiter:\n    enabled: true\n"


def _config(tmp_path: Path, body: str, name: str = "brotrading.yaml") -> str:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return str(path)


def _price(fill_line: str) -> float:
    match = re.search(r" à ([0-9]+(?:\.[0-9]+)?)", fill_line)
    return float(match.group(1)) if match else float("nan")


def _scenario(journal: Path, plan: dict, argv: list[str]) -> str:
    return (
        "import sys\n"
        f"sys.path.insert(0, {str(FIXTURES)!r})\n"
        "from jupiter_double import install\n"
        f"install({str(journal)!r}, {plan!r})\n"
        "from brotrading.cli import main\n"
        f"sys.exit(main({argv!r}))\n"
    )


# --- instruments et configuration ------------------------------------------------------------------


def test_declared_pairs_become_jupiter_instruments():
    from brotrading.venues.jupiter.instruments import build_instruments

    from brotrading.config import BroConfig

    cfg = BroConfig.model_validate({
        "strategy": "demo",
        "venues": {"jupiter": {
            "enabled": True,
            "pairs": ["SOL/USDC", "BONK/SOL"],
            "tokens": {"BONK": {"mint": BONK_MINT, "decimals": 5}},
        }},
    })
    instruments = {str(i.id): i for i in build_instruments(cfg.venues.jupiter)}
    assert set(instruments) == {"SOL/USDC.JUPITER", "BONK/SOL.JUPITER"}
    sol = instruments["SOL/USDC.JUPITER"]
    assert sol.base_currency.code == "SOL"
    assert sol.quote_currency.code == "USDC"
    assert sol.size_precision == 9  # décimales on-chain de SOL, pas la précision par défaut de Nautilus
    assert instruments["BONK/SOL.JUPITER"].size_precision == 5


@pytest.mark.parametrize(
    "section, expected",
    [
        ("    pairs: ['FOO/USDC']\n", "FOO"),
        ("    pairs: ['SOLUSDC']\n", "BASE/QUOTE"),
        ("    tokens:\n      BAD: {mint: 'pas-un-mint', decimals: 6}\n", "mint"),
        (f"    tokens:\n      BIG: {{mint: '{BONK_MINT}', decimals: 40}}\n", "decimals"),
    ],
)
def test_bad_jupiter_pairs_and_tokens_are_refused(bro_home, cli, tmp_path, section, expected):
    cfg = _config(tmp_path, f"mode: paper\nstrategy: demo\n{JUPITER}{section}")
    result = cli("config", "check", "--config", cfg)
    assert result.code != 0
    assert expected in result.text
    assert "Traceback" not in result.text


def test_jupiter_needs_no_key_in_paper_and_a_wallet_in_live(bro_home):
    from brotrading.config import BroConfig
    from brotrading.secrets import SecretStore
    from brotrading.venues import VenueContext, preflight

    cfg = BroConfig.model_validate(
        {"strategy": "demo", "venues": {"jupiter": {"enabled": True, "pairs": ["SOL/USDC"]}}}
    )
    ready, excluded = preflight(VenueContext(cfg, "paper", bro_home, SecretStore()))
    assert [spec.name for spec in ready] == ["jupiter"], excluded
    ready, excluded = preflight(VenueContext(cfg, "live", bro_home, SecretStore()))
    assert ready == []
    assert excluded and excluded[0][0] == "jupiter"
    assert "wallet import" in excluded[0][1]


# --- cotation de bout en bout, en papier -----------------------------------------------------------


def test_paper_run_quotes_jupiter_without_taker(bro_home, run_py, tmp_path):
    cfg = _config(
        tmp_path,
        "mode: paper\nstrategy: demo\n"
        "strategies:\n  demo:\n    instrument: SOL/USDC.JUPITER\n    amount_usd: 2\n    interval_secs: 1\n"
        f"{JUPITER}    pairs: [SOL/USDC]\n    poll_secs: 0.5\n    max_requests_per_sec: 50\n",
    )
    journal = tmp_path / "jupiter.jsonl"
    result = run_py(_scenario(journal, {}, ["run", "--config", cfg, "--duration", "7"]))
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    for marker in ("mode papier", "ordre simulé", "ordre rempli", "arrêt propre"):
        assert marker in low, marker

    fills = [
        line for line in result.text.splitlines() if "ordre rempli" in line and "SOL/USDC.JUPITER" in line
    ]
    assert any("BUY" in line and abs(_price(line) - 150.0) < 0.01 for line in fills), fills  # prix demandé
    assert any("SELL" in line and abs(_price(line) - 149.7) < 0.01 for line in fills), fills  # prix offert

    entries = read_journal(journal)
    quotes = [e for e in entries if e["kind"] == "quote"]
    assert len(quotes) >= 2
    assert {q["params"]["inputMint"] for q in quotes} == {SOL_MINT, USDC_MINT}
    assert all("taker" not in q["params"] for q in quotes)
    assert all(int(q["params"]["amount"]) > 0 for q in quotes)
    assert not [e for e in entries if e["kind"] in ("order", "execute")]  # papier : rien n'est signé
    assert all(e["api_key"] is None for e in entries)  # sans clé, l'API publique suffit


# --- limites de débit et reprise -------------------------------------------------------------------


def _order_calls(tmp_path, monkeypatch, plan: dict, calls: int, rate: float):
    import brotrading.net as net
    from brotrading.venues.jupiter.http import JupiterHttp

    journal = tmp_path / "http.jsonl"
    monkeypatch.setattr(net, "TRANSPORT", JupiterDouble(journal, plan).transport())

    async def scenario():
        http = JupiterHttp(api_key=None, max_requests_per_sec=rate)
        try:
            return await asyncio.gather(
                *(
                    http.order(input_mint=USDC_MINT, output_mint=SOL_MINT, amount=1_000_000)
                    for _ in range(calls)
                ),
                return_exceptions=True,
            )
        finally:
            await http.aclose()

    results = asyncio.run(scenario())
    times = [e["t"] for e in read_journal(journal) if e["kind"] == "quote"]
    return results, times


def test_429_retry_after_is_honoured_and_requests_never_burst(tmp_path, monkeypatch):
    results, times = _order_calls(tmp_path, monkeypatch, {"quotes": ["ok", "429:1"]}, calls=4, rate=10)
    assert all(isinstance(r, dict) and r["outAmount"] for r in results), results
    assert len(times) == 5  # 4 cotations + 1 nouvel essai après le 429
    gaps = [b - a for a, b in zip(times, times[1:], strict=False)]
    assert min(gaps) >= 0.1 * 0.8  # 10 req/s au plus, même avec 4 appels simultanés
    assert gaps[1] >= 0.95  # après le 429, plus aucune requête avant `Retry-After: 1`


def test_backoff_grows_then_recovers_after_network_error(tmp_path, monkeypatch):
    plan = {"quotes": ["429", "429", "neterr", "ok"]}
    results, times = _order_calls(tmp_path, monkeypatch, plan, calls=1, rate=20)
    assert isinstance(results[0], dict) and results[0]["outAmount"], results
    assert len(times) == 4
    gaps = [b - a for a, b in zip(times, times[1:], strict=False)]
    assert gaps[0] >= 0.2  # pas de nouvel essai immédiat
    assert gaps[1] >= 1.5 * gaps[0]  # recul exponentiel
    assert gaps[2] >= 0.2  # reprise après l'erreur réseau, sans rafale
    assert times[-1] - times[0] < 20  # recul borné


def test_endless_429_gives_up_without_burst(tmp_path, monkeypatch):
    from brotrading.venues.jupiter.http import JupiterError

    results, times = _order_calls(tmp_path, monkeypatch, {"quotes": ["429:0"] * 50}, calls=1, rate=20)
    assert isinstance(results[0], JupiterError), results
    assert 2 <= len(times) <= 10  # nombre d'essais borné
    gaps = [b - a for a, b in zip(times, times[1:], strict=False)]
    assert min(gaps) >= 0.05 * 0.8  # `Retry-After: 0` ne lève pas l'espacement minimal


# --- recherche de jetons ---------------------------------------------------------------------------


def test_markets_search_shows_symbol_mint_and_decimals(bro_home, cli, tmp_path, monkeypatch):
    import brotrading.net as net

    journal = tmp_path / "search.jsonl"
    monkeypatch.setattr(net, "TRANSPORT", JupiterDouble(journal).transport())
    result = cli("markets", "jupiter", "bonk")
    assert result.code == 0, result.text
    lines = [line for line in result.text.splitlines() if BONK_MINT in line]
    assert lines, result.text
    assert any(re.search(r"\b5\b", line) and "bonk" in line.lower() for line in lines), lines
    searches = [e for e in read_journal(journal) if e["kind"] == "search"]
    assert searches and searches[0]["params"]["query"] == "bonk"
    assert searches[0]["path"] == "/tokens/v2/search"
