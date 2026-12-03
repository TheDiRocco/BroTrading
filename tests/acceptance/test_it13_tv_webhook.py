"""IT-13 (lot 7a, CA-7) : webhook TradingView (D-015, D-033).

- `WebhookServer` dans le processus, contre une `SignalHub` réelle : codes 200, 401, 404, 405, 408, 400,
  411, 413, 422 et 503 ; secret comparé avant tout autre champ ; aucune entrée renvoyée ; ni secret ni
  corps au journal ; un client lent ne bloque pas les autres.
- Nœud papier réel (`brotrading run`, FAKE) : POST réels, signal livré à `on_signal` sur le thread du
  nœud, mauvais secret sans signal, signal d'une autre stratégie ignoré, aucun ordre passé par le
  récepteur, secret absent des sorties et de `brotrading.log` (même en DEBUG). Sans secret, ou avec un
  secret trop court, le webhook ne démarre pas et le bot tourne.
"""

from __future__ import annotations

import concurrent.futures
import http.client
import inspect
import json
import logging
import re
import socket
import textwrap
import time
from datetime import datetime
from pathlib import Path

import pytest

SECRET = "tv-" + "s3cr3t-" * 3  # factice, construit à l'exécution
ROUTE = "/webhook/tradingview"
INSTRUMENT = "DEMO/USD.FAKE"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _post(port: int, body: object, path: str = ROUTE, method: str = "POST", raw: bytes | None = None):
    """(statut, corps JSON ou texte) d'une requête HTTP sur 127.0.0.1:port."""
    data = raw if raw is not None else (json.dumps(body).encode("utf-8") if body is not None else b"")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request(method, path, body=data if method == "POST" else None,
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        text = resp.read().decode("utf-8", errors="replace")
    finally:
        conn.close()
    try:
        return resp.status, json.loads(text)
    except ValueError:
        return resp.status, text


def _raw(port: int, payload: bytes, wait: float = 10.0) -> tuple[int | None, float]:
    """Envoie des octets bruts ; rend (statut HTTP lu, secondes avant la réponse)."""
    t0 = time.monotonic()
    with socket.create_connection(("127.0.0.1", port), timeout=wait) as sock:
        sock.sendall(payload)
        chunks = b""
        try:
            while b"\r\n" not in chunks:
                part = sock.recv(4096)
                if not part:
                    break
                chunks += part
        except TimeoutError:
            return None, time.monotonic() - t0
    match = re.match(rb"HTTP/1\.[01] (\d{3})", chunks)
    return (int(match.group(1)) if match else None), time.monotonic() - t0


def _good(**extra) -> dict:
    body = {"secret": SECRET, "action": "BUY", "instrument": INSTRUMENT, "amount_usd": 5}
    body.update(extra)
    return body


@pytest.fixture
def server():
    from brotrading.signals import SignalHub
    from brotrading.signals.webhook import WebhookServer

    started = []

    def _start(maxsize: int = 16, read_timeout: float = 1.0):
        hub = SignalHub(maxsize=maxsize)
        srv = WebhookServer(hub=hub, secret=SECRET, host="127.0.0.1", port=0, read_timeout=read_timeout)
        srv.start()
        started.append(srv)
        return srv, hub

    yield _start
    for srv in started:
        srv.stop()


# --- Serveur dans le processus ------------------------------------------------------------------


def test_good_secret_is_accepted_and_the_signal_is_queued(server):
    srv, hub = server()
    t0 = time.monotonic()
    status, body = _post(srv.port, _good(comment="RSI croisé"))
    assert status == 200, body
    assert body == {"ok": True}
    assert time.monotonic() - t0 < 2.0  # réponse immédiate (F-041 : TradingView attend ≈ 3 s)
    signals = hub.drain_signals()
    assert len(signals) == 1
    signal = signals[0]
    assert isinstance(signal, dict)
    assert "secret" not in signal
    assert signal["action"] == "buy"
    assert signal["instrument"] == INSTRUMENT
    assert signal["amount_usd"] == 5
    assert signal["comment"] == "RSI croisé"
    assert signal["source"] == "tradingview"
    received = datetime.fromisoformat(signal["received_at"])
    assert received.tzinfo is not None and received.utcoffset().total_seconds() == 0


def test_symbol_alone_is_enough(server):
    srv, hub = server()
    status, _ = _post(srv.port, {"secret": SECRET, "action": "sell", "symbol": "BINANCE:SOLUSDT"})
    assert status == 200
    assert hub.drain_signals()[0]["symbol"] == "BINANCE:SOLUSDT"


@pytest.mark.parametrize(
    "body",
    [
        {"action": "buy", "instrument": INSTRUMENT},  # sans secret
        {"secret": SECRET + "x", "action": "buy", "instrument": INSTRUMENT},
        {"secret": SECRET[:-1], "action": "buy", "instrument": INSTRUMENT},
        {"secret": 123, "action": "buy", "instrument": INSTRUMENT},
        {"secret": "", "action": "buy", "instrument": INSTRUMENT},
    ],
    ids=["absent", "trop-long", "tronque", "nombre", "vide"],
)
def test_wrong_or_missing_secret_is_401_and_queues_nothing(server, body):
    srv, hub = server()
    status, answer = _post(srv.port, body)
    assert status == 401, answer
    assert answer["ok"] is False
    assert hub.drain_signals() == []


def test_secret_is_checked_before_the_other_fields(server):
    srv, hub = server()
    status, _ = _post(srv.port, {"secret": "faux", "instrument": INSTRUMENT})  # sans action
    assert status == 401
    status, _ = _post(srv.port, {"secret": SECRET, "instrument": INSTRUMENT})
    assert status == 422
    assert hub.drain_signals() == []


def test_secret_comparison_is_constant_time():
    import brotrading.signals.webhook as webhook

    assert "compare_digest" in inspect.getsource(webhook)


@pytest.mark.parametrize(
    ("method", "path", "raw", "expected"),
    [
        ("GET", ROUTE, None, 405),
        ("POST", "/webhook/autre", None, 404),
        ("POST", "/", None, 404),
        ("POST", ROUTE, b"{pas du json", 400),
        ("POST", ROUTE, b"[1, 2, 3]", 400),
        ("POST", ROUTE, b"\xff\xfe\x00{}", 400),
        ("POST", ROUTE, json.dumps({"secret": SECRET, "action": "", "instrument": INSTRUMENT}).encode(), 422),
        ("POST", ROUTE, json.dumps({"secret": SECRET, "action": "buy"}).encode(), 422),
        ("POST", ROUTE, json.dumps({"secret": SECRET, "action": 3, "instrument": INSTRUMENT}).encode(), 422),
        ("POST", ROUTE, json.dumps({"secret": SECRET, "action": "buy", "instrument": ""}).encode(), 422),
    ],
    ids=["get", "autre-chemin", "racine", "json-invalide", "liste", "pas-utf8", "action-vide",
         "sans-instrument", "action-nombre", "instrument-vide"],
)
def test_bad_requests_are_refused(server, method, path, raw, expected):
    srv, hub = server()
    if method == "POST" and raw is None:
        raw = json.dumps(_good()).encode()
    status, _ = _post(srv.port, None, path=path, method=method, raw=raw)
    assert status == expected
    assert hub.drain_signals() == []


def test_missing_content_length_is_411(server):
    srv, hub = server()
    status, _ = _raw(srv.port, f"POST {ROUTE} HTTP/1.1\r\nHost: x\r\n\r\n".encode())
    assert status == 411
    assert hub.drain_signals() == []


def test_oversized_body_is_413_without_reading_it(server):
    srv, hub = server(read_timeout=5.0)
    head = (
        f"POST {ROUTE} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
        "Content-Length: 70000\r\n\r\n"
    )
    status, seconds = _raw(srv.port, head.encode())  # le corps n'est jamais envoyé
    assert status == 413
    assert seconds < 2.0  # refusé sur l'en-tête, sans attendre un corps (délai de lecture : 5 s)
    status, _ = _post(srv.port, None, raw=b"{" + b" " * 65537 + b"}")
    assert status == 413
    assert hub.drain_signals() == []


def test_full_queue_is_503(server):
    srv, hub = server(maxsize=2)
    statuses = [_post(srv.port, _good())[0] for _ in range(3)]
    assert statuses == [200, 200, 503]
    assert len(hub.drain_signals()) == 2


def test_slow_client_gets_408_and_does_not_block_others(server):
    srv, hub = server(read_timeout=1.0)
    head = f"POST {ROUTE} HTTP/1.1\r\nHost: x\r\nContent-Length: 100\r\n\r\n" + "{" * 10
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        slow = pool.submit(_raw, srv.port, head.encode(), 10.0)
        time.sleep(0.2)
        t0 = time.monotonic()
        status, _ = _post(srv.port, _good())
        assert status == 200
        assert time.monotonic() - t0 < 1.0  # servi pendant que le client lent occupe un thread
        slow_status, slow_seconds = slow.result(timeout=15)
    assert slow_status == 408
    assert slow_seconds < 5.0
    assert len(hub.drain_signals()) == 1


def test_errors_never_echo_input_and_logs_never_show_secret_or_body(server, caplog):
    caplog.set_level(logging.DEBUG)
    srv, hub = server()
    marker = "MARQUEUR-CORPS-7f3a"
    answers = [
        _post(srv.port, _good(note=marker)),
        _post(srv.port, {"secret": "mauvais-" + marker, "action": "buy", "instrument": INSTRUMENT}),
        _post(srv.port, {"secret": SECRET, "action": "buy", "note": marker}),
        _post(srv.port, None, raw=("{" + marker).encode()),
    ]
    assert [status for status, _ in answers] == [200, 401, 422, 400]
    for _, body in answers:
        assert marker not in json.dumps(body, ensure_ascii=False)
        assert SECRET not in json.dumps(body, ensure_ascii=False)
    assert SECRET not in caplog.text
    assert marker not in caplog.text
    assert "alerte TradingView reçue" in caplog.text
    assert "secret invalide" in caplog.text


def test_stop_frees_the_port():
    from brotrading.signals import SignalHub
    from brotrading.signals.webhook import WebhookServer

    srv = WebhookServer(hub=SignalHub(), secret=SECRET, host="127.0.0.1", port=0)
    srv.start()
    port = srv.port
    assert _post(port, _good())[0] == 200
    srv.stop()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=1).close()


