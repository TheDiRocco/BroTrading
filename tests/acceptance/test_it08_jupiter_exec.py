"""IT-08 (lot 3, CA-3) : exécution Jupiter Swap en live, contre une doublure.

Dans l'ordre : ordre MARKET (achat en monnaie de cotation, vente en base) → `GET /swap/v2/order`
avec taker = wallet → signature partielle d'une transaction à 2 signataires (le teneur de marché a
déjà signé à l'index 0) → `POST /swap/v2/execute` → fill aux montants réels, ou rejet.

Invariant I4 : un `/execute` ambigu est resoumis une seule fois avec les mêmes octets ; s'il reste
ambigu, le statut est inconnu, le kill switch est posé, une alerte CRITICAL part, et aucun second
`/order` n'est demandé pour cet ordre. La clé API Jupiter et la clé privée n'apparaissent jamais.

Doublure : `tests/fixtures/jupiter/jupiter_double.py`. Aucun appel réseau réel, aucune vraie clé.
"""

from __future__ import annotations

import os
import sys
from collections import Counter
from pathlib import Path

import pytest
from solders.keypair import Keypair

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "jupiter"
sys.path.insert(0, str(FIXTURES))

from jupiter_double import SOL_MINT, USDC_MINT, read_journal  # noqa: E402

