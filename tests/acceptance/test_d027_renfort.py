"""D-027 : renfort tiré de la relecture indépendante du lot 4 (Jupiter Swap et Jupiter Prediction).

Constats couverts :
- M1 : la liquidation ne soumet pas de tranche sur une plateforme qui a déjà un ordre ouvert ou en vol,
  et un rejet « déjà en cours » de l'adaptateur ne compte pas comme un échec de liquidation ;
- M2 (JUPPRED) : après `/execute`, `Failed` ou un 4xx n'est pas un rejet net. La signature, connue
  avant l'envoi, est écrite dans la trace `inflight` ; la chaîne est relue (`getSignatureStatuses`,
  `getBlockHeight`) jusqu'à `lastValidBlockHeight` : atterrie et réussie = suivi puis fill, atterrie
  en échec ou expirée = rejet net, illisible = statut inconnu (kill switch, CRITICAL). Un statut
  `partiallyfilled` puis `failed` donne un fill partiel lu dans `/history`, sinon un statut inconnu ;
- M3 (`solana_tx`) : frais de priorité (Compute Budget) et de signature comptés dans la sortie SOL du
  payeur et comparés à `prioritizationFeeLamports` ; un virement Token signé par le wallet n'est
  accepté que depuis l'ATA du wallet pour le jeton vendu (et, pour JUPPRED, vers le compte d'ordre) ;
- mineurs m1, m2, m3, m5 à m9, m11, m12 ;
- oracles des mutants survivants de la relecture (MP1, MP2, MP3, MP6b, MP7, MS1, MS2, MS3, ML2, ML5, ML7).

Deux bancs :
- un adaptateur d'exécution sans nœud (vrais clients HTTP et RPC sur les doublures D-027, émetteurs
  d'événements Nautilus enregistrés) pour l'inspection, les issues de `/execute` et les gardes ;
- un nœud live complet (sous-processus) pour la liquidation et les cas principaux de M2.

Doublures : `tests/fixtures/jupiter/jupiter_d027.py` et
`tests/fixtures/jupiter_predict/jupiter_predict_d027.py`, sous-classes des doublures hostiles (les
doublures gelées ne changent pas). Aucun appel réseau réel.
"""

from __future__ import annotations

import asyncio
import base64
import datetime as dt
import io
import json
import logging
import os
import stat
import sys
import time
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from solders.keypair import Keypair
from solders.transaction import VersionedTransaction

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SWAP = FIXTURES / "jupiter"
PREDICT = FIXTURES / "jupiter_predict"
sys.path.insert(0, str(SWAP))
sys.path.insert(0, str(PREDICT))

from jupiter_d027 import SwapDoubleD027  # noqa: E402
from jupiter_double import SOL_MINT, USDC_MINT, read_journal  # noqa: E402
from jupiter_predict_d027 import LAST_VALID, PREDICTION_PROGRAM, PredictDoubleD027  # noqa: E402
from jupiter_predict_double import FEE_RATE_BPS, MARKET_ID, REAL_BUY_PRICE  # noqa: E402

YES = f"{MARKET_ID}-YES.JUPPRED"
SOL_USDC = "SOL/USDC.JUPITER"
SOL_USDT = "SOL/USDT.JUPITER"
USDT_MINT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
RPC_URL = "https://rpc.doublure.test"
API_KEY = "jup-doublure-d027"  # secret-scan: allow clé factice de la doublure
BUSY = "déjà en cours"


# =====================================================================================================
# Banc : un adaptateur d'exécution sans nœud
# =====================================================================================================


class _Clock:
    @staticmethod
    def timestamp_ns() -> int:
        return time.time_ns()


class _Quotes:
    """Le cache du nœud, vu par l'adaptateur JUPPRED : dernière cotation OUI (0,62 / 0,65), d'âge réglable."""

    def __init__(self, age_secs: float = 0.0) -> None:
        self.age = age_secs

    def quote(self, _instrument_id):
        ts = time.time_ns() - int(self.age * 1e9)
        return SimpleNamespace(bid_price=Decimal("0.62"), ask_price=Decimal("0.65"), ts_event=ts, ts_init=ts)


def _bare_init(self, **kwargs) -> None:
    """`ExecutionClient.__init__` sans nœud : seuls le cache et l'horloge servent à l'adaptateur."""
    self.cache = kwargs.get("cache")
    self.clock = kwargs.get("clock")


def _instrumented(cls):
    class Instrumented(cls):
        def generate_order_submitted(self, order, *args, **kwargs):
            self.bench_events.append(("submitted", str(order.client_order_id), {}))

        def generate_order_accepted(self, order, *args, **kwargs):
            self.bench_events.append(("accepted", str(order.client_order_id), {}))

        def generate_order_rejected(self, order, reason, *args, **kwargs):
            self.bench_events.append(("rejected", str(order.client_order_id), {"reason": str(reason)}))

        def generate_order_updated(self, order, venue_order_id, quantity, *args, **kwargs):
            self.bench_events.append(("updated", str(order.client_order_id), {"qty": str(quantity)}))

        def generate_order_filled(
            self, order, venue_order_id, venue_position_id, trade_id, last_qty, last_px, *a
        ):
            self.bench_events.append(
                ("filled", str(order.client_order_id), {"qty": str(last_qty), "px": str(last_px)})
            )

        def generate_account_state(self, *args, **kwargs):
            self.bench_events.append(("account", "", {}))

        def create_task(self, coroutine, name="background"):
            task = asyncio.get_running_loop().create_task(coroutine, name=name)
            self.bench_tasks.append(task)
            return task

    return Instrumented


