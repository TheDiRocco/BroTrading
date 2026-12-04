"""IT-11 (lot 6, CA-4) : Polymarket par l'adaptateur de NautilusTrader (D-029).

- `venues.polymarket.instruments` : identifiants Nautilus `<condition_id>-<token_id>.POLYMARKET`,
  copiés depuis `markets polymarket` ; le même périmètre (`load_ids`) pour les données et l'exécution.
- Données : client Rust de Nautilus en papier comme en live (Gamma, puis WebSocket du carnet) ; ici
  contre un faux serveur local branché par `brotrading.venues.polymarket.ENDPOINTS`.
- Papier : Sandbox au comptant en pUSD (solde `paper.starting_balance_usd`).
- Live : configs Nautilus explicites (clé EVM du wallet, identifiants L2 du coffre, `funder`,
  `signature_type`) ; les variables `POLYMARKET_*` sont retirées, jamais lues en silence.
- Forme d'ordre (papier = live) : LIMIT seulement (`take` = limite IOC au prix opposé), prix sur la
  grille de l'instrument dans [pas ; 1 − pas], achat d'au moins `min_order_size` parts, achat immédiat
  d'au moins 1 pUSD, position longue seulement.
- `markets polymarket <recherche>` : marchés ouverts, `instrument_id` copiables (jeton `positionIds` en
  v2, `clobTokenIds` en v1), jamais masqués.

Doublures : `tests/fixtures/polymarket/polymarket_double.py`. Aucun appel réseau réel, aucune vraie clé.
"""

from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "polymarket"
sys.path.insert(0, str(FIXTURES))

from polymarket_double import (  # noqa: E402
    CLOSED_COND,
    FINE_COND,
    FINE_NO,
    FINE_YES,
    GAMMA_HOST,
    MAIN_COND,
    MAIN_NO,
    MAIN_NO_CLOB,
    MAIN_NO_TOKEN,
    MAIN_YES,
    MAIN_YES_CLOB,
    MAIN_YES_TOKEN,
    NOVERSION_COND,
    PAUSED_COND,
    V3_COND,
    read_journal,
    search_transport,
)

EVM_KEY = "0x" + "4c" * 32  # clé de test, construite à l'exécution
FUNDER = "0x" + "5e" * 20
L2 = {
    "BROTRADING_POLYMARKET_API_KEY": "cle-l2-de-test-0001",
    "BROTRADING_POLYMARKET_API_SECRET": "c2VjcmV0LWwyLWRlLXRlc3Q=",
    "BROTRADING_POLYMARKET_PASSPHRASE": "phrase-l2-de-test",
}
FOREIGN = {  # variables laissées par un autre outil : jamais lues (O-123)
    "POLYMARKET_PK": "0x" + "9a" * 32,
    "POLYMARKET_API_KEY": "cle-etrangere-0002",
    "POLYMARKET_API_SECRET": "c2VjcmV0LWV0cmFuZ2Vy",
    "POLYMARKET_PASSPHRASE": "phrase-etrangere",
    "POLYMARKET_FUNDER": "0x" + "77" * 20,
}
ALL = [MAIN_YES, MAIN_NO, FINE_YES, FINE_NO]


def _signer() -> str:
    from eth_account import Account

    return Account.from_key(EVM_KEY).address


def _config(tmp_path: Path, body: str, name: str = "brotrading.yaml") -> str:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return str(path)


def _venue(instruments: list[str] | None = None, extra: str = "") -> str:
    listed = ", ".join(f'"{i}"' for i in (ALL if instruments is None else instruments))
    return f"venues:\n  polymarket:\n    enabled: true\n    instruments: [{listed}]\n{extra}"


def _scenario(journal: Path, plan: dict, argv: list[str]) -> str:
    return (
        "import sys\n"
        f"sys.path.insert(0, {str(FIXTURES)!r})\n"
        "from polymarket_double import install_venue\n"
        f"install_venue({str(journal)!r}, {plan!r})\n"
        "from brotrading.cli import main\n"
        f"sys.exit(main({argv!r}))\n"
    )