LIVE_CONFIG = """\
mode: live
strategy: {strategy}
strategies:
  demo:
    instrument: SOL/USDC.JUPITER
    amount_usd: 2
    interval_secs: 1
risk:
  max_order_usd: 10
  max_slippage_bps: 75
venues:
  jupiter:
    enabled: true
    pairs: [SOL/USDC]
    poll_secs: 0.5
    max_requests_per_sec: 50
    rpc_url: https://rpc.doublure.test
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

    def kind(self, kind: str) -> list[dict]:
        return [e for e in self.entries if e["kind"] == kind]

    def executes_of(self, request_id: str) -> list[dict]:
        return [e for e in self.kind("execute") if e["request_id"] == request_id]

    @property
    def kill_engaged(self) -> bool:
        from brotrading.risk import KillSwitch

        return KillSwitch(self.home).engaged


@pytest.fixture
def live_run(bro_home, run_py, tmp_path):
    def _run(plan: dict | None = None, strategy: str = "demo", duration: int = 8) -> LiveRun:
        cfg = tmp_path / "brotrading.yaml"
        cfg.write_text(LIVE_CONFIG.format(strategy=strategy), encoding="utf-8")
        journal = tmp_path / "jupiter.jsonl"
        keypair = Keypair()
        api_key = "jup-doublure-" + os.urandom(12).hex()
        argv = ["run", "--config", str(cfg), "--live", "--duration", str(duration)]
        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(FIXTURES)!r})\n"
            "from jupiter_double import install\n"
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


# --- chemin nominal --------------------------------------------------------------------------------


def test_live_swap_buys_in_quote_sells_in_base_and_fills_at_real_amounts(live_run):
    run = live_run()
    assert run.result.code == 0, run.text[-4000:]
    assert "arrêt propre" in run.low
    orders = run.kind("order")
    assert len(orders) >= 2, run.text[-4000:]
    buy, sell = orders[0], orders[1]

    # Achat : 2 USDC dépensés (6 décimales), taker = wallet, glissement borné par la config.
    assert buy["params"]["inputMint"] == USDC_MINT and buy["params"]["outputMint"] == SOL_MINT
    assert buy["params"]["amount"] == "2000000"
    assert buy["params"]["taker"] == run.wallet
    assert buy["params"]["slippageBps"] == "75"

    # Vente de ce qui a réellement été reçu (13 293 334 lamports, pas les 13 333 333 cotés).
    assert sell["params"]["inputMint"] == SOL_MINT and sell["params"]["outputMint"] == USDC_MINT
    assert sell["params"]["amount"] == "13293334"
    assert sell["params"]["taker"] == run.wallet

    # Chaque ordre signé par le wallet à son index, message intact, signature du teneur gardée.
    for order in (buy, sell):
        executes = run.executes_of(order["request_id"])
        assert len(executes) == 1
        assert executes[0]["sig_ok"] and executes[0]["maker_ok"] and executes[0]["msg_ok"], executes[0]
    counts = Counter(e["request_id"] for e in run.kind("execute"))
    assert max(counts.values()) == 1  # aucun ordre exécuté deux fois sur le chemin nominal

    fills = [line for line in run.text.splitlines() if "ordre rempli" in line and "SOL/USDC.JUPITER" in line]
    assert fills, run.text[-4000:]
    assert "0.013293334" in fills[0] and "BUY" in fills[0]
    assert "0.013333333" not in fills[0]

    # Les cotations restent sans taker ; la clé API part dans l'en-tête, jamais dans un journal.
    assert all("taker" not in q["params"] for q in run.kind("quote"))
    jupiter = [e for e in run.entries if e["host"] == "api.jup.ag"]
    assert jupiter and all(e["api_key"] == run.api_key for e in jupiter)
    _no_secret_anywhere(run)
    assert not run.kill_engaged


# --- invariant I4 : /execute ambigu ----------------------------------------------------------------


def test_ambiguous_execute_is_resubmitted_once_then_kill_switch(live_run):
    run = live_run({"executes": ["timeout", "timeout"]})
    assert run.result.code == 0, run.text[-4000:]
    orders = run.kind("order")
    assert len(orders) == 1, orders  # jamais de second /order
    executes = run.kind("execute")
    assert len(executes) == 2  # une seule resoumission
    assert executes[0]["body"] == executes[1]["body"]  # mêmes octets, même requestId
    assert executes[0]["request_id"] == orders[0]["request_id"]
    assert run.kill_engaged
    assert "CRITICAL" in run.text
    assert "statut inconnu" in run.low
    assert "ordre rempli" not in run.low
    _no_secret_anywhere(run)


def test_ambiguous_then_success_on_the_same_bytes_fills_once(live_run):
    run = live_run({"executes": ["500", "success"]})
    assert run.result.code == 0, run.text[-4000:]
    first = run.kind("order")[0]
    executes = run.executes_of(first["request_id"])
    assert len(executes) == 2
    assert executes[0]["body"] == executes[1]["body"]
    assert "ordre rempli" in run.low
    assert not run.kill_engaged
    _no_secret_anywhere(run)


# --- échecs définitifs : rejet, sans resoumission ni kill switch -----------------------------------


@pytest.mark.parametrize("outcome", ["failed:-1005", "failed:-2003", "400:-2"])
def test_definitive_failure_is_rejected_without_resubmission(live_run, outcome):
    run = live_run({"executes": [outcome]})
    assert run.result.code == 0, run.text[-4000:]
    first = run.kind("order")[0]
    assert len(run.executes_of(first["request_id"])) == 1
    assert "rejeté" in run.low
    assert not run.kill_engaged


@pytest.mark.parametrize("outcome", ["unbuildable", "wrong_amount", "foreign"])
def test_order_not_safe_to_sign_is_rejected_before_execute(live_run, outcome):
    run = live_run({"orders": [outcome]})
    assert run.result.code == 0, run.text[-4000:]
    first = run.kind("order")[0]
    assert run.executes_of(first["request_id"]) == []  # rien n'est signé ni envoyé
    assert "rejeté" in run.low
    if outcome == "unbuildable":
        assert "insufficient funds" in run.low  # la raison donnée par Jupiter est relayée
    assert not run.kill_engaged


# --- état du compte ---------------------------------------------------------------------------------


SOLDE_STRATEGY = """\
from brotrading.strategies import BroStrategy


class Solde(BroStrategy):
    name = "solde"

    def on_start(self):
        self.every(1, "solde")

    def on_timer(self, name):
        print("SOLDES", sorted(self.balances("JUPITER").items()), flush=True)
"""


def test_account_state_comes_from_solana_rpc(live_run, tmp_path):
    (tmp_path / "strategies").mkdir()
    (tmp_path / "strategies" / "solde.py").write_text(SOLDE_STRATEGY, encoding="utf-8")
    run = live_run(strategy="solde", duration=6)
    assert run.result.code == 0, run.text[-4000:]
    lines = [line for line in run.text.splitlines() if line.startswith("SOLDES")]
    assert lines, run.text[-4000:]
    assert "('SOL', 2.5)" in lines[-1] and "('USDC', 42.5)" in lines[-1], lines[-1]
    balance_calls = [e for e in run.kind("rpc") if e["rpc_method"] == "getBalance"]
    assert balance_calls and balance_calls[0]["rpc_params"][0] == run.wallet
    assert run.kind("order") == []
    _no_secret_anywhere(run)
