"""D-037 : renfort tiré de la relecture indépendante du lot 7a (webhook TradingView, analyse technique,
recherche Firecrawl). Les numéros des tests sont ceux des points du contrat D-037 (registre).

Webhook (`WebhookServer`, vrais sockets sur 127.0.0.1) :
- 1 à 3 (M-1) : 16 connexions servies au plus (503 immédiat au-delà, threads bornés), délai total de
  `read_timeout` pour la ligne de requête et les en-têtes, budget de 16 Kio d'en-têtes (431) ;
- 4 (M04) : corps au goutte-à-goutte coupé en 408 ; 5 (M01) : `hmac.compare_digest` espionné ;
- 6 (M-3) : redémarrage immédiat sur le même port (POSIX) ; `SO_EXCLUSIVEADDRUSE` (Windows) ;
- 7 à 14 (m-1, m-2, m-3, m-4, m-5, m-17, m-18, m-20) : surrogate isolée, requêtes mal formées en JSON
  sans écho, `Expect: 100-continue`, `instrument` vide et `symbol` valide, `NaN` et caractères de
  contrôle, WARN de 401 regroupés, secret court ou hôte vide refusés, exception imprévue sans trace ;
- 15 (m-6) et 16 (M15, M16, M24, M25) : vrai `brotrading run` (papier, FAKE).
Stratégie : 17 (M-2, stratégie maison sans `name`, nœud réel), 18 (m-19, stratégie sans services dans un
nœud Nautilus monté à la main).
Analyse technique (`TaProvider`, `FETCH` remplacé) : 19 à 25 (M10, M27, M28, m-7 à m-11, M17).
Recherche (`FirecrawlProvider`, `Research`, config, CLI) : 26 à 32 (M-4, m-12 à m-16, M18, M22, M26).
Divers : 33 (m-21).

Couplages assumés (le plus petit trouvé) :
- 5 : l'espion remplace `hmac.compare_digest` (module `hmac` tel que `brotrading.signals.webhook` l'importe) ;
- 18 : un nœud `LiveNode` monté à la main (API Nautilus), comme le ferait un utilisateur ;
- 32 : « coffre indisponible » de deux façons : `SecretStore()` qui lève `SecretStoreError` (classe publique
  remplacée dans un sous-processus), et un coffre `keyring` en échec (`PYTHON_KEYRING_BACKEND`, réglage
  public de la bibliothèque) ;
- 33 : « une seule source » n'est pas observable en boîte noire : analyse statique (ast) du paquet installé,
  plus une garde de comportement (mêmes intervalles acceptés par la config et par `TaProvider`).

Aucun appel réseau réel : serveurs locaux sur 127.0.0.1, `httpx.MockTransport`, faux proxy local. Valeurs
factices construites à l'exécution.
"""

from __future__ import annotations

import ast
import concurrent.futures
import contextlib
import hmac
import http.server
import json
import logging
import os
import re
import select
import socket
import textwrap
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest

SECRET = "tv-" + "d037-" * 4  # factice (23 caractères)
ROUTE = "/webhook/tradingview"
INSTRUMENT = "DEMO/USD.FAKE"
FC_KEY = "fc-" + "oracle" + "d037" * 6  # factice
BAD_LEFT, BAD_RIGHT = "GAUCHE" * 3, "DROITE" * 3
BUY = {
    "summary": {"RECOMMENDATION": "BUY", "BUY": 12, "SELL": 3, "NEUTRAL": 11},
    "indicators": {"RSI": 55.5, "close": 142.3},
}


# --- Client HTTP brut -------------------------------------------------------------------------------


@dataclass
class Reply:
    raw: bytes
    seconds: float

    @property
    def status(self) -> int | None:
        match = re.match(rb"HTTP/1\.[01] (\d{3})", self.raw)
        return int(match.group(1)) if match else None

    @property
    def body(self) -> bytes:
        if not self.raw.startswith(b"HTTP/"):
            return self.raw  # réponse sans ligne de statut (forme HTTP/0.9)
        _, sep, rest = self.raw.partition(b"\r\n\r\n")
        return rest if sep else b""

    def json(self) -> object:
        return json.loads(self.body.decode("utf-8"))


def _complete(raw: bytes) -> bool:
    """Une réponse finale (pas 1xx) entière, d'après Content-Length."""
    rest = raw
    while True:
        head, sep, after = rest.partition(b"\r\n\r\n")
        match = re.match(rb"HTTP/1\.[01] (\d{3})", head)
        if not sep or not match:
            return False
        if match.group(1).startswith(b"1"):
            rest = after
            continue
        length = re.search(rb"(?im)^content-length:\s*(\d+)", head)
        return length is not None and len(after) >= int(length.group(1))


def _exchange(port: int, payload: bytes, wait: float = 10.0) -> Reply:
    """Envoie des octets bruts sur 127.0.0.1:port ; lit jusqu'à la fermeture, à une réponse entière ou à
    `wait` secondes."""
    t0 = time.monotonic()
    raw = b""
    with socket.create_connection(("127.0.0.1", port), timeout=wait) as sock:
        with contextlib.suppress(OSError):
            sock.sendall(payload)
        with contextlib.suppress(OSError):
            while time.monotonic() - t0 < wait:
                sock.settimeout(max(0.01, wait - (time.monotonic() - t0)))
                part = sock.recv(65536)
                if not part:
                    break
                raw += part
                if _complete(raw):
                    break
    return Reply(raw, time.monotonic() - t0)


def _request(body: object, path: str = ROUTE, headers: str = "") -> bytes:
    data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
    head = (
        f"POST {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
        f"Content-Length: {len(data)}\r\n{headers}\r\n"
    )
    return head.encode("latin-1") + data


def _post(port: int, body: object, wait: float = 10.0) -> Reply:
    return _exchange(port, _request(body), wait)


def _good(**extra) -> dict:
    body = {"secret": SECRET, "action": "BUY", "instrument": INSTRUMENT, "amount_usd": 5}
    body.update(extra)
    return body


def _drip(port: int, first: bytes, piece: bytes, every: float, cap: float) -> tuple[object, float]:
    """Envoie `first`, puis `piece` toutes les `every` secondes. Rend (statut lu, « fermeture » ou None
    si rien avant `cap`, secondes écoulées depuis la connexion)."""
    t0 = time.monotonic()
    with socket.create_connection(("127.0.0.1", port), timeout=cap) as sock:
        sock.sendall(first)
        next_send = t0 + every
        while True:
            now = time.monotonic()
            if now - t0 >= cap:
                return None, now - t0
            ready, _, _ = select.select([sock], [], [], max(0.0, min(next_send, t0 + cap) - now))
            if ready:
                try:
                    data = sock.recv(4096)
                except OSError:
                    return "fermeture", time.monotonic() - t0
                match = re.match(rb"HTTP/1\.[01] (\d{3})", data)
                return (int(match.group(1)) if match else "fermeture"), time.monotonic() - t0
            if time.monotonic() >= next_send:
                try:
                    sock.sendall(piece)
                except OSError:
                    return "fermeture", time.monotonic() - t0
                next_send += every


def _until(predicate, seconds: float, step: float = 0.02) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return bool(predicate())


def _warnings(caplog, *fragments: str) -> list[str]:
    return [
        r.getMessage() for r in caplog.records
        if r.levelno == logging.WARNING and any(f in r.getMessage() for f in fragments)
    ]


@pytest.fixture
def server():
    """Fabrique de `WebhookServer` sur 127.0.0.1, port libre ; tous arrêtés à la fin du test."""
    from brotrading.signals import SignalHub
    from brotrading.signals.webhook import WebhookServer

    started = []

    def _start(maxsize: int = 16, read_timeout: float = 1.0, hub=None):
        hub = hub if hub is not None else SignalHub(maxsize=maxsize)
        srv = WebhookServer(hub=hub, secret=SECRET, host="127.0.0.1", port=0, read_timeout=read_timeout)
        srv.start()
        started.append(srv)
        return srv, hub

    yield _start
    for srv in started:
        srv.stop()


# --- 1 à 3 (M-1) : épuisement du webhook ------------------------------------------------------------

REQUEST_LINE = f"POST {ROUTE} HTTP/1.1\r\n".encode()


