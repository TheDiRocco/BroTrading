"""IT-12 (lot 5, CA-7) : données Kalshi, signature des requêtes, et trading en papier (D-026).

- `venues.kalshi.markets` (des tickers) devient deux options binaires par marché,
  `<ticker>-YES.KALSHI` et `<ticker>-NO.KALSHI`, en USD, prix à 4 décimales, quantités à 2.
- Cotations tirées du carnet `GET /markets/{ticker}/orderbook` (bids OUI et bids NON) : OUI = max(oui)
  / 1 − max(non) ; NON = max(non) / 1 − max(oui). Un côté vide ne donne aucune cotation.
- Lecture publique (papier, `markets kalshi`) : production, sans clé ni signature. En live : hôte de
  `environment` (démo par défaut), requêtes `/portfolio/*` signées (RSA-PSS SHA-256 ou Ed25519).
- Clés : identifiant par le coffre, clé privée PEM par `private_key_path` ou
  `BROTRADING_KALSHI_PRIVATE_KEY`, exigés en live seulement ; jamais dans un journal.

Doublure : `tests/fixtures/kalshi/kalshi_double.py`, branchée par `brotrading.net.TRANSPORT`.
Aucun appel réseau réel, aucune vraie clé.
"""

from __future__ import annotations

import base64
import re
import sys
import time
import uuid
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "kalshi"
sys.path.insert(0, str(FIXTURES))

from kalshi_double import (  # noqa: E402
    DEMO_HOST,
    OLD,
    PROD_HOST,
    RAIN,
    TICKER,
    KalshiDouble,
    read_journal,
)

YES = f"{TICKER}-YES.KALSHI"
NO = f"{TICKER}-NO.KALSHI"
GONE = "KXGONE-26DEC31-T9"
UNREADABLE_PEM = (
    "-----BEGIN PRIVATE KEY-----\nAAAAnotakey\n-----END PRIVATE KEY-----\n"  # secret-scan: allow factice
)


def _config(tmp_path: Path, body: str, name: str = "brotrading.yaml") -> str:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return str(path)


def _rsa_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _pem(key, fmt=serialization.PrivateFormat.PKCS8, password: bytes | None = None) -> str:
    encryption = serialization.BestAvailableEncryption(password) if password else serialization.NoEncryption()
    return key.private_bytes(serialization.Encoding.PEM, fmt, encryption).decode()


def _public_pem(key) -> str:
    return (
        key.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )


def _pem_body_lines(pem: str) -> list[str]:
    return [line for line in pem.splitlines() if line and not line.startswith("-----")]


def _verify(public, signature_b64: str, message: bytes) -> bool:
    raw = base64.b64decode(signature_b64, validate=True)
    try:
        if isinstance(public, rsa.RSAPublicKey):
            public.verify(
                raw,
                message,
                padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH),
                hashes.SHA256(),
            )
        else:
            public.verify(raw, message)
    except Exception:  # noqa: BLE001 - signature invalide
        return False
    return True


def _scenario(journal: Path, plan: dict, argv: list[str]) -> str:
    return (
        "import sys\n"
        f"sys.path.insert(0, {str(FIXTURES)!r})\n"
        "from kalshi_double import install\n"
        f"install({str(journal)!r}, {plan!r})\n"
        "from brotrading.cli import main\n"
        f"sys.exit(main({argv!r}))\n"
    )