class _Collect(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


class Bench:
    def __init__(self, venue: str, client, double, journal: Path, home: Path, keypair: Keypair) -> None:
        self.venue = venue
        self.client = client
        self.double = double
        self.journal = journal
        self.home = home
        self.keypair = keypair
        self.entries: list[dict] = []
        self.records: list[logging.LogRecord] = []
        name = "jupiter_predict" if venue == "predict" else "jupiter"
        self.trace_path = home / "inflight" / f"{name}.json"

    def run(self, *orders, together: bool = False, timeout: float = 90.0) -> Bench:
        client = self.client
        client.bench_events, client.bench_tasks = [], []

        async def settle() -> None:
            busy = [t for t in client.bench_tasks if not t.done() and "sold" not in t.get_name()]
            if busy:
                await asyncio.wait(busy)

        async def scenario() -> None:
            await client._connect()
            try:
                for order in orders:
                    await client._submit_order(SimpleNamespace(order=order))
                    if not together:
                        await settle()
                await settle()
            finally:
                await client._disconnect()

        logger = logging.getLogger("brotrading")
        handler, level = _Collect(), logger.level
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
        try:
            asyncio.run(asyncio.wait_for(scenario(), timeout))
        finally:
            logger.removeHandler(handler)
            logger.setLevel(level)
        self.records = handler.records
        self.entries = read_journal(self.journal)
        return self

    # --- lecture ---------------------------------------------------------------------------------

    @property
    def events(self) -> list[tuple]:
        return self.client.bench_events

    def of(self, kind: str, order: str | None = None) -> list[dict]:
        return [e[2] for e in self.events if e[0] == kind and (order is None or e[1] == order)]

    def rejections(self, order: str | None = None) -> list[str]:
        return [e["reason"].lower() for e in self.of("rejected", order)]

    def kind(self, *kinds: str) -> list[dict]:
        return [e for e in self.entries if e.get("kind") in kinds]

    def rpc(self, method: str) -> list[dict]:
        return [e for e in self.kind("rpc") if e.get("rpc_method") == method]

    def signature(self) -> str:
        """Signature (identifiant) de la transaction envoyée au premier `/execute`."""
        body = self.kind("execute")[0]["body"]
        return str(VersionedTransaction.from_bytes(base64.b64decode(body["signedTransaction"])).signatures[0])

    def messages(self, level: int) -> list[str]:
        return [r.getMessage() for r in self.records if r.levelno == level]

    @property
    def kill_engaged(self) -> bool:
        from brotrading.risk import KillSwitch

        return KillSwitch(self.home).engaged

    def summary(self) -> str:
        kinds = [(e.get("kind"), e.get("outcome"), e.get("rpc_method")) for e in self.entries]
        logs = [f"{r.levelname} {r.getMessage()}" for r in self.records if r.levelno >= logging.INFO]
        return f"événements={self.events}\njournal={kinds}\nlogs={logs[-12:]}"


@pytest.fixture
def bench(tmp_path, monkeypatch):
    from nautilus_trader.live.clients import ExecutionClient

    import brotrading.net as net

    monkeypatch.setattr(ExecutionClient, "__init__", _bare_init)
    made: list[Bench] = []

    def _make(venue: str, plan=None, *, quote_age: float = 0.0, fill_timeout: float = 6.0) -> Bench:
        home = tmp_path / f"donnees-{len(made)}"
        home.mkdir()
        if callable(plan):
            plan = plan(home)
        journal = tmp_path / f"journal-{len(made)}.jsonl"
        keypair = Keypair()
        if venue == "predict":
            from brotrading.venues.jupiter_predict.data import SharedPredictHttp
            from brotrading.venues.jupiter_predict.execution import PredictExecutionClient

            double = PredictDoubleD027(journal, plan)
            monkeypatch.setattr(net, "TRANSPORT", double.transport())
            client = _instrumented(PredictExecutionClient)(
                markets=[MARKET_ID],
                shared=SharedPredictHttp(API_KEY, 50),
                keypair=keypair,
                rpc_url=RPC_URL,
                slippage_bps=75,
                fill_timeout_secs=fill_timeout,
                data_dir=home,
                poll_secs=0.5,
                cache=_Quotes(quote_age),
                clock=_Clock(),
            )
        else:
            from brotrading.venues.jupiter.data import SharedHttp
            from brotrading.venues.jupiter.execution import JupiterExecutionClient
            from brotrading.venues.jupiter.instruments import Pair, Token

            double = SwapDoubleD027(journal, plan)
            monkeypatch.setattr(net, "TRANSPORT", double.transport())
            pair = Pair(Token("SOL", SOL_MINT, 9), Token("USDC", USDC_MINT, 6))
            client = _instrumented(JupiterExecutionClient)(
                pairs=[pair],
                shared=SharedHttp(API_KEY, 50),
                keypair=keypair,
                rpc_url=RPC_URL,
                slippage_bps=75,
                data_dir=home,
                cache=None,
                clock=_Clock(),
            )
        made.append(Bench(venue, client, double, journal, home, keypair))
        return made[-1]

    return _make


def _order(cid: str, instrument: str, side: str, qty: str, quote: bool):
    from nautilus_trader.model import InstrumentId, OrderSide, OrderType, Quantity

    return SimpleNamespace(
        client_order_id=cid,
        instrument_id=InstrumentId.from_str(instrument),
        side=OrderSide.BUY if side == "BUY" else OrderSide.SELL,
        order_type=OrderType.MARKET,
        quantity=Quantity.from_str(qty),
        is_quote_quantity=quote,
    )


def predict_buy(cid: str = "O-ACHAT-1", usd: str = "6"):
    return _order(cid, YES, "BUY", usd, True)


def predict_sell(cid: str = "O-VENTE-1", contracts: str = "20"):
    return _order(cid, YES, "SELL", contracts, False)


def swap_buy(cid: str = "O-SWAP-1", usdc: str = "2"):
    return _order(cid, SOL_USDC, "BUY", usdc, True)


def _assert_refused(run: Bench, fragment: str, order: str) -> None:
    reasons = run.rejections(order)
    assert reasons, f"aucun refus\n{run.summary()}"
    assert fragment in reasons[0], f"refus pour une autre raison : {reasons[0]!r}\n{run.summary()}"
    assert run.kind("execute") == [], f"transaction signée et envoyée malgré tout\n{run.summary()}"
    assert run.of("filled") == []


def _assert_filled(run: Bench, order: str) -> None:
    assert run.rejections() == [], run.summary()
    assert run.of("filled", order), run.summary()
    assert len(run.kind("execute")) == 1, run.summary()


# =====================================================================================================
# M3 : inspection avant signature, pièges à la limite exacte des bornes (et MP6b, MP7, MS1 à MS3, m12)
# =====================================================================================================

# Jupiter Prediction : le wallet paie les frais (5 000 lamports par signature) et signe seul ; achat de
# 6 USD (6 000 000 unités USDC), cotation OUI 0,62 / 0,65, `max_slippage_bps` 75.
PREDICT_TRAPS = [
    ("lamports:9995000", None),  # 9 995 000 + 5 000 de frais = la marge de 0,01 SOL, pile
    ("lamports:9995001", "lamports"),  # 1 lamport de trop une fois les frais comptés
    ("create:9990001", "lamports"),  # CreateAccount + 2 signatures (10 000) : 1 lamport de trop
    ("cu:1000000:9995000", None),  # frais de priorité 9 995 000 + 5 000 : pile
    ("cu:1000000:9995001", "lamports"),  # frais de priorité : 1 lamport de trop
    ("cu:500000:19990001", "lamports"),  # 9 995 000,5 lamports, arrondis au-dessus comme Solana
    ("token:escrow:6000000", None),  # le dépôt vers le compte d'ordre, depuis l'ATA USDC du wallet
    ("token:escrow_checked:6000000", None),
    ("token:escrow:6000001", "unités"),  # 1 unité de plus que le dépôt
    ("token:other_source:1000000", "source"),
    ("token:other_mint:1000000", "mint"),
    ("token:third_party:1000000", "destination"),
    ("cost:6000000", None),  # coût de l'ordre = dépôt
    ("cost:6000001", "coût"),  # m12 : coût annoncé au-delà du dépôt
    ("price:654875", None),  # MP7 : 0,65 × (1 + 75 bps) pile
    ("price:654876", "prix plafond"),
]


@pytest.mark.parametrize("outcome, refusal", PREDICT_TRAPS, ids=[t[0] for t in PREDICT_TRAPS])
def test_predict_transaction_is_bounded_to_the_lamport(bench, outcome, refusal):
    run = bench("predict", {"orders": [outcome]}).run(predict_buy())
    if refusal is None:
        _assert_filled(run, "O-ACHAT-1")
    else:
        _assert_refused(run, refusal, "O-ACHAT-1")
    assert not run.kill_engaged
    assert not run.trace_path.exists()


# Jupiter Swap : achat de 2 USDC ; le teneur de marché paie les frais, sauf « payer_cu » (le wallet
# paie et signe seul).
SWAP_TRAPS = [
    ("lamports:10000000", None),
    ("lamports:10000001", "lamports"),  # MS3, MP6b
    ("create:10000001", "lamports"),  # MS1
    ("payer_cu:200000:50000:10000", None),  # 10 000 lamports de priorité, 10 000 annoncés
    ("payer_cu:200000:50000:9999", "annoncés"),
    ("payer_cu:1000000:9995000", None),  # priorité 9 995 000 + 5 000 de frais : pile
    ("payer_cu:1000000:9995001", "lamports"),
    ("token:other_source:1000000", "source"),
    ("token:other_mint:1000000", "mint"),
    ("token:third_party:1000000", "destination"),
]


@pytest.mark.parametrize("outcome, refusal", SWAP_TRAPS, ids=[t[0] for t in SWAP_TRAPS])
def test_swap_transaction_is_bounded_to_the_lamport(bench, outcome, refusal):
    run = bench("swap", {"orders": [outcome]}).run(swap_buy())
    if refusal is None:
        _assert_filled(run, "O-SWAP-1")
    else:
        _assert_refused(run, refusal, "O-SWAP-1")
    assert not run.kill_engaged
    assert not run.trace_path.exists()


# =====================================================================================================
# M2 (banc) : issues de `/execute` relues sur la chaîne, remplissage partiel
# =====================================================================================================


def test_predict_failed_execute_that_landed_in_error_is_a_clean_rejection(bench):
    run = bench("predict", {"executes": ["failed_onchain_err"]}).run(predict_buy())
    statuses = run.rpc("getSignatureStatuses")
    assert statuses, f"statut on-chain jamais lu\n{run.summary()}"
    assert statuses[0]["rpc_params"][0] == [run.signature()]
    reasons = run.rejections("O-ACHAT-1")
    assert reasons and "échec" in reasons[0], run.summary()
    assert run.of("filled") == []
    assert not run.kill_engaged
    assert not run.trace_path.exists()


@pytest.mark.parametrize("chain", ["error", "neterr"])
def test_predict_unreadable_chain_after_failed_execute_is_unknown(bench, chain):
    run = bench("predict", {"executes": ["failed_landed"], "chain": chain}).run(predict_buy())
    assert run.rpc("getSignatureStatuses") or chain == "neterr", run.summary()
    assert run.rejections() == [], f"rejet net sans issue connue\n{run.summary()}"
    assert run.of("filled") == []
    assert run.kill_engaged
    assert run.messages(logging.CRITICAL), run.summary()
    assert run.trace_path.exists()


def test_predict_failed_execute_landing_after_a_few_reads_is_followed(bench):
    # La transaction n'apparaît qu'à la troisième lecture, avant l'expiration de son blockhash.
    run = bench("predict", {"executes": ["failed_landed"], "chain": "late"}).run(predict_buy())
    assert run.rejections() == [], f"rejet net avant l'expiration du blockhash\n{run.summary()}"
    assert len(run.rpc("getSignatureStatuses")) >= 3, run.summary()
    assert len(run.of("filled", "O-ACHAT-1")) == 1, run.summary()
    assert not run.kill_engaged
    assert not run.trace_path.exists()


def _half_fill_micro() -> int:
    fee = 6_000_000 * FEE_RATE_BPS // 10_000 // 2
    return (6_000_000 - 2 * fee) * 1_000_000 // REAL_BUY_PRICE // 2


def test_predict_partial_fill_then_failed_fills_what_history_shows(bench):
    run = bench("predict", {"keeper": "partial"}).run(predict_buy())
    expected = Decimal(_half_fill_micro()) / Decimal(1_000_000)
    fills = run.of("filled", "O-ACHAT-1")
    assert len(fills) == 1, run.summary()
    assert Decimal(fills[0]["qty"]) == expected, fills
    updates = run.of("updated", "O-ACHAT-1")
    assert updates and Decimal(updates[-1]["qty"]) == expected, updates  # l'ordre est clos au partiel
    assert run.rejections() == []
    assert not run.kill_engaged
    assert not run.trace_path.exists()


def test_predict_partial_then_failed_without_history_is_unknown(bench):
    run = bench("predict", {"keeper": "partial_nohist"}).run(predict_buy())
    assert run.rejections() == [], f"rejet net alors qu'une partie a été exécutée\n{run.summary()}"
    assert run.of("filled") == []
    assert run.kill_engaged
    assert run.messages(logging.CRITICAL)
    assert run.trace_path.exists()


# =====================================================================================================
# Parité JUPPRED et mutants survivants (MP1, MP2, MP3, ML7)
# =====================================================================================================


def test_predict_one_order_at_a_time(bench):
    run = bench("predict", {"executes": ["slow:1"]}).run(
        predict_buy("O-ACHAT-1"), predict_buy("O-ACHAT-2"), together=True
    )
    assert run.of("filled", "O-ACHAT-1"), run.summary()
    second = run.rejections("O-ACHAT-2")
    assert second and BUSY in second[0], run.summary()
    assert len(run.kind("create_order")) == 1, run.summary()


def test_predict_kill_switch_refuses_buys_and_lets_sells_through(bench):
    from brotrading.risk import KillSwitch

    made = bench("predict", {"positions": {f"{MARKET_ID}:yes": 20_000_000}})
    KillSwitch(made.home).engage("essai D-027")
    run = made.run(predict_buy("O-ACHAT-1"), predict_sell("O-VENTE-1"))
    refused = run.rejections("O-ACHAT-1")
    assert refused and "kill" in refused[0], run.summary()
    assert run.of("filled", "O-VENTE-1"), run.summary()
    assert len(run.kind("create_order", "close_position")) == 1  # la vente seule
    assert run.rejections("O-VENTE-1") == []


def test_predict_trace_left_before_a_restart_blocks_orders(bench):
    made = bench("predict")
    made.trace_path.parent.mkdir(parents=True)
    made.trace_path.write_text(json.dumps({"order_pubkey": "ordre-d027-77", "signature": "sig-77"}))
    run = made.run(predict_buy())
    assert run.kill_engaged
    assert any("ordre-d027-77" in m for m in run.messages(logging.CRITICAL)), run.summary()
    assert run.rejections("O-ACHAT-1"), run.summary()
    assert run.kind("create_order") == []


@pytest.mark.parametrize("venue", ["predict", "swap"])
def test_unreadable_trace_blocks_orders(bench, venue):
    made = bench(venue)
    made.trace_path.parent.mkdir(parents=True)
    made.trace_path.write_text("{trace tronquée", encoding="utf-8")
    run = made.run(predict_buy() if venue == "predict" else swap_buy())
    assert run.kill_engaged, run.summary()
    assert run.messages(logging.CRITICAL), run.summary()
    assert run.rejections(), run.summary()
    assert run.kind("create_order", "order") == []


# =====================================================================================================
# Mineurs
# =====================================================================================================


@pytest.mark.parametrize("venue", ["predict", "swap"])
def test_m1_kill_switch_posed_while_preparing_a_buy_stops_it_before_execute(bench, venue):
    made = bench(venue, lambda home: {"kill_home": str(home)})
    run = made.run(predict_buy() if venue == "predict" else swap_buy())
    assert run.kind("execute") == [], f"achat envoyé sous kill switch\n{run.summary()}"
    reasons = run.rejections()
    assert reasons and "kill" in reasons[0], run.summary()
    assert not run.trace_path.exists()


def test_m2_unreadable_fill_keeps_the_trace(bench):
    run = bench("predict", {"orders": ["no_contracts"], "history": "empty"}).run(predict_buy())
    assert run.kill_engaged, run.summary()
    assert run.trace_path.exists(), "trace effacée alors que l'issue de l'ordre n'est pas connue"


def test_m3_order_shape_is_checked_before_any_request(bench):
    run = bench("predict").run(predict_buy(usd="3"))
    reasons = run.rejections()
    assert reasons and "5 usd" in reasons[0], run.summary()
    assert run.kind("trading_status", "create_order") == [], run.summary()


def test_m6_trace_carries_the_signature_before_execute(bench):
    made = bench("predict", lambda home: {"trace_file": str(home / "inflight" / "jupiter_predict.json")})
    run = made.run(predict_buy())
    trace = run.kind("execute")[0].get("trace")
    assert isinstance(trace, dict), run.summary()
    assert trace.get("signature") == run.signature(), trace


def test_m6_unknown_status_critical_names_the_trace_and_the_signature(bench):
    run = bench("predict", {"executes": ["timeout_lost"]}, fill_timeout=1.5).run(predict_buy())
    assert run.kill_engaged
    critical = run.messages(logging.CRITICAL)
    assert any(str(run.trace_path) in m and run.signature() in m for m in critical), critical


def test_m7_programs_are_logged_and_a_new_program_warns_once(bench):
    run = bench("predict", {"orders": ["program", "program"]}).run(predict_buy("O-1"), predict_buy("O-2"))
    program = str(PREDICTION_PROGRAM)
    infos = [m for m in run.messages(logging.INFO) if program in m]
    warnings = [m for m in run.messages(logging.WARNING) if program in m]
    assert len(infos) >= 2, run.summary()
    assert len(warnings) == 1, warnings


def test_m7_swap_programs_are_logged_at_info(bench):
    run = bench("swap").run(swap_buy())
    assert any("programmes" in m for m in run.messages(logging.INFO)), run.summary()


def test_m9_stale_quote_is_not_a_reference(bench):
    run = bench("predict", quote_age=30).run(predict_buy())
    reasons = run.rejections()
    assert reasons and "cotation" in reasons[0] and "ancienne" in reasons[0], run.summary()
    assert run.kind("create_order") == []


def test_m5_malformed_log_call_never_shows_a_secret(monkeypatch, capsys):
    from brotrading import logs

    secret = "cle-d027-" + os.urandom(8).hex()
    monkeypatch.setattr(logs, "_secrets", {secret})
    record = logging.LogRecord(
        "brotrading.essai", logging.WARNING, __file__, 1, "valeur %s puis %s", (secret,), None
    )
    logs.SecretFilter().filter(record)
    assert secret not in str(record.msg) and secret not in repr(record.args)
    logging.StreamHandler(io.StringIO()).emit(record)  # erreur de formatage : rapportée sur stderr
    assert secret not in capsys.readouterr().err


def test_m8_trace_and_kill_file_are_written_durably(tmp_path, monkeypatch):
    from brotrading.risk import KillSwitch
    from brotrading.venues.inflight import InflightTrace

    events: list[str] = []
    real_fsync, real_replace = os.fsync, os.replace

    def spy(fd):
        events.append("dossier" if stat.S_ISDIR(os.fstat(fd).st_mode) else "fichier")
        return real_fsync(fd)

    def spy_replace(src, dst):
        events.append("remplacement")
        return real_replace(src, dst)

    # Fichier synchronisé, remplacé, puis dossier synchronisé : `write_durably` ne synchronise le dossier
    # que si `os.O_DIRECTORY` existe, ce qui n'est pas le cas sous Windows (D-042).
    expected = ["fichier", "remplacement"] + (["dossier"] if hasattr(os, "O_DIRECTORY") else [])
    monkeypatch.setattr(os, "fsync", spy)
    monkeypatch.setattr(os, "replace", spy_replace)
    InflightTrace(tmp_path, "essai").write(order_pubkey="ordre")
    assert events == expected, events
    events.clear()
    KillSwitch(tmp_path).engage("essai D-027")
    assert events == expected, events


def test_m11_untrusted_paper_pnl_halts_paper_orders_without_the_shared_kill(tmp_path):
    from brotrading.config import RiskConfig
    from brotrading.risk import DailyPnl, KillSwitch, OrderIntent, RiskGuard

    day = dt.datetime.now(dt.UTC).date().isoformat()
    paper = tmp_path / "pnl" / "paper"
    paper.mkdir(parents=True)
    (paper / f"{day}.json").write_text('{"realized_usd": Infinity}', encoding="utf-8")
    pnl = DailyPnl(tmp_path, keep_positions=False)
    assert not KillSwitch(tmp_path).engaged, "un registre papier douteux arrête aussi le live"
    guard = RiskGuard(RiskConfig(), KillSwitch(tmp_path), pnl.today)
    assert not guard.check(OrderIntent(SOL_USDC, "BUY", 2.0, "essai")).ok
    assert guard.check(OrderIntent(SOL_USDC, "SELL", 2.0, "essai", reduces_exposure=True)).ok

    live = tmp_path / "live"
    (live / "pnl").mkdir(parents=True)
    (live / "pnl" / f"{day}.json").write_text('{"realized_usd": Infinity}', encoding="utf-8")
    DailyPnl(live, keep_positions=True)
    assert KillSwitch(live).engaged  # en live, le kill switch commun reste posé


# =====================================================================================================
# Nœud live complet : liquidation (M1, ML2, ML5) et issues principales de M2
# =====================================================================================================

SWAP_LIVE = """\
mode: live
strategy: attente
risk:
  max_order_usd: {max_usd}
  max_slippage_bps: 75
venues:
  jupiter:
    enabled: true
    pairs: [{pairs}]
    poll_secs: 0.5
    max_requests_per_sec: 50
    rpc_url: https://rpc.doublure.test
"""

ATTENTE = """\
from brotrading.strategies import BroStrategy

IIDS = {iids!r}


class Attente(BroStrategy):
    name = "attente"

    def on_start(self):
        self.every(1, "etat")

    def on_timer(self, name):
        print("POSITIONS", [(iid, self.position(iid)) for iid in IIDS], flush=True)

    def on_order_filled(self, event):
        print("REMPLI", event.order_side, event.last_qty, event.instrument_id, flush=True)

    def on_order_rejected(self, event):
        print("REJETE", event.reason, flush=True)
"""

PREDICT_LIVE = """\
mode: live
strategy: achat
risk:
  max_order_usd: 40
  max_slippage_bps: 75
venues:
  jupiter_predict:
    enabled: true
    markets: [{market}]
    poll_secs: 0.5
    max_requests_per_sec: 50
    rpc_url: https://rpc.doublure.test
    fill_timeout_secs: 4
"""

ACHAT = """\
from brotrading.strategies import BroStrategy

IID = "{iid}"


class Achat(BroStrategy):
    name = "achat"

    def on_start(self):
        self.done = False
        self.watch(IID)

    def on_quote(self, quote):
        if not self.done and str(quote.instrument_id) == IID:
            self.done = True
            verdict = self.take_usd(IID, 6)
            print("ETAPE", "ok" if verdict.ok else verdict.code, flush=True)

    def on_order_filled(self, event):
        print("REMPLI", event.order_side, event.last_qty, flush=True)

    def on_order_rejected(self, event):
        print("REJETE", event.reason, flush=True)
"""


class NodeRun:
    def __init__(self, result, entries: list[dict], home: Path) -> None:
        self.result = result
        self.text = result.text
        self.low = result.text.lower()
        self.entries = entries
        self.home = home

    def kind(self, *kinds: str) -> list[dict]:
        return [e for e in self.entries if e.get("kind") in kinds]

    def rpc(self, method: str) -> list[dict]:
        return [e for e in self.kind("rpc") if e.get("rpc_method") == method]

    def lines(self, prefix: str) -> list[str]:
        return [line for line in self.text.splitlines() if line.startswith(prefix)]

    def sells(self) -> list[dict]:
        return [o for o in self.kind("order") if o["params"].get("inputMint") == SOL_MINT]

    @property
    def kill_engaged(self) -> bool:
        from brotrading.risk import KillSwitch

        return KillSwitch(self.home).engaged

    def tail(self) -> str:
        return self.text[-5000:]


@pytest.fixture
def node_run(bro_home, run_py, tmp_path):
    def _run(venue: str, plan: dict, config: str, strategy: str, source: str, duration: int) -> NodeRun:
        (tmp_path / "strategies").mkdir(exist_ok=True)
        (tmp_path / "strategies" / f"{strategy}.py").write_text(source, encoding="utf-8")
        cfg = tmp_path / "brotrading.yaml"
        cfg.write_text(config, encoding="utf-8")
        journal = tmp_path / f"{venue}.jsonl"
        folder, module = (SWAP, "jupiter_d027") if venue == "swap" else (PREDICT, "jupiter_predict_d027")
        keypair = Keypair()
        argv = ["run", "--config", str(cfg), "--live", "--duration", str(duration)]
        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(folder)!r})\n"
            f"from {module} import install\n"
            f"install({str(journal)!r}, {plan!r})\n"
            "from brotrading.cli import main\n"
            f"sys.exit(main({argv!r}))\n"
        )
        env = {
            "BROTRADING_SOLANA_PRIVATE_KEY": str(keypair),
            "BROTRADING_JUPITER_API_KEY": "jup-doublure-" + os.urandom(12).hex(),
            "BROTRADING_I_UNDERSTAND_LIVE": "yes",
        }
        result = run_py(script, env=env, timeout=240)
        return NodeRun(result, read_journal(journal), bro_home)

    return _run


