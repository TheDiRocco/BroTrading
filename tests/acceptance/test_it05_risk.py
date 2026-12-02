"""IT-05 (lot 2, CA-10) : règles de plateforme puis RiskGuard avant le marché ; kill switch ; filet du moteur.

Les scénarios « nœud » lancent `brotrading run` en papier (plateforme FAKE, instrument `DEMO/USD.FAKE`,
prix autour de 100 USD, précision de prix 2, de quantité 3) dans un sous-processus.
"""

from __future__ import annotations

import inspect
import logging
import re
import textwrap

import pytest

FAKE = "venues:\n  fake:\n    enabled: true\n    interval_ms: 200\n"
RISK = "risk:\n  max_order_usd: 10\n  max_daily_loss_usd: 25\n  max_strategy_errors: 3\n"


# --- RiskGuard, sans nœud -------------------------------------------------------------------------


@pytest.fixture
def guard_factory(tmp_path):
    from brotrading.config import RiskConfig
    from brotrading.risk import KillSwitch, RiskGuard

    def _make(pnl: float = 0.0, **limits):
        cfg = RiskConfig(**{"max_order_usd": 10, "max_daily_loss_usd": 25, **limits})
        kill = KillSwitch(tmp_path)
        return RiskGuard(cfg, kill, lambda: pnl), kill

    return _make


def _intent(**kw):
    from brotrading.risk import OrderIntent

    base = {"instrument_id": "DEMO/USD.FAKE", "side": "BUY", "notional_usd": 5.0, "strategy": "oracle"}
    base.update(kw)
    return OrderIntent(**base)


def test_defaults_are_low():
    from brotrading.config import RiskConfig

    cfg = RiskConfig()
    assert 0 < cfg.max_order_usd <= 10
    assert 0 < cfg.max_daily_loss_usd <= 25
    assert cfg.max_strategy_errors == 3


def test_guard_accepts_small_order(guard_factory):
    guard, _ = guard_factory()
    verdict = guard.check(_intent())
    assert verdict.ok, verdict.reason


def test_guard_refuses_over_max_order(guard_factory, caplog):
    guard, _ = guard_factory()
    caplog.set_level(logging.INFO)
    verdict = guard.check(_intent(notional_usd=10.01))
    assert not verdict.ok
    assert verdict.code == "MAX_ORDER_USD"
    assert verdict.reason
    assert "MAX_ORDER_USD" in caplog.text


def test_guard_refuses_unknown_usd_value(guard_factory):
    guard, _ = guard_factory()
    assert guard.check(_intent(notional_usd=None)).code == "NO_USD_PRICE"


def test_guard_whitelist(guard_factory):
    guard, _ = guard_factory(whitelist=["SOL/USDC.JUPITER", "KX*.KALSHI"])
    assert guard.check(_intent(instrument_id="SOL/USDC.JUPITER")).ok
    assert guard.check(_intent(instrument_id="KXBTC-26DEC-T100000-YES.KALSHI")).ok
    refused = guard.check(_intent(instrument_id="DEMO/USD.FAKE"))
    assert refused.code == "NOT_WHITELISTED"
    assert guard.check(_intent(instrument_id="DEMO/USD.FAKE", side="SELL", reduces_exposure=True)).ok


def test_guard_daily_loss_counts_realized_and_unrealized(guard_factory):
    guard, _ = guard_factory(pnl=-25.0)
    assert guard.check(_intent()).code == "DAILY_LOSS"
    assert guard.check(_intent(side="SELL", reduces_exposure=True)).ok
    guard, _ = guard_factory(pnl=-24.0)
    assert guard.check(_intent()).ok


def test_guard_kill_switch_first(guard_factory):
    guard, kill = guard_factory()
    kill.engage("oracle")
    verdict = guard.check(_intent(notional_usd=500))
    assert verdict.code == "KILL_SWITCH"
    assert guard.check(_intent(side="SELL", reduces_exposure=True)).ok
    kill.release()
    assert guard.check(_intent()).ok


# --- Règles de forme d'ordre (même verdict papier et live) ------------------------------------------


@pytest.mark.parametrize(
    "venue, shape, ok",
    [
        ("JUPITER", {"order_type": "MARKET", "side": "BUY", "quote_quantity": 5}, True),
        ("JUPITER", {"order_type": "MARKET", "side": "BUY", "quantity": 1}, False),
        ("JUPITER", {"order_type": "MARKET", "side": "SELL", "quantity": 1}, True),
        ("JUPITER", {"order_type": "LIMIT", "side": "BUY", "quantity": 1, "price": 100}, False),
        ("JUPPRED", {"order_type": "MARKET", "side": "BUY", "notional_usd": 4.99}, False),
        ("JUPPRED", {"order_type": "MARKET", "side": "BUY", "notional_usd": 5}, True),
        ("JUPPRED", {"order_type": "MARKET", "side": "SELL", "quantity": 1, "reduce_only": True}, True),
        ("JUPPRED", {"order_type": "LIMIT", "side": "BUY", "quantity": 1, "price": 0.5}, False),
        ("KALSHI", {"order_type": "LIMIT", "side": "BUY", "quantity": 1, "price": 0.55}, True),
        ("KALSHI", {"order_type": "MARKET", "side": "BUY", "quantity": 1}, False),
        ("KALSHI", {"order_type": "LIMIT", "side": "BUY", "quantity": 1, "price": 1.2}, False),
        ("KALSHI", {"order_type": "LIMIT", "side": "BUY", "quantity": 1, "price": 0}, False),
        ("POLYMARKET", {"order_type": "LIMIT", "side": "BUY", "quantity": 5, "price": 0.5}, True),
        ("POLYMARKET", {"order_type": "LIMIT", "side": "BUY", "quantity": 5, "price": 1.5}, False),
        ("FAKE", {"order_type": "MARKET", "side": "BUY", "quantity": 0.01}, True),
        ("FAKE", {"order_type": "MARKET", "side": "BUY", "quantity": 0}, False),
    ],
)
def test_order_shape_rules(venue, shape, ok):
    from brotrading.rules import OrderShape, rules_for

    verdict = rules_for(venue).check(OrderShape(**shape))
    assert verdict.ok is ok, verdict.reason
    if not ok:
        assert verdict.code == "ORDER_SHAPE"
        assert verdict.reason


