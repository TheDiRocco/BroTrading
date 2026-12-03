"""IT-15 (lot 7a, CA-9) : port `ResearchProvider`, adaptateur Firecrawl et façade non bloquante (D-033).

- `FirecrawlProvider` contre une doublure `httpx.MockTransport` (`brotrading.net.TRANSPORT`) :
  - routes v2 (`GET /health/liveness`, `POST /v2/scrape`, `POST /v2/search`) ;
  - les deux formes de `search` (liste, ou `{web, news, images}`, F-062) ;
  - erreurs nommées ; clé facultative en Bearer, jamais journalisée.
- Firecrawl réellement éteint (port fermé) : « indisponible ».
- Façade `Research` : rend la main sans attendre, résultat déposé dans la file.
- Nœud papier réel contre un faux Firecrawl local : résultats livrés à `on_research` sur le thread du
  nœud ; Firecrawl éteint : « indisponible » et le bot tourne.
"""

from __future__ import annotations

import concurrent.futures
import http.server
import json
import logging
import re
import socket
import textwrap
import threading
import time
from pathlib import Path

import httpx
import pytest

API_KEY = "fc-" + "0123456789abcdef" * 2  # factice

DOC = {
    "markdown": "# Solana\n\nLe réseau Solana…",
    "metadata": {"title": "Solana — actualités", "sourceURL": "https://example.com/sol", "statusCode": 200},
}
HITS = [
    {"url": "https://example.com/a", "title": "A", "description": "premier"},
    {"url": "https://example.com/b", "title": "B", "description": "second", "markdown": "# B"},
]
GROUPED = {
    "web": [{"url": "https://example.com/w", "title": "W", "description": "web"}],
    "news": [{"url": "https://example.com/n", "title": "N", "snippet": "brève", "date": "2026-12-01"}],
    "images": [{"url": "https://example.com/i.png", "title": "I", "imageUrl": "https://example.com/i.png"}],
}


class FirecrawlDouble:
    """Doublure des routes v2 de Firecrawl ; note chaque requête."""

    def __init__(self, search_data=None, scrape_status=200, scrape_body=None):
        self.requests: list[httpx.Request] = []
        self.search_data = HITS if search_data is None else search_data
        self.scrape_status = scrape_status
        self.scrape_body = scrape_body

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if request.method == "GET" and path == "/health/liveness":
            return httpx.Response(200, json={"status": "ok"})
        if request.method == "POST" and path == "/v2/scrape":
            body = self.scrape_body or {"success": True, "data": DOC}
            return httpx.Response(self.scrape_status, json=body)
        if request.method == "POST" and path == "/v2/search":
            return httpx.Response(200, json={"success": True, "data": self.search_data, "creditsUsed": 1})
        return httpx.Response(404, json={"success": False, "error": "route inconnue"})


@pytest.fixture
def double(monkeypatch):
    import brotrading.net as net

    def _install(**kwargs) -> FirecrawlDouble:
        fake = FirecrawlDouble(**kwargs)
        monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(fake))
        return fake

    return _install


def _provider(**kwargs):
    from brotrading.research.firecrawl import FirecrawlProvider

    return FirecrawlProvider(kwargs.pop("base_url", "http://localhost:3002"), **kwargs)


def _closed_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


# --- Adaptateur Firecrawl -------------------------------------------------------------------------


def test_health_scrape_and_search_use_the_v2_routes(double):
    fake = double()
    provider = _provider()
    provider.health()
    page = provider.scrape("https://example.com/sol")
    hits = provider.search("solana etf", limit=3)

    calls = [(r.method, r.url.host, r.url.port, r.url.path) for r in fake.requests]
    assert calls == [
        ("GET", "localhost", 3002, "/health/liveness"),
        ("POST", "localhost", 3002, "/v2/scrape"),
        ("POST", "localhost", 3002, "/v2/search"),
    ]
    scrape_body = json.loads(fake.requests[1].content)
    assert scrape_body == {"url": "https://example.com/sol", "formats": ["markdown"], "onlyMainContent": True}
    assert json.loads(fake.requests[2].content) == {"query": "solana etf", "limit": 3}
    assert "authorization" not in {k.lower() for k in fake.requests[1].headers}

    assert page.url == "https://example.com/sol"
    assert page.markdown.startswith("# Solana")
    assert page.title == "Solana — actualités"
    assert page.status_code == 200

    assert [(h.kind, h.url, h.title, h.description) for h in hits] == [
        ("web", "https://example.com/a", "A", "premier"),
        ("web", "https://example.com/b", "B", "second"),
    ]
    assert hits[0].markdown is None and hits[1].markdown == "# B"


