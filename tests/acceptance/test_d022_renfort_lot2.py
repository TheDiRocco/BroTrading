"""D-022 : renfort des oracles des lots 1 et 2 après la relecture indépendante du lot 2 (O-061 à O-076).

Chaque test vise un constat du relecteur ou une version fausse du code que les oracles gelés laissaient
passer. Aucun oracle existant n'est modifié.

Les scénarios « nœud » lancent `brotrading run` en papier, dans un sous-processus :
- plateforme FAKE ;
- instrument `DEMO/USD.FAKE` ;
- prix autour de 100 USD ;
- frais de 0,1 % ;
- compte au comptant.

Le scénario « live » rejoue la doublure Jupiter du lot 3.
"""

from __future__ import annotations

import math
import os
import re
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "jupiter"

FAKE = "venues:\n  fake:\n    enabled: true\n    interval_ms: 200\n"


def _risk(max_daily_loss: float = 25) -> str:
    return f"risk:\n  max_order_usd: 10\n  max_daily_loss_usd: {max_daily_loss}\n  max_strategy_errors: 3\n"


def _write(tmp_path: Path, name: str, source: str, extra: str = "") -> Path:
    (tmp_path / "strategies").mkdir(exist_ok=True)
    (tmp_path / "strategies" / f"{name}.py").write_text(textwrap.dedent(source), encoding="utf-8")
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(f"mode: paper\nstrategy: {name}\n{FAKE}{extra or _risk()}", encoding="utf-8")
    return cfg


def _run(tmp_path, uv_cli, name: str, source: str, duration: int = 5, extra: str = "", env=None):
    cfg = _write(tmp_path, name, source, extra)
    return uv_cli("run", "--config", str(cfg), "--duration", str(duration), env=env)


def _oracle(text: str, label: str) -> str:
    """Valeur de la dernière ligne `ORACLE <label> : <valeur>` du journal."""
    found = re.findall(rf"ORACLE {re.escape(label)} : (.*)", text)
    assert found, f"ligne « ORACLE {label} » absente :\n{text[-3000:]}"
    return found[-1].strip()


HEADER = '''
    import logging
    import os
    from pathlib import Path

    from nautilus_trader.model import OrderSide, Quantity
    from nautilus_trader.trading import Strategy

    from brotrading.risk import KillSwitch
    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")
    I = "DEMO/USD.FAKE"
    FIFTY = Quantity.from_str("0.050")


    def kill(flatten=False, reason="oracle"):
        KillSwitch(Path(os.environ["BROTRADING_HOME"])).engage(reason, flatten=flatten)
'''


# --- B1 (O-061) : une vente à cours limité vaut au moins le prix acheteur -----------------------------

LIMIT_SELL = HEADER + '''

    class VenteBradee(BroStrategy):
        name = "vente_bradee"

        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n == 1:
                assert self.buy(I, 0.05).ok
            elif self._n == 4:
                verdict = self.limit(I, "SELL", 50, 0.01)
                log.warning("ORACLE grosse vente bradée : %s %s", verdict.ok, verdict.code)
            elif self._n == 6:
                for _ in range(2):
                    order = self.order_factory.market(quote.instrument_id, OrderSide.SELL, FIFTY)
                    Strategy.submit_order(self, order)
            elif self._n == 14:
                log.warning("ORACLE position : %.3f", self.position(I))
'''


def test_limit_sell_is_valued_at_bid_and_paper_account_cannot_short(bro_home, uv_cli, tmp_path):
    result = _run(tmp_path, uv_cli, "vente_bradee", LIMIT_SELL, duration=5)
    assert result.code == 0, result.text[-3000:]
    # 50 × ~100 USD : refusé par le plafond, quel que soit le prix limite affiché.
    assert _oracle(result.text, "grosse vente bradée") == "False MAX_ORDER_USD"
    # Chemin direct : deux ventes de 0,05 pour 0,05 détenu. Au comptant, la seconde ne passe pas.
    assert _oracle(result.text, "position") == "0.000"
    assert result.text.lower().count("ordre rempli : sell") == 1


