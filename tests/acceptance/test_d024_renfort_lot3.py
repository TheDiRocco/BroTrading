"""D-024 (renfort du lot 3) : Jupiter Swap, et parité Jupiter Prediction (JUPPRED) quand elle s'applique.

Tiré de la relecture indépendante du lot 3 (constats B1 à B3, M1 à M4, mineurs, mutants survivants).
Lignes de conduite tenues ici (registre, D-024) :
- un ordre à la fois, visible : jamais deux swaps en vol, une seule exécution par intention ;
- après l'envoi, jamais de rejet net : après un premier envoi ambigu, seul un succès conclut ;
  une exception après l'envoi = statut inconnu (kill switch, CRITICAL) ;
- trace durable `<données>/inflight/<plateforme>.json` avant l'envoi ; présente au démarrage = kill ;
- sous kill switch, une vente passe (liquidation), un achat non ;
- inspection de la transaction avant signature (programmes connus, bornes System et Token) ;
- `x-ratelimit-reset` (doc Jupiter) et `Retry-After` réellement respectés.

Doublures : sous-classes hostiles des doublures gelées (`jupiter_hostile.py`,
`jupiter_predict_hostile.py`). Aucun appel réseau réel, aucune vraie clé.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from solders.keypair import Keypair

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SWAP = FIXTURES / "jupiter"
PREDICT = FIXTURES / "jupiter_predict"
sys.path.insert(0, str(SWAP))
sys.path.insert(0, str(PREDICT))

from jupiter_double import BONK_MINT, SOL_MINT, USDC_MINT, read_journal  # noqa: E402
from jupiter_hostile import DEFAULT_SIGNATURE, HostileDouble  # noqa: E402
from jupiter_predict_double import MARKET_ID  # noqa: E402
from jupiter_predict_hostile import HostilePredictDouble  # noqa: E402

PYUSD_MINT = "2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo"

SWAP_CONFIG = """\
mode: live
strategy: {strategy}
strategies:
  demo:
    instrument: SOL/USDC.JUPITER
    amount_usd: 2
    interval_secs: {interval}
risk:
  max_order_usd: 10
  max_slippage_bps: 75
venues:
  jupiter:
    enabled: true
    pairs: [{pairs}]
{tokens}    poll_secs: 0.5
    max_requests_per_sec: 50
    rpc_url: https://rpc.doublure.test
"""

INSISTANT = """\
from brotrading.strategies import BroStrategy


class Insistant(BroStrategy):
    name = "insistant"

    def on_start(self):
        self.watch("SOL/USDC.JUPITER")
        self.every(0.5, "achat")

    def on_timer(self, name):
        verdict = self.take_usd("SOL/USDC.JUPITER", 2)
        print("ESSAI", "ok" if verdict.ok else verdict.code, flush=True)
"""

FLAT = """\
from brotrading.strategies import BroStrategy
from brotrading.risk import KillSwitch
from brotrading.paths import data_dir


class Flat(BroStrategy):
    name = "flat"

    def on_start(self):
        self.done = False
        self.watch("SOL/USDC.JUPITER")
        self.every(1, "position")

    def on_quote(self, quote):
        if not self.done:
            self.done = True
            self.take_usd("SOL/USDC.JUPITER", 2)

    def on_order_filled(self, event):
        print("REMPLI", event.order_side, event.last_qty, flush=True)
        if not KillSwitch(data_dir()).engaged:
            KillSwitch(data_dir()).engage("essai de liquidation", flatten=True)

    def on_timer(self, name):
        print("POSITION", self.position("SOL/USDC.JUPITER"), flush=True)
"""

SOLDE = """\
from nautilus_trader.model import Currency, Venue
from brotrading.strategies import BroStrategy


class Solde(BroStrategy):
    name = "solde"

    def on_start(self):
        self.every(1, "solde")

    def on_timer(self, name):
        print("SOLDES", sorted(self.balances("JUPITER").items()), flush=True)
        account = self.portfolio.account(Venue("JUPITER"))
        if account is not None:
            print("SOL_EXACT", account.balance_total(Currency.from_str("SOL")), flush=True)