def _seed_and_flatten(home: Path, positions: dict[str, float]) -> None:
    """Positions gardées par le registre live, puis kill switch avec liquidation, avant le démarrage."""
    from brotrading.risk import KillSwitch

    day = dt.datetime.now(dt.UTC).date().isoformat()
    (home / "pnl").mkdir(parents=True, exist_ok=True)
    kept = {
        iid: {"qty": qty, "cost": 150.0, "mark": None, "ref": None, "day": day}
        for iid, qty in positions.items()
    }
    (home / "pnl" / "positions.json").write_text(json.dumps(kept), encoding="utf-8")
    KillSwitch(home).engage("essai D-027 : liquidation", flatten=True)


def _flat_at_the_end(run: NodeRun, iids: list[str]) -> None:
    last = run.lines("POSITIONS")
    assert last, run.tail()
    for iid in iids:
        assert f"('{iid}', 0.0)" in last[-1], last[-1]


# --- M1 : une tranche à la fois par plateforme ------------------------------------------------------


def _no_chunk_sent_to_a_busy_venue(run: NodeRun) -> None:
    """Une tranche ne part que vers une plateforme sans ordre ouvert. Un rejet « déjà en cours » ne peut
    venir que juste après un fill (l'adaptateur relit le wallet avant de se libérer), au plus un par
    fill ; un rejet avant tout fill, ou plusieurs par fill, est une tranche envoyée pendant un ordre."""
    fills = busy = 0
    for line in run.text.splitlines():
        low = line.lower()
        if "ordre rempli :" in low:
            fills += 1
        elif "rejeté par la plateforme" in low and BUSY in low:
            busy += 1
            assert busy <= fills, f"tranche soumise pendant un ordre en vol ({busy} rejets, {fills} fills)"