def test_search_accepts_the_grouped_form(double):
    double(search_data=GROUPED)
    hits = _provider().search("solana", limit=5)
    assert [(h.kind, h.url) for h in hits] == [
        ("web", "https://example.com/w"),
        ("news", "https://example.com/n"),
        ("images", "https://example.com/i.png"),
    ]
    assert hits[1].title == "N"


@pytest.mark.parametrize(
    ("status", "body", "fragment"),
    [
        (402, {"success": False, "error": "Insufficient credits"}, "Insufficient credits"),
        (500, {"success": False, "error": "Internal error"}, "500"),
        (200, {"success": False, "error": "URL bloquée"}, "URL bloquée"),
    ],
    ids=["402", "500", "success-false"],
)
def test_firecrawl_errors_are_named(double, status, body, fragment):
    from brotrading.research import ResearchError

    double(scrape_status=status, scrape_body=body)
    with pytest.raises(ResearchError) as caught:
        _provider().scrape("https://example.com")
    message = str(caught.value)
    assert "Firecrawl" in message
    assert fragment in message


def test_firecrawl_switched_off_is_unavailable():
    from brotrading.research import ResearchError

    port = _closed_port()
    provider = _provider(base_url=f"http://127.0.0.1:{port}", timeout_secs=3)
    for call in (provider.health, lambda: provider.search("x"), lambda: provider.scrape("https://example.com")):
        with pytest.raises(ResearchError) as caught:
            call()
        assert "indisponible" in str(caught.value)
        assert f"127.0.0.1:{port}" in str(caught.value)


def test_api_key_is_sent_as_bearer_and_never_logged(double, caplog):
    caplog.set_level(logging.DEBUG)
    fake = double()
    provider = _provider(api_key=API_KEY)
    provider.search("solana")
    assert fake.requests[-1].headers["authorization"] == f"Bearer {API_KEY}"
    assert API_KEY not in caplog.text
    assert API_KEY not in repr(provider)


def test_research_config_default_url_and_validation():
    from pydantic import ValidationError

    from brotrading.config import BroConfig

    cfg = BroConfig(strategy="demo")
    assert cfg.research.firecrawl_url == "http://localhost:3002"
    assert cfg.research.timeout_secs == 30
    assert cfg.research.max_parallel == 2
    BroConfig(strategy="demo", research={"firecrawl_url": "https://firecrawl.example.org"})
    for bad in ("localhost:3002", "ftp://localhost:3002", ""):
        with pytest.raises(ValidationError):
            BroConfig(strategy="demo", research={"firecrawl_url": bad})


# --- Façade non bloquante -------------------------------------------------------------------------


class SlowProvider:
    def __init__(self, delay: float = 1.0, fail: bool = False):
        self.delay, self.fail = delay, fail

    def health(self):
        time.sleep(self.delay)

    def scrape(self, url):
        from brotrading.research import Page, ResearchError

        time.sleep(self.delay)
        if self.fail:
            raise ResearchError("Firecrawl indisponible (http://localhost:3002) : connexion refusée")
        return Page(url=url, markdown="# ok", title="ok", status_code=200)

    def search(self, query, limit=5):
        from brotrading.research import SearchHit

        time.sleep(self.delay)
        return [SearchHit(kind="web", url="https://example.com", title="t", description="d", markdown=None)]


def _drain_until(hub, count: int, seconds: float) -> list:
    results, deadline = [], time.monotonic() + seconds
    while len(results) < count and time.monotonic() < deadline:
        results.extend(hub.drain_research())
        time.sleep(0.02)
    return results


def test_facade_never_waits_and_delivers_through_the_queue():
    from brotrading.research import Research, ResearchResult
    from brotrading.signals import SignalHub

    hub = SignalHub()
    research = Research(SlowProvider(delay=1.0), hub, max_parallel=2)
    try:
        t0 = time.perf_counter()
        scrape_id = research.scrape("https://example.com/x")
        search_id = research.search("solana", limit=2)
        assert time.perf_counter() - t0 < 0.05
        assert scrape_id != search_id
        results = _drain_until(hub, 2, 5.0)
    finally:
        research.close()
    assert len(results) == 2
    by_id = {r.request_id: r for r in results}
    assert all(isinstance(r, ResearchResult) for r in results)
    scrape, search = by_id[scrape_id], by_id[search_id]
    assert (scrape.kind, scrape.query, scrape.ok) == ("scrape", "https://example.com/x", True)
    assert scrape.error is None
    assert scrape.data.markdown == "# ok"
    assert (search.kind, search.query, search.ok) == ("search", "solana", True)
    assert search.data[0].url == "https://example.com"