"""


class Run:
    def __init__(self, result, entries, home, wallet, api_key, secret):
        self.result = result
        self.text = result.text
        self.low = result.text.lower()
        self.entries = entries
        self.home = home
        self.wallet = wallet
        self.api_key = api_key
        self.secret = secret

    def kind(self, *kinds: str) -> list[dict]:
        return [e for e in self.entries if e["kind"] in kinds]

    def executes_of(self, request_id: str) -> list[dict]:
        return [e for e in self.kind("execute") if e.get("request_id") == request_id]

    def lines(self, prefix: str) -> list[str]:
        return [line for line in self.text.splitlines() if line.startswith(prefix)]

    @property
    def kill_engaged(self) -> bool:
        from brotrading.risk import KillSwitch

        return KillSwitch(self.home).engaged

    def no_secret(self) -> None:
        log_file = self.home / "logs" / "brotrading.log"
        for text in (self.text, log_file.read_text(encoding="utf-8") if log_file.exists() else ""):
            assert self.api_key not in text
            assert self.secret not in text


@pytest.fixture
def swap_run(bro_home, run_py, tmp_path):
    def _run(
        plan=None,
        strategy="demo",
        duration=8,
        interval=1,
        prelude="",
        source=None,
        pairs="SOL/USDC",
        tokens="",
    ) -> Run:
        if source is not None:
            (tmp_path / "strategies").mkdir(exist_ok=True)
            (tmp_path / "strategies" / f"{strategy}.py").write_text(source, encoding="utf-8")
        cfg = tmp_path / "brotrading.yaml"
        cfg.write_text(
            SWAP_CONFIG.format(strategy=strategy, interval=interval, pairs=pairs, tokens=tokens),
            encoding="utf-8",
        )
        journal = tmp_path / "jupiter.jsonl"
        keypair = Keypair()
        api_key = "jup-doublure-" + os.urandom(12).hex()
        argv = ["run", "--config", str(cfg), "--live", "--duration", str(duration)]
        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(SWAP)!r})\n"
            "from jupiter_hostile import install\n"
            f"install({str(journal)!r}, {plan or {}!r})\n"
            f"{prelude}\n"
            "from brotrading.cli import main\n"
            f"sys.exit(main({argv!r}))\n"
        )
        env = {
            "BROTRADING_SOLANA_PRIVATE_KEY": str(keypair),
            "BROTRADING_JUPITER_API_KEY": api_key,
            "BROTRADING_I_UNDERSTAND_LIVE": "yes",
        }
        result = run_py(script, env=env, timeout=240)
        return Run(result, read_journal(journal), bro_home, str(keypair.pubkey()), api_key, str(keypair))

    return _run


def _buys(run: Run) -> list[dict]:
    return [o for o in run.kind("order") if o["params"].get("inputMint") == USDC_MINT]


# --- O-091 (B1) : un ordre à la fois, visible ------------------------------------------------------


def test_slow_execute_demo_never_buys_twice_in_a_row(swap_run):
    run = swap_run({"executes": ["slow:2.5"] * 4}, duration=9, interval=1)
    assert run.result.code == 0, run.text[-4000:]
    mints = [o["params"]["inputMint"] for o in run.kind("order")]
    assert mints and mints[0] == USDC_MINT, run.text[-4000:]
    assert all(a != b for a, b in zip(mints, mints[1:], strict=False)), mints  # achat, vente, achat…
    assert "ordre rempli" in run.low
    assert not run.kill_engaged


def test_adapter_never_has_two_swaps_in_flight(swap_run):
    run = swap_run({"executes": ["slow:3"] * 4}, strategy="insistant", source=INSISTANT, duration=7)
    assert run.result.code == 0, run.text[-4000:]
    starts = {e["request_id"]: e["t"] for e in run.kind("execute_start")}
    ends = {e["request_id"]: e["t"] for e in run.kind("execute")}
    assert starts, run.text[-4000:]
    windows = [(starts[r], ends.get(r, float("inf"))) for r in starts]
    for order in run.kind("order"):
        assert not any(a < order["t"] < b for a, b in windows), (
            order,
            windows,
        )  # aucun /order pendant un swap
    assert len(_buys(run)) <= len(windows) + 1
    assert not run.kill_engaged


# --- O-092 (B2) et mutants M03, M04 : après un envoi ambigu, seul un succès conclut ------------------


@pytest.mark.parametrize(
    "executes",
    [
        ["timeout", "failed:-2003"],
        ["500", "400:-2"],
        ["timeout", "failed:-1005"],
        ["timeout", "failed:-1"],
        ["failed:-1000", "failed:-1000"],
    ],
)
def test_definitive_looking_answer_after_ambiguous_send_is_unknown(swap_run, executes):
    run = swap_run({"executes": list(executes)})
    assert run.result.code == 0, run.text[-4000:]
    orders = run.kind("order")
    assert len(orders) == 1, orders  # aucun nouvel achat
    assert len(run.executes_of(orders[0]["request_id"])) == 2
    assert run.kill_engaged
    assert "CRITICAL" in run.text and "statut inconnu" in run.low
    assert "ordre rempli" not in run.low
    run.no_secret()


# --- O-093 (B3) : une exception après l'envoi n'est jamais un rejet net -----------------------------


def test_exception_after_execute_is_unknown_not_rejected(swap_run):
    run = swap_run({"executes": ["success_garbled"]})
    assert run.result.code == 0, run.text[-4000:]
    assert len(run.kind("order")) == 1, run.kind("order")
    assert run.kill_engaged
    assert "CRITICAL" in run.text
    assert "avant envoi" not in run.low


# --- O-094 (M1) : la transaction est inspectée avant signature ---------------------------------------


@pytest.mark.parametrize("outcome", ["drain", "approve", "close_third", "unknown_program"])
def test_trapped_transaction_is_never_signed(swap_run, outcome):
    run = swap_run({"orders": [outcome]})
    assert run.result.code == 0, run.text[-4000:]
    first = run.kind("order")[0]
    assert first["outcome"] == outcome
    assert run.executes_of(first["request_id"]) == []  # rien n'est signé ni envoyé
    assert "rejeté" in run.low
    assert not run.kill_engaged


def test_realistic_transaction_with_known_programs_is_signed(swap_run):
    run = swap_run({"orders": ["legit_full"]})
    assert run.result.code == 0, run.text[-4000:]
    first = run.kind("order")[0]
    executes = run.executes_of(first["request_id"])
    assert len(executes) == 1 and executes[0]["sig_ok"], run.text[-4000:]
    assert "ordre rempli" in run.low


def test_wrong_mint_in_order_reply_is_refused(swap_run):
    run = swap_run({"orders": ["wrong_mint"]})
    first = run.kind("order")[0]
    assert run.executes_of(first["request_id"]) == []
    assert "rejeté" in run.low and "jetons" in run.low


def test_wallet_not_signer_is_refused_with_its_own_reason(swap_run):
    run = swap_run({"orders": ["foreign"]})
    first = run.kind("order")[0]
    assert run.executes_of(first["request_id"]) == []
    assert "signataire" in run.low
    assert "erreur interne" not in run.low


# --- O-095 (M2) : issues connues sans kill switch ----------------------------------------------------


@pytest.mark.parametrize("executes", [["failed:6001"], ["failed:-1007"], ["429"] * 8])
def test_known_outcomes_reject_without_kill_switch(swap_run, executes):
    run = swap_run({"executes": list(executes)})
    assert run.result.code == 0, run.text[-4000:]
    first = run.kind("order")[0]
    if executes[0].startswith("failed"):
        assert len(run.executes_of(first["request_id"])) == 1  # atterri en échec : pas de resoumission
    assert "rejeté" in run.low
    assert not run.kill_engaged
    assert "CRITICAL" not in run.text


# --- O-096 (M3) : arrêt pendant un /execute, trace durable ----------------------------------------


def test_stop_during_long_execute_engages_kill_and_leaves_a_trace(swap_run):
    run = swap_run({"executes": ["slow:30"]}, interval=60, duration=3)
    assert run.kind("execute_start"), run.text[-4000:]
    assert len(run.kind("order")) == 1  # rien n'est envoyé après la demande d'arrêt
    assert run.kill_engaged
    assert "CRITICAL" in run.text
    trace = run.home / "inflight" / "jupiter.json"
    assert trace.exists()
    assert json.loads(trace.read_text(encoding="utf-8"))["request_id"] == "req-1"


def test_unresolved_trace_at_start_engages_kill_and_blocks_orders(swap_run, bro_home):
    (bro_home / "inflight").mkdir()
    (bro_home / "inflight" / "jupiter.json").write_text(
        json.dumps({"request_id": "req-77", "signature": "sig-77"}), encoding="utf-8"
    )
    run = swap_run(duration=4)
    assert run.result.code == 0, run.text[-4000:]
    assert run.kind("order") == []
    assert run.kill_engaged
    assert "CRITICAL" in run.text and "req-77" in run.text


# --- O-097 (M4, N1) : kill --flatten liquide en live ------------------------------------------------


def test_kill_flatten_sells_the_position_on_jupiter(swap_run):
    run = swap_run(strategy="flat", source=FLAT, duration=9)
    assert run.result.code == 0, run.text[-4000:]
    sells = [o for o in run.kind("order") if o["params"].get("inputMint") == SOL_MINT]
    assert len(_buys(run)) == 1
    assert sells and sells[0]["params"]["amount"] == "13293334", run.text[-4000:]
    assert any("SELL" in line for line in run.lines("REMPLI")), run.text[-4000:]
    assert run.lines("POSITION")[-1].endswith(" 0.0"), run.lines("POSITION")


def test_buy_is_still_refused_under_kill_switch(swap_run, bro_home):
    from brotrading.risk import KillSwitch

    KillSwitch(bro_home).engage("essai")
    run = swap_run(strategy="insistant", source=INSISTANT, duration=4)
    assert run.result.code == 0, run.text[-4000:]
    assert _buys(run) == []


# --- O-098 (m1, M17) : débit ---------------------------------------------------------------------------


def _quote_times(tmp_path, monkeypatch, plan):
    import brotrading.net as net
    from brotrading.venues.jupiter.http import JupiterHttp

    journal = tmp_path / "http.jsonl"
    monkeypatch.setattr(net, "TRANSPORT", HostileDouble(journal, plan).transport())

    async def scenario():
        http = JupiterHttp(api_key=None, max_requests_per_sec=20)
        try:
            return await http.order(input_mint=USDC_MINT, output_mint=SOL_MINT, amount=1_000_000)
        finally:
            await http.aclose()

    result = asyncio.run(scenario())
    assert isinstance(result, dict) and result["outAmount"], result
    return [e["t"] for e in read_journal(journal) if e["kind"] == "quote"]


def test_x_ratelimit_reset_is_honoured(tmp_path, monkeypatch):
    times = _quote_times(tmp_path, monkeypatch, {"quotes": ["429reset:3"]})
    assert len(times) == 2
    assert 1.9 <= times[1] - times[0] < 10


def test_retry_after_longer_than_backoff_is_honoured(tmp_path, monkeypatch):
    times = _quote_times(tmp_path, monkeypatch, {"quotes": ["429:3"]})
    assert len(times) == 2
    assert times[1] - times[0] >= 2.9


def test_predict_http_honours_x_ratelimit_reset(tmp_path, monkeypatch):
    import brotrading.net as net
    from brotrading.venues.jupiter_predict.http import PredictHttp

    journal = tmp_path / "predict.jsonl"
    monkeypatch.setattr(
        net, "TRANSPORT", HostilePredictDouble(journal, {"markets": ["429reset:3"]}).transport()
    )

    async def scenario():
        http = PredictHttp("jup-doublure-cle", max_requests_per_sec=20)
        try:
            return await http.market(MARKET_ID)
        finally:
            await http.aclose()

    market = asyncio.run(scenario())
    assert market
    times = [e["t"] for e in read_journal(journal) if e["kind"] == "market"]
    assert len(times) == 2
    assert 1.9 <= times[1] - times[0] < 10


def test_execute_does_not_wait_behind_the_read_limiter(tmp_path, monkeypatch):
    import brotrading.net as net
    from brotrading.venues.jupiter.http import JupiterHttp

    journal = tmp_path / "http.jsonl"
    monkeypatch.setattr(net, "TRANSPORT", HostileDouble(journal).transport())
    taker = str(Keypair().pubkey())

    async def scenario():
        http = JupiterHttp(
            api_key="jup-doublure-cle",  # secret-scan: allow clé factice de la doublure
            max_requests_per_sec=1,
        )
        try:
            order = await http.order(
                input_mint=USDC_MINT, output_mint=SOL_MINT, amount=2_000_000, taker=taker
            )
            return await http.execute(order["transaction"], order["requestId"])
        finally:
            await http.aclose()

    asyncio.run(scenario())
    entries = read_journal(journal)
    order_t = next(e["t"] for e in entries if e["kind"] == "order")
    execute_t = next(e["t"] for e in entries if e["kind"] == "execute")
    assert execute_t - order_t < 0.5  # `/execute` a son propre quota


# --- O-099 (m2, m5, m11) ----------------------------------------------------------------------------


def test_unsigned_rfq_slot_is_never_shown_as_the_signature(swap_run):
    run = swap_run({"orders": ["rfq"], "executes": ["timeout", "timeout"]})
    assert run.kill_engaged
    assert "CRITICAL" in run.text
    assert DEFAULT_SIGNATURE not in run.text


def test_large_sol_balance_is_exact_to_the_lamport(swap_run):
    run = swap_run({"sol_lamports": 98_765_432_987_654_321}, strategy="solde", source=SOLDE, duration=5)
    assert run.result.code == 0, run.text[-4000:]
    exact = run.lines("SOL_EXACT")
    assert exact and "98765432.987654321" in exact[-1], exact


def test_rejection_reason_never_carries_the_api_key(swap_run):
    run = swap_run({"orders": ["echo_key"]})
    assert run.result.code == 0, run.text[-4000:]
    assert "rejeté" in run.low
    run.no_secret()


# --- O-101 (m4) : RPC en panne au démarrage ---------------------------------------------------------


def test_rpc_down_at_start_blocks_every_order(swap_run):
    run = swap_run({"rpc_down": True}, duration=5)
    assert run.result.code == 0, run.text[-4000:]
    assert run.kind("order") == []
    assert "aucun ordre tant que l'état du compte n'est pas connu" in run.low


# --- O-102 (m6, m7) : jetons déclarés et `markets` ----------------------------------------------------


JUPITER_PAPER = "mode: paper\nstrategy: demo\nvenues:\n  jupiter:\n    enabled: true\n"


@pytest.mark.parametrize(
    "section, expected",
    [
        (f"    tokens:\n      EUR: {{mint: '{BONK_MINT}', decimals: 5}}\n", "EUR"),
        (f"    tokens:\n      SOL: {{mint: '{BONK_MINT}', decimals: 5}}\n", "SOL"),
        (
            f"    tokens:\n      AAA: {{mint: '{BONK_MINT}', decimals: 5}}\n"
            f"      BBB: {{mint: '{BONK_MINT}', decimals: 5}}\n",
            "mint",
        ),
        (f"    tokens:\n      MYUSD: {{mint: '{USDC_MINT}', decimals: 6}}\n", "mint"),
    ],
)
def test_declared_token_cannot_shadow_a_currency_or_reuse_a_mint(bro_home, cli, tmp_path, section, expected):
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(JUPITER_PAPER + section, encoding="utf-8")
    result = cli("config", "check", "--config", str(cfg))
    assert result.code != 0, result.text
    assert expected in result.text
    assert "Traceback" not in result.text


def test_markets_proposes_the_verified_token_and_never_shadows_a_builtin(
    bro_home, cli, tmp_path, monkeypatch
):
    import brotrading.net as net

    fake = [
        {
            "id": "Fake1111111111111111111111111111111111111bonk",
            "name": "Bonk",
            "symbol": "Bonk",
            "decimals": 5,
            "isVerified": False,
            "tags": [],
        },
        {
            "id": "Fake1111111111111111111111111111111111111soL1",
            "name": "Solana",
            "symbol": "SOL",
            "decimals": 9,
            "isVerified": False,
            "tags": [],
        },
    ]
    monkeypatch.setattr(
        net, "TRANSPORT", HostileDouble(tmp_path / "s.jsonl", {"catalogue_extra": fake}).transport()
    )
    result = cli("markets", "jupiter", "bonk")
    assert result.code == 0, result.text
    snippet = result.text.split("brotrading.yaml", 1)[-1]
    assert BONK_MINT in snippet and "Fake" not in snippet, result.text
    result = cli("markets", "jupiter", "sol")
    assert result.code == 0, result.text
    assert "        SOL: {" not in result.text, result.text


# --- O-103 : mutants survivants (M05, M08, M09, M10) ------------------------------------------------


def test_fill_uses_total_amounts_not_results(swap_run):
    run = swap_run({"executes": ["success_split"]})
    fills = [line for line in run.text.splitlines() if "ordre rempli" in line and "BUY" in line]
    assert fills, run.text[-4000:]
    assert "0.013293334" in fills[0], fills[0]


PRELUDE_KILL_UNWRITABLE = """
import brotrading.risk as risk
def _refuse(self, *args, **kwargs):
    raise OSError(28, "No space left on device")
