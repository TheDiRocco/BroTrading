"""IT-10 (lot 4, CA-6) : exécution Jupiter Prediction en live, contre une doublure.

Achat en USD (au moins 5) : `POST /orders` (`depositAmount` en unités USDC) → contrôles de la
réponse → signature du wallet → `POST /execute` avec le `context` reçu → suivi par
`GET /orders/status/{orderPubkey}` → fill aux montants réels de `GET /history`.
Vente en contrats : position lue par `GET /positions` ; moins que la position = `POST /orders`,
toute la position = `DELETE /positions/{pk}`, plus = refus.

Invariant I4 : jamais de second `/orders` ni de second `/execute` pour un ordre ; un `/execute`
ambigu se résout par le statut ; statut introuvable ou illisible au délai = kill switch, CRITICAL.
La clé d'API et la clé privée n'apparaissent jamais.

Doublure : `tests/fixtures/jupiter_predict/jupiter_predict_double.py`. Aucun appel réseau réel.
"""

from __future__ import annotations

import os
import sys
from collections import Counter
from pathlib import Path

import pytest
from solders.keypair import Keypair

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "jupiter_predict"
sys.path.insert(0, str(FIXTURES))

from jupiter_predict_double import MARKET_ID, USDC_MINT, read_journal  # noqa: E402

YES = f"{MARKET_ID}-YES.JUPPRED"

LIVE_CONFIG = """\
mode: live
strategy: suite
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

SUITE_STRATEGY = """\
from brotrading.strategies import BroStrategy

STEPS = {steps!r}
IID = "{iid}"


class Suite(BroStrategy):
    name = "suite"

    def on_start(self):
        self._i = -1
        self.watch(IID)
        self.every(1, "soldes")

    def on_timer(self, name):
        print("SOLDES", sorted(self.balances("JUPPRED").items()), flush=True)

    def _next(self):
        self._i += 1
        while self._i < len(STEPS):
            kind, amount = STEPS[self._i]
            if kind == "usd":
                verdict = self.take_usd(IID, amount)
            else:
                qty = self.position(IID) if amount == "reste" else amount
                verdict = self.sell(IID, qty)
            print("ETAPE", self._i, kind, amount, "ok" if verdict.ok else verdict.code, flush=True)
            if verdict.ok:
                return
            self._i += 1
        print("FIN", round(self.position(IID), 6), flush=True)

    def on_quote(self, quote):
        if self._i == -1 and str(quote.instrument_id) == IID:
            self._next()

    def on_order_filled(self, event):
        print("REMPLI", self._i, round(self.position(IID), 6), flush=True)
        self._next()

    def on_order_rejected(self, event):
        print("REJETE", self._i, event.reason, flush=True)
        self._next()

    def on_order_denied(self, event):
        print("REFUSE", self._i, event.reason, flush=True)
        self._next()
"""


class LiveRun:
    def __init__(self, result, journal, wallet, api_key, secret, home):
        self.result = result
        self.text = result.text
        self.low = result.text.lower()
        self.entries = journal
        self.wallet = wallet
        self.api_key = api_key
        self.secret = secret
        self.home = home

    def kind(self, *kinds: str) -> list[dict]:
        return [e for e in self.entries if e["kind"] in kinds]

    def builds(self) -> list[dict]:
        """Ordres construits (`POST /orders` et `DELETE /positions`), dans l'ordre."""
        return self.kind("create_order", "close_position")

    def executes_of(self, order_pubkey: str) -> list[dict]:
        return [e for e in self.kind("execute") if e["order_pubkey"] == order_pubkey]

    def lines(self, prefix: str) -> list[str]:
        return [line for line in self.text.splitlines() if line.startswith(prefix)]

    @property
    def kill_engaged(self) -> bool:
        from brotrading.risk import KillSwitch

        return KillSwitch(self.home).engaged


@pytest.fixture
def live_run(bro_home, run_py, tmp_path):
    def _run(steps: list, plan: dict | None = None, duration: int = 12) -> LiveRun:
        (tmp_path / "strategies").mkdir(exist_ok=True)
        (tmp_path / "strategies" / "suite.py").write_text(
            SUITE_STRATEGY.format(steps=steps, iid=YES), encoding="utf-8"
        )
        cfg = tmp_path / "brotrading.yaml"
        cfg.write_text(LIVE_CONFIG.format(market=MARKET_ID), encoding="utf-8")
        journal = tmp_path / "predict.jsonl"
        keypair = Keypair()
        api_key = "jup-doublure-" + os.urandom(12).hex()
        argv = ["run", "--config", str(cfg), "--live", "--duration", str(duration)]
        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(FIXTURES)!r})\n"
            "from jupiter_predict_double import install\n"
            f"install({str(journal)!r}, {plan or {}!r})\n"
            "from brotrading.cli import main\n"
            f"sys.exit(main({argv!r}))\n"
        )
        env = {
            "BROTRADING_SOLANA_PRIVATE_KEY": str(keypair),
            "BROTRADING_JUPITER_API_KEY": api_key,
            "BROTRADING_I_UNDERSTAND_LIVE": "yes",
        }
        result = run_py(script, env=env, timeout=180)
        return LiveRun(result, read_journal(journal), str(keypair.pubkey()), api_key, str(keypair), bro_home)

    return _run