# --- B2, M4 (O-062, O-065) : ce qui « réduit » se calcule, ordres en vol compris -----------------------

UNDER_KILL = HEADER + '''

    class SousKill(BroStrategy):
        name = "sous_kill"

        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n == 1:
                assert self.buy(I, 0.05).ok
            elif self._n == 5:
                kill()
                codes = [self.sell(I, 0.05).code or "OK" for _ in range(4)]
                log.warning("ORACLE ventes sous kill : %s", ",".join(codes))
            elif self._n == 9:
                log.warning("ORACLE vente sans position : %s", self.sell(I, 0.02).code)
                order = self.order_factory.market(
                    quote.instrument_id, OrderSide.BUY, Quantity.from_str("0.050"), reduce_only=True
                )
                log.warning("ORACLE achat reduce_only : %s", self.submit_order(order).code)
            elif self._n == 14:
                log.warning("ORACLE position : %.3f", self.position(I))
'''


def test_reducing_orders_count_orders_in_flight_and_ignore_the_flag(bro_home, uv_cli, tmp_path):
    result = _run(tmp_path, uv_cli, "sous_kill", UNDER_KILL, duration=5)
    assert result.code == 0, result.text[-3000:]
    assert _oracle(result.text, "ventes sous kill") == "OK,KILL_SWITCH,KILL_SWITCH,KILL_SWITCH"
    assert _oracle(result.text, "vente sans position") == "KILL_SWITCH"
    assert _oracle(result.text, "achat reduce_only") == "KILL_SWITCH"
    assert _oracle(result.text, "position") == "0.000"


TV_DOUBLE = HEADER + '''
    from brotrading.strategies.builtin.tv_signal import TvSignal


    class TvDouble(TvSignal):
        name = "tv_double"

        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n == 2:
                self.services.hub.put_signal({"action": "buy", "instrument": I, "amount_usd": 5})
            elif self._n == 8:
                for _ in range(2):
                    self.services.hub.put_signal({"action": "close", "instrument": I})
            elif self._n == 16:
                log.warning("ORACLE position : %.3f", self.position(I))
'''


def test_tv_signal_does_not_sell_twice_on_two_close_alerts(bro_home, uv_cli, tmp_path):
    result = _run(tmp_path, uv_cli, "tv_double", TV_DOUBLE, duration=5)
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    assert "ordre rempli : buy" in low
    assert low.count("ordre simulé : market sell") == 1
    assert _oracle(result.text, "position") == "0.000"


# --- M1 (O-063) : un kill qui passe à « liquider » liquide ---------------------------------------------

REKILL = HEADER + '''

    class ReKill(BroStrategy):
        name = "rekill"

        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n == 1:
                assert self.buy(I, 0.05).ok
            elif self._n == 4:
                kill(reason="oracle sans liquidation")
            elif self._n == 12:
                kill(flatten=True, reason="oracle avec liquidation")
            elif self._n == 26:
                log.warning("ORACLE position : %.3f", self.position(I))
'''


def test_second_kill_with_flatten_liquidates(bro_home, uv_cli, tmp_path):
    result = _run(tmp_path, uv_cli, "rekill", REKILL, duration=7)
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    assert "liquidation" in low
    assert "ordre rempli : sell" in low
    assert _oracle(result.text, "position") == "0.000"


BUYER = '''
    from brotrading.strategies import BroStrategy


    class Acheteur(BroStrategy):
        name = "acheteur"

        def on_start(self):
            self.watch("DEMO/USD.FAKE")

        def on_quote(self, quote):
            self.buy_quote("DEMO/USD.FAKE", 2)
'''