def test_m1_flatten_sends_one_chunk_at_a_time_on_a_slow_execute(node_run, bro_home):
    # `/execute` répond en 4 s : trois tours de surveillance (1 s) passent pendant chaque tranche.
    _seed_and_flatten(bro_home, {SOL_USDC: 0.02})
    run = node_run(
        "swap",
        {"executes": ["slow:4"] * 4},
        SWAP_LIVE.format(max_usd=2, pairs="SOL/USDC"),
        "attente",
        ATTENTE.format(iids=[SOL_USDC]),
        duration=20,
    )
    assert run.result.code == 0, run.tail()
    _no_chunk_sent_to_a_busy_venue(run)
    assert "liquidation impossible" not in run.low, run.tail()
    sells = run.sells()
    assert len(sells) >= 2, run.tail()  # 0,02 SOL en tranches de 1,90 USD au plus
    assert sum(int(o["params"]["amount"]) for o in sells) == 20_000_000, sells
    assert "liquidation terminée" in run.low, run.tail()
    _flat_at_the_end(run, [SOL_USDC])


def test_m1_flatten_two_instruments_of_one_venue_one_after_the_other(node_run, bro_home):
    _seed_and_flatten(bro_home, {SOL_USDC: 0.01, SOL_USDT: 0.01})
    run = node_run(
        "swap",
        {"executes": ["slow:4", "slow:4"]},
        SWAP_LIVE.format(max_usd=10, pairs="SOL/USDC, SOL/USDT"),
        "attente",
        ATTENTE.format(iids=[SOL_USDC, SOL_USDT]),
        duration=18,
    )
    assert run.result.code == 0, run.tail()
    _no_chunk_sent_to_a_busy_venue(run)
    assert "liquidation impossible" not in run.low, run.tail()
    sold = sorted((o["params"]["outputMint"], o["params"]["amount"]) for o in run.sells())
    assert sold == sorted([(USDC_MINT, "10000000"), (USDT_MINT, "10000000")]), sold
    _flat_at_the_end(run, [SOL_USDC, SOL_USDT])