# --- configuration et prérequis --------------------------------------------------------------------


@pytest.mark.parametrize(
    "section, expected",
    [
        ('    instruments: ["0xc0de-1.POLYMARKET"]\n', "0xc0de-1.POLYMARKET"),
        (f'    instruments: ["{MAIN_COND}-12a.POLYMARKET"]\n', "12a.POLYMARKET"),
        (f'    instruments: ["{MAIN_COND}-1.KALSHI"]\n', "1.KALSHI"),
        (f'    instruments: ["{MAIN_YES}", "{MAIN_YES}"]\n', "doublon"),
        (f'    instruments: ["{MAIN_YES}"]\n    funder: "0x1234"\n', "funder"),
        (f'    instruments: ["{MAIN_YES}"]\n    signature_type: magic\n', "signature_type"),
    ],
)
def test_bad_polymarket_config_is_refused(bro_home, cli, tmp_path, section, expected):
    cfg = _config(
        tmp_path, f"mode: paper\nstrategy: demo\nvenues:\n  polymarket:\n    enabled: true\n{section}"
    )
    result = cli("config", "check", "--config", cfg)
    assert result.code != 0, result.text
    assert expected in result.text
    assert "Traceback" not in result.text


def test_good_polymarket_config_passes_and_instrument_ids_are_not_taken_for_secrets(bro_home, cli, tmp_path):
    extra = f'    signature_type: deposit\n    funder: "{FUNDER}"\n'
    cfg = _config(tmp_path, "mode: paper\nstrategy: demo\n" + _venue(extra=extra))
    result = cli("config", "check", "--config", cfg)
    assert result.code == 0, result.text


def test_polymarket_prerequisites_by_mode(bro_home, tmp_path, monkeypatch):
    from brotrading.config import BroConfig
    from brotrading.secrets import SecretStore
    from brotrading.venues import VENUES, VenueContext, preflight

    def ctx(mode: str, polymarket: dict) -> VenueContext:
        cfg = BroConfig.model_validate(
            {"strategy": "demo", "venues": {"polymarket": {"enabled": True, **polymarket}}}
        )
        return VenueContext(cfg, mode, bro_home, SecretStore())

    # Papier : données publiques, aucune clé.
    ready, excluded = preflight(ctx("paper", {"instruments": [MAIN_YES, MAIN_NO]}))
    assert [spec.name for spec in ready] == ["polymarket"], excluded
    assert sorted(VENUES["polymarket"].known_instruments(ctx("paper", {"instruments": [MAIN_YES]}))) == [
        MAIN_YES
    ]

    ready, excluded = preflight(ctx("paper", {"instruments": []}))
    assert ready == [] and "instruments" in excluded[0][1]

    deposit = {"instruments": [MAIN_YES], "signature_type": "deposit", "funder": FUNDER}
    # Live : clé EVM du wallet…
    ready, excluded = preflight(ctx("live", deposit))
    assert ready == [] and "wallet import --evm" in excluded[0][1], excluded
    monkeypatch.setenv("BROTRADING_EVM_PRIVATE_KEY", EVM_KEY)
    # … puis les identifiants L2 (rangés par `polymarket setup`)…
    ready, excluded = preflight(ctx("live", deposit))
    assert ready == [] and "polymarket setup" in excluded[0][1], excluded
    for name, value in L2.items():
        monkeypatch.setenv(name, value)
    ready, excluded = preflight(ctx("live", deposit))
    assert [spec.name for spec in ready] == ["polymarket"], excluded

    # … et un funder cohérent avec le type de signature.
    ready, excluded = preflight(ctx("live", {"instruments": [MAIN_YES], "signature_type": "deposit"}))
    assert ready == [] and "funder" in excluded[0][1], excluded
    ready, excluded = preflight(ctx("live", {**deposit, "funder": _signer()}))
    assert ready == [] and "funder" in excluded[0][1], excluded
    ready, excluded = preflight(
        ctx("live", {"instruments": [MAIN_YES], "signature_type": "eoa", "funder": FUNDER})
    )
    assert ready == [] and "funder" in excluded[0][1], excluded
    ready, excluded = preflight(ctx("live", {"instruments": [MAIN_YES], "signature_type": "eoa"}))
    assert [spec.name for spec in ready] == ["polymarket"], excluded
    for _, reason in excluded:
        assert EVM_KEY[2:] not in reason
        for value in L2.values():
            assert value not in reason


