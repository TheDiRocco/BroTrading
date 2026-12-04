"""D-024, volet lot 2 : renfort après la relecture des correctifs du lot 2 (O-097, O-104 à O-108).

Chaque test vise un constat du relecteur (N1 à N11), un mutant qui survivait aux oracles gelés
(M06, M07, M10, M11, M12, M18, M19, M21, M22, M23, M27, M28 ; D4 de D-020), ou le volet
« stratégies » de O-091. Aucun oracle existant n'est modifié.

Les scénarios « nœud » lancent `brotrading run` en papier, dans un sous-processus :
- plateforme FAKE, instrument `DEMO/USD.FAKE`, prix autour de 100 USD, compte au comptant ;
- une position « fabriquée » (`services.pnl.on_fill`) simule un registre qui croit détenir ce que la
  plateforme n'a pas : chaque vente est alors refusée par le moteur, comme un rejet systématique.

Le scénario « live » rejoue la doublure Jupiter du lot 3 (aucun appel réseau).
"""

from __future__ import annotations

import datetime as dt
import errno
import math
import os
import re
import signal
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "jupiter"
FAKE = "venues:\n  fake:\n    enabled: true\n    interval_ms: 200\n"
INSTRUMENT = "DEMO/USD.FAKE"


def _risk(max_errors: int = 3, max_daily_loss: float = 25, max_order: float = 10) -> str:
    return (
        f"risk:\n  max_order_usd: {max_order}\n  max_daily_loss_usd: {max_daily_loss}\n"
        f"  max_strategy_errors: {max_errors}\n"
    )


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

    from brotrading.risk import KillSwitch
    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")
    I = "DEMO/USD.FAKE"


    def kill(flatten=False, reason="oracle"):
        KillSwitch(Path(os.environ["BROTRADING_HOME"])).engage(reason, flatten=flatten)
'''


# --- N2 (O-104) : un `logging.basicConfig()` de stratégie n'affiche aucun secret --------------------

BASIC_CONFIG = '''
    import logging
    import os

    from brotrading.strategies import BroStrategy

    logging.basicConfig(level=logging.INFO, format="BASIC %(name)s %(message)s")
    log = logging.getLogger("brotrading.strategy")


    class BasicCfg(BroStrategy):
        name = "basic_cfg"

        def on_start(self):
            self.watch("DEMO/USD.FAKE")
            log.warning("ORACLE journal : %s", os.environ["BROTRADING_JUPITER_API_KEY"])
            logging.getLogger(__name__).error(
                "ORACLE trace", exc_info=RuntimeError("clé " + os.environ["BROTRADING_JUPITER_API_KEY"])
            )

        def on_quote(self, quote):
            raise RuntimeError("appel refusé avec la clé " + os.environ["BROTRADING_JUPITER_API_KEY"])
'''


def test_basic_config_in_a_strategy_does_not_leak_secrets(bro_home, uv_cli, tmp_path):
    key = "jup-oracle-" + os.urandom(16).hex()
    result = _run(tmp_path, uv_cli, "basic_cfg", BASIC_CONFIG, duration=3,
                  env={"BROTRADING_JUPITER_API_KEY": key})
    assert result.code == 0, result.text[-3000:]
    log_file = (bro_home / "logs" / "brotrading.log").read_text(encoding="utf-8")
    assert "ORACLE journal" in result.text
    assert "erreur de stratégie" in result.text
    for text in (result.text, log_file):
        assert key not in text


# --- N3 (O-105) : réentrance d'un crochet, toujours encadrée -------------------------------------------

REENTRANT = '''
    import logging
    import os

    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")
    I = "DEMO/USD.FAKE"


    class Reentrante(BroStrategy):
        name = "reentrante"

        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n == 1:
                assert self.limit(I, "BUY", 0.02, 50.0).ok  # au repos, loin du marché

        def on_order_event(self, event):
            # Lève à l'acceptation, puis sur chaque événement suivant (l'annulation faite par BroTrading
            # rappelle ce crochet pendant qu'il est encore actif).
            if type(event).__name__ == "OrderAccepted" or self.kill_engaged:
                raise RuntimeError("appel refusé avec la clé " + os.environ["BROTRADING_JUPITER_API_KEY"])