def _no_secret_anywhere(run: LiveRun) -> None:
    log_file = run.home / "logs" / "brotrading.log"
    texts = [run.text, log_file.read_text(encoding="utf-8") if log_file.exists() else ""]
    for text in texts:
        assert run.api_key not in text
        assert run.secret not in text


def _one_execute_per_build(run: LiveRun) -> None:
    counts = Counter(e["order_pubkey"] for e in run.kind("execute"))
    assert not counts or max(counts.values()) == 1, counts


# --- chemin nominal --------------------------------------------------------------------------------


def test_live_buy_in_usd_partial_sell_then_close_at_real_amounts(live_run):
    run = live_run([("usd", 6), ("sell", 4), ("sell", "reste")], duration=15)
    assert run.result.code == 0, run.text[-4000:]
    assert "arrêt propre" in run.low
    builds = run.builds()
    assert [b["kind"] for b in builds] == ["create_order", "create_order", "close_position"], builds

    # Achat : 6 USDC en unités natives, côté OUI, mint USDC, wallet propriétaire.
    buy = builds[0]["body"]
    assert buy["ownerPubkey"] == run.wallet
    assert buy["marketId"] == MARKET_ID and buy["isYes"] is True and buy["isBuy"] is True
    assert str(buy["depositAmount"]) == "6000000"
    assert buy["depositMint"] == USDC_MINT

    # Vente partielle : 4 contrats en micro-contrats, sur la position de la plateforme.
    sell = builds[1]["body"]
    assert sell["ownerPubkey"] == run.wallet and sell["isBuy"] is False
    assert str(sell["contractsMicro"]) == "4000000"
    assert sell["positionPubkey"]
    # Fermeture du reste : DELETE /positions/{pk}, même position.
    close = builds[2]
    assert close["method"] == "DELETE" and close["body"]["ownerPubkey"] == run.wallet
    assert close["position_pubkey"] == sell["positionPubkey"]

    # Chaque ordre : un seul /execute, signé par le wallet, message intact, contexte tel quel.
    for build in builds:
        executes = run.executes_of(build["order_pubkey"])
        assert len(executes) == 1, build
        assert executes[0]["sig_ok"] and executes[0]["msg_ok"] and executes[0]["ctx_ok"], executes[0]
    _one_execute_per_build(run)

    # Fill aux montants réels de /history : 9,110429 contrats à 0,652, pas 9,138461 estimés.
    fills = [line for line in run.text.splitlines() if "ordre rempli" in line and YES in line]
    assert len(fills) == 3, run.text[-4000:]
    assert "BUY" in fills[0] and "9.110429" in fills[0] and "0.652" in fills[0]
    assert "9.138461" not in fills[0]
    assert "SELL" in fills[1] and "4" in fills[1] and "0.619" in fills[1]
    assert "SELL" in fills[2] and "5.110429" in fills[2]
    assert run.lines("FIN") and float(run.lines("FIN")[-1].split()[-1]) == 0  # tout est vendu

    statuses = run.kind("status")
    assert statuses and all(s["order_pubkey"] in {b["order_pubkey"] for b in builds} for s in statuses)
    assert run.kind("trading_status")  # lu avant les ordres
    jupiter = [e for e in run.entries if e["host"] == "api.jup.ag"]
    assert all(e["api_key"] == run.api_key for e in jupiter)
    _no_secret_anywhere(run)
    assert not run.kill_engaged


# --- refus locaux et contrôles avant signature -----------------------------------------------------


def test_buy_under_five_dollars_is_refused_without_any_order(live_run):
    run = live_run([("usd", 4.99)], duration=6)
    assert run.result.code == 0, run.text[-4000:]
    assert run.lines("ETAPE 0") and "ORDER_SHAPE" in run.lines("ETAPE 0")[0]
    assert run.builds() == [] and run.kind("execute") == []
    assert not run.kill_engaged


@pytest.mark.parametrize(
    "outcome", ["slippage:120", "price:700000", "foreign", "wrong_market", "no_order_pubkey"]
)
def test_order_not_safe_to_sign_is_rejected_before_execute(live_run, outcome):
    run = live_run([("usd", 6)], {"orders": [outcome]}, duration=8)
    assert run.result.code == 0, run.text[-4000:]
    assert len(run.builds()) == 1
    assert run.kind("execute") == []  # rien n'est signé ni envoyé
    assert run.lines("REJETE"), run.text[-4000:]
    assert "ordre rempli" not in run.low
    assert not run.kill_engaged