# --- câblage live (configs Nautilus) -----------------------------------------------------------------


class _Recorder:
    """Constructeur de nœud factice : note chaque appel et se rend lui-même."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple, dict]] = []

    def __getattr__(self, name: str):
        def method(*args, **kwargs):
            self.calls.append((name, args, kwargs))
            return self

        return method

    def named(self, name: str) -> list[tuple]:
        return [args for called, args, _ in self.calls if called == name]


def _live_ctx(bro_home, monkeypatch, polymarket: dict):
    from brotrading.config import BroConfig
    from brotrading.secrets import SecretStore
    from brotrading.venues import VenueContext

    monkeypatch.setenv("BROTRADING_EVM_PRIVATE_KEY", EVM_KEY)
    for name, value in L2.items():
        monkeypatch.setenv(name, value)
    cfg = BroConfig.model_validate(
        {"strategy": "demo", "venues": {"polymarket": {"enabled": True, **polymarket}}}
    )
    return VenueContext(cfg, "live", bro_home, SecretStore())


def test_live_configs_are_explicit_and_foreign_polymarket_variables_are_dropped(
    bro_home, tmp_path, monkeypatch, caplog
):
    from nautilus_trader.adapters.polymarket import (
        PolymarketDataClientConfig,
        PolymarketDataClientFactory,
        PolymarketExecutionClientConfig,
        PolymarketExecutionClientFactory,
        PolymarketSignatureType,
    )

    from brotrading.venues import VENUES

    for name, value in FOREIGN.items():
        monkeypatch.setenv(name, value)
    ctx = _live_ctx(
        bro_home,
        monkeypatch,
        {"instruments": [MAIN_YES, MAIN_NO], "signature_type": "deposit", "funder": FUNDER},
    )
    recorder = _Recorder()
    with caplog.at_level(logging.WARNING):
        VENUES["polymarket"].install(recorder, ctx)

    # Les variables étrangères sont retirées, nommées dans un WARN, jamais recopiées.
    for name, value in FOREIGN.items():
        assert name not in __import__("os").environ, name
        assert name in caplog.text
        assert value not in caplog.text

    ((data_name, data_factory, data_config),) = recorder.named("add_data_client")
    ((exec_name, exec_factory, exec_config),) = recorder.named("add_exec_client")
    assert isinstance(data_factory, PolymarketDataClientFactory)
    assert isinstance(exec_factory, PolymarketExecutionClientFactory)
    assert isinstance(data_config, PolymarketDataClientConfig)
    assert isinstance(exec_config, PolymarketExecutionClientConfig)
    expected = sorted([MAIN_YES, MAIN_NO])
    assert sorted(str(i) for i in data_config.instrument_config.load_ids) == expected
    assert sorted(str(i) for i in exec_config.instrument_config.load_ids) == expected
    assert str(exec_config.account_id) == "POLYMARKET-001"
    assert exec_config.signature_type == PolymarketSignatureType.Poly1271
    assert str(exec_config.funder).lower() == FUNDER.lower()
    text = repr(exec_config) + str(exec_config)
    assert EVM_KEY[2:] not in text
    for value in L2.values():
        assert value not in text
    assert not recorder.named("add_simulated_exec_client")
    assert (30,) in recorder.named("with_timeout_disconnection_secs")
    assert (30,) in recorder.named("with_delay_post_stop_secs")


LIVE_BUILD = """\
import os
from nautilus_trader.common import Environment
from nautilus_trader.live import LiveNode
from nautilus_trader.model import TraderId
from brotrading.config import BroConfig
from brotrading.secrets import SecretStore
from brotrading.venues import VENUES, VenueContext