'''


def test_reentrant_hook_stays_framed_and_masked(bro_home, uv_cli, tmp_path):
    from brotrading.risk import KillSwitch

    key = "jup-oracle-" + os.urandom(16).hex()
    result = _run(tmp_path, uv_cli, "reentrante", REENTRANT, duration=3, extra=_risk(max_errors=1),
                  env={"BROTRADING_JUPITER_API_KEY": key})
    assert result.code == 0, result.text[-3000:]
    assert key not in result.text
    assert "on_order_event failed" not in result.text
    assert "Traceback" not in result.text
    assert KillSwitch(bro_home).engaged
    assert "ordre annulé" in result.text.lower()


# --- N4, N5, N6, M18 (O-106, O-107, O-108) : PnL du jour ----------------------------------------------

SOL = "SOL/USDC.JUPITER"


def _day(offset: int) -> str:
    return (dt.datetime.now(dt.UTC) + dt.timedelta(days=offset)).date().isoformat()


def _on_day(offset: int):
    from brotrading.risk import DailyPnl

    return mock.patch.object(DailyPnl, "_today", staticmethod(lambda: _day(offset)))


def _guard(base: Path, pnl):
    from brotrading.config import RiskConfig
    from brotrading.risk import KillSwitch, RiskGuard

    return RiskGuard(RiskConfig(max_daily_loss_usd=25), KillSwitch(base), pnl.today)


def _buy_code(base: Path, pnl) -> str:
    from brotrading.risk import OrderIntent

    return _guard(base, pnl).check(OrderIntent(SOL, "BUY", 5.0, "oracle")).code or "OK"


def test_daily_pnl_measures_the_day_from_the_mark_at_the_day_change(tmp_path):
    from brotrading.risk import DailyPnl

    # A, sans redémarrage : achat à 100, monté à 200 le jour J ; le lendemain, 130 (−70 dans la journée).
    pnl = DailyPnl(tmp_path, keep_positions=True)
    pnl.on_fill(SOL, "BUY", 1.0, 100.0)
    pnl.mark(SOL, 200.0)
    with _on_day(1):
        pnl.mark(SOL, 130.0)
        assert pnl.today() == pytest.approx(-70.0)
        assert _buy_code(tmp_path, pnl) == "DAILY_LOSS"


def test_daily_pnl_after_a_restart_on_a_new_day_starts_from_the_first_mark(tmp_path):
    from brotrading.risk import DailyPnl

    # A', redémarrage le lendemain : la référence du jour est la première marque reçue ce jour-là.
    DailyPnl(tmp_path, keep_positions=True).on_fill(SOL, "BUY", 1.0, 100.0)
    with _on_day(1):
        pnl = DailyPnl(tmp_path, keep_positions=True)
        assert pnl.position(SOL) == pytest.approx(1.0)
        pnl.mark(SOL, 130.0)
        assert pnl.today() == pytest.approx(0.0)
        pnl.mark(SOL, 60.0)
        assert pnl.today() == pytest.approx(-70.0)
        assert _buy_code(tmp_path, pnl) == "DAILY_LOSS"
        pnl.on_fill(SOL, "SELL", 1.0, 60.0)
        assert pnl.realized == pytest.approx(-70.0)


def test_yesterday_unrealized_loss_does_not_block_the_following_days(tmp_path):
    from brotrading.risk import DailyPnl

    # B : achat à 100, tombé à 70 le jour J (−30). Les jours suivants, sans mouvement : rien perdu ce jour.
    pnl = DailyPnl(tmp_path, keep_positions=True)
    pnl.on_fill(SOL, "BUY", 1.0, 100.0)
    pnl.mark(SOL, 70.0)
    assert _buy_code(tmp_path, pnl) == "DAILY_LOSS"
    for offset in (1, 5):
        with _on_day(offset):
            again = DailyPnl(tmp_path, keep_positions=True)
            again.mark(SOL, 70.0)
            assert again.today() == pytest.approx(0.0)
            assert _buy_code(tmp_path, again) == "OK"


def test_same_day_restart_keeps_the_last_saved_price(tmp_path):
    from brotrading.risk import DailyPnl

    pnl = DailyPnl(tmp_path, keep_positions=True)
    pnl.on_fill(SOL, "BUY", 1.0, 100.0)
    pnl.on_fill(SOL, "BUY", 1.0, 80.0)  # coût moyen 90, dernier prix connu 80
    again = DailyPnl(tmp_path, keep_positions=True)
    assert again.unrealized == pytest.approx(-20.0)
    assert again.today() == pytest.approx(-20.0)


def test_paper_and_live_daily_pnl_do_not_share_their_realized(tmp_path):
    from brotrading.risk import DailyPnl

    paper = DailyPnl(tmp_path)
    paper.on_fill(INSTRUMENT, "BUY", 1.0, 100.0)
    paper.on_fill(INSTRUMENT, "SELL", 1.0, 200.0)
    live = DailyPnl(tmp_path, keep_positions=True)
    live.on_fill(SOL, "BUY", 1.0, 150.0)
    live.on_fill(SOL, "SELL", 1.0, 40.0)
    assert live.today() == pytest.approx(-110.0)
    assert _buy_code(tmp_path, live) == "DAILY_LOSS"
    assert DailyPnl(tmp_path, keep_positions=True).realized == pytest.approx(-110.0)
    assert DailyPnl(tmp_path).realized == pytest.approx(100.0)


@pytest.mark.parametrize("content", [
    '{"SOL/USDC.JUPITER": {"qty": 1.0, "cost": 100',
    '{"SOL/USDC.JUPITER": {"qty": NaN, "cost": 100, "mark": 50}}',
    '{"SOL/USDC.JUPITER": {"qty": 1.0, "cost": Infinity, "mark": 50}}',
])
def test_unreadable_kept_positions_are_set_aside_and_engage_the_kill_switch(tmp_path, caplog, content):
    from brotrading.risk import DailyPnl, KillSwitch

    folder = tmp_path / "pnl"
    folder.mkdir()
    (folder / "positions.json").write_text(content, encoding="utf-8")
    with caplog.at_level("CRITICAL"):
        pnl = DailyPnl(tmp_path, keep_positions=True)
    aside = sorted(p.name for p in folder.iterdir() if p.name.startswith("positions.json.corrompu-"))
    assert aside, sorted(p.name for p in folder.iterdir())
    assert (folder / aside[0]).read_text(encoding="utf-8") == content
    assert math.isfinite(pnl.today())
    assert KillSwitch(tmp_path).engaged
    assert "positions" in (KillSwitch(tmp_path).reason or "")
    assert any(record.levelname == "CRITICAL" for record in caplog.records)
    # Le fichier mis de côté n'est pas écrasé par l'exécution suivante.
    pnl.on_fill(SOL, "BUY", 1.0, 100.0)
    assert (folder / aside[0]).read_text(encoding="utf-8") == content


# --- M06, M07, M28 (O-108) : ce que `pending()` compte -------------------------------------------------


class _Order(SimpleNamespace):
    pass


class _Cache:
    def __init__(self, orders=(), open_count=0, inflight=0):
        self._orders = list(orders)
        self._open = open_count
        self._inflight = inflight

    def orders(self, instrument_id=None, side=None, **_kwargs):
        return [o for o in self._orders
                if (instrument_id is None or str(o.instrument_id) == str(instrument_id))
                and (side is None or o.side == side)]

    def orders_open_count(self, *args, **kwargs):
        return self._open

    def orders_inflight_count(self, *args, **kwargs):
        return self._inflight

    def instrument(self, _iid):
        return None

    def quote(self, _iid):
        return SimpleNamespace(bid_price="99.00", ask_price="100.00")


def _probe(base_cls, cache, params=None):
    """Stratégie hors nœud, sur un cache simulé ; les ordres demandés sont notés, jamais envoyés."""
    from nautilus_trader.model import StrategyId
    from nautilus_trader.trading import StrategyConfig

    from brotrading.verdict import ACCEPTED

    calls: list[tuple] = []

    class Probe(base_cls):
        name = f"probe_{base_cls.__name__.lower()}"

        @property
        def cache(self):
            return cache

        def take(self, *args):
            calls.append(("take", *args))
            return ACCEPTED

        def take_usd(self, *args):
            calls.append(("take_usd", *args))
            return ACCEPTED

    strategy = Probe(StrategyConfig(strategy_id=StrategyId(f"{Probe.name}-001")), params=params)
    return strategy, calls


def _order(side: str, quantity: str, leaves: str, closed: bool = False, quote: bool = False):
    from nautilus_trader.model import OrderSide

    return _Order(instrument_id=INSTRUMENT, side=OrderSide.SELL if side == "SELL" else OrderSide.BUY,
                  quantity=quantity, leaves_qty=leaves, is_closed=closed, is_quote_quantity=quote)


@pytest.mark.parametrize(("orders", "expected"), [
    ([_order("BUY", "0.050", "0.030")], 0.03),  # partiellement rempli : le reste seulement (M07)
    ([_order("BUY", "0.040", "0.040", closed=True)], 0.0),  # clos (annulé) : rien en vol (M06)
    ([_order("BUY", "9.00", "9.00", quote=True)], 0.09),  # 9 USD au prix vendeur 100 : 0,09 (M28)
])
def test_pending_counts_what_is_left_of_open_orders_in_base_units(bro_home, orders, expected):
    from brotrading.strategies import BroStrategy

    strategy, _ = _probe(BroStrategy, _Cache(orders))
    assert strategy.pending(INSTRUMENT, "BUY") == pytest.approx(expected)
    assert strategy.pending(INSTRUMENT, "SELL") == 0.0


# --- O-091 (volet stratégies) : un ordre en vol bloque les stratégies intégrées ------------------------


def _quote(price: float, instrument: str = INSTRUMENT):
    return SimpleNamespace(instrument_id=instrument, bid_price=f"{price - 0.01:.2f}",
                           ask_price=f"{price + 0.01:.2f}")


def test_demo_waits_for_an_order_in_flight(bro_home):
    from brotrading.strategies.builtin.demo import Demo

    strategy, calls = _probe(Demo, _Cache(inflight=1))
    strategy.on_start()
    strategy.on_quote(_quote(100.0))
    assert len(calls) == 1  # premier achat
    strategy.on_timer("alterne")
    strategy.on_timer("alterne")
    assert len(calls) == 1


@pytest.mark.parametrize(("inflight", "expected"), [(0, 1), (1, 0)])
def test_threshold_waits_for_an_order_in_flight(bro_home, inflight, expected):
    from brotrading.strategies.builtin.threshold import Threshold

    strategy, calls = _probe(Threshold, _Cache(inflight=inflight))
    strategy.on_start()
    strategy.on_quote(_quote(0.20))
    assert len(calls) == expected


@pytest.mark.parametrize(("inflight", "expected"), [(0, 1), (1, 0)])
def test_ema_cross_waits_for_an_order_in_flight(bro_home, inflight, expected):
    from brotrading.strategies.builtin.ema_cross import EmaCross, EmaCrossParams

    params = EmaCrossParams(instrument=INSTRUMENT, fast=2, slow=3, amount_usd=5)
    strategy, calls = _probe(EmaCross, _Cache(inflight=inflight), params=params)
    strategy.on_start()
    for price in (100.0, 100.0, 100.0, 100.0, 120.0):
        strategy.on_quote(_quote(price))
    assert len(calls) == expected


# --- N1 (O-097), M12, M19 : liquidation que la plateforme refuse ----------------------------------------

REFUSED_FLATTEN = HEADER + '''

    class Fabrique(BroStrategy):
        name = "fabrique"

        def on_start(self):
            self._k = 0
            self.every(0.5, "t")

        def on_timer(self, name):
            self._k += 1
            if self._k == 1:
                # Registre qui croit détenir 0,05 que le compte n'a pas, et aucune cotation reçue.
                self.services.pnl.on_fill(I, "BUY", 0.05, 100.0)
                log.warning("ORACLE vente limite sans cotation : %s", self.limit(I, "SELL", 0.05, 100.0).code)
                kill(flatten=True)
            elif self._k == 18:
                log.warning("ORACLE position : %.3f", self.position(I))
