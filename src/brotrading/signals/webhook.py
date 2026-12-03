"""Récepteur des alertes TradingView : `POST /webhook/tradingview`, dans un thread démon (D-015, D-033).

Le récepteur ne touche à aucun objet Nautilus et ne passe aucun ordre : il vérifie le secret,
valide la forme, puis dépose un `dict` neuf dans la `SignalHub`. La stratégie le reçoit dans
`on_signal`, sur le thread du nœud, à la vidange suivante (toutes les 0,25 s).

Le secret est comparé en temps constant (`hmac.compare_digest`) avant tout autre champ. Ni le corps
ni le secret ne vont au journal, à aucun niveau ; le journal d'accès de `http.server` est coupé.
Les réponses d'erreur ne renvoient jamais l'entrée.
"""

from __future__ import annotations

import contextlib
import hmac
import json
import logging
import socket
import threading
import time
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit

from brotrading.signals.hub import SignalHub, printable

log = logging.getLogger("brotrading.webhook")

ROUTE = "/webhook/tradingview"
DEFAULT_PORT = 8787
DEFAULT_MAX_BODY = 65536
DEFAULT_READ_TIMEOUT = 5.0
MIN_SECRET_LENGTH = 16
LINGER_SECS = 1.0  # après un refus sans lecture du corps : vidange courte, pour que la réponse arrive
LINGER_MAX_BYTES = 1 << 20
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = False

    def __init__(self, address: tuple[str, int], receiver: WebhookServer) -> None:
        self.receiver = receiver
        super().__init__(address, _Handler)


class _Handler(BaseHTTPRequestHandler):
    server: _Server
    server_version = "BroTrading"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def setup(self) -> None:
        self.timeout = self.server.receiver.read_timeout  # lecture de la requête et des en-têtes
        super().setup()

    # --- Journal : coupé (aucun corps, aucune requête brute) -------------------------------------

    def log_message(self, format: str, *args: Any) -> None:
        return

    def log_error(self, format: str, *args: Any) -> None:
        return

    # --- Réponses -------------------------------------------------------------------------------

    def _reply(self, status: int, error: str | None = None) -> None:
        payload = {"ok": True} if error is None else {"ok": False, "error": error}
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.close_connection = True
        with contextlib.suppress(OSError):
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)
            self.wfile.flush()

    def _reply_and_linger(self, status: int, error: str) -> None:
        """Répond sans avoir lu le corps, puis vide brièvement la connexion : fermer un socket qui a
        encore des octets non lus enverrait un RST, et le client perdrait la réponse."""
        self._reply(status, error)
        sock = self.connection
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_WR)
            deadline = time.monotonic() + LINGER_SECS
            drained = 0
            while drained < LINGER_MAX_BYTES:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                sock.settimeout(remaining)
                chunk = sock.recv(65536)
                if not chunk:
                    break
                drained += len(chunk)

    def _not_post(self) -> None:
        if urlsplit(self.path).path != ROUTE:
            self._reply(404, "chemin inconnu")
        else:
            self._reply(405, "méthode non permise : POST seulement")

    do_GET = do_HEAD = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _not_post

    # --- POST -------------------------------------------------------------------------------------

    def do_POST(self) -> None:
        receiver = self.server.receiver
        if urlsplit(self.path).path != ROUTE:
            self._reply(404, "chemin inconnu")
            return
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            self._reply_and_linger(411, "en-tête Content-Length requis")
            return
        try:
            length = int(raw_length.strip())
        except ValueError:
            length = -1
        if length < 0:
            receiver.refused(400, "Content-Length invalide")
            self._reply_and_linger(400, "Content-Length invalide")
            return
        if length > receiver.max_body:
            receiver.refused(413, f"corps trop grand ({length} octets, limite {receiver.max_body})")
            self._reply_and_linger(413, f"corps trop grand (limite : {receiver.max_body} octets)")
            return
        body = self._read_body(length, receiver.read_timeout)
        if body is None:
            self._reply(408, "corps incomplet : délai de lecture dépassé")
            return
        status, error = receiver.accept(body, self.client_address[0])
        self._reply(status, error)

    def _read_body(self, length: int, read_timeout: float) -> bytes | None:
        """Lit `length` octets avant `read_timeout` secondes (délai total, pas par paquet)."""
        deadline = time.monotonic() + read_timeout
        parts: list[bytes] = []
        received = 0
        try:
            while received < length:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self.connection.settimeout(remaining)
                chunk = self.rfile.read1(length - received)
                if not chunk:
                    return None
                parts.append(chunk)
                received += len(chunk)
        except (TimeoutError, OSError):
            return None
        return b"".join(parts)