def _venue(markets: str = f"[{TICKER}]", extra: str = "") -> str:
    return (
        "venues:\n  kalshi:\n    enabled: true\n"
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


def _all_quotes(text: str) -> list[tuple[str, float, float, float, float]]:
    rows = []
    for line in text.splitlines():
        if line.startswith("COTE "):
            _, iid, bid, ask, bid_size, ask_size = line.split()
            rows.append((iid, float(bid), float(ask), float(bid_size), float(ask_size)))
    return rows


NOMINAL = {YES: (0.41, 0.44, 120.0, 35.5), NO: (0.56, 0.59, 35.5, 120.0)}


def _assert_nominal(quotes: dict, text: str) -> None:
    assert set(quotes) == {YES, NO}, text[-4000:]
    for iid, expected in NOMINAL.items():
        assert quotes[iid] == pytest.approx(expected), (iid, quotes[iid])


@pytest.fixture
def kalshi_run(bro_home, run_py, tmp_path):
    def _run(
        plan: dict | None = None,
        mode: str = "paper",
        strategy: str = "cotes",
        venue: str | None = None,
        strategies: str = "",
        env: dict | None = None,
        duration: int = 6,
    ):
        if strategy == "cotes":
            (tmp_path / "strategies").mkdir(exist_ok=True)
            (tmp_path / "strategies" / "cotes.py").write_text(
                COTES_STRATEGY.format(yes=YES, no=NO), encoding="utf-8"
            )
        head = f"mode: {mode}\nstrategy: {strategy}\n{strategies}risk:\n  max_order_usd: 10\n"
        cfg = _config(tmp_path, head + (venue or _venue()))
        journal = tmp_path / "kalshi.jsonl"
        argv = ["run", "--config", cfg, "--duration", str(duration)]
        if mode == "live":
            argv.append("--live")
        full_env = dict(env or {})
        if mode == "live":
            full_env["BROTRADING_I_UNDERSTAND_LIVE"] = "yes"
        result = run_py(_scenario(journal, plan or {}, argv), env=full_env, timeout=150)
        return result, read_journal(journal)

    return _run


def _no_secret(text: str, key_id: str, pem: str) -> None:
    assert key_id not in text
    for line in _pem_body_lines(pem):
        assert line not in text


# --- configuration et prérequis --------------------------------------------------------------------


@pytest.mark.parametrize(
    "section, expected",
    [
        ("    markets: ['KX DEMO-1']\n", "KX DEMO-1"),
        ("    markets: ['KX/DEMO-1']\n", "KX/DEMO-1"),
        (f"    markets: [{TICKER}, {TICKER}]\n", "doublon"),
        (f"    markets: [{TICKER}]\n    poll_secs: 0\n", "poll_secs"),
        (f"    markets: [{TICKER}]\n    environment: staging\n", "environment"),
        (f"    markets: [{TICKER}]\n    max_requests_per_sec: 0\n", "max_requests_per_sec"),
    ],
)
def test_bad_kalshi_config_is_refused(bro_home, cli, tmp_path, section, expected):
    cfg = _config(tmp_path, f"mode: paper\nstrategy: demo\nvenues:\n  kalshi:\n    enabled: true\n{section}")
    result = cli("config", "check", "--config", cfg)
    assert result.code != 0
    assert expected in result.text
    assert "Traceback" not in result.text


def test_kalshi_needs_markets_and_in_live_a_key_id_and_a_private_key(bro_home, tmp_path, monkeypatch):
    from brotrading.config import BroConfig
    from brotrading.secrets import SecretStore
    from brotrading.venues import VENUES, VenueContext, preflight

    def ctx(mode: str, kalshi: dict) -> VenueContext:
        cfg = BroConfig.model_validate(
            {"strategy": "demo", "venues": {"kalshi": {"enabled": True, **kalshi}}}
        )
        return VenueContext(cfg, mode, bro_home, SecretStore())

    # Papier : ni clé ni signature, les tickers suffisent.
    ready, excluded = preflight(ctx("paper", {"markets": [TICKER]}))
    assert [spec.name for spec in ready] == ["kalshi"], excluded
    assert sorted(VENUES["kalshi"].known_instruments(ctx("paper", {"markets": [TICKER]}))) == sorted(
        [YES, NO]
    )

    ready, excluded = preflight(ctx("paper", {"markets": []}))
    assert ready == [] and excluded[0][0] == "kalshi" and "markets" in excluded[0][1]

    # Live : identifiant de clé exigé…
    ready, excluded = preflight(ctx("live", {"markets": [TICKER]}))
    assert ready == [] and "BROTRADING_KALSHI_API_KEY_ID" in excluded[0][1]

    # … puis la clé privée PEM (fichier ou variable), jamais par le coffre.
    key_id = str(uuid.uuid4())
    monkeypatch.setenv("BROTRADING_KALSHI_API_KEY_ID", key_id)
    ready, excluded = preflight(ctx("live", {"markets": [TICKER]}))
    assert ready == [] and "private_key_path" in excluded[0][1]
    assert "BROTRADING_KALSHI_PRIVATE_KEY" in excluded[0][1]

    missing = tmp_path / "absente.pem"
    ready, excluded = preflight(ctx("live", {"markets": [TICKER], "private_key_path": str(missing)}))
    assert ready == [] and "absente.pem" in excluded[0][1]

    key = _rsa_key()
    encrypted = tmp_path / "chiffree.pem"
    encrypted.write_text(_pem(key, password=b"mot-de-passe-doublure"), encoding="utf-8")
    ready, excluded = preflight(ctx("live", {"markets": [TICKER], "private_key_path": str(encrypted)}))
    assert ready == [] and "chiffrée" in excluded[0][1]

    good = tmp_path / "kalshi.pem"
    pem = _pem(key)
    good.write_text(pem, encoding="utf-8")
    ready, excluded = preflight(ctx("live", {"markets": [TICKER], "private_key_path": str(good)}))
    assert [spec.name for spec in ready] == ["kalshi"], excluded

    monkeypatch.setenv("BROTRADING_KALSHI_PRIVATE_KEY", pem)
    ready, excluded = preflight(ctx("live", {"markets": [TICKER]}))
    assert [spec.name for spec in ready] == ["kalshi"], excluded
    for _, reason in excluded:
        _no_secret(reason, key_id, pem)


# --- signature des requêtes privées ----------------------------------------------------------------


@pytest.mark.parametrize("kind", ["rsa-pkcs8", "rsa-pkcs1", "ed25519"])
def test_signature_covers_timestamp_method_and_full_path_without_query(kind):
    from brotrading.venues.kalshi.auth import KalshiSigner

    if kind == "ed25519":
        key = ed25519.Ed25519PrivateKey.generate()
        pem = _pem(key)
    else:
        key = _rsa_key()
        fmt = (
            serialization.PrivateFormat.PKCS8
            if kind == "rsa-pkcs8"
            else serialization.PrivateFormat.TraditionalOpenSSL
        )
        pem = _pem(key, fmt)
    key_id = str(uuid.uuid4())
    signer = KalshiSigner(key_id, pem)

    headers = signer.headers(
        "get", "/trade-api/v2/portfolio/balance?subaccount=0&exchange_index=1", now_ms=1703123456789
    )
    assert headers["KALSHI-ACCESS-KEY"] == key_id
    assert headers["KALSHI-ACCESS-TIMESTAMP"] == "1703123456789"
    signature = headers["KALSHI-ACCESS-SIGNATURE"]
    public = key.public_key()
    assert _verify(public, signature, b"1703123456789GET/trade-api/v2/portfolio/balance")
    assert not _verify(
        public, signature, b"1703123456789GET/trade-api/v2/portfolio/balance?subaccount=0&exchange_index=1"
    )
    assert not _verify(public, signature, b"1703123456789GET/portfolio/balance")

    post = signer.headers("POST", "/trade-api/v2/portfolio/events/orders", now_ms=1767225600000)
    assert _verify(
        public, post["KALSHI-ACCESS-SIGNATURE"], b"1767225600000POST/trade-api/v2/portfolio/events/orders"
    )
    if kind != "ed25519":
        assert len(signature) == 344  # RSA-2048 en Base64 standard
        again = signer.headers("GET", "/trade-api/v2/portfolio/balance", now_ms=1703123456789)
        assert again["KALSHI-ACCESS-SIGNATURE"] != signature  # PSS : sel aléatoire

    now = signer.headers("GET", "/trade-api/v2/portfolio/balance")
    assert abs(int(now["KALSHI-ACCESS-TIMESTAMP"]) - time.time() * 1000) < 5_000

    for text in (repr(signer), str(signer)):
        _no_secret(text, key_id, pem)


def test_unusable_private_keys_are_refused_without_echoing_them():
    from brotrading.venues.kalshi.auth import KalshiKeyError, KalshiSigner

    rsa_key = _rsa_key()
    cases = {
        "chiffrée": _pem(rsa_key, password=b"mot-de-passe-doublure"),
        "ec": _pem(ec.generate_private_key(ec.SECP256R1())),
        "illisible": UNREADABLE_PEM,
        "vide": "",
    }
    for label, pem in cases.items():
        with pytest.raises(KalshiKeyError) as caught:
            KalshiSigner(str(uuid.uuid4()), pem)
        message = str(caught.value)
        assert message, label
        for line in _pem_body_lines(pem):
            assert line not in message, label
    with pytest.raises(KalshiKeyError) as caught:
        KalshiSigner(str(uuid.uuid4()), cases["chiffrée"])
    assert "chiffrée" in str(caught.value)
    with pytest.raises(KalshiKeyError):
        KalshiSigner("", _pem(rsa_key))


# --- cotations de bout en bout, en papier ----------------------------------------------------------


def test_paper_quotes_come_from_the_production_orderbook_without_any_signature(kalshi_run):
    key = _rsa_key()
    pem = _pem(key)
    key_id = str(uuid.uuid4())
    env = {"BROTRADING_KALSHI_API_KEY_ID": key_id, "BROTRADING_KALSHI_PRIVATE_KEY": pem}
    result, entries = kalshi_run(env=env)
    assert result.code == 0, result.text[-4000:]
    # Carnet : bids OUI 0,41 (120) et 0,40 ; bids NON 0,56 (35,5) et 0,55. Pas l'instantané de /markets.
    _assert_nominal(_quotes(result.text), result.text)

    instruments = {
        line.split()[1]: line.split()[2:] for line in result.text.splitlines() if line.startswith("INSTR ")
    }
    assert set(instruments) == {YES, NO}
    now = time.time()
    for kind, currency, price_prec, size_prec, activation, expiration in instruments.values():
        assert kind == "BinaryOption"
        assert currency == "USD"
        assert (price_prec, size_prec) == ("4", "2")
        assert abs(int(activation) - (now - 86_400)) < 600  # `open_time` du marché
        assert abs(int(expiration) - (now + 30 * 86_400)) < 600  # `close_time`, pas l'expiration (+37 j)

    assert entries
    assert {e["host"] for e in entries} == {PROD_HOST}  # données réelles, même avec environment: demo
    assert all(e["path"].startswith("/trade-api/v2/") for e in entries)
    assert {e["kind"] for e in entries} >= {"orderbook"}
    assert not [e for e in entries if e["signed"]]  # aucune signature en papier
    assert not [e for e in entries if e["path"].startswith("/trade-api/v2/portfolio")]
    _no_secret(result.text, key_id, pem)


@pytest.mark.parametrize(
    "books",
    [["yes_null"] * 4, ["no_empty"] * 4, ["no_absent"] * 4, ["yes_null", "no_empty", "no_absent"] * 2],
    ids=["oui-null", "non-vide", "non-absent", "melange"],
)
def test_an_empty_book_side_publishes_no_quote_and_polling_goes_on(kalshi_run, books):
    result, entries = kalshi_run({"books": books}, duration=8)
    assert result.code == 0, result.text[-4000:]
    assert "Traceback" not in result.text
    rows = _all_quotes(result.text)
    assert {row[0] for row in rows} == {YES, NO}, result.text[-4000:]
    for iid, *values in rows:  # jamais une cotation bancale (côté manquant pris pour 0 ou 1)
        assert tuple(values) == pytest.approx(NOMINAL[iid]), (iid, values)
    assert len([e for e in entries if e["kind"] == "orderbook"]) > len(books)


def test_missing_market_is_skipped_and_closed_market_is_flagged(kalshi_run):
    result, entries = kalshi_run(venue=_venue(markets=f"[{TICKER}, {GONE}, {OLD}]"), duration=7)
    assert result.code == 0, result.text[-4000:]
    quotes = _quotes(result.text)
    assert quotes.get(YES) == pytest.approx(NOMINAL[YES]), result.text[-4000:]
    gone = [line for line in result.text.splitlines() if GONE in line]
    assert gone and any("WARN" in line.upper() for line in gone), result.text[-4000:]
    old = [line for line in result.text.splitlines() if OLD in line]
    assert old and any("WARN" in line.upper() for line in old), result.text[-4000:]
    assert any("closed" in line or "fermé" in line for line in old), old
    assert f"{GONE}-YES.KALSHI" not in _quotes(result.text)
    assert "Traceback" not in result.text


def test_network_errors_and_429_on_reads_back_off_then_quotes_resume(kalshi_run):
    plan = {"books": ["neterr", "neterr", "429", "ok", "429"], "markets": ["neterr"]}
    result, entries = kalshi_run(plan, duration=9)
    assert result.code == 0, result.text[-4000:]
    _assert_nominal(_quotes(result.text), result.text)
    assert "Traceback" not in result.text
    kalshi = [e for e in entries if e["host"] in (PROD_HOST, DEMO_HOST)]
    limited = [e for e in kalshi if e.get("outcome") == "429"]
    assert len(limited) == 2
    for hit in limited:  # recul après un 429 : rien pendant au moins 0,5 s
        after = [e for e in kalshi if e["t"] > hit["t"]]
        assert after and after[0]["t"] - hit["t"] >= 0.5 * 0.9
    gaps = [b["t"] - a["t"] for a, b in zip(kalshi, kalshi[1:], strict=False)]
    assert min(gaps) >= (1 / 20) * 0.8  # 20 requêtes/s au plus


# --- hôtes et signature en live ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "environment, host",
    [("", DEMO_HOST), ("    environment: production\n", PROD_HOST)],
    ids=["demo", "production"],
)
def test_live_follows_the_environment_and_signs_only_portfolio_requests(
    kalshi_run, bro_home, tmp_path, environment, host
):
    key = _rsa_key()
    pem = _pem(key, serialization.PrivateFormat.TraditionalOpenSSL)
    key_path = tmp_path / "kalshi.pem"
    key_path.write_text(pem, encoding="utf-8")
    key_id = str(uuid.uuid4())
    venue = _venue(extra=f"{environment}    private_key_path: {key_path}\n")
    result, entries = kalshi_run(
        {"public_pem": _public_pem(key)},
        mode="live",
        venue=venue,
        env={"BROTRADING_KALSHI_API_KEY_ID": key_id},
        duration=7,
    )
    assert result.code == 0, result.text[-4000:]
    _assert_nominal(_quotes(result.text), result.text)
    assert entries and {e["host"] for e in entries} == {host}
    private = [e for e in entries if e["path"].startswith("/trade-api/v2/portfolio")]
    public = [e for e in entries if not e["path"].startswith("/trade-api/v2/portfolio")]
    assert {e["kind"] for e in private} >= {"balance", "positions"}  # état du compte au démarrage
    assert not [e for e in entries if e["kind"] == "auth_refusee"]
    for entry in private:
        assert entry["signed"] and entry["sig_ok"] is True, entry
        assert entry["key_id"] == key_id
        assert abs(entry["ts_skew_ms"]) < 5_000
    assert public and not [e for e in public if e["signed"]]
    log_file = bro_home / "logs" / "brotrading.log"
    texts = [result.text, log_file.read_text(encoding="utf-8") if log_file.exists() else ""]
    for text in texts:
        _no_secret(text, key_id, pem)