def test_flatten_kill_engaged_before_run_is_applied_at_start(bro_home, uv_cli, cli, tmp_path):
    assert cli("kill", "--flatten", "--reason", "avant le lancement").code == 0
    result = _run(tmp_path, uv_cli, "acheteur", BUYER, duration=3)
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    assert "liquidation" in low
    assert "ordre refusé (kill_switch)" in low
    assert "ordre simulé" not in low


# --- M2, m1 (O-064, O-069) : tout crochet de la stratégie est encadré, même hérité d'un mixin -----------

MIXIN = HEADER + '''

    class Outils:
        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_order_filled(self, event):
            log.warning("ORACLE fill vu par le mixin : %s", event.order_side)


    class Mixee(Outils, BroStrategy):
        name = "mixee"

        def on_quote(self, quote):
            self._n += 1
            if self._n == 1:
                assert self.buy(I, 0.05).ok
                assert self.limit(I, "BUY", 0.02, 50.0).ok
            elif self._n == 4:
                kill()
            elif self._n == 16:
                opened = len(self.cache.orders_open())
                log.warning("ORACLE position : %.3f ; ouverts %d", self.position(I), opened)
'''


def test_hooks_inherited_from_a_mixin_are_framed(bro_home, uv_cli, tmp_path):
    result = _run(tmp_path, uv_cli, "mixee", MIXIN, duration=5)
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    assert "oracle fill vu par le mixin" in low
    assert "ordre rempli : buy" in low
    assert "ordre annulé" in low
    assert _oracle(result.text, "position") == "0.050 ; ouverts 0"


OTHER_HOOK = HEADER + '''

    class AutreCrochet(BroStrategy):
        name = "autre_crochet"

        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n <= 3:
                self.buy_quote(I, 1)

        def on_order_submitted(self, event):
            raise RuntimeError("panne dans on_order_submitted")
'''


def test_errors_in_any_strategy_hook_are_counted(bro_home, uv_cli, tmp_path):
    from brotrading.risk import KillSwitch

    result = _run(tmp_path, uv_cli, "autre_crochet", OTHER_HOOK, duration=4)
    assert result.code == 0, result.text[-3000:]
    assert "panne dans on_order_submitted" in result.text
    kill = KillSwitch(bro_home)
    assert kill.engaged
    assert "erreur" in (kill.reason or "").lower()


# --- M3 (O-066) : en live, les positions survivent au redémarrage ---------------------------------------


def test_daily_pnl_keeps_positions_only_when_asked(tmp_path):
    from brotrading.risk import DailyPnl

    sol = "SOL/USDC.JUPITER"
    live = DailyPnl(tmp_path / "live", keep_positions=True)
    live.on_fill(sol, "BUY", 1.0, 100.0)
    again = DailyPnl(tmp_path / "live", keep_positions=True)
    assert again.position(sol) == pytest.approx(1.0)
    again.mark(sol, 70.0)
    assert again.unrealized == pytest.approx(-30.0)
    assert again.today() == pytest.approx(-30.0)
    again.on_fill(sol, "SELL", 1.0, 70.0)
    assert again.realized == pytest.approx(-30.0)
    assert DailyPnl(tmp_path / "live", keep_positions=True).position(sol) == 0.0

    paper = DailyPnl(tmp_path / "papier")
    paper.on_fill(sol, "BUY", 1.0, 100.0)
    assert DailyPnl(tmp_path / "papier").position(sol) == 0.0