def test_01_beyond_16_connections_an_immediate_503_then_the_slots_come_back(server):
    srv, hub = server(read_timeout=5.0)
    idle = []
    try:
        for _ in range(16):
            sock = socket.create_connection(("127.0.0.1", srv.port), timeout=5)
            sock.sendall(REQUEST_LINE)  # ligne de requête seule : la connexion reste servie
            idle.append(sock)
        time.sleep(0.5)
        reply = _post(srv.port, _good(), wait=5.0)
        assert reply.status == 503, f"17e connexion : {reply.raw[:80]!r} (503 immédiat attendu)"
        assert reply.seconds < 1.5, f"503 au bout de {reply.seconds:.2f} s (immédiat attendu)"
        payload = reply.json()
        assert payload["ok"] is False and isinstance(payload["error"], str) and payload["error"].strip()
        assert hub.drain_signals() == []
    finally:
        for sock in idle:
            sock.close()
    assert _until(lambda: _post(srv.port, _good(), wait=3.0).status == 200, 4.0, step=0.2), (
        "les places ne reviennent pas une fois les connexions fermées"
    )


def test_01_thread_count_stays_bounded_with_100_open_connections(server):
    srv, _ = server(read_timeout=5.0)
    time.sleep(0.2)
    before = threading.active_count()
    socks = []
    try:
        for _ in range(100):
            try:
                sock = socket.create_connection(("127.0.0.1", srv.port), timeout=5)
            except OSError:
                continue
            socks.append(sock)
            with contextlib.suppress(OSError):
                sock.sendall(REQUEST_LINE)
        time.sleep(1.0)
        extra = threading.active_count() - before
    finally:
        for sock in socks:
            sock.close()
    assert len(socks) >= 90, f"seulement {len(socks)} connexions ouvertes sur 100"
    assert extra <= 20, f"{extra} threads de plus pour 100 connexions ouvertes (16 servies au plus)"


def test_02_request_line_and_headers_share_one_total_read_timeout(server):
    srv, hub = server(read_timeout=1.0)
    outcome, seconds = _drip(srv.port, REQUEST_LINE, b"X-Goutte: a\r\n", every=0.6, cap=5.0)
    assert outcome in (408, "fermeture"), f"en-têtes au goutte-à-goutte : {outcome} après {seconds:.1f} s"
    assert seconds < 1.5, f"coupé au bout de {seconds:.2f} s (read_timeout 1 s + 0,5 s au plus)"
    assert hub.drain_signals() == []


def _filler(count: int) -> bytes:
    """`count` en-têtes d'environ 500 octets chacun."""
    return b"".join(b"X-Remplissage-%02d: %s\r\n" % (index, b"a" * 480) for index in range(count))


def test_03_headers_over_16_kib_are_refused_with_431_without_waiting(server):
    srv, hub = server(read_timeout=5.0)
    unfinished = REQUEST_LINE + b"Host: x\r\n" + _filler(40)  # ~20 Kio, sans ligne vide finale
    reply = _exchange(srv.port, unfinished, wait=7.0)
    assert reply.status == 431, f"20 Kio d'en-têtes : {reply.raw[:80]!r} après {reply.seconds:.1f} s"
    assert reply.seconds < 2.0, f"431 au bout de {reply.seconds:.2f} s (sans attendre la fin des en-têtes)"
    assert hub.drain_signals() == []


def test_03_complete_request_with_18_kib_of_headers_is_431(server):
    srv, hub = server(read_timeout=5.0)
    body = json.dumps(_good()).encode()
    head = (
        REQUEST_LINE + b"Host: x\r\nContent-Type: application/json\r\n" + _filler(36)
        + b"Content-Length: %d\r\n\r\n" % len(body)
    )
    reply = _exchange(srv.port, head + body, wait=7.0)
    assert reply.status == 431, f"18 Kio d'en-têtes : {reply.raw[:80]!r}"
    assert hub.drain_signals() == []


def test_03_guard_12_kib_of_headers_are_still_served(server):
    srv, hub = server(read_timeout=5.0)
    body = json.dumps(_good()).encode()
    head = (
        REQUEST_LINE + b"Host: x\r\nContent-Type: application/json\r\n" + _filler(24)
        + b"Content-Length: %d\r\n\r\n" % len(body)
    )
    reply = _exchange(srv.port, head + body, wait=7.0)
    assert reply.status == 200, f"12 Kio d'en-têtes (sous le budget de 16 Kio) : {reply.raw[:80]!r}"
    assert len(hub.drain_signals()) == 1


# --- 4 et 5 (M-5 : mutants M04 et M01) --------------------------------------------------------------


def test_04_body_one_byte_every_0_6_s_gets_408_in_under_1_5_s(server):
    srv, hub = server(read_timeout=1.0)
    head = f"POST {ROUTE} HTTP/1.1\r\nHost: x\r\nContent-Length: 100\r\n\r\n".encode()
    outcome, seconds = _drip(srv.port, head, b"{", every=0.6, cap=5.0)
    assert outcome == 408, f"corps au goutte-à-goutte : {outcome} après {seconds:.1f} s"
    assert seconds < 1.5, f"408 au bout de {seconds:.2f} s (délai total de 1 s attendu)"
    assert hub.drain_signals() == []


def test_05_secret_is_compared_by_hmac_compare_digest_on_200_and_401(server, monkeypatch):
    import brotrading.signals.webhook as webhook

    calls: list[tuple[object, object]] = []
    real = hmac.compare_digest

    def spy(a, b):
        calls.append((a, b))
        return real(a, b)

    monkeypatch.setattr(hmac, "compare_digest", spy)
    if hasattr(webhook, "compare_digest"):  # `from hmac import compare_digest`
        monkeypatch.setattr(webhook, "compare_digest", spy)
    srv, _ = server()
    expected = (SECRET, SECRET.encode("utf-8"))
    for body, status in ((_good(), 200), (_good(secret="faux-" + "x" * 20), 401)):
        calls.clear()
        assert _post(srv.port, body).status == status
        assert any(a in expected or b in expected for a, b in calls), (
            f"HTTP {status} : hmac.compare_digest jamais appelé avec le secret attendu ({len(calls)} appels)"
        )


# --- 6 (M-3) : port libre au redémarrage ------------------------------------------------------------


@pytest.mark.skipif(os.name == "nt", reason="POSIX : TIME_WAIT côté serveur (Windows : test suivant)")
def test_06_a_new_server_starts_at_once_on_the_same_port_after_a_served_post():
    from brotrading.signals import SignalHub
    from brotrading.signals.webhook import WebhookServer

    hub = SignalHub()
    first = WebhookServer(hub=hub, secret=SECRET, host="127.0.0.1", port=0)
    first.start()
    port = first.port
    try:
        raw = b""
        with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
            sock.sendall(_request(_good()))
            while part := sock.recv(65536):  # lu jusqu'à la fermeture : le serveur ferme le premier
                raw += part
        assert raw.startswith(b"HTTP/1.1 200"), raw[:80]
    finally:
        first.stop()
    second = WebhookServer(hub=hub, secret=SECRET, host="127.0.0.1", port=port)
    try:
        try:
            second.start()
        except OSError as exc:
            pytest.fail(f"redémarrage impossible sur le même port juste après l'arrêt : {exc}")
        assert _post(port, _good()).status == 200
    finally:
        second.stop()


@pytest.mark.skipif(os.name != "nt", reason="SO_EXCLUSIVEADDRUSE : Windows seulement")
def test_06_windows_listening_socket_cannot_be_hijacked_with_so_reuseaddr():
    from brotrading.signals import SignalHub
    from brotrading.signals.webhook import WebhookServer

    srv = WebhookServer(hub=SignalHub(), secret=SECRET, host="127.0.0.1", port=0)
    srv.start()
    thief = socket.socket()
    try:
        thief.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        with pytest.raises(OSError):
            thief.bind(("127.0.0.1", srv.port))
    finally:
        thief.close()
        srv.stop()


# --- 7 à 14 : mineurs du webhook ----------------------------------------------------------------------