def test_m1_busy_rejection_is_not_a_flatten_failure(node_run, bro_home):
    # Après chaque fill, l'adaptateur relit le wallet (RPC lent ici) et reste occupé : l'ordre est déjà
    # rempli pour le cache, la tranche suivante part et l'adaptateur la rejette « déjà en cours ».
    _seed_and_flatten(bro_home, {SOL_USDC: 0.02})
    run = node_run(
        "swap",
        {"rpc_slow": 1.3},
        SWAP_LIVE.format(max_usd=2, pairs="SOL/USDC"),
        "attente",
        ATTENTE.format(iids=[SOL_USDC]),
        duration=20,
    )
    assert run.result.code == 0, run.tail()
    assert BUSY in run.low, run.tail()  # le cas visé s'est produit
    assert "liquidation impossible" not in run.low, run.tail()
    assert sum(int(o["params"]["amount"]) for o in run.sells()) == 20_000_000, run.sells()
    _flat_at_the_end(run, [SOL_USDC])


# --- ML2 : un fill remet à zéro le compte des refus de suite ----------------------------------------


def test_ml2_a_fill_resets_the_flatten_failure_count(node_run, bro_home):
    _seed_and_flatten(bro_home, {SOL_USDC: 0.03})
    executes = ["failed:6001", "failed:6001", "success"] * 2
    run = node_run(
        "swap",
        {"executes": executes},
        SWAP_LIVE.format(max_usd=2, pairs="SOL/USDC"),
        "attente",
        ATTENTE.format(iids=[SOL_USDC]),
        duration=18,
    )
    assert run.result.code == 0, run.tail()
    assert "liquidation impossible" not in run.low, run.tail()
    assert len([e for e in run.kind("execute") if e.get("outcome") == "success"]) == 3, run.tail()
    _flat_at_the_end(run, [SOL_USDC])