class WebhookServer:
    """Serveur HTTP local des alertes TradingView. `port=0` prend un port libre (lu ensuite dans `.port`)."""

    def __init__(
        self,
        hub: SignalHub,
        secret: str,
        host: str = "127.0.0.1",
        port: int = DEFAULT_PORT,
        max_body: int = DEFAULT_MAX_BODY,
        read_timeout: float = DEFAULT_READ_TIMEOUT,
    ) -> None:
        if not secret:
            raise ValueError("secret du webhook vide")
        self.hub = hub
        self.host = host
        self.max_body = max_body
        self.read_timeout = read_timeout
        self._requested_port = port
        self._secret = secret.encode("utf-8")
        self._server: _Server | None = None
        self._thread: threading.Thread | None = None

    def __repr__(self) -> str:
        return f"WebhookServer(host={self.host!r}, port={self.port!r})"

    @property
    def port(self) -> int:
        if self._server is None:
            return self._requested_port
        return int(self._server.server_address[1])

    @property
    def url(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"http://{host}:{self.port}{ROUTE}"

    def start(self) -> None:
        """Lie le port (OSError s'il est pris) et sert dans un thread démon `brotrading-webhook`."""
        if self._server is not None:
            return
        server_cls = _Server
        if ":" in self.host:
            server_cls = type("_Server6", (_Server,), {"address_family": socket.AF_INET6})
        self._server = server_cls((self.host, self._requested_port), self)
        self._thread = threading.Thread(
            target=self._server.serve_forever, kwargs={"poll_interval": 0.2},
            name="brotrading-webhook", daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        server, thread = self._server, self._thread
        if server is None:
            return
        with contextlib.suppress(Exception):
            server.shutdown()
        with contextlib.suppress(Exception):
            server.server_close()
        if thread is not None:
            thread.join(timeout=5)
        self._server = None
        self._thread = None

    # --- Appelés par le gestionnaire de requête ---------------------------------------------------

    def refused(self, status: int, why: str) -> None:
        log.warning("alerte TradingView refusée (HTTP %d) : %s", status, why)

    def _secret_ok(self, given: Any) -> bool:
        if isinstance(given, str):
            candidate = given.encode("utf-8")
        else:
            candidate = b""
        # Comparaison en temps constant, faite même si la valeur reçue n'est pas une chaîne.
        same = hmac.compare_digest(candidate, self._secret)
        return same and isinstance(given, str) and bool(given)

    def accept(self, body: bytes, client: str) -> tuple[int, str | None]:
        """Valide un corps reçu ; rend (statut HTTP, message d'erreur ou None)."""
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            self.refused(400, "corps illisible (JSON UTF-8 attendu)")
            return 400, "corps illisible : un objet JSON en UTF-8 est attendu"
        if not isinstance(data, dict):
            self.refused(400, "le JSON reçu n'est pas un objet")
            return 400, "un objet JSON est attendu"
        if not self._secret_ok(data.get("secret")):
            log.warning("alerte TradingView refusée (HTTP 401) : secret invalide (client %s)", client)
            return 401, "secret invalide"
        action = data.get("action")
        if not isinstance(action, str) or not action.strip():
            self.refused(422, "champ « action » absent ou vide")
            return 422, "champ « action » requis (chaîne non vide)"
        target = None
        for key in ("instrument", "symbol"):
            if key not in data:
                continue
            value = data[key]
            if not isinstance(value, str) or not value.strip():
                self.refused(422, f"champ « {key} » vide ou invalide")
                return 422, f"champ « {key} » invalide (chaîne non vide)"
            target = target or value
        if target is None:
            self.refused(422, "ni « instrument » ni « symbol »")
            return 422, "champ « instrument » ou « symbol » requis"
        signal = {key: value for key, value in data.items() if key != "secret"}
        signal["action"] = action.strip().lower()
        signal["source"] = "tradingview"
        signal["received_at"] = datetime.now(UTC).isoformat()
        if not self.hub.put_signal(signal):
            self.refused(503, "file des signaux pleine, alerte perdue")
            return 503, "file des signaux pleine : réessayez plus tard"
        log.info("alerte TradingView reçue : %s %s", printable(signal["action"]), printable(target))
        return 200, None


def is_local_host(host: str) -> bool:
    return host.strip().lower() in LOCAL_HOSTS