def test_07_lone_surrogate_secret_is_a_clean_401(server, caplog, capfd):
    caplog.set_level(logging.INFO)
    srv, hub = server()
    raw = b'{"secret": "\\ud800", "action": "buy", "instrument": "DEMO/USD.FAKE"}'
    reply = _post(srv.port, raw)
    time.sleep(0.2)
    err = capfd.readouterr().err
    assert reply.status == 401, f"secret \\ud800 : {reply.raw[:80]!r}"
    assert reply.json()["ok"] is False
    assert _warnings(caplog, "secret invalide"), "aucun WARN « secret invalide »"
    assert "Traceback" not in err and "UnicodeEncodeError" not in err, f"trace sur stderr :\n{err[-1500:]}"
    assert hub.drain_signals() == []


MARK = "MARQUEUR"
MALFORMED = {
    "methode-inconnue": f"FOO<script>{MARK} {ROUTE} HTTP/1.1\r\nHost: x\r\n\r\n".encode(),
    "version-invalide": f"POST {ROUTE} HTTP/{MARK}\r\nHost: x\r\n\r\n".encode(),
    "syntaxe-invalide": f"POST {ROUTE} {MARK} HTTP/1.1 HTTP/1.1\r\nHost: x\r\n\r\n".encode(),
    "uri-trop-longue": f"POST {ROUTE}?q={MARK}{'M' * 70000} HTTP/1.1\r\nHost: x\r\n\r\n".encode(),
}


@pytest.mark.parametrize("payload", list(MALFORMED.values()), ids=list(MALFORMED))
def test_08_malformed_requests_get_a_json_error_that_never_echoes_the_input(server, payload):
    srv, hub = server(read_timeout=2.0)
    reply = _exchange(srv.port, payload, wait=6.0)
    assert reply.raw, "aucune réponse"
    for echo in (MARK.encode(), b"script", b"MMMMMMMMMM"):
        assert echo not in reply.raw, f"l'entrée est recopiée dans la réponse : {reply.raw[:200]!r}"
    assert b"<html" not in reply.body.lower(), f"réponse HTML : {reply.raw[:200]!r}"
    try:
        payload_json = reply.json()
    except ValueError:
        pytest.fail(f"réponse qui n'est pas du JSON : {reply.raw[:200]!r}")
    assert isinstance(payload_json, dict) and payload_json.get("ok") is False, payload_json
    error = payload_json.get("error")
    assert isinstance(error, str) and error.strip(), payload_json
    for english in ("Bad request", "Unsupported method", "Too Long"):
        assert english not in error, f"message anglais de http.server : {error!r}"
    assert hub.drain_signals() == []


@pytest.mark.parametrize(
    ("path", "length", "expected"),
    [(ROUTE, 70000, 413), ("/webhook/autre", 10, 404)],
    ids=["corps-trop-grand", "autre-chemin"],
)
def test_09_expect_100_continue_is_never_sent_before_a_refusal(server, path, length, expected):
    srv, hub = server(read_timeout=3.0)
    head = (
        f"POST {path} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
        f"Content-Length: {length}\r\nExpect: 100-continue\r\n\r\n"
    ).encode()
    reply = _exchange(srv.port, head, wait=5.0)
    assert b"100 Continue" not in reply.raw, f"« 100 Continue » envoyé avant le refus : {reply.raw[:120]!r}"
    assert reply.status == expected, reply.raw[:120]
    assert hub.drain_signals() == []


def test_09_guard_expect_100_continue_still_delivers_a_valid_alert(server):
    srv, hub = server(read_timeout=3.0)
    body = json.dumps(_good()).encode()
    head = (
        f"POST {ROUTE} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
        f"Content-Length: {len(body)}\r\nExpect: 100-continue\r\n\r\n"
    ).encode()
    raw = b""
    with socket.create_connection(("127.0.0.1", srv.port), timeout=5) as sock:
        sock.sendall(head)
        ready, _, _ = select.select([sock], [], [], 0.5)  # comme curl : corps envoyé après une courte attente
        if ready:
            raw += sock.recv(4096)
        sock.sendall(body)
        with contextlib.suppress(OSError):
            while not _complete(raw):
                part = sock.recv(4096)
                if not part:
                    break
                raw += part
    statuses = re.findall(rb"HTTP/1\.[01] (\d{3})", raw)
    assert statuses and statuses[-1] == b"200", raw[:200]
    assert len(hub.drain_signals()) == 1


@pytest.mark.parametrize(
    ("extra", "field", "value"),
    [
        ({"instrument": "", "symbol": "SOLUSDT"}, "symbol", "SOLUSDT"),
        ({"instrument": INSTRUMENT, "symbol": ""}, "instrument", INSTRUMENT),
    ],
    ids=["instrument-vide", "symbol-vide"],
)
def test_10_one_non_empty_target_is_enough(server, caplog, extra, field, value):
    caplog.set_level(logging.INFO)
    srv, hub = server()
    body = {"secret": SECRET, "action": "buy", **extra}
    reply = _post(srv.port, body)
    assert reply.status == 200, f"{extra} : {reply.raw[:120]!r} (un seul des deux suffit)"
    signals = hub.drain_signals()
    assert len(signals) == 1 and signals[0][field] == value
    infos = [r.getMessage() for r in caplog.records if "alerte TradingView reçue" in r.getMessage()]
    assert any(value in message for message in infos), infos


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_11_nan_and_infinity_are_400(server, constant):
    srv, hub = server()
    raw = (
        f'{{"secret": "{SECRET}", "action": "buy", "instrument": "{INSTRUMENT}", "amount_usd": {constant}}}'
    ).encode()
    reply = _post(srv.port, raw)
    assert reply.status == 400, f"amount_usd {constant} : {reply.raw[:120]!r}"
    assert hub.drain_signals() == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("action", "bu\ny"),
        ("action", "bu\x7fy"),
        ("instrument", "DEMO\r/USD.FAKE"),
        ("instrument", "DEMO/USD\x00.FAKE"),
        ("symbol", "SOL\tUSDT"),
        ("strategy", "ecoute\x1b[31m"),
    ],
    ids=["action-lf", "action-del", "instrument-cr", "instrument-nul", "symbol-tab", "strategy-esc"],
)
def test_11_control_characters_in_routing_fields_are_422(server, field, value):
    srv, hub = server()
    body = _good(**{field: value})
    if field == "symbol":
        body.pop("instrument")
    reply = _post(srv.port, body)
    assert reply.status == 422, f"{field}={value!r} : {reply.raw[:120]!r}"
    assert hub.drain_signals() == []


def _numbers(text: str) -> set[int]:
    return {int(n) for n in re.findall(r"(?<![\d.])\d+(?![\d.])", text)}


def test_12_a_flood_of_401_gives_one_warn_per_10_s_window_with_the_count(server, caplog):
    caplog.set_level(logging.INFO)
    srv, _ = server()
    bad = _good(secret="faux-" + "y" * 20)
    t_first = time.monotonic()
    assert _post(srv.port, bad).status == 401
    first = _warnings(caplog, "secret invalide", "401")
    assert len(first) == 1, f"premier refus : {len(first)} WARN (le premier est toujours journalisé)"
    for _ in range(49):
        assert _post(srv.port, bad).status == 401
    assert time.monotonic() - t_first < 5.0, "flot trop lent pour la fenêtre de 10 s"
    flood = _warnings(caplog, "secret invalide", "401")
    assert len(flood) == 1, f"50 refus en moins de 5 s : {len(flood)} WARN (un par fenêtre de 10 s attendu)"
    time.sleep(max(0.0, t_first + 10.5 - time.monotonic()))
    assert _post(srv.port, bad).status == 401
    time.sleep(0.3)
    later = _warnings(caplog, "secret invalide", "401")[1:]
    assert 1 <= len(later) <= 2, later
    assert any(_numbers(message) & {49, 50, 51} for message in later), (
        f"aucun WARN ne donne le nombre de refus de la fenêtre : {later}"
    )


@pytest.mark.parametrize(
    "secret",
    ["court-" + "x" * 9, " " * 16, "  " + "z" * 15 + "  "],
    ids=["15-car", "espaces", "15-car-entoure"],
)
def test_13_short_or_blank_secret_is_refused_by_the_server_itself(secret):
    from brotrading.signals import SignalHub
    from brotrading.signals.webhook import WebhookServer

    with pytest.raises(ValueError) as caught:
        WebhookServer(hub=SignalHub(), secret=secret, host="127.0.0.1", port=0)
    if secret.strip():
        assert secret.strip() not in str(caught.value)