# --- Nœud papier réel ----------------------------------------------------------------------------

STRATEGY = '''
    import logging
    import threading

    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")


    class Ecoute(BroStrategy):
        name = "ecoute"

        def on_start(self):
            self._thread = threading.current_thread().name
            self.watch("DEMO/USD.FAKE")
            log.warning("ORACLE démarrage")

        def on_signal(self, signal):
            same = threading.current_thread().name == self._thread
            log.warning(
                "ORACLE signal : %s %s %s meme_thread=%s",
                signal.get("action"), signal.get("instrument"), signal.get("source"), same,
            )
'''


def _write(tmp_path: Path, port: int, level: str = "DEBUG") -> Path:
    (tmp_path / "strategies").mkdir(exist_ok=True)
    (tmp_path / "strategies" / "ecoute.py").write_text(textwrap.dedent(STRATEGY), encoding="utf-8")
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(
        "mode: paper\nstrategy: ecoute\n"
        f"log_level: {level}\n"
        "venues:\n  fake:\n    enabled: true\n    interval_ms: 200\n"
        "tradingview:\n  webhook:\n    enabled: true\n    host: 127.0.0.1\n"
        f"    port: {port}\n",
        encoding="utf-8",
    )
    return cfg


def _wait_listening(port: int, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            return True
        except OSError:
            time.sleep(0.2)
    return False


def _log_file(bro_home: Path) -> str:
    path = bro_home / "logs" / "brotrading.log"
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""


def test_webhook_on_a_paper_node_delivers_signals_on_the_node_thread(bro_home, uv_cli, tmp_path):
    port = _free_port()
    cfg = _write(tmp_path, port)
    env = {"BROTRADING_TRADINGVIEW_WEBHOOK_SECRET": SECRET}
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        run = pool.submit(uv_cli, "run", "--config", str(cfg), "--duration", "10", env=env, timeout=120)
        assert _wait_listening(port, 60), "webhook jamais à l'écoute"
        time.sleep(0.5)
        statuses = [
            _post(port, _good())[0],
            _post(port, {"secret": "faux-secret-de-test", "action": "sell", "instrument": INSTRUMENT})[0],
            _post(port, _good(strategy="autre_strategie", action="sell"))[0],
        ]
        result = run.result(timeout=150)
    text = result.text
    assert result.code == 0, text[-3000:]
    assert statuses == [200, 401, 200]
    assert "à l'écoute" in text and ROUTE in text
    delivered = re.findall(r"ORACLE signal : (.*)", text)
    assert delivered == [f"buy {INSTRUMENT} tradingview meme_thread=True"], delivered
    assert "autre_strategie" in text and "ignorée" in text
    low = text.lower()
    assert "ordre simulé" not in low and "ordre rempli" not in low  # le récepteur ne passe aucun ordre
    assert SECRET not in text
    assert SECRET not in _log_file(bro_home)
    assert "Traceback" not in text


@pytest.mark.parametrize("secret", [None, "court-15-chars!"], ids=["absent", "trop-court"])
def test_webhook_without_a_valid_secret_is_not_started_and_the_bot_runs(bro_home, uv_cli, tmp_path, secret):
    port = _free_port()
    cfg = _write(tmp_path, port, level="INFO")
    env = {"BROTRADING_TRADINGVIEW_WEBHOOK_SECRET": secret} if secret else {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        run = pool.submit(uv_cli, "run", "--config", str(cfg), "--duration", "4", env=env, timeout=120)
        listening = _wait_listening(port, 8)
        result = run.result(timeout=150)
    text = result.text
    assert result.code == 0, text[-3000:]
    assert not listening
    assert "ORACLE démarrage" in text  # le bot tourne
    assert "tradingview_webhook_secret" in text
    if secret:
        assert "16 caractères" in text
        assert secret not in text
    assert "à l'écoute" not in text
