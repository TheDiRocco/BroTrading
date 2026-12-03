"""Récepteur des alertes TradingView : `POST /webhook/tradingview`, dans un thread démon (D-015, D-033).

Le récepteur ne touche à aucun objet Nautilus et ne passe aucun ordre : il vérifie le secret,
valide la forme, puis dépose un `dict` neuf dans la `SignalHub`. La stratégie le reçoit dans
`on_signal`, sur le thread du nœud, à la vidange suivante (toutes les 0,25 s).

Le secret est comparé en temps constant (`hmac.compare_digest`) avant tout autre champ. Ni le corps
ni le secret ne vont au journal, à aucun niveau. Les réponses d'erreur sont du JSON en français et ne
renvoient jamais l'entrée (ni le corps, ni la méthode, ni le chemin, ni la version).

Résistance à l'épuisement (D-037) :
- 16 connexions servies au plus. Au-delà, le thread d'écoute répond 503 tout de suite, sans créer de
  thread, et vide la connexion un court instant avant de la fermer ;
- un seul délai, `read_timeout`, compté depuis la connexion, pour toute la requête (ligne, en-têtes, corps) ;
- 16 Kio au plus pour la ligne de requête et les en-têtes ensemble (431, ou 414 pour une ligne trop longue).
La requête est donc lue ici, à la main : le gestionnaire de `http.server` lit les en-têtes sans délai total
ni budget, et répond en HTML en recopiant l'entrée. Le serveur reste un `ThreadingHTTPServer` (D-015) dont
seule la création des threads est remplacée.

Les refus vont au journal en WARN regroupés : un tout de suite, puis un par fenêtre de 10 s avec le nombre
de refus tus (un flot de 401 ne fait pas tourner le journal).
"""

from __future__ import annotations

import contextlib
import hmac
import http.client
import io
import json
import logging
import math
import os
import re
import socket
import socketserver
import sys
import threading
import time
import unicodedata
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit

from brotrading.signals.hub import SignalHub, WarnWindow, printable

log = logging.getLogger("brotrading.webhook")

ROUTE = "/webhook/tradingview"
DEFAULT_PORT = 8787
DEFAULT_MAX_BODY = 65536
DEFAULT_READ_TIMEOUT = 5.0
MIN_SECRET_LENGTH = 16
MAX_CONNECTIONS = 16  # connexions servies en même temps ; au-delà, 503 immédiat
MAX_HEAD_BYTES = 16384  # ligne de requête et en-têtes ensemble
POLL_SECS = 0.2
WRITE_TIMEOUT_SECS = 2.0
LINGER_SECS = 1.0  # après une réponse : vidange courte, pour que le client la reçoive (pas de RST)
LINGER_MAX_BYTES = 1 << 20
LINGER_MAX_SOCKETS = 128  # connexions refusées en cours de vidange dans le thread d'écoute
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

_METHOD = re.compile(r"[A-Z]{1,16}")
_VERSION = re.compile(r"HTTP/1\.[01]")
_LENGTH = re.compile(r"[0-9]{1,12}")
_CONTINUE = b"HTTP/1.1 100 Continue\r\n\r\n"


def _response(status: int, error: str | None, body: bool = True) -> bytes:
    """Réponse complète, toujours en JSON (`{"ok": …}`), connexion fermée ensuite."""
    payload = {"ok": True} if error is None else {"ok": False, "error": error}
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    try:
        phrase = HTTPStatus(status).phrase
    except ValueError:
        phrase = "Error"
    head = (
        f"HTTP/1.1 {status} {phrase}\r\n"
        "Content-Type: application/json; charset=utf-8\r\n"
        f"Content-Length: {len(data)}\r\n"
        "Connection: close\r\n\r\n"
    ).encode("ascii")
    return head + data if body else head