'''


def test_flatten_stops_after_three_refusals_with_a_critical(bro_home, uv_cli, tmp_path):
    result = _run(tmp_path, uv_cli, "fabrique", REFUSED_FLATTEN, duration=10)
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    assert _oracle(result.text, "vente limite sans cotation") == "NO_USD_PRICE"
    sells = low.count("ordre simulé : market sell")
    assert 1 <= sells <= 3, result.text[-3000:]  # surveillée puis tentée (M12), puis abandonnée
    critical = [
        line for line in result.text.splitlines() if "CRITICAL" in line and "liquidation impossible" in line
    ]
    assert critical, result.text[-3000:]
    assert INSTRUMENT in critical[0]
    assert _oracle(result.text, "position") == "0.050"


DUST_FLATTEN = HEADER + '''

    class Poussiere(BroStrategy):
        name = "poussiere"

        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n == 2:
                self.services.pnl.on_fill(I, "BUY", 0.0004, 100.0)  # sous le pas de 0,001
                kill(flatten=True)
'''


def test_flatten_ignores_dust_below_the_size_increment(bro_home, uv_cli, tmp_path):
    result = _run(tmp_path, uv_cli, "poussiere", DUST_FLATTEN, duration=4)
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    assert "liquidation terminée" in low
    assert "order_shape" not in low
    assert "ordre simulé : market sell" not in low


# --- M11, M23 (O-108) : liquidation par tranches, et pas d'achat « réducteur » sous kill ----------------

TRANCHES = HEADER + '''

    class Tranches(BroStrategy):
        name = "tranches"

        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n <= 5:
                assert self.buy(I, 0.09).ok  # 0,45 en tout, environ 45 USD pour un plafond de 10 USD
            elif self._n == 8:
                kill()
                log.warning("ORACLE achat sous kill avec un long : %s", self.buy(I, 0.04).code or "OK")
            elif self._n == 12:
                kill(flatten=True)

        def on_stop(self):
            log.warning("ORACLE position finale : %.3f", self.position(I))