cfg = BroConfig.model_validate({"strategy": "demo", "venues": {"polymarket": __VENUE__}})
ctx = VenueContext(cfg, "live", __HOME__, SecretStore())
builder = LiveNode.builder("BroTrading", TraderId("BRO-001"), Environment.LIVE)
builder = VENUES["polymarket"].install(builder, ctx)
print("RESTE", sorted(k for k in os.environ if k.startswith("POLYMARKET_")), flush=True)
node = builder.build()
print("CONSTRUIT", type(node).__name__, flush=True)
"""


def test_live_node_builds_from_the_values_passed_by_brotrading(bro_home, run_py):
    """Nautilus accepte ces configs : le nœud live se construit (sans réseau), sans variable étrangère."""
    venue = {"enabled": True, "instruments": [MAIN_YES], "signature_type": "deposit", "funder": FUNDER}
    script = LIVE_BUILD.replace("__VENUE__", repr(venue)).replace("__HOME__", repr(str(bro_home)))
    env = {**FOREIGN, **L2, "BROTRADING_EVM_PRIVATE_KEY": EVM_KEY}
    result = run_py(script, env=env, timeout=120)
    assert result.code == 0, result.text[-5000:]
    assert "RESTE []" in result.text, result.text[-5000:]
    assert "CONSTRUIT LiveNode" in result.text, result.text[-5000:]
    for value in [EVM_KEY[2:], *L2.values(), *FOREIGN.values()]:
        assert value not in result.text


@pytest.mark.parametrize(
    "signature_type, member", [("eoa", "Eoa"), ("proxy", "PolyProxy"), ("safe", "PolyGnosisSafe")]
)
def test_signature_types_map_to_nautilus(bro_home, monkeypatch, signature_type, member):
    from nautilus_trader.adapters.polymarket import PolymarketSignatureType

    from brotrading.venues import VENUES

    polymarket = {"instruments": [MAIN_YES], "signature_type": signature_type}
    if signature_type != "eoa":
        polymarket["funder"] = FUNDER
    recorder = _Recorder()
    VENUES["polymarket"].install(recorder, _live_ctx(bro_home, monkeypatch, polymarket))
    ((_, _, exec_config),) = recorder.named("add_exec_client")
    assert exec_config.signature_type == getattr(PolymarketSignatureType, member)
    if signature_type == "eoa":
        assert str(exec_config.funder or _signer()).lower() == _signer().lower()


def test_paper_install_uses_the_nautilus_data_client_and_the_sandbox(bro_home, monkeypatch):
    from nautilus_trader.adapters.polymarket import PolymarketDataClientFactory
    from nautilus_trader.adapters.sandbox import SandboxExecutionClientFactory

    from brotrading.config import BroConfig
    from brotrading.secrets import SecretStore
    from brotrading.venues import VENUES, VenueContext

    cfg = BroConfig.model_validate(
        {"strategy": "demo", "venues": {"polymarket": {"enabled": True, "instruments": ALL}}}
    )
    recorder = _Recorder()
    VENUES["polymarket"].install(recorder, VenueContext(cfg, "paper", bro_home, SecretStore()))
    ((_, data_factory, data_config),) = recorder.named("add_data_client")
    ((sim_name, sim_factory, _),) = recorder.named("add_simulated_exec_client")
    assert isinstance(data_factory, PolymarketDataClientFactory)
    assert sorted(str(i) for i in data_config.instrument_config.load_ids) == sorted(ALL)
    assert isinstance(sim_factory, SandboxExecutionClientFactory)
    assert str(sim_name) == "POLYMARKET"
    assert not recorder.named("add_exec_client")


# --- papier, contre le faux serveur ------------------------------------------------------------------

COTES_STRATEGY = """\
from brotrading.strategies import BroStrategy