# --- ML5 : pas de poussière à la liquidation --------------------------------------------------------


def test_ml5_flatten_sells_a_float_artefact_position_exactly(node_run, bro_home):
    _seed_and_flatten(bro_home, {SOL_USDC: 0.3 - 0.1})  # 0.19999999999999998
    run = node_run(
        "swap",
        {},
        SWAP_LIVE.format(max_usd=40, pairs="SOL/USDC"),
        "attente",
        ATTENTE.format(iids=[SOL_USDC]),
        duration=9,
    )
    assert run.result.code == 0, run.tail()
    assert [o["params"]["amount"] for o in run.sells()] == ["200000000"], run.tail()


# --- M2 (nœud) : `Failed` ou 4xx relus sur la chaîne (remplace deux cas d'IT-10) ---------------------


def _predict_node(node_run, bro_home, plan: dict, duration: int = 12) -> NodeRun:
    plan = {**plan, "trace_file": str(bro_home / "inflight" / "jupiter_predict.json")}
    return node_run(
        "predict", plan, PREDICT_LIVE.format(market=MARKET_ID), "achat", ACHAT.format(iid=YES), duration
    )


def _signature(execute: dict) -> str:
    raw = base64.b64decode(execute["body"]["signedTransaction"])
    return str(VersionedTransaction.from_bytes(raw).signatures[0])