'''


def test_flatten_sells_a_large_position_in_capped_chunks_and_buys_stay_blocked(bro_home, uv_cli, tmp_path):
    result = _run(tmp_path, uv_cli, "tranches", TRANCHES, duration=11)
    assert result.code == 0, result.text[-3000:]
    assert _oracle(result.text, "achat sous kill avec un long") == "KILL_SWITCH"
    sells = re.findall(r"ordre simulé : MARKET SELL ([0-9.]+) DEMO/USD\.FAKE \(([0-9.]+) USD\)", result.text)
    assert len(sells) >= 4, result.text[-3000:]
    assert all(float(usd) <= 10 for _, usd in sells)
    assert "MAX_ORDER_USD" not in result.text
    assert _oracle(result.text, "position finale") == "0.000"


# --- M21, M27 (O-108) : KILL impossible à écrire ; crochets du cycle de vie d'une stratégie suspendue ----

SUSPENDED = HEADER + '''

    class Suspendue(BroStrategy):
        name = "suspendue"

        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n == 2:
                raise RuntimeError("panne voulue")
            if self._n > 2:
                self.buy_quote(I, 1)

        def on_dispose(self):
            log.warning("ORACLE on_dispose : appelé")
'''


def test_unwritable_kill_file_still_suspends_and_lifecycle_hooks_still_run(bro_home, uv_cli, tmp_path):
    (bro_home / "KILL.tmp").mkdir()
    result = _run(tmp_path, uv_cli, "suspendue", SUSPENDED, duration=3, extra=_risk(max_errors=1))
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    assert "fichier kill impossible à écrire" in low
    assert "ordre simulé" not in low
    assert _oracle(result.text, "on_dispose") == "appelé"


# --- N11 (O-107) : pas de poussière d'arrondi après un « close » --------------------------------------

TV_DUST = HEADER + '''
    from brotrading.strategies.builtin.tv_signal import TvSignal


    class TvPoussiere(TvSignal):
        name = "tv_poussiere"

        def on_start(self):
            self.watch(I)
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n <= 3:
                assert self.buy(I, 0.1).ok
            elif self._n == 6:
                assert self.limit(I, "SELL", 0.1, 450.0).ok  # au repos, loin du marché
            elif self._n == 8:
                self.services.hub.put_signal({"action": "close", "instrument": I})
            elif self._n == 16:
                held, pending = self.position(I), self.pending(I, "SELL")
                log.warning("ORACLE après close : %.6f ; en vol %.6f", held, pending)