@pytest.mark.parametrize("host", ["", "   "], ids=["vide", "espaces"])
def test_13_empty_host_is_refused(host):
    from brotrading.signals import SignalHub
    from brotrading.signals.webhook import WebhookServer

    with pytest.raises(ValueError):
        WebhookServer(hub=SignalHub(), secret=SECRET, host=host, port=0)


def test_13_guard_a_16_character_secret_is_accepted():
    from brotrading.signals import SignalHub
    from brotrading.signals.webhook import WebhookServer

    WebhookServer(hub=SignalHub(), secret="s" * 16, host="127.0.0.1", port=0)


def test_14_unexpected_exception_is_a_warn_with_its_type_only_never_a_trace(server, caplog, capfd):
    from brotrading.signals import SignalHub

    class BrokenHub(SignalHub):
        def put_signal(self, signal):
            raise RuntimeError("MARQUEUR-EXCEPTION détail interne")

    caplog.set_level(logging.INFO)
    srv, _ = server(hub=BrokenHub())
    with contextlib.suppress(OSError):
        _post(srv.port, _good(), wait=5.0)
    time.sleep(0.3)
    err = capfd.readouterr().err
    assert "Traceback" not in err and "MARQUEUR-EXCEPTION" not in err, f"trace sur stderr :\n{err[-1500:]}"
    typed = _warnings(caplog, "RuntimeError")
    assert typed, "aucun WARN avec le type de l'exception"
    assert all("MARQUEUR-EXCEPTION" not in message for message in typed), typed
    assert "MARQUEUR-EXCEPTION" not in caplog.text