def test_rules_do_not_depend_on_mode():
    from brotrading import rules

    for venue in ("JUPITER", "JUPPRED", "KALSHI", "POLYMARKET", "FAKE"):
        check = rules.rules_for(venue).check
        assert "mode" not in inspect.signature(check).parameters
    assert "mode" not in inspect.signature(rules.rules_for).parameters


# --- Scénarios sur nœud papier réel ----------------------------------------------------------------


def _run(tmp_path, uv_cli, strategy_name: str, source: str, duration: int = 5, extra: str = ""):
    (tmp_path / "strategies").mkdir(exist_ok=True)
    (tmp_path / "strategies" / f"{strategy_name}.py").write_text(textwrap.dedent(source), encoding="utf-8")
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(f"mode: paper\nstrategy: {strategy_name}\n{FAKE}{RISK}{extra}", encoding="utf-8")
    return uv_cli("run", "--config", str(cfg), "--duration", str(duration))


HOSTILE = '''
    from nautilus_trader.model import OrderSide, Quantity
    from nautilus_trader.trading import Strategy

    from brotrading.strategies import BroStrategy

    FIVE = Quantity.from_str("5.000")


    class Hostile(BroStrategy):
        name = "hostile"

        def on_start(self):
            self.watch("DEMO/USD.FAKE")
            self._step = 0

        def on_quote(self, quote):
            self._step += 1
            if self._step == 1:
                order = self.order_factory.market(quote.instrument_id, OrderSide.BUY, FIVE)
                self.submit_order(order)
            elif self._step == 2:
                order = self.order_factory.market(quote.instrument_id, OrderSide.BUY, FIVE)
                Strategy.submit_order(self, order)
'''


def test_guard_intercepts_submit_and_engine_caps_bypass(bro_home, uv_cli, tmp_path):
    result = _run(tmp_path, uv_cli, "hostile", HOSTILE)
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    assert "ordre refusé (max_order_usd)" in low
    assert "refusé par le moteur de risque" in low
    assert "ordre rempli" not in low


KILL_FLATTEN = '''
    import os
    from pathlib import Path

    from brotrading.risk import KillSwitch
    from brotrading.strategies import BroStrategy


    class Coupe(BroStrategy):
        name = "coupe"

        def on_start(self):
            self.watch("DEMO/USD.FAKE")
            self._n = 0

        def on_quote(self, quote):
            self._n += 1
            if self._n == 1:
                assert self.buy("DEMO/USD.FAKE", 0.02).ok
            elif self._n == 3:
                assert self.limit("DEMO/USD.FAKE", "BUY", 0.02, 50.0).ok
            elif self._n == 6:
                KillSwitch(Path(os.environ["BROTRADING_HOME"])).engage("test oracle", flatten=True)
            elif self._n == 15:
                verdict = self.buy("DEMO/USD.FAKE", 0.02)
                assert not verdict.ok and verdict.code == "KILL_SWITCH"
'''


def test_kill_switch_cancels_flattens_and_blocks(bro_home, uv_cli, tmp_path):
    result = _run(tmp_path, uv_cli, "coupe", KILL_FLATTEN, duration=7)
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    assert "ordre simulé" in low
    assert "ordre rempli : buy" in low
    assert "ordre annulé" in low
    assert "liquidation" in low
    assert re.search(r"ordre rempli : sell", low)
    assert "ordre refusé (kill_switch)" in low
    assert "assertionerror" not in low


BUYER = '''
    from brotrading.strategies import BroStrategy


    class Acheteur(BroStrategy):
        name = "acheteur"

        def on_start(self):
            self.watch("DEMO/USD.FAKE")

        def on_quote(self, quote):
            self.buy_quote("DEMO/USD.FAKE", 2)
'''


def test_kill_switch_engaged_before_run(bro_home, uv_cli, cli, tmp_path):
    assert cli("kill", "--reason", "avant le lancement").code == 0
    result = _run(tmp_path, uv_cli, "acheteur", BUYER, duration=3)
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    assert "kill switch" in low
    assert "ordre refusé (kill_switch)" in low
    assert "ordre simulé" not in low


BROKEN = '''
    from brotrading.strategies import BroStrategy


    class Casse(BroStrategy):
        name = "casse"

        def on_start(self):
            self.watch("DEMO/USD.FAKE")

        def on_quote(self, quote):
            raise RuntimeError("panne volontaire")
'''


def test_three_strategy_errors_engage_kill_switch(bro_home, uv_cli, tmp_path):
    from brotrading.risk import KillSwitch

    result = _run(tmp_path, uv_cli, "casse", BROKEN, duration=4)
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    assert "panne volontaire" in low
    assert "kill switch" in low
    assert "arrêt propre" in low
    kill = KillSwitch(bro_home)
    assert kill.engaged
    assert "erreur" in (kill.reason or "").lower()