def test_trading_paused_refuses_the_order_before_building_it(live_run):
    run = live_run([("usd", 6)], {"trading": ["off"] * 20}, duration=6)
    assert run.result.code == 0, run.text[-4000:]
    assert run.kind("trading_status")
    assert run.builds() == [] and run.kind("execute") == []
    assert run.lines("REJETE") or run.lines("REFUSE"), run.text[-4000:]
    assert not run.kill_engaged


def test_sell_is_judged_on_the_platform_position(live_run):
    plan = {"positions": {f"{MARKET_ID}:yes": 20_000_000}}
    run = live_run([("sell", 50), ("sell", 20)], plan, duration=10)
    assert run.result.code == 0, run.text[-4000:]
    builds = run.builds()
    # 50 contrats > 20 détenus : refus sans rien construire ; 20 = toute la position : DELETE.
    assert [b["kind"] for b in builds] == ["close_position"], builds
    assert run.kind("positions")
    assert len(run.executes_of(builds[0]["order_pubkey"])) == 1
    fills = [line for line in run.text.splitlines() if "ordre rempli" in line and YES in line]
    assert len(fills) == 1 and "SELL" in fills[0] and "20" in fills[0]
    assert run.lines("REJETE")
    assert not run.kill_engaged


# --- invariant I4 : /execute ambigu ----------------------------------------------------------------


def test_ambiguous_execute_that_landed_fills_once_without_resubmission(live_run):
    run = live_run([("usd", 6)], {"executes": ["timeout"]}, duration=10)
    assert run.result.code == 0, run.text[-4000:]
    assert len(run.builds()) == 1
    assert len(run.kind("execute")) == 1  # aucune resoumission
    assert run.kind("status")
    fills = [line for line in run.text.splitlines() if "ordre rempli" in line and YES in line]
    assert len(fills) == 1 and "9.110429" in fills[0]
    assert not run.kill_engaged
    _no_secret_anywhere(run)


@pytest.mark.parametrize(
    "plan",
    [
        {"executes": ["timeout_lost"]},
        {"executes": ["500_lost"]},
        {"executes": ["500"], "statuses": ["500"] * 200},
        {"executes": ["success"], "statuses": ["neterr"] * 200},
        {"executes": ["success"], "fill_after": 1000},
    ],
    ids=["timeout-perdu", "500-perdu", "statut-illisible", "statut-injoignable", "jamais-rempli"],
)
def test_unknown_outcome_at_timeout_engages_the_kill_switch(live_run, plan):
    run = live_run([("usd", 6), ("usd", 6)], plan, duration=12)
    assert run.result.code == 0, run.text[-4000:]
    assert len(run.builds()) == 1  # jamais de second ordre après un statut inconnu
    assert len(run.kind("execute")) == 1
    assert run.kill_engaged
    assert "CRITICAL" in run.text
    assert "statut inconnu" in run.low
    assert "ordre rempli" not in run.low
    _no_secret_anywhere(run)


# --- échecs définitifs : rejet, sans resoumission ni kill switch -----------------------------------


# D-027 : `Failed` et HTTP 4xx de `/execute` ne sont plus des rejets nets (la transaction signée a pu
# atterrir) ; leurs cas, plus exigeants, sont dans `test_d027_renfort.py`.
@pytest.mark.parametrize("plan", [{"keeper": "fail"}, {"orders": ["400"]}])
def test_definitive_failure_is_rejected_without_resubmission(live_run, plan):
    run = live_run([("usd", 6)], plan, duration=8)
    assert run.result.code == 0, run.text[-4000:]
    assert len(run.builds()) == 1
    assert len(run.kind("execute")) <= 1
    assert run.lines("REJETE"), run.text[-4000:]
    assert "ordre rempli" not in run.low
    assert not run.kill_engaged


# --- état du compte ---------------------------------------------------------------------------------


def test_account_state_comes_from_solana_rpc_and_positions_are_logged(live_run):
    plan = {"positions": {f"{MARKET_ID}:yes": 20_000_000}}
    run = live_run([], plan, duration=6)
    assert run.result.code == 0, run.text[-4000:]
    lines = run.lines("SOLDES")
    assert lines, run.text[-4000:]
    assert "('USDC', 42.5)" in lines[-1], lines[-1]
    rpc = run.kind("rpc")
    assert rpc and any(run.wallet in str(e["rpc_params"]) for e in rpc)  # soldes du wallet, en lecture
    positions = run.kind("positions")
    assert positions and positions[0]["params"]["ownerPubkey"] == run.wallet
    logged = [
        line
        for line in run.text.splitlines()
        if MARKET_ID in line and "20" in line and "position" in line.lower()
    ]
    assert logged, run.text[-4000:]
    assert run.builds() == []
    _no_secret_anywhere(run)