risk.KillSwitch.engage = _refuse
"""


def test_unknown_status_halts_the_adapter_even_if_kill_file_cannot_be_written(swap_run):
    run = swap_run(
        {"executes": ["timeout", "timeout"]},
        strategy="insistant",
        source=INSISTANT,
        duration=6,
        prelude=PRELUDE_KILL_UNWRITABLE,
    )
    assert run.result.code == 0, run.text[-4000:]
    assert len(run.kind("order")) == 1, run.kind("order")
    assert "CRITICAL" in run.text


def test_amounts_are_rounded_down_to_the_smallest_unit():
    from brotrading.venues.jupiter.instruments import Token

    assert Token("SOL", SOL_MINT, 9).to_units(Decimal("0.0000000019")) == 1
    assert Token("USDC", USDC_MINT, 6).to_units("2.0000009") == 2_000_000


def test_token_2022_balance_is_read(swap_run):
    tokens = f"    tokens:\n      PYUSD: {{mint: '{PYUSD_MINT}', decimals: 6}}\n"
    plan = {"token2022": {"mint": PYUSD_MINT, "amount": 12_500_000, "decimals": 6}}
    run = swap_run(
        plan, strategy="solde", source=SOLDE, duration=5, pairs="SOL/USDC, PYUSD/USDC", tokens=tokens
    )
    assert run.result.code == 0, run.text[-4000:]
    lines = run.lines("SOLDES")
    assert lines and "('PYUSD', 12.5)" in lines[-1], lines


# --- parité JUPPRED (O-094, O-096) -------------------------------------------------------------------


PREDICT_CONFIG = """\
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

    def on_order_rejected(self, event):
        print("REJETE", event.reason, flush=True)