# --- 15 et 16 : nœud papier réel -----------------------------------------------------------------------


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _listening(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
    except OSError:
        return False
    return True


def _wait_listening(port: int, seconds: float) -> bool:
    return _until(lambda: _listening(port), seconds, step=0.2)


def _config(tmp_path: Path, strategy: str, source: str, extra: str = "") -> Path:
    (tmp_path / "strategies").mkdir(exist_ok=True)
    (tmp_path / "strategies" / f"{strategy}.py").write_text(textwrap.dedent(source), encoding="utf-8")
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(
        f"mode: paper\nstrategy: {strategy}\n"
        "venues:\n  fake:\n    enabled: true\n    interval_ms: 200\n" + extra,
        encoding="utf-8",
    )
    return cfg


def _webhook_yaml(port: int, enabled: bool = True, host: str = "127.0.0.1") -> str:
    return (
        f"tradingview:\n  webhook:\n    enabled: {'true' if enabled else 'false'}\n"
        f"    host: '{host}'\n    port: {port}\n"
    )


def _log_file(bro_home: Path) -> str:
    path = bro_home / "logs" / "brotrading.log"
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""


def _post_or_refused(port: int, body: object) -> int | None:
    """Statut HTTP, ou None si la connexion est refusée, coupée ou sans réponse."""
    try:
        return _post(port, body, wait=5.0).status
    except OSError:
        return None


TEMOIN = '''
    import logging
    import os

    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")


    class Temoin(BroStrategy):
        name = "temoin"

        def on_start(self):
            log.warning("ORACLE démarrage")
            log.warning("ORACLE clé : %s", os.environ.get("BROTRADING_FIRECRAWL_API_KEY"))
'''

ARRET = '''
    import logging
    import pathlib
    import time

    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")


    class Arret(BroStrategy):
        name = "arret"

        def on_start(self):
            log.warning("ORACLE démarrage")

        def on_signal(self, signal):
            log.warning("ORACLE signal : %s", signal.get("action"))
            if signal.get("action") == "panne":
                raise RuntimeError("panne voulue par l'oracle")

        def on_stop(self):
            pathlib.Path("arret_en_cours").write_text("1", encoding="utf-8")
            time.sleep(3.0)
            log.warning("ORACLE fin de on_stop")
'''


def test_15_webhook_stops_accepting_before_the_node_stops_and_counts_undelivered_alerts(
    bro_home, uv_cli, tmp_path
):
    port = _free_port()
    cfg = _config(tmp_path, "arret", ARRET, _webhook_yaml(port) + "risk:\n  max_strategy_errors: 1\n")
    env = {"BROTRADING_TRADINGVIEW_WEBHOOK_SECRET": SECRET}
    flag = tmp_path / "arret_en_cours"
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        run = pool.submit(uv_cli, "run", "--config", str(cfg), "--duration", "6", env=env, timeout=120)
        assert _wait_listening(port, 60), "webhook jamais à l'écoute"
        time.sleep(0.3)
        panne = _post(port, _good(action="panne")).status  # erreur de stratégie : suspendue (1 erreur)
        time.sleep(1.0)
        queued = [_post(port, _good(action=action)).status for action in ("buy", "sell")]  # en file
        assert _until(flag.exists, 60, step=0.05), "on_stop jamais appelé"
        time.sleep(0.3)
        during_stop = _post_or_refused(port, _good(action="pendant-l-arret"))
        result = run.result(timeout=150)
    text = result.text
    assert result.code == 0, text[-3000:]
    assert (panne, queued) == (200, [200, 200]), (panne, queued)
    assert during_stop in (503, None), (
        f"alerte reçue pendant l'arrêt : HTTP {during_stop} (503 ou connexion refusée attendus)"
    )
    assert "ORACLE fin de on_stop" in text
    assert re.findall(r"ORACLE signal : (\S+)", text) == ["panne"]
    found = re.search(r"(\d+) alerte(?:s|\(s\))? non livrée", text)
    assert found, "aucun WARN « N alerte(s) non livrée(s) » à l'arrêt"
    assert int(found.group(1)) == 2, found.group(0)
    line = next(ln for ln in text.splitlines() if found.group(0) in ln)
    assert "WARNING" in line, line
    assert "Traceback" not in text


def test_16_disabled_webhook_opens_no_port_and_the_bot_runs(bro_home, uv_cli, tmp_path):
    port = _free_port()
    cfg = _config(tmp_path, "temoin", TEMOIN, _webhook_yaml(port, enabled=False))
    env = {"BROTRADING_TRADINGVIEW_WEBHOOK_SECRET": SECRET}
    seen = False
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        run = pool.submit(uv_cli, "run", "--config", str(cfg), "--duration", "3", env=env, timeout=120)
        while not run.done():
            seen = seen or _listening(port)
            time.sleep(0.1)
        result = run.result(timeout=150)
    text = result.text
    assert result.code == 0, text[-3000:]
    assert "ORACLE démarrage" in text
    assert not seen, "un port est ouvert alors que `tradingview.webhook.enabled: false`"
    assert "à l'écoute" not in text


def test_16_port_already_taken_is_an_error_and_the_bot_runs(bro_home, uv_cli, tmp_path):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        cfg = _config(tmp_path, "temoin", TEMOIN, _webhook_yaml(port))
        env = {"BROTRADING_TRADINGVIEW_WEBHOOK_SECRET": SECRET}
        result = uv_cli("run", "--config", str(cfg), "--duration", "3", env=env, timeout=120)
    text = result.text
    assert result.code == 0, text[-3000:]
    assert "ORACLE démarrage" in text  # le bot tourne
    errors = [ln for ln in text.splitlines() if "ERROR" in ln and "webhook" in ln.lower()]
    assert errors, "port déjà pris : aucune ligne ERROR sur le webhook"
    assert "à l'écoute" not in text
    assert "Traceback" not in text


NETTOYAGE = '''
    import logging

    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")


    class Nettoyage(BroStrategy):
        name = "nettoyage"

        def on_start(self):
            log.warning("ORACLE démarrage")
            self.ta.latest("SOLUSDT")  # crée le pool de l'analyse technique
            self.research.health()  # crée le pool de la recherche

        def on_research(self, result):
            log.warning("ORACLE recherche : %s ok=%s", result.kind, result.ok)
'''

IN_PROCESS_RUN = '''
    import json
    import socket
    import threading
    import time

    import httpx

    import brotrading.net as net
    import brotrading.signals.ta as ta_module

    net.TRANSPORT = httpx.MockTransport(lambda request: httpx.Response(200, json={{"status": "ok"}}))
    ta_module.FETCH = lambda *args: {{"summary": {{"RECOMMENDATION": "BUY"}}, "indicators": {{}}}}

    from brotrading.cli import main

    before = {{t.ident for t in threading.enumerate()}}
    during = []


    def snapshot():
        time.sleep(1.5)
        during.extend(t.name for t in threading.enumerate() if t.ident not in before)


    threading.Thread(target=snapshot, name="oracle-photo", daemon=True).start()
    code = main(["run", "--config", "brotrading.yaml", "--duration", "3"])
    time.sleep(0.5)
    left = sorted(t.name for t in threading.enumerate() if t.ident not in before and t.is_alive())
    try:
        socket.create_connection(("{connect}", {port}), timeout=1).close()
        listening = True
    except OSError:
        listening = False
    state = {{"code": code, "listening": listening, "during": during, "left": left}}
    print("ORACLE APRES " + json.dumps(state))
'''


def test_16_31_exposed_host_warns_and_webhook_and_pools_stop_with_the_node(
    bro_home, run_py, tmp_path, monkeypatch
):
    port = _free_port()
    # Sous Windows, écouter sur 0.0.0.0 ferait surgir l'invite du pare-feu pendant les tests : une autre
    # adresse de bouclage (127.0.0.2), hors de 127.0.0.1 et localhost, doit donner le même WARN (D-033).
    host, connect = ("127.0.0.2", "127.0.0.2") if os.name == "nt" else ("0.0.0.0", "127.0.0.1")  # noqa: S104
    _config(tmp_path, "nettoyage", NETTOYAGE, _webhook_yaml(port, host=host))
    monkeypatch.setenv("BROTRADING_TRADINGVIEW_WEBHOOK_SECRET", SECRET)
    result = run_py(IN_PROCESS_RUN.format(port=port, connect=connect), timeout=120)
    text = result.text
    found = re.search(r"ORACLE APRES (\{.*\})", text)
    assert found, text[-3000:]
    after = json.loads(found.group(1))
    assert after["code"] == 0, text[-3000:]
    warns = [ln for ln in text.splitlines() if "WARNING" in ln and "exposé au réseau" in ln]
    assert warns, f"host {host} : aucun WARN « exposé au réseau »"
    assert "ORACLE recherche : health ok=True" in text
    assert len(after["during"]) >= 3, f"threads pendant la course : {after['during']}"
    assert after["listening"] is False, "le webhook écoute encore après la fin de `brotrading run`"
    assert after["left"] == [], f"threads encore vivants après l'arrêt du nœud : {after['left']}"


# --- 17 et 18 : stratégie --------------------------------------------------------------------------------

MA_STRAT = '''
    import logging

    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")


    class MaStrat(BroStrategy):
        def on_start(self):
            log.warning("ORACLE démarrage")

        def on_signal(self, signal):
            log.warning("ORACLE signal : %s %s", signal.get("action"), signal.get("strategy"))
'''


def test_17_strategy_without_name_receives_alerts_addressed_to_its_registry_name(bro_home, uv_cli, tmp_path):
    port = _free_port()
    cfg = _config(tmp_path, "ma_strat", MA_STRAT, _webhook_yaml(port))
    env = {"BROTRADING_TRADINGVIEW_WEBHOOK_SECRET": SECRET}
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        run = pool.submit(uv_cli, "run", "--config", str(cfg), "--duration", "5", env=env, timeout=120)
        assert _wait_listening(port, 60), "webhook jamais à l'écoute"
        time.sleep(0.3)
        statuses = [
            _post(port, _good(strategy="ma_strat", action="buy")).status,
            _post(port, _good(strategy="autre", action="sell")).status,
        ]
        result = run.result(timeout=150)
    text = result.text
    assert result.code == 0, text[-3000:]
    assert statuses == [200, 200]
    delivered = re.findall(r"ORACLE signal : (.*)", text)
    assert delivered == ["buy ma_strat"], f"livrées à `on_signal` : {delivered} (« buy ma_strat » attendu)"
    assert re.search(r"ignorée.*autre", text), "alerte pour « autre » : INFO « ignorée » attendu"
    assert "destinée à la stratégie ma_strat" not in text


NO_SERVICES = '''
    import asyncio
    import logging
    import sys

    import httpx

    import brotrading.net as net

    net.TRANSPORT = httpx.MockTransport(lambda request: httpx.Response(200, json={"status": "ok"}))

    from nautilus_trader.common import Environment, LoggerConfig
    from nautilus_trader.live import LiveNode
    from nautilus_trader.model import StrategyId, TraderId
    from nautilus_trader.trading import StrategyConfig

    from brotrading.strategies import BroStrategy

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stdout)
    log = logging.getLogger("brotrading.strategy")


    class SansServices(BroStrategy):
        name = "sans_services"

        def on_start(self):
            try:
                request_id = self.research.health()
            except Exception as exc:
                log.warning("ORACLE refus : %s: %s", type(exc).__name__, exc)
            else:
                log.warning("ORACLE demande : %s", request_id)

        def on_research(self, result):
            log.warning("ORACLE recherche : %s ok=%s erreur=%s", result.kind, result.ok, result.error)


    node = (
        LiveNode.builder("Oracle", TraderId("ORACLE-001"), Environment.SANDBOX)
        .with_logging(LoggerConfig.from_spec("stdout=Warn;is_colored=false"))
        .with_delay_post_stop_secs(0)
        .with_reconciliation(False)
        .build()
    )
    node.add_strategy(SansServices(StrategyConfig(strategy_id=StrategyId("sans_services-001"))))


    async def main():
        handle = node.handle()
        task = asyncio.create_task(node.run_async())
        await asyncio.sleep(3.0)
        handle.stop()
        await asyncio.wait_for(task, 30)


    asyncio.run(main())
    node.dispose()
    print("ORACLE fin")
'''


def test_18_strategy_without_services_never_loses_a_research_result_silently(bro_home, run_py):
    result = run_py(NO_SERVICES, timeout=120)
    text = result.text
    assert "ORACLE fin" in text, text[-3000:]
    delivered = re.findall(r"ORACLE recherche : health ok=(\w+)", text)
    refused = re.findall(r"ORACLE refus : (\w+): (.+)", text)
    assert delivered or refused, (
        "stratégie sans services : ni `on_research` ni refus clair (résultat perdu en silence)\n"
        + text[-2000:]
    )
    if refused:
        message = refused[0][1].lower()
        assert "recherche" in message or "services" in message, f"refus peu clair : {refused[0]}"


# --- 19 à 25 : analyse technique ---------------------------------------------------------------------------


@pytest.fixture
def ta(monkeypatch):
    """Rend (fabrique de TaProvider, appels à la source) ; `FETCH` remplacé par le test."""
    import brotrading.signals.ta as ta_module

    providers = []
    calls: list[tuple[float, str, str]] = []

    def _make(fetch, timeout_secs: float = 1.0, ttl_secs: float = 60.0, cfg=None):
        def recorded(symbol, exchange, screener, interval, timeout):
            calls.append((time.monotonic(), symbol, exchange))
            return fetch(symbol, exchange, screener, interval, timeout)

        monkeypatch.setattr(ta_module, "FETCH", recorded if fetch is not None else None)
        if cfg is not None:
            provider = ta_module.TaProvider.from_config(cfg)
        else:
            provider = ta_module.TaProvider(
                exchange="BINANCE", screener="crypto", interval="1h", timeout_secs=timeout_secs,
                ttl_secs=ttl_secs,
            )
        providers.append(provider)
        return provider

    yield _make, calls
    for provider in providers:
        with contextlib.suppress(Exception):
            provider.close()


def test_19_failing_source_is_read_at_most_once_per_minimal_ttl(ta, caplog):
    from pydantic import ValidationError

    from brotrading.config import BroConfig

    caplog.set_level(logging.INFO)
    with pytest.raises(ValidationError):
        BroConfig(strategy="demo", tradingview={"ta": {"ttl_secs": 4.9}})
    cfg = BroConfig(strategy="demo", tradingview={"ta": {"ttl_secs": 5, "timeout_secs": 1}}).tradingview.ta
    make, calls = ta

    def broken(*_args):
        raise RuntimeError("source en panne")

    provider = make(broken, cfg=cfg)
    slowest = 0.0
    t_end = time.monotonic() + 1.0
    while time.monotonic() < t_end:
        t0 = time.perf_counter()
        reading = provider.latest("SOLUSDT")
        slowest = max(slowest, time.perf_counter() - t0)
        time.sleep(0.005)
    assert len(calls) == 1, f"{len(calls)} appels à la source en 1 s (ttl 5 s : un seul attendu)"
    assert slowest < 0.05
    assert reading.status == "indisponible" and "panne" in (reading.reason or "")
    assert len(_warnings(caplog, "indisponible")) == 1


def test_19_warn_once_per_outage_and_info_on_recovery(ta, caplog):
    caplog.set_level(logging.INFO)
    make, calls = ta
    script = ["panne", "panne", "panne", "ok"]

    def flaky(*_args):
        step = script[len(calls) - 1] if len(calls) <= len(script) else "panne"
        if step == "panne":
            raise RuntimeError("source en panne")
        return BUY

    provider = make(flaky, ttl_secs=0.3)
    deadline = time.monotonic() + 8.0
    while time.monotonic() < deadline:
        reading = provider.latest("SOLUSDT")
        if len(calls) >= 5 and reading.status == "indisponible":
            break
        time.sleep(0.02)
    assert len(calls) >= 5, f"{len(calls)} lectures en 8 s"
    events = []
    for record in caplog.records:
        message = record.getMessage()
        if "SOLUSDT" not in message:
            continue
        if record.levelno == logging.WARNING and "indisponible" in message:
            events.append("WARN")
        elif record.levelno == logging.INFO and "indisponible" not in message:
            events.append("INFO")
    assert events == ["WARN", "INFO", "WARN"], (
        f"journal de la source : {events} (WARN une fois par panne, INFO au retour)"
    )


class _Http429Handler:
    """Doublure de `tradingview_ta.TA_Handler` : lève l'exception de la bibliothèque (HTTP 429 ou 503)."""

    calls: list[float] = []
    status = 429

    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def get_analysis(self):
        type(self).calls.append(time.monotonic())
        raise Exception(  # même type et même texte que tradingview_ta
            f"Can't access TradingView's API. HTTP status code: {type(self).status}. "
            "Check for invalid symbol, exchange, or indicators."
        )


@pytest.mark.parametrize("status", [429, 503])
def test_20_rate_limit_or_5xx_pauses_every_key_with_backoff(ta, monkeypatch, status):
    import tradingview_ta

    _Http429Handler.calls = []
    _Http429Handler.status = status
    monkeypatch.setattr(tradingview_ta, "TA_Handler", _Http429Handler)
    make, _ = ta
    provider = make(None, timeout_secs=1.0, ttl_secs=1.0)
    symbols = [f"S{index}USDT" for index in range(20)]
    t_end = time.monotonic() + 3.0
    slowest = 0.0
    while time.monotonic() < t_end:
        for symbol in symbols:
            t0 = time.perf_counter()
            provider.latest(symbol)
            slowest = max(slowest, time.perf_counter() - t0)
        time.sleep(0.05)
    count = len(_Http429Handler.calls)
    assert count < 20, f"HTTP {status} sur 20 symboles : {count} appels en 3 ttl (pause commune attendue)"
    assert slowest < 0.05


def test_21_a_reading_waiting_for_a_worker_is_not_declared_late(ta):
    make, _ = ta
    release = threading.Event()

    def source(symbol, *_args):
        if symbol in ("AAAUSDT", "BBBUSDT"):
            release.wait(2.6)  # les deux threads du pool sont pris 2,6 s
        return BUY

    provider = make(source, timeout_secs=1.0)  # « délai dépassé » au-delà de 2 s de lecture
    try:
        provider.latest("AAAUSDT")
        provider.latest("BBBUSDT")
        time.sleep(0.1)
        statuses, reasons = [], []
        deadline = time.monotonic() + 4.0
        while time.monotonic() < deadline:
            reading = provider.latest("CCCUSDT")
            statuses.append(reading.status)
            if reading.status == "indisponible":
                reasons.append(reading.reason)
            if reading.status == "ok":
                break
            time.sleep(0.02)
    finally:
        release.set()
    assert not reasons, (
        f"lecture en file déclarée « indisponible » ({reasons[0] if reasons else ''}) : le délai part du "
        "début réel de la lecture"
    )
    assert statuses[-1] == "ok"


def test_21_after_a_timeout_one_retry_after_ttl_and_the_abandoned_result_is_ignored(ta):
    make, calls = ta
    release_first = threading.Event()
    sell = {"summary": {"RECOMMENDATION": "SELL"}, "indicators": {"RSI": 10.0}}

    def source(*_args):
        if len(calls) == 1:
            release_first.wait(15)  # première lecture bloquée, abandonnée
            return sell
        return BUY

    provider = make(source, timeout_secs=0.3, ttl_secs=2.0)  # « délai dépassé » à 1,3 s
    try:
        provider.latest("SOLUSDT")
        t_first = calls[0][0] if _until(lambda: calls, 1.0) else time.monotonic()
        recovered = _until(lambda: provider.latest("SOLUSDT").status == "ok", 6.0)
        assert recovered, f"aucun nouvel essai après le délai dépassé ({len(calls)} lecture(s) en 6 s)"
        assert len(calls) == 2, f"{len(calls)} lectures (un seul nouvel essai attendu)"
        retry_after = calls[1][0] - t_first
        assert retry_after >= 1.8, f"nouvel essai {retry_after:.2f} s après le début (ttl de 2 s ignoré)"
        assert provider.latest("SOLUSDT").recommendation == "BUY"
        release_first.set()
        time.sleep(0.3)
        reading = provider.latest("SOLUSDT")
        assert reading.recommendation == "BUY", "le résultat de la lecture abandonnée a été pris"
        assert len(calls) == 2
    finally:
        release_first.set()


def test_22_thread_start_failure_makes_latest_unavailable_and_not_stuck(ta, monkeypatch):
    make, calls = ta
    provider = make(lambda *_: BUY, ttl_secs=0.3)

    def cannot_start(self):
        raise RuntimeError("can't start new thread")

    with monkeypatch.context() as patch:
        patch.setattr(threading.Thread, "start", cannot_start)
        try:
            reading = provider.latest("SOLUSDT")
        except Exception as exc:  # noqa: BLE001 - l'échec est le constat
            pytest.fail(f"latest a levé : {type(exc).__name__}: {exc}")
    assert reading.status == "indisponible", reading
    assert reading.reason, "« indisponible » sans raison"
    assert _until(lambda: provider.latest("SOLUSDT").status == "ok", 3.0), (
        "entrée bloquée « en cours » après l'échec de Thread.start()"
    )
    assert calls


def test_22_close_does_not_raise_after_a_thread_start_failure(ta, monkeypatch):
    make, _ = ta
    provider = make(lambda *_: BUY)

    def cannot_start(self):
        raise RuntimeError("can't start new thread")

    with monkeypatch.context() as patch:
        patch.setattr(threading.Thread, "start", cannot_start)
        with contextlib.suppress(Exception):
            provider.latest("SOLUSDT")
    try:
        provider.close()
    except Exception as exc:  # noqa: BLE001 - l'échec est le constat
        pytest.fail(f"close() a levé : {type(exc).__name__}: {exc}")


def test_23_reading_dicts_cannot_alter_the_next_reading(ta):
    make, _ = ta
    provider = make(lambda *_: json.loads(json.dumps(BUY)))
    assert _until(lambda: provider.latest("SOLUSDT").status == "ok", 2.0)
    reading = provider.latest("SOLUSDT")
    with contextlib.suppress(TypeError):
        reading.indicators["RSI"] = 99
    with contextlib.suppress(TypeError):
        reading.summary["BUY"] = 0
    with contextlib.suppress(TypeError, AttributeError):
        reading.indicators.clear()
    again = provider.latest("SOLUSDT")
    assert again.indicators.get("RSI") == 55.5, f"lecture suivante modifiée : {dict(again.indicators)}"
    assert again.summary.get("BUY") == 12, f"lecture suivante modifiée : {dict(again.summary)}"


def test_24_exchange_and_symbol_case_does_not_split_the_key(ta):
    make, calls = ta
    provider = make(lambda *_: BUY)
    for symbol in ("binance:SOLUSDT", "BINANCE:solusdt", "Binance:SolUsdt", "SOLUSDT"):
        provider.latest(symbol)
    assert _until(lambda: provider.latest("binance:solusdt").status == "ok", 2.0)
    time.sleep(0.2)
    assert len(calls) == 1, f"{len(calls)} lectures pour un même marché : {[c[1:] for c in calls]}"


def test_25_an_error_after_an_ok_reading_is_not_masked(ta):
    make, calls = ta

    def source(*_args):
        if len(calls) == 1:
            return BUY
        raise RuntimeError("source en panne")

    provider = make(source, ttl_secs=0.3)
    assert _until(lambda: provider.latest("SOLUSDT").status == "ok", 2.0)
    assert _until(lambda: provider.latest("SOLUSDT").status == "indisponible", 3.0), (
        "erreur masquée par la lecture ok précédente"
    )
    for _ in range(5):
        reading = provider.latest("SOLUSDT")
        assert reading.status == "indisponible" and "panne" in (reading.reason or "")
        time.sleep(0.02)


# --- 26 à 32 : recherche -------------------------------------------------------------------------------


class _RecordingServer(http.server.ThreadingHTTPServer):
    """Serveur HTTP local qui note chaque requête (méthode, cible, Authorization) et répond en JSON."""

    daemon_threads = True

    def __init__(self, status: int = 200, payload: dict | None = None) -> None:
        self.seen: list[tuple[str, str, str | None]] = []
        self.status = status
        self.payload = payload if payload is not None else {"success": True, "status": "ok", "data": []}
        super().__init__(("127.0.0.1", 0), _RecordingHandler)
        self.thread = threading.Thread(target=self.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"

    def close(self) -> None:
        self.shutdown()
        self.server_close()


class _RecordingHandler(http.server.BaseHTTPRequestHandler):
    server: _RecordingServer

    def log_message(self, *_args) -> None:
        pass

    def _answer(self) -> None:
        self.server.seen.append((self.command, self.path, self.headers.get("Authorization")))
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        data = json.dumps(self.server.payload).encode()
        self.send_response(self.server.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = _answer

    def do_CONNECT(self) -> None:
        self.server.seen.append(("CONNECT", self.path, self.headers.get("Proxy-Authorization")))
        self.send_response(502)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()


@pytest.fixture
def local_http():
    servers: list[_RecordingServer] = []

    def _start(**kwargs) -> _RecordingServer:
        srv = _RecordingServer(**kwargs)
        servers.append(srv)
        return srv

    yield _start
    for srv in servers:
        srv.close()


@pytest.fixture
def system_proxy(monkeypatch, local_http):
    """Faux proxy local posé en HTTP_PROXY et HTTPS_PROXY, sans NO_PROXY ; vrai transport httpx."""
    import brotrading.net as net

    proxy = local_http()
    for name in list(os.environ):
        if name.lower() in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
            monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HTTP_PROXY", proxy.url)
    monkeypatch.setenv("HTTPS_PROXY", proxy.url)
    monkeypatch.setattr(net, "TRANSPORT", None)
    return proxy


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_26_local_firecrawl_goes_direct_never_through_the_system_proxy(system_proxy, local_http, host):
    from brotrading.research.firecrawl import FirecrawlProvider

    firecrawl = local_http()
    url = f"http://{host}:{firecrawl.server_address[1]}"
    provider = FirecrawlProvider(url, api_key=FC_KEY, timeout_secs=5)
    with contextlib.suppress(Exception):
        provider.health()
    assert system_proxy.seen == [], (
        f"Firecrawl local envoyé au proxy : {[(m, t) for m, t, _ in system_proxy.seen]}"
    )
    assert [(m, t) for m, t, _ in firecrawl.seen] == [("GET", "/health/liveness")]
    assert firecrawl.seen[0][2] == f"Bearer {FC_KEY}"


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_26_guard_external_firecrawl_still_uses_the_system_proxy(system_proxy, scheme):
    from brotrading.research import ResearchError
    from brotrading.research.firecrawl import FirecrawlProvider

    provider = FirecrawlProvider(f"{scheme}://firecrawl.example.invalid", api_key=FC_KEY, timeout_secs=5)
    with contextlib.suppress(ResearchError):
        provider.health()
    targets = [(m, t) for m, t, _ in system_proxy.seen]
    expected = (
        ("GET", "http://firecrawl.example.invalid/health/liveness") if scheme == "http"
        else ("CONNECT", "firecrawl.example.invalid:443")
    )
    assert targets[:1] == [expected], f"hôte externe : le proxy du système a reçu {targets} (D-021)"


@pytest.mark.parametrize("status", [302, 307, 503])
@pytest.mark.parametrize("call", ["health", "scrape", "search"])
def test_27_redirect_or_503_with_a_json_object_is_a_research_error(monkeypatch, status, call):
    import brotrading.net as net
    from brotrading.research import ResearchError
    from brotrading.research.firecrawl import FirecrawlProvider

    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if status == 503:
            payload: dict = {"status": "down"}
        elif call == "health":
            payload = {"status": "ok"}
        elif call == "scrape":
            payload = {"success": True, "data": {"markdown": "# x", "metadata": {"statusCode": 200}}}
        else:
            payload = {"success": True, "data": [{"url": "https://example.com/a", "title": "A"}]}
        headers = {"Location": "http://ailleurs.example.invalid/"} if status < 400 else {}
        return httpx.Response(status, json=payload, headers=headers)

    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(handler))
    provider = FirecrawlProvider("http://localhost:3002")
    action = {
        "health": provider.health,
        "scrape": lambda: provider.scrape("https://example.com"),
        "search": lambda: provider.search("solana"),
    }[call]
    with pytest.raises(ResearchError) as caught:
        action()
    message = str(caught.value)
    assert "Firecrawl" in message and str(status) in message, message
    assert all("ailleurs" not in url for url in seen), f"redirection suivie : {seen}"


def _url_with_credentials(kind: str) -> tuple[str, str]:
    """(URL, valeur à ne jamais recopier) ; construites à l'exécution."""
    password = "mdp" + "-oracle-" + "d037"
    if kind == "utilisateur-et-mot-de-passe":
        return "http://utilisateur" + ":" + password + "@localhost:3002", password
    return "http://" + password + "@localhost:3002", password


@pytest.mark.parametrize("kind", ["utilisateur-et-mot-de-passe", "jeton-seul"])
def test_28_firecrawl_url_with_credentials_is_refused_by_config_validation(kind):
    from pydantic import ValidationError

    from brotrading.config import BroConfig

    url, password = _url_with_credentials(kind)
    with pytest.raises(ValidationError) as caught:
        BroConfig(strategy="demo", research={"firecrawl_url": url})
    messages = " ".join(str(err.get("msg", "")) for err in caught.value.errors())
    assert "firecrawl_url" in str(caught.value)
    assert password not in messages, f"message de validation qui recopie le mot de passe : {messages}"


@pytest.mark.parametrize("kind", ["utilisateur-et-mot-de-passe", "jeton-seul"])
def test_28_config_check_names_the_field_and_never_echoes_the_password(bro_home, cli, tmp_path, kind):
    url, password = _url_with_credentials(kind)
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(
        "mode: paper\nstrategy: demo\nvenues:\n  fake:\n    enabled: true\n"
        f"research:\n  firecrawl_url: '{url}'\n",
        encoding="utf-8",
    )
    result = cli("config", "check", "--config", str(cfg))
    assert result.code == 2, result.text
    assert "firecrawl_url" in result.text
    assert password not in result.text


@pytest.mark.parametrize("control", ["\n", "\x1b"], ids=["saut-de-ligne", "echappement"])
def test_29_firecrawl_key_with_a_control_character_is_never_sent_nor_echoed(local_http, monkeypatch, control):
    import brotrading.net as net
    from brotrading.research import ResearchError
    from brotrading.research.firecrawl import FirecrawlProvider

    monkeypatch.setattr(net, "TRANSPORT", None)
    firecrawl = local_http()
    bad_key = "fc-" + BAD_LEFT + control + BAD_RIGHT
    messages = []
    try:
        provider = FirecrawlProvider(firecrawl.url, api_key=bad_key, timeout_secs=5)
    except (ValueError, ResearchError) as exc:  # refusée à la construction
        messages.append(str(exc))
    else:
        try:
            provider.health()
        except ResearchError as exc:
            messages.append(str(exc))
        else:
            messages.append("")
        messages.append(repr(provider))
    for message in messages:
        assert BAD_LEFT not in message and BAD_RIGHT not in message, f"clé recopiée : {message!r}"
    sent = [auth for _, _, auth in firecrawl.seen if auth]
    assert not any(BAD_LEFT in auth or BAD_RIGHT in auth for auth in sent), "clé mal formée envoyée"


CHERCHEUR = '''
    import logging

    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")


    class Chercheur(BroStrategy):
        name = "chercheur"

        def on_start(self):
            log.warning("ORACLE démarrage")
            self.research.health()

        def on_research(self, result):
            log.warning("ORACLE recherche : %s ok=%s erreur=%s", result.kind, result.ok, result.error)
'''


def test_29_node_refuses_a_firecrawl_key_with_a_control_character_at_load(
    bro_home, uv_cli, tmp_path, local_http
):
    firecrawl = local_http()
    cfg = _config(tmp_path, "chercheur", CHERCHEUR, f"research:\n  firecrawl_url: {firecrawl.url}\n")
    env = {"BROTRADING_FIRECRAWL_API_KEY": "fc-" + BAD_LEFT + "\n" + BAD_RIGHT}
    result = uv_cli("run", "--config", str(cfg), "--duration", "3", env=env, timeout=120)
    text = result.text + _log_file(bro_home)
    assert BAD_LEFT not in text and BAD_RIGHT not in text, "clé Firecrawl mal formée recopiée dans la sortie"
    assert "firecrawl_api_key" in text or "clé firecrawl" in text.lower(), (
        "clé Firecrawl mal formée : aucun message au chargement\n" + result.text[-2000:]
    )
    sent = [auth for _, _, auth in firecrawl.seen if auth]
    assert not any(BAD_LEFT in auth or BAD_RIGHT in auth for auth in sent), "clé mal formée envoyée"
    assert "Traceback" not in result.text


class _BlockedProvider:
    def __init__(self) -> None:
        self.release = threading.Event()
        self.calls = 0

    def _wait(self) -> None:
        self.calls += 1
        self.release.wait(10)

    def health(self) -> None:
        self._wait()

    def scrape(self, url):
        from brotrading.research import Page

        self._wait()
        return Page(url=url, markdown="# ok", title="ok", status_code=200)

    def search(self, query, limit=5):
        self._wait()
        return []


def _collect(hub, count: int, seconds: float) -> list:
    """Résultats de recherche déposés dans la file, jusqu'à `count` ou `seconds`."""
    results: list = []
    deadline = time.monotonic() + seconds
    while len(results) < count and time.monotonic() < deadline:
        results.extend(hub.drain_research())
        time.sleep(0.02)
    return results


def test_30_at_most_32_pending_research_requests_beyond_that_an_immediate_failure(caplog):
    from brotrading.research import Research
    from brotrading.signals import SignalHub

    caplog.set_level(logging.INFO)
    hub = SignalHub()
    provider = _BlockedProvider()
    research = Research(provider, hub, max_parallel=1)
    try:
        ids, slowest = [], 0.0
        for index in range(50):
            t0 = time.perf_counter()
            if index % 2:
                ids.append(research.search(f"q{index}"))
            else:
                ids.append(research.scrape(f"https://example.com/{index}"))
            slowest = max(slowest, time.perf_counter() - t0)
        assert slowest < 0.05, f"un appel a attendu {slowest:.3f} s"
        assert len(set(ids)) == 50
        refused = _collect(hub, 18, 1.0)
        time.sleep(0.2)
        refused.extend(hub.drain_research())
        assert 17 <= len(refused) <= 18, f"{len(refused)} refus immédiats sur 50 (32 en attente au plus)"
        for result in refused:
            assert result.ok is False and "trop de recherches en attente" in (result.error or ""), result
            assert result.request_id in ids
        warns = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
        assert len(warns) <= 2, f"WARN non regroupés : {len(warns)} pour {len(refused)} refus"
        provider.release.set()
        accepted = _collect(hub, 50 - len(refused), 5.0)
        assert len(accepted) == 50 - len(refused), "requêtes acceptées perdues"
        assert all(result.ok for result in accepted)
    finally:
        provider.release.set()
        research.close()


def test_31_full_hub_warns_that_a_research_result_is_lost(caplog):
    from brotrading.research import Page, Research
    from brotrading.signals import SignalHub

    class Instant:
        def health(self):
            return None

        def scrape(self, url):
            return Page(url=url, markdown="# ok")

        def search(self, query, limit=5):
            return []

    caplog.set_level(logging.INFO)
    research = Research(Instant(), SignalHub(maxsize=1), max_parallel=1)
    try:
        for index in range(3):
            research.scrape(f"https://example.com/{index}")
        assert _until(lambda: bool(_warnings(caplog, "résultat de recherche perdu (file pleine)")), 3.0), (
            "file pleine : aucun WARN « résultat de recherche perdu (file pleine) »"
        )
    finally:
        research.close()


VAULT_DOWN = '''
    import brotrading.secrets as secrets


    def _unavailable(self, *args, **kwargs):
        raise secrets.SecretStoreError("coffre du système indisponible (oracle D-037)")


    secrets.SecretStore.__init__ = _unavailable

    from brotrading.cli import main

    print("ORACLE code", main(["run", "--config", "brotrading.yaml", "--duration", "2"]))
'''


def test_32_env_secret_is_masked_when_the_vault_cannot_be_opened(bro_home, run_py, tmp_path, monkeypatch):
    _config(tmp_path, "temoin", TEMOIN)
    monkeypatch.setenv("BROTRADING_FIRECRAWL_API_KEY", FC_KEY)
    result = run_py(VAULT_DOWN, timeout=120)
    text = result.text
    assert "ORACLE code 0" in text, text[-3000:]
    assert "ORACLE clé :" in text, text[-3000:]
    assert FC_KEY not in text, "clé lue dans l'environnement, en clair dans le journal (coffre absent)"
    assert FC_KEY not in _log_file(bro_home)


def test_32_env_secret_is_masked_and_the_bot_runs_when_the_vault_fails(bro_home, uv_cli, tmp_path):
    cfg = _config(tmp_path, "temoin", TEMOIN)
    env = {
        "BROTRADING_KEYRING": "",
        "PYTHON_KEYRING_BACKEND": "keyring.backends.fail.Keyring",
        "BROTRADING_FIRECRAWL_API_KEY": FC_KEY,
    }
    result = uv_cli("run", "--config", str(cfg), "--duration", "2", env=env, timeout=120)
    text = result.text
    assert result.code == 0, (
        "coffre en échec : le bot doit tourner sur les variables d'environnement\n" + text[-2500:]
    )
    assert "ORACLE clé :" in text
    assert FC_KEY not in text and FC_KEY not in _log_file(bro_home)
    assert "Traceback" not in text


# --- 33 : intervalles de l'analyse technique --------------------------------------------------------------

INTERVAL_PROBE = {"1m", "5m", "1h", "1d", "1W", "1M"}


def test_33_guard_config_and_ta_accept_the_same_intervals():
    from pydantic import ValidationError

    import brotrading.signals.ta as ta_module
    from brotrading.config import BroConfig

    for interval in ta_module.INTERVALS:
        BroConfig(strategy="demo", tradingview={"ta": {"interval": interval}})
        ta_module.TaProvider(interval=interval).close()
    for outsider in ("3h", "1w", "1y", "2d", ""):
        with pytest.raises(ValidationError):
            BroConfig(strategy="demo", tradingview={"ta": {"interval": outsider}})
        with pytest.raises(ValueError):
            ta_module.TaProvider(interval=outsider)


def test_33_ta_intervals_are_written_in_one_place_only():
    import brotrading

    root = Path(brotrading.__file__).resolve().parent
    found = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
                values = {
                    e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)
                }
                if INTERVAL_PROBE <= values:
                    found.append(f"{path.relative_to(root).as_posix()}:{node.lineno}")
    assert len(found) == 1, f"liste des intervalles écrite {len(found)} fois : {found} (une seule source)"