IIDS = __IIDS__


class Cotes(BroStrategy):
    name = "cotes"

    def on_start(self):
        for iid in IIDS:
            print("SUIVI", iid, self.watch(iid), flush=True)
        self._shown = set()

    def on_quote(self, quote):
        iid = str(quote.instrument_id)
        print("COTE", iid, float(quote.bid_price), float(quote.ask_price),
              float(quote.bid_size), float(quote.ask_size), flush=True)
        if iid not in self._shown:
            self._shown.add(iid)
            inst = self.cache.instrument(quote.instrument_id)
            print("INSTR", iid, type(inst).__name__, inst.quote_currency.code, inst.price_precision,
                  str(inst.price_increment), flush=True)
"""

SUITE_STRATEGY = """\
from brotrading.strategies import BroStrategy

STEPS = __STEPS__
IIDS = __IIDS__


class Suite(BroStrategy):
    name = "suite"

    def on_start(self):
        self._i = -1
        self._step_of = {}
        self._advanced = set()
        self._started = False
        self._ticks = 0
        for iid in IIDS.values():
            self.watch(iid)
        self.every(1, "tic")

    def _begin(self):
        if not self._started:
            self._started = True
            self._next()

    def on_quote(self, quote):
        if self._bro_quote(IIDS["YES"]) is not None and self._bro_quote(IIDS["FYES"]) is not None:
            self._begin()

    def on_timer(self, name):
        print("SOLDES", sorted(self.balances("POLYMARKET").items()), flush=True)
        self._ticks += 1
        if self._ticks >= 5:
            self._begin()

    def _tag(self):
        orders = list(self.cache.orders())
        if orders:
            newest = max(orders, key=lambda o: o.ts_init)
            self._step_of.setdefault(str(newest.client_order_id), self._i)

    def _advance(self, step):
        if step is not None and step == self._i and step not in self._advanced:
            self._advanced.add(step)
            self._next()

    def _next(self):
        self._i += 1
        while self._i < len(STEPS):
            step = STEPS[self._i]
            kind = step[0]
            if kind == "cancel":
                orders = list(self.cache.orders_open())
                print("ETAPE", self._i, "cancel", len(orders), flush=True)
                for order in orders:
                    self._step_of[str(order.client_order_id)] = self._i
                    self.cancel_order(order)
                if orders:
                    return
                self._i += 1
                continue
            iid = IIDS[step[1]]
            if kind == "take":
                verdict = self.take(iid, step[2], step[3])
            elif kind == "sell_market":
                verdict = self.sell(iid, step[2])
            else:
                verdict = self.limit(iid, step[2], step[3], step[4], tif=step[5])
            outcome = "ok" if verdict.ok else f"{verdict.code} {verdict.reason}"
            print("ETAPE", self._i, kind, step[1], outcome, flush=True)
            if verdict.ok:
                self._tag()
                return
            self._i += 1
        print("FIN", round(self.position(IIDS["YES"]), 6), round(self.position(IIDS["FYES"]), 6), flush=True)

    def _step(self, event):
        return self._step_of.get(str(event.client_order_id))

    def on_order_accepted(self, event):
        step = self._step(event)
        print("ACCEPTE", step, flush=True)
        if step is not None and STEPS[step][0] == "limit" and STEPS[step][5] == "GTC":
            self._advance(step)

    def on_order_filled(self, event):
        step = self._step(event)
        print("REMPLI", step, event.order_side, float(event.last_qty), float(event.last_px), flush=True)
        order = self.cache.order(event.client_order_id)
        if order is not None and order.is_closed:
            self._advance(step)

    def on_order_canceled(self, event):
        print("ANNULE", self._step(event), flush=True)
        self._advance(self._step(event))

    def on_order_rejected(self, event):
        print("REJETE", self._step(event), event.reason, flush=True)
        self._advance(self._step(event))

    def on_order_denied(self, event):
        print("REFUSE", self._step(event), event.reason, flush=True)
        self._advance(self._step(event))