"""


@pytest.fixture
def predict_run(bro_home, run_py, tmp_path):
    def _run(plan=None, duration=8) -> Run:
        (tmp_path / "strategies").mkdir(exist_ok=True)
        (tmp_path / "strategies" / "achat.py").write_text(
            ACHAT.format(iid=f"{MARKET_ID}-YES.JUPPRED"), encoding="utf-8"
        )
        cfg = tmp_path / "brotrading.yaml"
        cfg.write_text(PREDICT_CONFIG.format(market=MARKET_ID), encoding="utf-8")
        journal = tmp_path / "predict.jsonl"
        keypair = Keypair()
        api_key = "jup-doublure-" + os.urandom(12).hex()
        argv = ["run", "--config", str(cfg), "--live", "--duration", str(duration)]
        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(PREDICT)!r})\n"
            "from jupiter_predict_hostile import install\n"
            f"install({str(journal)!r}, {plan or {}!r})\n"
            "from brotrading.cli import main\n"
            f"sys.exit(main({argv!r}))\n"
        )
        env = {
            "BROTRADING_SOLANA_PRIVATE_KEY": str(keypair),
            "BROTRADING_JUPITER_API_KEY": api_key,
            "BROTRADING_I_UNDERSTAND_LIVE": "yes",
        }
        result = run_py(script, env=env, timeout=240)
        return Run(result, read_journal(journal), bro_home, str(keypair.pubkey()), api_key, str(keypair))

    return _run


def test_predict_trapped_transaction_is_never_signed(predict_run):
    run = predict_run({"orders": ["drain"]})
    assert run.result.code == 0, run.text[-4000:]
    assert run.kind("create_order"), run.text[-4000:]
    assert run.kind("execute") == []
    assert run.lines("REJETE"), run.text[-4000:]
    assert not run.kill_engaged


def test_predict_stop_during_long_execute_engages_kill_and_leaves_a_trace(predict_run):
    run = predict_run({"executes": ["slow:30"]}, duration=3)
    assert run.kind("execute_start"), run.text[-4000:]
    assert len(run.kind("create_order")) == 1
    assert run.kill_engaged
    assert "CRITICAL" in run.text
    assert (run.home / "inflight" / "jupiter_predict.json").exists()
