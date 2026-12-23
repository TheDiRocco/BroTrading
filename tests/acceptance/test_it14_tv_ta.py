"""IT-14 (lot 7a, CA-7) : analyse technique TradingView non bloquante (O-020, D-033).

- `TaProvider` dans le processus : `latest` n'attend jamais ; source bloquée = « indisponible » au-delà
  du délai, WARN une seule fois ; cache jusqu'au `ttl` ; erreur = « indisponible » avec la raison ;
  bourse, symbole, intervalle et délai passés à la source ; les bourses lues avec un délai
  explicite (sa valeur par défaut est `None`, F-042).
- Nœud papier réel : une source bloquée 5 s ne retarde pas les minuteries de la stratégie (I8).
"""

from __future__ import annotations

import logging
import re
import textwrap
import threading
import time
from pathlib import Path

import pytest

BUY = {
    "summary": {"RECOMMENDATION": "BUY", "BUY": 12, "SELL": 3, "NEUTRAL": 11},
    "indicators": {"RSI": 55.5, "close": 142.3},
}


@pytest.fixture
def ta(monkeypatch):
    """Rend (fabrique de TaProvider, journal des appels) ; `FETCH` remplacé par le test."""
    import brotrading.signals.ta as ta_module

    providers = []
    calls: list[dict] = []

    def _make(fetch, timeout_secs: float = 1.0, ttl_secs: float = 60.0):
        def recorded(symbol, exchange, screener, interval, timeout):
            calls.append(
                {"symbol": symbol, "exchange": exchange, "screener": screener, "interval": interval,
                 "timeout": timeout}
            )
            return fetch(symbol, exchange, screener, interval, timeout)

        monkeypatch.setattr(ta_module, "FETCH", recorded if fetch is not None else None)
        provider = ta_module.TaProvider(
            exchange="BINANCE", screener="crypto", interval="1h", timeout_secs=timeout_secs, ttl_secs=ttl_secs
        )
        providers.append(provider)
        return provider

    yield _make, calls
    for provider in providers:
        provider.close()


def _until(predicate, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


def _timed(provider, *args, **kwargs):
    t0 = time.perf_counter()
    reading = provider.latest(*args, **kwargs)
    return reading, time.perf_counter() - t0


def test_latest_never_waits_and_a_blocked_source_becomes_unavailable(ta, caplog):
    caplog.set_level(logging.INFO)
    make, calls = ta
    release = threading.Event()

    def blocked(*_args):
        release.wait(5)
        return BUY

    provider = make(blocked, timeout_secs=1.0)
    try:
        reading, seconds = _timed(provider, "SOLUSDT")
        assert seconds < 0.05
        assert reading.status == "en attente"
        assert reading.symbol == "SOLUSDT" and reading.interval == "1h"
        slowest = 0.0
        t_end = time.monotonic() + 2.6
        while time.monotonic() < t_end:
            reading, seconds = _timed(provider, "SOLUSDT")
            slowest = max(slowest, seconds)
            time.sleep(0.05)
        assert slowest < 0.05, f"latest a attendu {slowest:.3f} s"
        assert reading.status == "indisponible"
        assert "délai" in (reading.reason or "")
        assert len(calls) == 1  # une seule lecture en cours par symbole, malgré ~50 appels
        warnings = [
            r for r in caplog.records if r.levelno == logging.WARNING and "indisponible" in r.getMessage()
        ]
        assert len(warnings) == 1, [r.getMessage() for r in warnings]
        assert "SOLUSDT" in warnings[0].getMessage()
    finally:
        release.set()


def test_successful_reading_is_cached_until_ttl(ta):
    make, calls = ta
    provider = make(lambda *_: BUY, ttl_secs=0.5)
    assert provider.latest("SOLUSDT").status == "en attente"
    assert _until(lambda: provider.latest("SOLUSDT").status == "ok", 2.0)
    reading = provider.latest("SOLUSDT")
    assert reading.recommendation == "BUY"
    assert reading.summary["BUY"] == 12
    assert reading.indicators["RSI"] == 55.5
    assert reading.reason is None
    assert reading.at is not None and reading.at.utcoffset().total_seconds() == 0
    count = len(calls)
    for _ in range(10):
        assert provider.latest("SOLUSDT").status == "ok"
    assert len(calls) == count  # servi par le cache
    time.sleep(0.6)
    stale = provider.latest("SOLUSDT")
    assert stale.status == "ok"  # la lecture périmée est rendue pendant le rafraîchissement
    assert _until(lambda: len(calls) == count + 1, 2.0)


def test_fetch_error_is_unavailable_with_its_reason(ta, caplog):
    caplog.set_level(logging.INFO)
    make, _ = ta

    def broken(*_args):
        raise RuntimeError("Can't access TradingView's API. HTTP status code: 429.")

    provider = make(broken)
    provider.latest("ETHUSDT")
    assert _until(lambda: provider.latest("ETHUSDT").status == "indisponible", 2.0)
    assert "429" in (provider.latest("ETHUSDT").reason or "")
    assert "indisponible" in caplog.text and "ETHUSDT" in caplog.text


def test_late_result_after_the_timeout_is_accepted(ta):
    make, _ = ta

    def late(*_args):
        time.sleep(2.0)
        return BUY

    provider = make(late, timeout_secs=0.5)
    provider.latest("SOLUSDT")
    assert _until(lambda: provider.latest("SOLUSDT").status == "indisponible", 2.0)
    assert _until(lambda: provider.latest("SOLUSDT").status == "ok", 3.0)
    assert provider.latest("SOLUSDT").recommendation == "BUY"


def test_exchange_prefix_interval_and_timeout_reach_the_source(ta):
    make, calls = ta
    provider = make(lambda *_: BUY, timeout_secs=2.5)
    provider.latest("COINBASE:BTCUSD", interval="4h")
    provider.latest("SOLUSDT")
    assert _until(lambda: len(calls) == 2, 2.0)
    by_symbol = {call["symbol"]: call for call in calls}
    assert by_symbol["BTCUSD"] == {
        "symbol": "BTCUSD", "exchange": "COINBASE", "screener": "crypto", "interval": "4h", "timeout": 2.5
    }
    assert by_symbol["SOLUSDT"]["exchange"] == "BINANCE"
    assert by_symbol["SOLUSDT"]["interval"] == "1h"


def test_default_source_reads_the_exchanges_with_an_explicit_timeout(ta, monkeypatch):  # U-D11
    import httpx

    import brotrading.net as net
    from brotrading.signals import bourses

    seen: list[dict] = []
    limits: list[dict] = []
    real = bourses.fetch

    def spied(symbol, exchange, screener, interval, timeout):
        seen.append(
            {"symbol": symbol, "exchange": exchange, "screener": screener, "interval": interval,
             "timeout": timeout}
        )  # fmt: skip
        return real(symbol, exchange, screener, interval, timeout)

    def rising(request):  # 300 bougies d'une heure, de plus en plus hautes
        limits.append(request.extensions["timeout"])
        last = int(time.time()) // 3600 * 3600
        prices = [(last - 3600 * k, 100.0 - 0.1 * k) for k in range(300)]
        return httpx.Response(200, json=[[ts, p - 0.1, p + 0.1, p - 0.05, p, 1.0] for ts, p in prices])

    monkeypatch.setattr(bourses, "fetch", spied)
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(rising))
    make, _ = ta
    provider = make(None, timeout_secs=3.0)
    provider.latest("SOLUSDT")
    assert _until(lambda: provider.latest("SOLUSDT").status == "ok", 2.0)
    assert seen, "bourses.fetch jamais appelé"
    kwargs = seen[0]
    assert kwargs.get("timeout") == 3.0
    assert kwargs.get("symbol") == "SOLUSDT"
    assert kwargs.get("exchange") == "BINANCE"
    assert kwargs.get("screener") == "crypto"
    assert kwargs.get("interval") == "1h"
    assert limits and all(0 < value <= 3.0 for limit in limits for value in limit.values()), limits
    assert provider.latest("SOLUSDT").recommendation in ("BUY", "STRONG_BUY")