@pytest.mark.parametrize("outcome", ["failed_landed", "400_landed"])
def test_m2_failed_or_4xx_execute_that_landed_is_followed_and_filled(node_run, bro_home, outcome):
    run = _predict_node(node_run, bro_home, {"executes": [outcome]})
    assert run.result.code == 0, run.tail()
    assert not run.lines("REJETE"), run.lines("REJETE")  # la transaction a atterri : pas de rejet net
    assert run.lines("REMPLI"), run.tail()
    executes = run.kind("execute")
    assert len(executes) == 1, executes
    signature = _signature(executes[0])
    statuses = run.rpc("getSignatureStatuses")
    assert statuses and statuses[0]["rpc_params"][0] == [signature], run.tail()
    assert (executes[0].get("trace") or {}).get("signature") == signature, executes[0].get("trace")
    assert not run.kill_engaged
    assert not (bro_home / "inflight" / "jupiter_predict.json").exists()


@pytest.mark.parametrize("outcome", ["failed_lost", "400_lost"])
def test_m2_failed_or_4xx_execute_that_never_landed_is_rejected_after_expiry(node_run, bro_home, outcome):
    run = _predict_node(node_run, bro_home, {"executes": [outcome]})
    assert run.result.code == 0, run.tail()
    assert len(run.kind("create_order")) == 1
    executes = run.kind("execute")
    assert len(executes) == 1, executes
    signature = _signature(executes[0])
    statuses = run.rpc("getSignatureStatuses")
    assert statuses, "rejet sans avoir lu la chaîne : la transaction signée a pu atterrir"
    assert all(s["rpc_params"][0] == [signature] for s in statuses), statuses
    reads = len(run.rpc("getBlockHeight"))  # hauteurs rendues : LAST_VALID - 3, puis +2 à chaque lecture
    assert reads and LAST_VALID - 3 + 2 * (reads - 1) > LAST_VALID, f"rejet avant l'expiration ({reads})"
    rejected = run.lines("REJETE")
    assert rejected and "expir" in rejected[0].lower(), run.tail()
    assert (executes[0].get("trace") or {}).get("signature") == signature, executes[0].get("trace")
    assert "ordre rempli" not in run.low
    assert not run.kill_engaged
    assert "CRITICAL" not in run.text
    assert not (bro_home / "inflight" / "jupiter_predict.json").exists()


def test_m2_partial_fill_then_failed_reaches_the_strategy(node_run, bro_home):
    run = _predict_node(node_run, bro_home, {"keeper": "partial"})
    assert run.result.code == 0, run.tail()
    expected = f"{Decimal(_half_fill_micro()) / Decimal(1_000_000)}"
    filled = run.lines("REMPLI")
    assert filled and expected in filled[0], run.tail()
    assert not run.lines("REJETE")
    assert not run.kill_engaged