def test_facade_failure_is_a_result_not_an_exception(caplog):
    from brotrading.research import Research
    from brotrading.signals import SignalHub

    caplog.set_level(logging.INFO)
    hub = SignalHub()
    research = Research(SlowProvider(delay=0.1, fail=True), hub, max_parallel=1)
    try:
        request_id = research.scrape("https://example.com/y")
        results = _drain_until(hub, 1, 3.0)
    finally:
        research.close()
    assert len(results) == 1
    result = results[0]
    assert result.request_id == request_id
    assert result.ok is False and result.data is None
    assert "indisponible" in result.error
    assert "indisponible" in caplog.text


# --- Nœud papier réel -----------------------------------------------------------------------------


class _FakeFirecrawlHandler(http.server.BaseHTTPRequestHandler):
    seen: list[tuple[str, str]] = []

    def log_message(self, *_args):
        pass

    def _send(self, status: int, payload: dict) -> None:
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        type(self).seen.append(("GET", self.path))
        self._send(200, {"status": "ok"})

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        type(self).seen.append(("POST", self.path))
        if self.path == "/v2/scrape":
            self._send(200, {"success": True, "data": DOC})
        elif self.path == "/v2/search":
            self._send(200, {"success": True, "data": HITS})
        else:
            self._send(404, {"success": False, "error": "inconnu"})


@pytest.fixture
def local_firecrawl():
    _FakeFirecrawlHandler.seen = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FakeFirecrawlHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}", _FakeFirecrawlHandler.seen
    server.shutdown()
    server.server_close()


STRATEGY = '''
    import logging
    import threading

    from brotrading.strategies import BroStrategy

    log = logging.getLogger("brotrading.strategy")


    class Chercheur(BroStrategy):
        name = "chercheur"

        def on_start(self):
            self._thread = threading.current_thread().name
            self._quotes = 0
            self.watch("DEMO/USD.FAKE")
            self.research.search("solana", limit=2)
            self.research.scrape("https://example.com/sol")

        def on_quote(self, quote):
            self._quotes += 1
            if self._quotes % 5 == 0:
                log.warning("ORACLE cotations : %d", self._quotes)

        def on_research(self, result):
            same = threading.current_thread().name == self._thread
            size = len(result.data) if isinstance(result.data, list) else (1 if result.data else 0)
            log.warning(
                "ORACLE recherche : %s ok=%s n=%d meme_thread=%s erreur=%s",
                result.kind, result.ok, size, same, result.error,
            )
'''


def _write(tmp_path: Path, url: str) -> Path:
    (tmp_path / "strategies").mkdir(exist_ok=True)
    (tmp_path / "strategies" / "chercheur.py").write_text(textwrap.dedent(STRATEGY), encoding="utf-8")
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(
        "mode: paper\nstrategy: chercheur\n"
        "venues:\n  fake:\n    enabled: true\n    interval_ms: 200\n"
        f"research:\n  firecrawl_url: {url}\n  timeout_secs: 5\n",
        encoding="utf-8",
    )
    return cfg


def test_research_results_reach_on_research_on_the_node_thread(bro_home, uv_cli, tmp_path, local_firecrawl):
    url, seen = local_firecrawl
    cfg = _write(tmp_path, url)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        result = pool.submit(uv_cli, "run", "--config", str(cfg), "--duration", "5").result(timeout=150)
    text = result.text
    assert result.code == 0, text[-3000:]
    lines = sorted(re.findall(r"ORACLE recherche : (.*)", text))
    assert lines == [
        "scrape ok=True n=1 meme_thread=True erreur=None",
        "search ok=True n=2 meme_thread=True erreur=None",
    ], lines
    assert ("POST", "/v2/search") in seen and ("POST", "/v2/scrape") in seen
    assert "Traceback" not in text


def test_firecrawl_switched_off_is_unavailable_and_the_bot_runs(bro_home, uv_cli, tmp_path):
    cfg = _write(tmp_path, f"http://127.0.0.1:{_closed_port()}")
    result = uv_cli("run", "--config", str(cfg), "--duration", "5")
    text = result.text
    assert result.code == 0, text[-3000:]
    lines = re.findall(r"ORACLE recherche : (\w+) ok=(\w+) n=0 meme_thread=True erreur=(.*)", text)
    assert sorted(kind for kind, _, _ in lines) == ["scrape", "search"], text[-3000:]
    assert all(ok == "False" and "indisponible" in error for _, ok, error in lines)
    quotes = [int(n) for n in re.findall(r"ORACLE cotations : (\d+)", text)]
    assert quotes and max(quotes) >= 10  # le bot continue de tourner
    assert "Traceback" not in text