def test_ta_config_defaults_and_bounds():
    from pydantic import ValidationError

    from brotrading.config import BroConfig

    cfg = BroConfig(strategy="demo")
    ta_cfg = cfg.tradingview.ta
    assert (ta_cfg.exchange, ta_cfg.screener, ta_cfg.interval) == ("BINANCE", "crypto", "1h")
    assert ta_cfg.timeout_secs == 5 and ta_cfg.ttl_secs == 60
    for bad in ({"timeout_secs": 0}, {"timeout_secs": 31}, {"ttl_secs": 4}, {"interval": "3h"}):
        with pytest.raises(ValidationError):
            BroConfig(strategy="demo", tradingview={"ta": bad})


# --- Nœud papier réel ----------------------------------------------------------------------------

STRATEGY = '''
    import logging
    import threading
    import time

    import brotrading.signals.ta as ta_module
    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")
    _RELEASE = threading.Event()


    def _blocked(symbol, exchange, screener, interval, timeout):
        _RELEASE.wait(5)  # source bloquée 5 s
        raise RuntimeError("source bloquée")


    ta_module.FETCH = _blocked


    class Minuterie(BroStrategy):
        name = "minuterie"

        def on_start(self):
            self._ticks = 0
            self._slowest = 0.0
            self.every(0.2, "tick")

        def on_timer(self, name):
            t0 = time.perf_counter()
            reading = self.ta.latest("SOLUSDT")
            self._slowest = max(self._slowest, time.perf_counter() - t0)
            self._ticks += 1
            log.warning(
                "ORACLE minuterie : %d %.1f %s", self._ticks, self._slowest * 1000, reading.status
            )
'''


def test_blocked_ta_does_not_delay_strategy_timers(bro_home, uv_cli, tmp_path: Path):
    (tmp_path / "strategies").mkdir()
    (tmp_path / "strategies" / "minuterie.py").write_text(textwrap.dedent(STRATEGY), encoding="utf-8")
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(
        "mode: paper\nstrategy: minuterie\n"
        "venues:\n  fake:\n    enabled: true\n    interval_ms: 200\n"
        "tradingview:\n  ta:\n    timeout_secs: 1\n",
        encoding="utf-8",
    )
    result = uv_cli("run", "--config", str(cfg), "--duration", "6")
    text = result.text
    assert result.code == 0, text[-3000:]
    lines = re.findall(r"ORACLE minuterie : (\d+) ([\d.]+) (.+)", text)
    assert lines, text[-3000:]
    ticks, slowest_ms, status = int(lines[-1][0]), float(lines[-1][1]), lines[-1][2].strip()
    assert ticks >= 15, f"{ticks} tours de minuterie en 6 s (attendu ~30)"
    assert slowest_ms < 50, f"latest a bloqué {slowest_ms} ms"
    assert status == "indisponible"
    assert "indisponible" in text.lower() and "SOLUSDT" in text
    assert "Traceback" not in text