def _drain(sock: socket.socket, seconds: float) -> None:
    """Lit et jette ce que le client envoie encore, jusqu'à sa fermeture ou `seconds` secondes. Fermer un
    socket qui a des octets non lus enverrait un RST, et le client pourrait perdre la réponse."""
    deadline = time.monotonic() + seconds
    drained = 0
    with contextlib.suppress(OSError):
        while drained < LINGER_MAX_BYTES:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            sock.settimeout(remaining)
            chunk = sock.recv(65536)
            if not chunk:
                return
            drained += len(chunk)


class _Refused(Exception):
    """Requête refusée avant d'être lue en entier : statut, message rendu, et motif du journal (ou None)."""

    def __init__(self, status: int, error: str, why: str | None = None) -> None:
        super().__init__(status)
        self.status, self.error, self.why = status, error, why


class _DeadlineReader(io.RawIOBase):
    """Lecture du socket bornée par une échéance unique : chaque `recv` n'attend que le temps qui reste.
    Un client qui envoie un octet de temps en temps ne prolonge donc pas la connexion."""

    def __init__(self, sock: socket.socket, deadline: float) -> None:
        self._sock = sock
        self._deadline = deadline

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("délai de lecture dépassé")
        self._sock.settimeout(remaining)
        return self._sock.recv_into(buffer)


class _Server(ThreadingHTTPServer):
    """Serveur d'écoute (D-015). `process_request` borne les connexions servies ; les connexions refusées
    sont vidées puis fermées par le thread d'écoute lui-même (`service_actions`), sans thread de plus."""

    daemon_threads = True
    block_on_close = False
    # POSIX : redémarrage immédiat sur le même port malgré les connexions en TIME_WAIT. Windows : jamais
    # SO_REUSEADDR (un autre processus pourrait prendre le port), mais SO_EXCLUSIVEADDRUSE.
    allow_reuse_address = os.name != "nt"
    request_queue_size = 64

    def __init__(self, address: tuple[str, int], receiver: WebhookServer) -> None:
        self.receiver = receiver
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self._lingering: list[tuple[socket.socket, float, int]] = []
        super().__init__(address, _Handler)

    def server_bind(self) -> None:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)  # pas de résolution DNS inverse (`getfqdn`) au démarrage
        self.server_port = port

    def process_request(self, request: Any, client_address: Any) -> None:
        receiver = self.receiver
        if not receiver.accepting:
            receiver.refused(503, "arrêt du bot en cours")
            self._turn_away(request, "arrêt en cours : alerte refusée")
            return
        if not self._slots.acquire(blocking=False):
            receiver.refused(503, f"plus de {MAX_CONNECTIONS} connexions simultanées")
            self._turn_away(request, "récepteur occupé : réessayez plus tard")
            return
        deadline = time.monotonic() + receiver.read_timeout
        thread = threading.Thread(
            target=self._serve, args=(request, client_address, deadline), name="brotrading-webhook-requete",
            daemon=True,
        )
        try:
            thread.start()
        except RuntimeError:
            self._slots.release()
            receiver.refused(503, "thread de requête impossible à lancer")
            self._turn_away(request, "récepteur occupé : réessayez plus tard")

    def _serve(self, request: Any, client_address: Any, deadline: float) -> None:
        try:
            _Handler(request, client_address, self, deadline)
        except Exception:  # noqa: BLE001 - jamais de trace sur stderr (m-20)
            self.handle_error(request, client_address)
        finally:
            self.shutdown_request(request)
            self._slots.release()

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Erreur imprévue : un WARN avec le type de l'exception seulement (son texte peut venir de
        l'entrée), jamais de trace sur stderr."""
        exc = sys.exception()
        log.warning("webhook TradingView : erreur imprévue (%s)", type(exc).__name__ if exc else "inconnue")

    def _turn_away(self, request: socket.socket, error: str) -> None:
        """503 immédiat, dans le thread d'écoute : la réponse part, puis la connexion est vidée et fermée
        par `service_actions` (au plus `LINGER_SECS`)."""
        try:
            request.setblocking(False)
            request.send(_response(503, error))
            request.shutdown(socket.SHUT_WR)
        except OSError:
            self.close_request(request)
            return
        self._lingering.append((request, time.monotonic() + LINGER_SECS, 0))
        if len(self._lingering) > LINGER_MAX_SOCKETS:
            oldest, _, _ = self._lingering.pop(0)
            self.close_request(oldest)

    def service_actions(self) -> None:
        """Appelé par la boucle d'écoute à chaque tour : vide les connexions refusées, ferme les finies."""
        if not self._lingering:
            return
        now = time.monotonic()
        keep = []
        for sock, deadline, drained in self._lingering:
            done = now >= deadline
            if not done:
                try:
                    chunk = sock.recv(65536)
                except BlockingIOError:
                    chunk = None
                except OSError:
                    chunk = b""
                if chunk is not None:
                    drained += len(chunk)
                    done = not chunk or drained >= LINGER_MAX_BYTES
            if done:
                self.close_request(sock)
            else:
                keep.append((sock, deadline, drained))
        self._lingering = keep

    def server_close(self) -> None:
        super().server_close()
        for sock, _, _ in self._lingering:
            self.close_request(sock)
        self._lingering = []