LIVE_CONFIG = """\
mode: live
strategy: {strategy}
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

LIVE_STRATEGIES = {
    "achat_unique": '''
        from brotrading.strategies import BroStrategy


        class AchatUnique(BroStrategy):
            name = "achat_unique"

            def on_start(self):
                self.watch("SOL/USDC.JUPITER")
                self._waiting = False

            def on_quote(self, quote):
                if self.position("SOL/USDC.JUPITER") == 0 and not self._waiting:
                    self._waiting = self.buy_quote("SOL/USDC.JUPITER", 2).ok

            def on_order_rejected(self, event):
                self._waiting = False
    ''',
    "voir_position": '''
        import logging

        from brotrading.strategies import BroStrategy

        log = logging.getLogger("brotrading.strategy")


        class VoirPosition(BroStrategy):
            name = "voir_position"

            def on_start(self):
                log.warning("ORACLE position reprise : %.9f", self.position("SOL/USDC.JUPITER"))
    ''',
}


def test_live_position_is_known_after_restart(bro_home, run_py, tmp_path):
    from solders.keypair import Keypair

    (tmp_path / "strategies").mkdir()
    for name, source in LIVE_STRATEGIES.items():
        (tmp_path / "strategies" / f"{name}.py").write_text(textwrap.dedent(source), encoding="utf-8")
    keypair = Keypair()
    env = {
        "BROTRADING_SOLANA_PRIVATE_KEY": str(keypair),
        "BROTRADING_JUPITER_API_KEY": "jup-doublure-" + os.urandom(12).hex(),
        "BROTRADING_I_UNDERSTAND_LIVE": "yes",
    }
    texts = []
    for name, duration in (("achat_unique", 6), ("voir_position", 3)):
        cfg = tmp_path / f"{name}.yaml"
        cfg.write_text(LIVE_CONFIG.format(strategy=name), encoding="utf-8")
        argv = ["run", "--config", str(cfg), "--live", "--duration", str(duration)]
        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(FIXTURES)!r})\n"
            "from jupiter_double import install\n"
            f"install({str(tmp_path / (name + '.jsonl'))!r}, {{}})\n"
            "from brotrading.cli import main\n"
            f"sys.exit(main({argv!r}))\n"
        )
        result = run_py(script, env=env, timeout=180)
        assert result.code == 0, result.text[-4000:]
        texts.append(result.text)
    assert "ordre rempli : buy" in texts[0].lower()
    assert _oracle(texts[1], "position reprise") == "0.013293334"


# --- M5 (O-067) : versions fausses que les oracles du lot 2 laissaient passer ------------------------


def test_daily_pnl_counts_unrealized_loss():
    from brotrading.risk import DailyPnl

    pnl = DailyPnl(None)
    pnl.on_fill("DEMO/USD.FAKE", "BUY", 2.0, 100.0)
    pnl.mark("DEMO/USD.FAKE", 85.0)
    assert pnl.realized == pytest.approx(0.0)
    assert pnl.unrealized == pytest.approx(-30.0)
    assert pnl.today() == pytest.approx(-30.0)


LOSER = HEADER + '''

    class Perdant(BroStrategy):
        name = "perdant"

        def on_start(self):
            self.watch(I)
            self._n = 0
            self._done = False

        def on_quote(self, quote):
            self._n += 1
            if self._done:
                return
            if self._n % 2 == 1:
                verdict = self.buy(I, 0.09)
                if not verdict.ok:
                    self._done = True
                    log.warning("ORACLE après perte : %s", verdict.code)
            elif self.position(I) > 0:
                self.sell(I, self.position(I))
'''


def test_fills_feed_the_daily_loss_on_the_node(bro_home, uv_cli, tmp_path):
    # Aller-retour de 0,09 : écart de 0,10 USD et 2 × 0,01 USD de frais, soit ~0,029 USD de perte.
    # Sans exécutions enregistrées, aucune vente ni perte : la ligne ORACLE n'arrive jamais.
    result = _run(tmp_path, uv_cli, "perdant", LOSER, duration=5, extra=_risk(max_daily_loss=0.005))
    assert result.code == 0, result.text[-3000:]
    assert result.text.lower().count("ordre rempli") >= 2
    assert _oracle(result.text, "après perte") == "DAILY_LOSS"


ONE_ERROR = HEADER + '''

    class UneErreur(BroStrategy):
        name = "une_erreur"

        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n == 1:
                raise RuntimeError("une seule panne")
            if self._n == 4:
                log.warning("ORACLE après une erreur : %s", self.buy(I, 0.01).code or "OK")

        def on_stop(self):
            log.warning("ORACLE ordre à l'arrêt : %s", self.buy(I, 0.01).code)
'''


def test_one_error_is_not_a_kill_and_no_order_after_stop(bro_home, uv_cli, tmp_path):
    from brotrading.risk import KillSwitch

    result = _run(tmp_path, uv_cli, "une_erreur", ONE_ERROR, duration=3)
    assert result.code == 0, result.text[-3000:]
    assert _oracle(result.text, "après une erreur") == "OK"
    assert _oracle(result.text, "ordre à l'arrêt") == "STOPPING"
    assert not KillSwitch(bro_home).engaged


LEAK = '''
    import logging
    import os

    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")
    maison = logging.getLogger(__name__)


    class Fuite(BroStrategy):
        name = "fuite"

        def on_start(self):
            self.watch("DEMO/USD.FAKE")
            key = os.environ["BROTRADING_JUPITER_API_KEY"]
            log.warning("ORACLE journal brotrading : %s", key)
            maison.warning("ORACLE journal maison : %s", key)

        def on_quote(self, quote):
            raise RuntimeError("appel refusé avec la clé " + os.environ["BROTRADING_JUPITER_API_KEY"])
'''


def test_secrets_are_masked_in_every_python_log_and_in_the_kill_file(bro_home, uv_cli, tmp_path):
    from brotrading.risk import KillSwitch

    key = "jup-oracle-" + os.urandom(16).hex()
    result = _run(tmp_path, uv_cli, "fuite", LEAK, duration=4, env={"BROTRADING_JUPITER_API_KEY": key})
    assert result.code == 0, result.text[-3000:]
    log_file = (bro_home / "logs" / "brotrading.log").read_text(encoding="utf-8")
    kill = KillSwitch(bro_home)
    assert kill.engaged
    for text in (result.text, log_file, kill.path.read_text(encoding="utf-8")):
        assert key not in text
    assert "ORACLE journal brotrading" in log_file
    assert "ORACLE journal maison" in log_file
    assert "ORACLE journal maison" in result.text


# --- m3, m4, m10 (O-070, O-071, O-076) : tailles impossibles -------------------------------------------

TINY = HEADER + '''

    class Minuscule(BroStrategy):
        name = "minuscule"

        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n == 1:
                codes = [
                    self.buy(I, 0.0001).code,
                    self.buy_quote(I, 0.001).code,
                    self.buy(I, float("nan")).code,
                    self.sell(I, float("inf")).code,
                    self.limit(I, "BUY", 0.0001, 50.0).code,
                    self.limit(I, "BUY", 0.01, float("nan")).code,
                ]
                log.warning("ORACLE tailles impossibles : %s", ",".join(str(c) for c in codes))
            elif self._n == 3:
                for _ in range(20):
                    self.buy(I, 0)
            elif self._n == 6:
                log.warning("ORACLE kill après tailles impossibles : %s", self.kill_engaged)
'''


def test_helpers_return_a_verdict_for_impossible_sizes_and_refusals_are_spaced(bro_home, uv_cli, tmp_path):
    result = _run(tmp_path, uv_cli, "minuscule", TINY, duration=3)
    assert result.code == 0, result.text[-3000:]
    codes = _oracle(result.text, "tailles impossibles").split(",")
    assert codes == ["ORDER_SHAPE"] * 6
    assert _oracle(result.text, "kill après tailles impossibles") == "False"
    assert "erreur de stratégie" not in result.text.lower()
    assert 1 <= result.text.count("ordre refusé (ORDER_SHAPE)") <= 2


@pytest.mark.parametrize("bad", [0.0, -3.0, math.nan, math.inf])
def test_rules_refuse_sizes_that_are_not_finite_and_positive(bad):
    from brotrading.rules import OrderShape, rules_for

    for venue in ("FAKE", "KALSHI", "POLYMARKET"):
        rules = rules_for(venue)
        assert not rules.check(OrderShape("LIMIT", "BUY", quantity=bad, price=0.5, notional_usd=5.0)).ok
        assert not rules.check(OrderShape("LIMIT", "BUY", quantity=1.0, price=bad, notional_usd=5.0)).ok
    jupiter = rules_for("JUPITER")
    assert not jupiter.check(OrderShape("MARKET", "BUY", quote_quantity=bad, notional_usd=5.0)).ok
    assert not jupiter.check(OrderShape("MARKET", "SELL", quantity=bad, notional_usd=5.0)).ok


# --- m6 (O-072) : durée et arrêt -----------------------------------------------------------------------


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf"])
def test_run_refuses_a_duration_that_is_not_finite_and_positive(bro_home, cli, tmp_path, value):
    cfg = _write(tmp_path, "acheteur", BUYER)
    result = cli("run", "--config", str(cfg), f"--duration={value}")
    assert result.code == 2, result.text
    assert "--duration" in result.text


STOPPER = '''
    import logging

    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")


    class Arret(BroStrategy):
        name = "arret"

        def on_start(self):
            self.watch("DEMO/USD.FAKE")

        def on_stop(self):
            log.warning("ORACLE on_stop appelé")
'''


@pytest.mark.skipif(os.name == "nt", reason="SIGTERM est POSIX ; Ctrl+Pause sous Windows : vérifié à la main")
def test_sigterm_stops_cleanly(bro_home, tmp_path):
    cfg = _write(tmp_path, "arret", STOPPER)
    exe = Path(sys.executable).with_name("brotrading")
    cmd = [str(exe)] if exe.exists() else [sys.executable, "-m", "brotrading"]
    env = dict(os.environ, PYTHONUTF8="1")
    proc = subprocess.Popen(
        [*cmd, "run", "--config", str(cfg)], cwd=tmp_path, env=env, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
    )
    try:
        time.sleep(5)
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode == 0, out[-3000:]
    assert "ORACLE on_stop appelé" in out
    assert "arrêt propre" in out


# --- m9 (O-075) : disque refusé ------------------------------------------------------------------------


def test_kill_and_unkill_report_disk_errors_without_traceback(bro_home, cli):
    blocked = bro_home / "KILL.tmp"
    blocked.mkdir()
    result = cli("kill", "--reason", "disque")
    assert result.code == 1, result.text
    assert "Traceback" not in result.text
    assert "impossible" in result.text.lower()
    blocked.rmdir()

    (bro_home / "KILL").mkdir()
    result = cli("unkill")
    assert result.code == 1, result.text
    assert "Traceback" not in result.text
    assert "impossible" in result.text.lower()


def test_a_pnl_file_that_cannot_be_written_does_not_hide_fills(bro_home, uv_cli, tmp_path):
    (bro_home / "pnl").write_text("pas un dossier", encoding="utf-8")
    source = HEADER + '''

    class UnAchat(BroStrategy):
        name = "un_achat"

        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n == 1:
                assert self.buy(I, 0.02).ok
            elif self._n == 6:
                log.warning("ORACLE position : %.3f", self.position(I))
'''
    result = _run(tmp_path, uv_cli, "un_achat", source, duration=3)
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    assert "ordre rempli : buy" in low
    assert "pnl" in low and "impossible" in low
    assert _oracle(result.text, "position") == "0.020"


# --- D-020, versions fausses survivantes (O-068) ------------------------------------------------------


@pytest.fixture
def captured_mode(monkeypatch):
    import brotrading.node as node

    seen: dict[str, str] = {}

    def fake_run_node(prepared, decision, base, duration=None):
        seen["mode"] = decision.mode
        return 0

    monkeypatch.setattr(node, "run_node", fake_run_node)
    return seen


def test_live_config_and_consent_variable_without_flag_stay_paper(bro_home, cli, tmp_path, captured_mode,
                                                                    monkeypatch):
    cfg = tmp_path / "live.yaml"
    cfg.write_text(f"mode: live\nstrategy: demo\n{FAKE}", encoding="utf-8")
    monkeypatch.setenv("BROTRADING_I_UNDERSTAND_LIVE", "yes")
    assert cli("run", "--config", str(cfg)).code == 0
    assert captured_mode["mode"] == "paper"


def test_ci_push_trigger_is_not_narrowed_to_some_branches():
    doc = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    triggers = doc.get("on", doc.get(True))
    push = triggers["push"] or {}
    assert "branches-ignore" not in push
    assert "paths" not in push and "paths-ignore" not in push
    assert push.get("branches") in (None, ["**"], "**")


def test_lock_errors_other_than_held_are_not_reported_as_running(tmp_path):
    from brotrading.lock import AlreadyRunning, InstanceLock, LockError

    directory = tmp_path / "verrou"
    directory.mkdir()
    with pytest.raises(LockError) as caught:
        InstanceLock(directory).acquire()
    assert not isinstance(caught.value, AlreadyRunning)
    assert "tourne déjà" not in str(caught.value)

    held = InstanceLock(tmp_path / "un.lock").acquire()
    try:
        with pytest.raises(AlreadyRunning):
            InstanceLock(tmp_path / "un.lock").acquire()
    finally:
        held.release()


def test_one_live_bot_per_wallet_across_data_dirs(bro_home, tmp_path, monkeypatch):
    from solders.keypair import Keypair

    from brotrading.app import prepare
    from brotrading.lock import InstanceLock, wallet_lock_path
    from brotrading.modes import ModeDecision
    from brotrading.node import run_node

    keypair = Keypair()
    monkeypatch.setenv("BROTRADING_SOLANA_PRIVATE_KEY", str(keypair))
    cfg = tmp_path / "live.yaml"
    cfg.write_text(f"mode: live\nstrategy: demo\n{FAKE}", encoding="utf-8")
    held = InstanceLock(wallet_lock_path(str(keypair.pubkey()))).acquire()
    try:
        code = run_node(prepare(str(cfg), None), ModeDecision("live"), bro_home, duration=1)
    finally:
        held.release()
    assert code == 2
    text = (bro_home / "logs" / "brotrading.log").read_text(encoding="utf-8")
    assert "tourne déjà" in text and str(keypair.pubkey()) in text


def test_secret_shapes_are_not_echoed_by_config_check(bro_home, cli, tmp_path):
    array = list(os.urandom(64))
    password = os.urandom(6).hex()
    for body in (
        f"strategies:\n  demo:\n    note: {array}\n",
        f"strategies:\n  demo:\n    note: '{array}'\n",
        f"research:\n  firecrawl_url: http://admin:{password}@localhost:3002\n",
    ):
        cfg = tmp_path / "secret.yaml"
        cfg.write_text(f"mode: paper\nstrategy: demo\n{FAKE}{body}", encoding="utf-8")
        result = cli("config", "check", "--config", str(cfg))
        assert result.code != 0
        assert ", ".join(str(b) for b in array[:8]) not in result.text
        assert password not in result.text


def test_strategy_file_calling_sys_exit_is_reported_not_fatal(bro_home, cli, tmp_path):
    (tmp_path / "strategies").mkdir()
    (tmp_path / "strategies" / "sortie.py").write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(f"mode: paper\nstrategy: demo\n{FAKE}", encoding="utf-8")
    result = cli("strategies", "list", "--config", str(cfg))
    assert result.code == 0, result.text
    assert "demo" in result.text
    assert "sortie" in result.text and "sys.exit" in result.text