# --- recherche de marchés --------------------------------------------------------------------------


def test_markets_search_pages_through_open_markets_without_a_key(bro_home, cli, tmp_path, monkeypatch):
    import brotrading.net as net

    journal = tmp_path / "search.jsonl"
    monkeypatch.setattr(net, "TRANSPORT", KalshiDouble(journal).transport())
    result = cli("markets", "kalshi", "rain")
    assert result.code == 0, result.text
    lines = [line for line in result.text.splitlines() if RAIN in line]
    assert lines, result.text
    assert any("0.45" in line and "0.40" in line for line in lines), lines  # achat / vente du OUI
    assert f"{RAIN}-YES.KALSHI" in result.text
    assert "kalshi" in result.text and "markets" in result.text  # extrait de config
    assert TICKER not in result.text  # filtré : « rain » ne le désigne pas
    entries = read_journal(journal)
    pages = [e for e in entries if e["kind"] == "markets_list"]
    assert len(pages) == 2, pages
    assert all(e["params"].get("status") == "open" for e in pages)
    assert "cursor" not in pages[0]["params"] and pages[1]["params"].get("cursor") == "page-2"
    assert {e["host"] for e in entries} == {PROD_HOST}
    assert not [e for e in entries if e["signed"]]


def test_markets_search_stops_after_five_pages(bro_home, cli, tmp_path, monkeypatch):
    import brotrading.net as net

    journal = tmp_path / "search.jsonl"
    monkeypatch.setattr(net, "TRANSPORT", KalshiDouble(journal, {"endless": True}).transport())
    result = cli("markets", "kalshi", "introuvable")
    assert "Traceback" not in result.text
    pages = [e for e in read_journal(journal) if e["kind"] == "markets_list"]
    assert 1 <= len(pages) <= 5
    assert re.search(r"aucun march", result.text, re.IGNORECASE), result.text