class _Server6(_Server):
    address_family = socket.AF_INET6


class _Handler(socketserver.BaseRequestHandler):
    """Une requête par connexion, lue à la main avec l'échéance et le budget du serveur."""

    server: _Server
    request: socket.socket

    def __init__(self, request: Any, client_address: Any, server: _Server, deadline: float) -> None:
        self.deadline = deadline
        self.command = ""
        super().__init__(request, client_address, server)

    def setup(self) -> None:
        self.receiver = self.server.receiver
        self.rfile = io.BufferedReader(_DeadlineReader(self.request, self.deadline))

    def handle(self) -> None:
        try:
            status, error = self._serve()
        except _Refused as refusal:
            if refusal.why:
                self.receiver.refused(refusal.status, refusal.why)
            status, error = refusal.status, refusal.error
        except TimeoutError:
            status, error = 408, "requête incomplète : délai de lecture dépassé"
        except OSError:  # connexion coupée par le client
            return
        except Exception as exc:  # noqa: BLE001 - le type seulement : le texte peut venir de l'entrée (m-20)
            log.warning("webhook TradingView : erreur imprévue pendant une requête (%s)", type(exc).__name__)
            status, error = 500, "erreur interne du récepteur"
        self._reply(status, error)

    # --- Lecture ------------------------------------------------------------------------------------

    def _serve(self) -> tuple[int, str | None]:
        receiver = self.receiver
        method, target = self._request_line()
        headers = self._headers()
        try:
            path = urlsplit(target).path
        except ValueError:
            raise _Refused(400, "chemin invalide", "chemin invalide") from None
        if path != ROUTE:
            return 404, "chemin inconnu"
        if method != "POST":
            return 405, "méthode non permise : POST seulement"
        length = self._content_length(headers)
        # `100 Continue` seulement une fois la requête jugée recevable (chemin, méthode, taille).
        if (headers.get("Expect") or "").strip().lower() == "100-continue":
            self.request.settimeout(WRITE_TIMEOUT_SECS)
            self.request.sendall(_CONTINUE)
        body = self.rfile.read(length) if length else b""
        if len(body) < length:
            raise _Refused(400, "corps incomplet : connexion fermée trop tôt")
        return receiver.accept(body, self.client_address[0])

    def _request_line(self) -> tuple[str, str]:
        line = self.rfile.readline(MAX_HEAD_BYTES + 1)
        self._budget = MAX_HEAD_BYTES - len(line)
        if not line.endswith(b"\n"):
            if len(line) > MAX_HEAD_BYTES:
                raise _Refused(414, "ligne de requête trop longue", "ligne de requête trop longue")
            raise _Refused(400, "requête incomplète")  # connexion fermée par le client
        words = line.decode("latin-1").split()
        if len(words) != 3 or not _METHOD.fullmatch(words[0]) or not _VERSION.fullmatch(words[2]):
            raise _Refused(400, "ligne de requête invalide", "ligne de requête invalide")
        self.command = words[0]
        return words[0], words[1]

    def _headers(self) -> http.client.HTTPMessage:
        lines = []
        while True:
            line = self.rfile.readline(self._budget + 1)
            self._budget -= len(line)
            if self._budget < 0:
                error = f"en-têtes trop grands ({MAX_HEAD_BYTES // 1024} Kio au plus)"
                raise _Refused(431, error, "en-têtes trop grands")
            if not line.endswith(b"\n"):
                raise _Refused(400, "requête incomplète")
            if line in (b"\r\n", b"\n"):
                break
            lines.append(line)
        try:
            return http.client.parse_headers(io.BytesIO(b"".join(lines) + b"\r\n"))
        except http.client.HTTPException:  # plus de 100 en-têtes
            raise _Refused(431, "en-têtes trop nombreux", "en-têtes trop nombreux") from None

    def _content_length(self, headers: http.client.HTTPMessage) -> int:
        receiver = self.receiver
        if headers.get("Transfer-Encoding") is not None:
            raise _Refused(411, "en-tête Content-Length requis (envoi par morceaux non pris en charge)")
        values = headers.get_all("Content-Length") or []
        if not values:
            raise _Refused(411, "en-tête Content-Length requis")
        texts = {value.strip() for value in values}
        text = texts.pop()
        if texts or not _LENGTH.fullmatch(text):
            raise _Refused(400, "Content-Length invalide", "Content-Length invalide")
        length = int(text)
        if length > receiver.max_body:
            raise _Refused(
                413, f"corps trop grand (limite : {receiver.max_body} octets)",
                f"corps trop grand ({length} octets, limite {receiver.max_body})",
            )
        return length

    # --- Réponse ------------------------------------------------------------------------------------

    def _reply(self, status: int, error: str | None) -> None:
        """Répond, puis vide brièvement la connexion avant que le serveur la ferme."""
        sock = self.request
        with contextlib.suppress(OSError):
            sock.settimeout(WRITE_TIMEOUT_SECS)
            sock.sendall(_response(status, error, body=self.command != "HEAD"))
            sock.shutdown(socket.SHUT_WR)
            _drain(sock, LINGER_SECS)