'''


def test_tv_close_with_an_order_in_flight_leaves_no_dust(bro_home, uv_cli, tmp_path):
    # Plafond à 100 USD : la vente au repos (0,1 à 450) et la vente du « close » passent le RiskGuard.
    result = _run(tmp_path, uv_cli, "tv_poussiere", TV_DUST, duration=5, extra=_risk(max_order=100))
    assert result.code == 0, result.text[-3000:]
    assert "MARKET SELL 0.200 DEMO/USD.FAKE" in result.text
    assert _oracle(result.text, "après close") == "0.100000 ; en vol 0.100000"


# --- N10 (O-107) : signaux d'arrêt POSIX ----------------------------------------------------------------

STOPPER = '''
    import logging

    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")


    class Arret(BroStrategy):
        name = "arret"

        def on_start(self):
            self.watch("DEMO/USD.FAKE")
            log.warning("ORACLE on_start appelé")

        def on_stop(self):
            log.warning("ORACLE on_stop appelé")
'''


class _Reader:
    """Lit la sortie d'un processus dans un fil, pour attendre une ligne sans bloquer le test."""

    def __init__(self, proc: subprocess.Popen) -> None:
        self.lines: list[str] = []
        self._thread = threading.Thread(target=self._read, args=(proc,), daemon=True)
        self._thread.start()

    def _read(self, proc: subprocess.Popen) -> None:
        for line in proc.stdout:
            self.lines.append(line)

    def wait_for(self, marker: str, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if any(marker in line for line in list(self.lines)):
                return True
            time.sleep(0.02)
        return False

    def text(self) -> str:
        self._thread.join(timeout=10)
        return "".join(self.lines)


def _start(tmp_path: Path) -> tuple[subprocess.Popen, _Reader]:
    cfg = _write(tmp_path, "arret", STOPPER)
    exe = Path(sys.executable).with_name("brotrading")
    cmd = [str(exe)] if exe.exists() else [sys.executable, "-m", "brotrading"]
    env = dict(os.environ, PYTHONUTF8="1")
    proc = subprocess.Popen(
        [*cmd, "run", "--config", str(cfg)], cwd=tmp_path, env=env, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
    )
    return proc, _Reader(proc)


def _stop(proc: subprocess.Popen, reader: _Reader, sig: int) -> str:
    try:
        proc.send_signal(sig)
        proc.wait(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()
    return reader.text()


@pytest.mark.skipif(os.name == "nt", reason="SIGTERM et SIGHUP sont POSIX")
def test_sigterm_right_after_the_first_log_line_stops_cleanly(bro_home, tmp_path):
    proc, reader = _start(tmp_path)
    assert reader.wait_for("mode papier", 60), reader.text()[-3000:]
    out = _stop(proc, reader, signal.SIGTERM)
    assert proc.returncode == 0, out[-3000:]
    assert "arrêt propre" in out


@pytest.mark.skipif(os.name == "nt", reason="SIGTERM et SIGHUP sont POSIX")
def test_sighup_stops_cleanly(bro_home, tmp_path):
    proc, reader = _start(tmp_path)
    assert reader.wait_for("ORACLE on_start appelé", 60), reader.text()[-3000:]
    out = _stop(proc, reader, signal.SIGHUP)
    assert proc.returncode == 0, out[-3000:]
    assert "ORACLE on_stop appelé" in out
    assert "arrêt propre" in out


# --- D4 de D-020 (O-108) : une erreur de verrou n'est pas « tourne déjà » -------------------------------


def test_lock_system_error_is_not_reported_as_already_running(tmp_path, monkeypatch):
    from brotrading.lock import AlreadyRunning, InstanceLock, LockError

    def broken(*_args, **_kwargs):
        raise OSError(errno.EIO, "erreur d'entrée-sortie")

    if os.name == "nt":
        import msvcrt

        monkeypatch.setattr(msvcrt, "locking", broken)
    else:
        import fcntl

        monkeypatch.setattr(fcntl, "flock", broken)
    with pytest.raises(LockError) as caught:
        InstanceLock(tmp_path / "un.lock").acquire()
    assert not isinstance(caught.value, AlreadyRunning)
    assert "tourne déjà" not in str(caught.value)


# --- M10 (O-108) : en live, la liquidation demandée avant le lancement part au démarrage -----------------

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
    "rien": '''
        from brotrading.strategies import BroStrategy


        class Rien(BroStrategy):
            name = "rien"
    ''',
}


def test_live_flatten_requested_before_start_sends_a_sell(bro_home, run_py, cli, tmp_path):
    from solders.keypair import Keypair

    (tmp_path / "strategies").mkdir()
    for name, source in LIVE_STRATEGIES.items():
        (tmp_path / "strategies" / f"{name}.py").write_text(textwrap.dedent(source), encoding="utf-8")
    env = {
        "BROTRADING_SOLANA_PRIVATE_KEY": str(Keypair()),
        "BROTRADING_JUPITER_API_KEY": "jup-doublure-" + os.urandom(12).hex(),
        "BROTRADING_I_UNDERSTAND_LIVE": "yes",
    }
    texts = []
    for name, duration in (("achat_unique", 6), ("rien", 5)):
        if name == "rien":
            assert cli("kill", "--flatten", "--reason", "avant le relancement").code == 0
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
    assert "ordre envoyé : market sell" in texts[1].lower(), texts[1][-4000:]