"""


class PaperRun:
    def __init__(self, result, journal):
        self.result = result
        self.text = result.text
        self.entries = journal

    def lines(self, prefix: str) -> list[str]:
        return [line for line in self.text.splitlines() if line.startswith(prefix)]

    def step(self, index: int) -> str:
        found = [line for line in self.lines("ETAPE ") if line.split()[1] == str(index)]
        assert found, self.text[-5000:]
        return found[0]

    def fills(self, index: int) -> list[tuple[str, float, float]]:
        rows = []
        for line in self.lines("REMPLI "):
            parts = line.split()
            if parts[1] == str(index):
                rows.append((parts[2], float(parts[3]), float(parts[4])))
        return rows

    def balances(self) -> dict[str, float]:
        lines = self.lines("SOLDES ")
        assert lines, self.text[-5000:]
        found = re.findall(r"\('([^']+)', ([0-9.]+)\)", lines[-1])
        return {code: float(value) for code, value in found}


@pytest.fixture
def paper_run(bro_home, run_py, tmp_path):
    def _run(strategy_code: str, strategy: str, plan: dict | None = None, duration: int = 9) -> PaperRun:
        (tmp_path / "strategies").mkdir(exist_ok=True)
        (tmp_path / "strategies" / f"{strategy}.py").write_text(strategy_code, encoding="utf-8")
        head = (
            f"mode: paper\nstrategy: {strategy}\nrisk:\n  max_order_usd: 20\n"
            "paper:\n  starting_balance_usd: 1000\n"
        )
        cfg = _config(tmp_path, head + _venue())
        journal = tmp_path / "polymarket.jsonl"
        argv = ["run", "--config", cfg, "--duration", str(duration)]
        result = run_py(_scenario(journal, plan or {}, argv), timeout=150)
        return PaperRun(result, read_journal(journal))

    return _run


def _cotes(iids: list[str]) -> str:
    return COTES_STRATEGY.replace("__IIDS__", repr(iids))


def _suite(steps: list) -> str:
    iids = {"YES": MAIN_YES, "NO": MAIN_NO, "FYES": FINE_YES}
    return SUITE_STRATEGY.replace("__STEPS__", repr(steps)).replace("__IIDS__", repr(iids))


def test_paper_quotes_and_instruments_come_from_the_nautilus_client(paper_run):
    run = paper_run(_cotes([MAIN_YES, MAIN_NO, FINE_YES]), "cotes", duration=6)
    assert run.result.code == 0, run.text[-5000:]
    quotes = {}
    for line in run.lines("COTE "):
        _, iid, bid, ask, bid_size, ask_size = line.split()
        quotes[iid] = (float(bid), float(ask), float(bid_size), float(ask_size))
    assert quotes.get(MAIN_YES) == pytest.approx((0.40, 0.45, 100, 50)), run.text[-5000:]
    assert quotes.get(MAIN_NO) == pytest.approx((0.54, 0.58, 80, 60))
    assert quotes.get(FINE_YES) == pytest.approx((0.123, 0.127, 200, 150))
    instruments = {line.split()[1]: line.split()[2:] for line in run.lines("INSTR ")}
    assert instruments[MAIN_YES] == ["BinaryOption", "pUSD", "4", "0.0100"]
    assert instruments[FINE_YES] == ["BinaryOption", "pUSD", "4", "0.0010"]
    # Gamma interrogé par identifiant de condition ; abonnement par jeton `positionIds` (v2).
    keyset = [e for e in run.entries if e["kind"] == "http" and e["path"] == "/markets/keyset"]
    asked = {c for e in keyset for value in e["query"].get("condition_ids", []) for c in value.split(",")}
    assert {MAIN_COND, FINE_COND} <= asked, keyset
    subscribed = {t for e in run.entries if e["kind"] == "ws" for t in e["message"].get("assets_ids", [])}
    assert {MAIN_YES_TOKEN, MAIN_NO_TOKEN} <= subscribed
    assert not {MAIN_YES_CLOB, MAIN_NO_CLOB} & subscribed
    assert not [e for e in run.entries if e["kind"] == "ws" and "auth" in e["message"]]
    assert "<valeur masquée>" not in run.text
    assert "Traceback" not in run.text


def test_paper_limit_cancel_take_and_sell_on_the_sandbox(paper_run):
    steps = [
        ("limit", "YES", "BUY", 10, 0.30, "GTC"),
        ("cancel",),
        ("take", "YES", "BUY", 10),
        ("take", "YES", "SELL", 4),
    ]
    run = paper_run(_suite(steps), "suite", duration=10)
    assert run.result.code == 0, run.text[-5000:]
    assert run.step(0).endswith("ok"), run.step(0)
    assert run.lines("ANNULE 1"), run.text[-5000:]
    assert run.fills(2) == [("BUY", 10.0, 0.45)], run.text[-5000:]  # IOC au prix demandé
    assert run.fills(3) == [("SELL", 4.0, 0.40)], run.text[-5000:]
    assert run.lines("FIN 6.0"), run.text[-5000:]
    assert run.balances().get("pUSD") == pytest.approx(1000 - 4.5 + 1.6, abs=0.05), run.balances()
    sent = [line for line in run.text.splitlines() if "ordre simulé" in line]
    assert len(sent) == 3, sent
    assert all("ordre simulé : LIMIT" in line for line in sent), sent  # take = limite IOC, jamais MARKET
    assert all(MAIN_YES in line for line in sent), sent  # identifiant d'instrument jamais masqué
    assert "<valeur masquée>" not in run.text
    assert "Traceback" not in run.text


def test_order_shape_follows_the_instrument_in_paper(paper_run):
    steps = [
        ("limit", "YES", "BUY", 10, 0.305, "GTC"),  # 0 : hors de la grille (pas 0,01)
        ("limit", "YES", "BUY", 10, 0.995, "GTC"),  # 1 : au-delà de 1 − pas
        ("limit", "YES", "BUY", 3, 0.30, "GTC"),  # 2 : sous le minimum de 5 parts
        ("take", "FYES", "BUY", 5),  # 3 : achat immédiat de 5 × 0,127 < 1 pUSD
        ("sell_market", "YES", 1),  # 4 : ordre au marché
        ("take", "YES", "SELL", 3),  # 5 : vente sans position
        ("limit", "FYES", "BUY", 10, 0.1235, "GTC"),  # 6 : hors de la grille (pas 0,001)
        ("limit", "FYES", "BUY", 10, 0.125, "GTC"),  # 7 : permis (au repos)
        ("limit", "YES", "BUY", 5, 0.10, "GTC"),  # 8 : au repos sous 1 pUSD : permis
    ]
    run = paper_run(_suite(steps), "suite", duration=9)
    assert run.result.code == 0, run.text[-5000:]
    expected = {
        0: "grille",
        1: "0.99",
        2: "minimum",
        3: "1 pusd",
        4: "limit",
        5: "position longue",
        6: "grille",
    }
    for index, fragment in expected.items():
        line = run.step(index)
        assert "ORDER_SHAPE" in line, line
        assert fragment in line.lower(), line
    assert run.step(7).endswith("ok") and run.step(8).endswith("ok"), run.text[-5000:]
    sent = [line for line in run.text.splitlines() if "ordre simulé" in line]
    assert len(sent) == 2, sent  # rien d'autre n'a atteint la Sandbox
    assert not run.lines("REJETE") and not run.lines("REFUSE"), run.text[-5000:]
    assert "Traceback" not in run.text


def test_missing_instrument_is_flagged_and_the_rest_runs(paper_run):
    # La stratégie ne suit que MAIN : l'alerte sur FINE (déclaré, introuvable chez Gamma) vient de la
    # plateforme, pas d'un `watch` raté.
    run = paper_run(_cotes([MAIN_YES]), "cotes", plan={"missing": [FINE_COND]}, duration=6)
    assert run.result.code == 0, run.text[-5000:]
    assert [line for line in run.lines("COTE ") if line.split()[1] == MAIN_YES], run.text[-5000:]
    assert not [line for line in run.lines("COTE ") if line.split()[1] in (FINE_YES, FINE_NO)]
    for missing in (FINE_YES, FINE_NO):
        warned = [line for line in run.text.splitlines() if missing in line and "introuvable" in line.lower()]
        assert warned, run.text[-5000:]
    assert "Traceback" not in run.text


# --- masque et recherche ------------------------------------------------------------------------------


def test_instrument_ids_survive_masking_but_keys_do_not():
    from brotrading.redact import mask_secrets

    line = f"REFUS : BUY {MAIN_YES} : prix hors de la grille ; {FINE_NO} suivi"
    assert mask_secrets(line) == line
    assert EVM_KEY not in mask_secrets(f"clé {EVM_KEY}")
    assert EVM_KEY[2:] not in mask_secrets(f"clé {EVM_KEY[2:]}")
    assert EVM_KEY not in mask_secrets(f"clé {EVM_KEY}-suite")


def test_markets_search_lists_copyable_instrument_ids_of_open_markets(bro_home, cli, tmp_path, monkeypatch):
    import brotrading.net as net

    journal = tmp_path / "search.jsonl"
    monkeypatch.setattr(net, "TRANSPORT", search_transport(journal))
    result = cli("markets", "polymarket", "brotrading")
    assert result.code == 0, result.text
    text = result.text
    for instrument in (MAIN_YES, MAIN_NO, FINE_YES, FINE_NO):
        assert instrument in text, text
    # v2 : jeton `positionIds`, jamais `clobTokenIds`.
    assert MAIN_YES_CLOB not in text and MAIN_NO_CLOB not in text
    # Fermé, suspendu, version inconnue ou absente : écartés.
    for cond in (CLOSED_COND, PAUSED_COND, V3_COND, NOVERSION_COND):
        assert cond not in text, cond
    yes_line = next(line for line in text.splitlines() if MAIN_YES in line)
    assert "Yes" in yes_line and "0.45" in yes_line, yes_line
    assert "Will the BroTrading test market resolve Yes?" in text
    assert "polymarket" in text and "instruments" in text  # extrait de config
    assert "<valeur masquée>" not in text
    entries = read_journal(journal)
    assert entries and all(e["host"] == GAMMA_HOST and e["path"] == "/public-search" for e in entries), (
        entries
    )
    assert entries[0]["params"].get("q") == "brotrading"
    assert not [e for e in entries if e["auth_headers"]]


@pytest.mark.parametrize("mode, code_ok, fragment", [("empty", True, "aucun march"), ("500", False, "500")])
def test_markets_search_reports_empty_results_and_errors(
    bro_home, cli, tmp_path, monkeypatch, mode, code_ok, fragment
):
    import brotrading.net as net

    journal = tmp_path / "search.jsonl"
    monkeypatch.setattr(net, "TRANSPORT", search_transport(journal, {"search": mode}))
    result = cli("markets", "polymarket", "rien")
    assert (result.code == 0) is code_ok, result.text
    assert re.search(fragment, result.text, re.IGNORECASE), result.text
    assert "Traceback" not in result.text