def _no_constant(name: str) -> Any:
    raise ValueError(f"constante JSON refusée : {name}")


def _finite(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("nombre hors limites")
    return value


def _has_control(value: str) -> bool:
    """Caractère de contrôle (codes 0 à 31, 127 à 159) : refusé dans les champs qui routent l'alerte."""
    return any(unicodedata.category(ch) == "Cc" for ch in value)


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
        if not isinstance(secret, str) or len(secret.strip()) < MIN_SECRET_LENGTH:
            raise ValueError(
                f"secret du webhook trop court : il faut au moins {MIN_SECRET_LENGTH} caractères "
                "(hors espaces)"
            )
        if not isinstance(host, str) or not host.strip():
            raise ValueError("hôte d'écoute du webhook vide (127.0.0.1 par défaut)")
        self.hub = hub
        self.host = host.strip()
        self.max_body = max_body
        self.read_timeout = read_timeout
        self.accepting = True
        self._requested_port = port
        self._secret = secret.encode("utf-8", "surrogatepass")
        self._server: _Server | None = None
        self._thread: threading.Thread | None = None
        self._warns: dict[int, WarnWindow] = {}
        self._warns_lock = threading.Lock()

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
        server_cls = _Server6 if ":" in self.host else _Server
        server = server_cls((self.host, self._requested_port), self)
        thread = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": POLL_SECS},
            name="brotrading-webhook", daemon=True,
        )
        try:
            thread.start()
        except RuntimeError:
            server.server_close()
            raise OSError("thread d'écoute impossible à lancer") from None
        self.accepting = True
        self._server, self._thread = server, thread

    def stop_accepting(self) -> None:
        """Refuse toute nouvelle alerte (503), port encore ouvert. Appelé dès la demande d'arrêt du bot, avant
        l'arrêt du nœud : aucune alerte n'est acceptée puis perdue pendant l'arrêt (D-037)."""
        self.accepting = False

    def stop(self) -> None:
        """Cesse d'accepter, ferme le port et attend la fin du thread d'écoute."""
        self.accepting = False
        server, thread = self._server, self._thread
        if server is None:
            return
        self._server = self._thread = None
        with contextlib.suppress(Exception):
            server.shutdown()
        with contextlib.suppress(Exception):
            server.server_close()
        if thread is not None:
            thread.join(timeout=5)
        for window in list(self._warns.values()):
            window.flush()

    # --- Appelés par le gestionnaire de requête ---------------------------------------------------

    def refused(self, status: int, why: str) -> None:
        """WARN de refus, regroupés par statut (un par fenêtre de 10 s, avec le nombre de refus tus)."""
        window = self._warns.get(status)
        if window is None:
            with self._warns_lock:
                window = self._warns.setdefault(status, WarnWindow(log, f"refus HTTP {status}"))
        window.warn("alerte TradingView refusée (HTTP %d) : %s", status, why)

    def _secret_ok(self, given: Any) -> bool:
        # `surrogatepass` : une surrogate isolée (« \ud800 », JSON valide) se compare sans lever (m-1).
        candidate = given.encode("utf-8", "surrogatepass") if isinstance(given, str) else b""
        # Comparaison en temps constant, faite même si la valeur reçue n'est pas une chaîne.
        same = hmac.compare_digest(candidate, self._secret)
        return same and isinstance(given, str)

    def accept(self, body: bytes, client: str) -> tuple[int, str | None]:
        """Valide un corps reçu ; rend (statut HTTP, message d'erreur ou None)."""
        try:
            data = json.loads(body.decode("utf-8"), parse_constant=_no_constant, parse_float=_finite)
        except (UnicodeDecodeError, ValueError, RecursionError):
            self.refused(400, "corps illisible (objet JSON en UTF-8 attendu, sans NaN ni Infinity)")
            return 400, "corps illisible : un objet JSON en UTF-8 est attendu (sans NaN ni Infinity)"
        if not isinstance(data, dict):
            self.refused(400, "le JSON reçu n'est pas un objet")
            return 400, "un objet JSON est attendu"
        if not self._secret_ok(data.get("secret")):
            self.refused(401, f"secret invalide (client {client})")
            return 401, "secret invalide"
        target, problem = self._routing(data)
        if problem is not None:
            self.refused(422, problem)
            return 422, problem
        signal = {key: value for key, value in data.items() if key != "secret"}
        signal["action"] = data["action"].strip().lower()
        signal["source"] = "tradingview"
        signal["received_at"] = datetime.now(UTC).isoformat()
        if not self.accepting:
            self.refused(503, "arrêt du bot en cours, alerte non déposée")
            return 503, "arrêt en cours : alerte refusée"
        if not self.hub.put_signal(signal):
            self.refused(503, "file des signaux pleine, alerte perdue")
            return 503, "file des signaux pleine : réessayez plus tard"
        log.info("alerte TradingView reçue : %s %s", printable(signal["action"]), printable(target))
        return 200, None

    @staticmethod
    def _routing(data: dict[str, Any]) -> tuple[str, str | None]:
        """(cible, message du 422 ou None). Exige `action` non vide et `instrument` ou `symbol` non vide
        (un seul suffit, m-4) ; `strategy` en texte s'il est donné ; aucun caractère de contrôle dans ces
        champs."""
        action = data.get("action")
        if not isinstance(action, str) or not action.strip():
            return "", "champ « action » requis (chaîne non vide)"
        target = ""
        for key in ("action", "instrument", "symbol", "strategy"):
            value = data.get(key)
            if value is None:
                continue
            if not isinstance(value, str):
                return "", f"champ « {key} » invalide (chaîne attendue)"
            if _has_control(value):
                return "", f"champ « {key} » invalide (caractère de contrôle)"
            if key in ("instrument", "symbol") and not target and value.strip():
                target = value
        if not target:
            return "", "champ « instrument » ou « symbol » requis (chaîne non vide)"
        return target, None


def is_local_host(host: str) -> bool:
    return host.strip().lower() in LOCAL_HOSTS
