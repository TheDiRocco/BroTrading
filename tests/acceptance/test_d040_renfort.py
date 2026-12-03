"""D-040 : renfort tiré de l'audit final (P7), suites M-1, M-4, m-1, m-2, m-3, m-5, m-6, m-7.

Contrat testé (registre, D-040) :
1. M-1 (Kalshi, prix miroir) : le prix d'un instrument NON tiré du carnet OUI (1 − p) est un prix de marché
   sur la grille de l'instrument ; un prix calculé par la stratégie n'est refusé « hors de la grille » que
   s'il est vraiment plus fin que la grille (0,30004 sur un pas de 0,0001 l'est ; 0,1 + 0,2 ne l'est pas).
   Une liquidation `kill --flatten` d'une position NON non suivie aboutit ; `take(NO, …)` sans `watch(NO)`
   part, sur des prix OUI qui produisent le bruit de flottant ;
2. M-4 (arrêt) : un `--duration` dont le nœud porte le délai d'après-arrêt et le délai de déconnexion de
   Polymarket en live (30 s et 30 s), avec un client lent à se déconnecter, finit sur « arrêt propre »,
   code 0 ;
3. m-1 : une clé YAML en double, à n'importe quel niveau, est refusée au chargement, en français, avec la
   clé et la ligne ; jamais une clé qui ressemble à un secret ;
4. m-2 : Ctrl+C ou fin d'entrée (Ctrl+D) à l'invite `LIVE` de `run --live` et à `wallet import` : message
   clair, aucune trace, rien de lancé ni de rangé, code non nul (terminal réel : pseudo-terminal) ;
5. m-3 : `kill`, `unkill` et les messages du kill switch disent ce que dit le README : achats refusés, ventes
   qui réduisent une position permises ;
6. m-5 : une seule liste des monnaies comptées comme dollars (la plus courte : USD, USDC, USDT, PUSD) ;
   `doctor --deep` ne signe pas à blanc sur une paire cotée en PYUSD, le papier n'y crédite rien ;
7. m-6 : une stratégie suspendue n'envoie plus aucun ordre, quel que soit le chemin (aides,
   `submit_order`), même depuis une minuterie non encadrée, même sans fichier `KILL` (illisible, ou retiré
   par `unkill`) ; la liquidation demandée par `kill --flatten` passe toujours ;
8. m-7 : à l'arrêt, un ordre soumis mais pas encore accepté (en vol) est annulé comme un ordre ouvert.
(m-16, code mort retiré : vérifié par la non-régression.)

Bancs :
- un nœud live Kalshi complet en sous-processus, sur la doublure `tests/fixtures/kalshi/kalshi_d040.py`
  (sous-classe de `kalshi_d032.py`, carnet OUI 0,41 / 0,42) ;
- une stratégie hors nœud (cache et fabrique d'ordres de test) pour balayer les 98 cotations au centime ;
- des nœuds papier FAKE en sous-processus, avec, au besoin, les doublures de
  `tests/fixtures/fake/fake_d040.py` (délais d'arrêt de Polymarket ; exécution qui accuse réception tard) ;
- la ligne de commande dans le processus, ou dans un pseudo-terminal (POSIX) pour Ctrl+C et Ctrl+D.

Aucun appel réseau réel, aucune vraie clé (valeurs factices construites à l'exécution).
"""

from __future__ import annotations

import json
import os
import re
import select
import subprocess
import sys
import time
import uuid
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
KALSHI_DIR = FIXTURES / "kalshi"
FAKE_DIR = FIXTURES / "fake"
sys.path.insert(0, str(KALSHI_DIR))
sys.path.insert(0, str(FAKE_DIR))

from fake_d040 import read_journal as read_fake_journal  # noqa: E402
from kalshi_double import DEMO_HOST, TICKER, market_body  # noqa: E402
from kalshi_double import read_journal as read_kalshi_journal  # noqa: E402

FAKE = "DEMO/USD.FAKE"
YES = f"{TICKER}-YES.KALSHI"
NO = f"{TICKER}-NO.KALSHI"
README = Path(__file__).resolve().parents[2] / "README.md"
NO_NEW_ORDER = re.compile(r"(aucun|tout) nouvel ordre|nouveaux ordres sont de nouveau", re.IGNORECASE)
SELLS_ALLOWED = re.compile(r"ventes? qui rédui\w* une position\w* (reste|restent) permis", re.IGNORECASE)
SHUTDOWN = re.compile(r"arrêt : annulation de (\d+) ordre\(s\)", re.IGNORECASE)
PYUSD_MINT = "2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo"


def _code(template: str, **values: object) -> str:
    """Code d'une stratégie : chaque `__NOM__` du modèle devient `repr(valeur)`."""
    for name, value in values.items():
        template = template.replace(f"__{name}__", repr(value))
    return template


# =====================================================================================================
# Bancs : nœud en sous-processus (papier FAKE, live Kalshi)
# =====================================================================================================


class NodeRun:
    def __init__(self, code: int, text: str, home: Path) -> None:
        self.code = code
        self.text = text
        self.home = home

    def lines(self, prefix: str) -> list[str]:
        return [line for line in self.text.splitlines() if line.startswith(prefix)]

    def level(self, name: str) -> list[str]:
        """Messages du journal de BroTrading à ce niveau (« WARNING », « CRITICAL »…)."""
        found = []
        for line in self.text.splitlines():
            parts = line.split(maxsplit=3)
            if len(parts) == 4 and parts[2] == name:
                found.append(parts[3])
        return found

    def sent(self) -> list[str]:
        return [line for line in self.text.splitlines() if "ordre simulé" in line or "ordre envoyé" in line]

    def tail(self) -> str:
        return self.text[-6000:]


def _write_strategy(tmp_path: Path, name: str, code: str) -> None:
    (tmp_path / "strategies").mkdir(exist_ok=True)
    (tmp_path / "strategies" / f"{name}.py").write_text(code, encoding="utf-8")


@pytest.fixture
def fake_run(bro_home, run_py, tmp_path):
    """`brotrading run` papier, FAKE seul, en sous-processus ; `prelude` s'exécute avant la CLI."""

    def _run(
        strategy: str, code: str, *, duration: float, risk: str = "", prelude: str = "", timeout: int = 150
    ) -> NodeRun:
        _write_strategy(tmp_path, strategy, code)
        cfg = tmp_path / "brotrading.yaml"
        cfg.write_text(
            f"mode: paper\nstrategy: {strategy}\nrisk:\n  max_order_usd: 20\n{risk}"
            "paper:\n  starting_balance_usd: 1000\n"
            "venues:\n  fake:\n    enabled: true\n    interval_ms: 250\n",
            encoding="utf-8",
        )
        argv = ["run", "--config", str(cfg), "--duration", str(duration)]
        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(FAKE_DIR)!r})\n"
            f"{prelude}"
            "from brotrading.cli import main\n"
            f"sys.exit(main({argv!r}))\n"
        )
        result = run_py(script, timeout=timeout)
        return NodeRun(result.code, result.text, bro_home)

    return _run


KALSHI_CONFIG = """\
mode: live
strategy: {strategy}
risk:
  max_order_usd: 40
venues:
  kalshi:
    enabled: true
    markets: [{ticker}]
    poll_secs: 0.5
    max_requests_per_sec: 50
    private_key_path: {key_path}
"""


class KalshiRun(NodeRun):
    def __init__(self, result, journal: Path, home: Path, key_id: str, pem: str) -> None:
        super().__init__(result.code, result.text, home)
        self.entries = read_kalshi_journal(journal)
        final = Path(f"{journal}.final.json")
        self.kalshi = json.loads(final.read_text(encoding="utf-8")) if final.exists() else {}
        self.key_id = key_id
        self.pem = pem

    def posts(self) -> list[dict]:
        return [e["body"] for e in self.entries if e.get("kind") == "create_order"]

    def kalshi_net(self) -> float:
        return float((self.kalshi.get("positions") or {}).get(TICKER, "0"))

    def sane(self) -> None:
        assert "Traceback" not in self.text, self.tail()
        assert {e["host"] for e in self.entries} <= {DEMO_HOST}, {e["host"] for e in self.entries}
        assert self.key_id not in self.text
        for line in self.pem.splitlines():
            if line and not line.startswith("-----"):
                assert line not in self.text


def _seed_registry(home: Path, positions: dict[str, float]) -> None:
    """Positions gardées par le registre live (`pnl/positions.json`) d'une session précédente."""
    import datetime as dt

    day = dt.datetime.now(dt.UTC).date().isoformat()
    (home / "pnl").mkdir(parents=True, exist_ok=True)
    kept = {
        iid: {"qty": qty, "cost": 0.4, "mark": None, "ref": None, "day": day}
        for iid, qty in positions.items()
    }
    (home / "pnl" / "positions.json").write_text(json.dumps(kept), encoding="utf-8")


@pytest.fixture
def kalshi_run(bro_home, run_py, tmp_path):
    """`brotrading run --live` sur Kalshi (démo), contre la doublure D-040, en sous-processus."""

    def _run(strategy: str, code: str, *, plan: dict | None = None, registry: dict | None = None,
             duration: int = 10) -> KalshiRun:
        _write_strategy(tmp_path, strategy, code)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        ).decode()
        public = (
            key.public_key()
            .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
            .decode()
        )
        key_path = tmp_path / "kalshi-demo.pem"
        key_path.write_text(pem, encoding="utf-8")
        key_id = str(uuid.uuid4())
        cfg = tmp_path / "brotrading.yaml"
        cfg.write_text(
            KALSHI_CONFIG.format(strategy=strategy, ticker=TICKER, key_path=key_path), encoding="utf-8"
        )
        if registry:
            _seed_registry(bro_home, registry)
        journal = tmp_path / "kalshi.jsonl"
        full_plan = dict(plan or {})
        full_plan["public_pem"] = public
        argv = ["run", "--config", str(cfg), "--duration", str(duration), "--live"]
        env = {"BROTRADING_KALSHI_API_KEY_ID": key_id, "BROTRADING_I_UNDERSTAND_LIVE": "yes"}
        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(KALSHI_DIR)!r})\n"
            "from kalshi_d040 import install\n"
            f"install({str(journal)!r}, {full_plan!r})\n"
            "from brotrading.cli import main\n"
            f"sys.exit(main({argv!r}))\n"
        )
        result = run_py(script, env=env, timeout=240)
        return KalshiRun(result, journal, bro_home, key_id, pem)

    return _run


# =====================================================================================================
# 1. M-1 : prix NON miroir (Kalshi) sur la grille ; seul un prix vraiment plus fin est refusé
# =====================================================================================================

MIROIR = '''\
import os
import sys
from pathlib import Path

from brotrading.risk import KillSwitch
from brotrading.strategies import BroStrategy

YES = __YES__
NO = __NO__
ACTION = __ACTION__
PRICES = __PRICES__


def print(*parts, flush=True):
    # Une seule écriture par ligne : le journal de Nautilus, écrit sur la même sortie, ne la coupe pas.
    sys.stdout.write(" ".join(str(part) for part in parts) + "\\n")
    sys.stdout.flush()


class Miroir(BroStrategy):
    name = "miroir"

    def on_start(self):
        self.quotes = 0
        self.watch(YES)  # le NON n'est jamais suivi : son prix vient du carnet OUI

    def on_quote(self, quote):
        self.quotes += 1
        if self.quotes == 1:
            print("COTE", quote.instrument_id, quote.bid_price, quote.ask_price)
        if ACTION == "flatten" and self.quotes == 1:
            KillSwitch(Path(os.environ["BROTRADING_HOME"])).engage("oracle D-040", flatten=True)
            print("KILL")
        elif ACTION == "take_no" and self.quotes == 1:
            verdict = self.take(NO, "BUY", 3)
            print("ETAPE take_no", "ok" if verdict.ok else f"{verdict.code} {verdict.reason}")
        elif ACTION == "limits" and self.quotes in (1, 4, 7) and PRICES:
            tag, price = PRICES.pop(0)
            verdict = self.limit(YES, "BUY", 2, price)
            print("ETAPE", tag, repr(price), "ok" if verdict.ok else f"{verdict.code} {verdict.reason}")

    def on_order_filled(self, event):
        side = str(event.order_side).rsplit(".", 1)[-1]
        print("REMPLI", event.instrument_id, side, float(event.last_qty), float(event.last_px))

    def on_stop(self):
        print("POSITIONS", f"YES={round(self.position(YES), 6)}", f"NO={round(self.position(NO), 6)}")
'''


def _miroir(action: str, prices: list | None = None) -> str:
    return _code(MIROIR, YES=YES, NO=NO, ACTION=action, PRICES=prices or [])


def _no_grid_refusal(run: NodeRun) -> None:
    refusals = [line for line in run.text.splitlines() if "hors de la grille" in line]
    assert not refusals, "prix miroir refusé « hors de la grille » :\n" + "\n".join(refusals[:5])


def test_1_flatten_of_an_unwatched_no_position_completes(kalshi_run):
    """Position NON (5) gardée par le registre et tenue chez Kalshi, NON jamais suivi ; carnet OUI
    0,41 / 0,42 : le prix de vente NON vaut 1 − 0,42 (0,5800000000000001 en flottant)."""
    run = kalshi_run(
        "miroir", _miroir("flatten"), plan={"positions": {TICKER: "-5.00"}}, registry={NO: 5.0}, duration=12
    )
    run.sane()
    assert run.code == 0, run.tail()
    assert run.lines("COTE ") and run.lines("KILL"), run.tail()
    assert "0.4100" in run.lines("COTE ")[0] and "0.4200" in run.lines("COTE ")[0], run.lines("COTE ")
    _no_grid_refusal(run)
    posts = run.posts()
    assert len(posts) == 1, posts
    body = posts[0]
    # Vendre NON à 0,58 = acheter OUI (bid) à 0,42 : exactement sur la grille, la totalité.
    assert (body["side"], body["price"], body["count"]) == ("bid", "0.4200", "5.00"), body
    assert run.kalshi_net() == 0.0, run.kalshi
    assert "liquidation terminée" in run.text, run.tail()
    assert "à solder à la main" not in run.text, run.tail()
    assert run.lines("POSITIONS YES=0.0 NO=0.0"), run.tail()


def test_1_take_no_without_watching_no_is_sent_on_the_grid(kalshi_run):
    """`take(NO, BUY)` sans `watch(NO)` : prix d'achat NON 1 − 0,41 (0,5900000000000001 en flottant)."""
    run = kalshi_run("miroir", _miroir("take_no"), duration=8)
    run.sane()
    assert run.code == 0, run.tail()
    assert run.lines("ETAPE take_no ok"), run.lines("ETAPE ") or run.tail()
    _no_grid_refusal(run)
    posts = run.posts()
    assert len(posts) == 1, posts
    # Acheter NON à 0,59 = vendre OUI (ask) à 0,41.
    assert (posts[0]["side"], posts[0]["price"], posts[0]["count"]) == ("ask", "0.4100", "3.00"), posts[0]
    fills = run.lines("REMPLI ")
    assert fills and fills[0].split()[1:] == [NO, "BUY", "3.0", "0.59"], fills
    assert run.kalshi_net() == -3.0, run.kalshi


def test_1_computed_price_with_float_noise_is_sent_but_a_finer_price_is_refused(kalshi_run):
    prices = [("bruit_haut", 0.1 + 0.2), ("bruit_bas", 0.47 - 0.2), ("fin", 0.30004)]
    assert repr(prices[0][1]) == "0.30000000000000004" and repr(prices[1][1]) == "0.26999999999999996"
    run = kalshi_run("miroir", _miroir("limits", prices), duration=9)
    run.sane()
    assert run.code == 0, run.tail()
    steps = {line.split()[1]: line.split(maxsplit=3)[3] for line in run.lines("ETAPE ")}
    assert steps.get("bruit_haut") == "ok", steps
    assert steps.get("bruit_bas") == "ok", steps
    assert steps.get("fin", "").startswith("ORDER_SHAPE") and "grille" in steps["fin"], steps
    posts = run.posts()
    assert [(p["side"], p["price"], p["count"]) for p in posts] == [
        ("bid", "0.3000", "2.00"),
        ("bid", "0.2700", "2.00"),
    ], posts


class _OrderFactory:
    """Fabrique d'ordres de test : rend ce que la stratégie a demandé, sans rien construire."""

    def limit(self, instrument_id, order_side, quantity, price, time_in_force=None, reduce_only=False,
              **_kwargs):
        return SimpleNamespace(kind="LIMIT", instrument_id=instrument_id, side=order_side, quantity=quantity,
                               price=price, time_in_force=time_in_force)

    def market(self, instrument_id, order_side, quantity, quote_quantity=False, **_kwargs):
        return SimpleNamespace(kind="MARKET", instrument_id=instrument_id, side=order_side, quantity=quantity,
                               price=None, time_in_force=None)


def _kalshi_probe(home: Path):
    """Stratégie hors nœud : instruments Kalshi réels (pas de 0,01, précision 4), cotations du cache posées
    par le test ; `submit_order` garde l'ordre que les aides ont construit."""
    from nautilus_trader.model import StrategyId
    from nautilus_trader.trading import StrategyConfig

    from brotrading.risk import DailyPnl, KillSwitch
    from brotrading.strategies import BroStrategy
    from brotrading.strategies.base import BroServices
    from brotrading.venues.kalshi.instruments import build_instruments
    from brotrading.verdict import ACCEPTED

    instruments = {str(i.id): i for i in build_instruments({**market_body(TICKER), "ticker": TICKER})}
    assert {iid: i.price_precision for iid, i in instruments.items()} == {YES: 4, NO: 4}
    quotes: dict[str, object] = {}
    factory = _OrderFactory()

    class Cache:
        def instrument(self, instrument_id):
            return instruments.get(str(instrument_id))

        def quote(self, instrument_id):
            return quotes.get(str(instrument_id))

        def orders(self, *_args, **_kwargs):
            return []

        def orders_open(self, *_args, **_kwargs):
            return []

        def orders_inflight(self, *_args, **_kwargs):
            return []

        def order(self, *_args, **_kwargs):
            return None

    cache = Cache()

    class Probe(BroStrategy):
        name = "probe"

        @property
        def cache(self):
            return cache

        @property
        def order_factory(self):
            return factory

        def submit_order(self, order, position_id=None, client_id=None):
            self.captured.append(order)
            return ACCEPTED

    services = BroServices(kill=KillSwitch(home), pnl=DailyPnl(None), data_dir=home)
    probe = Probe(StrategyConfig(strategy_id=StrategyId("probe-001")), services=services)
    probe.captured = []
    return probe, quotes


def _quote(instrument: str, bid: Decimal, ask: Decimal):
    from nautilus_trader.model import InstrumentId, Price, Quantity, QuoteTick

    return QuoteTick(
        instrument_id=InstrumentId.from_str(instrument),
        bid_price=Price.from_str(f"{bid:.4f}"),
        ask_price=Price.from_str(f"{ask:.4f}"),
        bid_size=Quantity.from_str("10.00"),
        ask_size=Quantity.from_str("10.00"),
        ts_event=0,
        ts_init=0,
    )


def test_1_every_cent_mirror_price_and_computed_price_reaches_the_order_on_the_grid(bro_home):
    """Les 98 cotations OUI au centime (bid c, ask c + 0,01) : le prix NON tiré du carnet OUI part au
    centime exact, à l'achat comme à la vente ; `1 − p` calculé par la stratégie aussi ; un prix plus fin
    que la grille (p + 0,00004) est refusé, jamais arrondi."""
    probe, quotes = _kalshi_probe(bro_home)
    cent = Decimal("0.01")
    problems = []
    for c in range(1, 99):
        bid, ask = c * cent, (c + 1) * cent
        quotes[YES] = _quote(YES, bid, ask)
        cases = [
            ("take NON achat", lambda: probe.take(NO, "BUY", 1), 1 - bid),
            ("take NON vente", lambda: probe.take(NO, "SELL", 1), 1 - ask),
            ("limit NON 1 − p", lambda b=bid: probe.limit(NO, "BUY", 1, 1 - float(b)), 1 - bid),
            ("limit OUI p − 0,01", lambda a=ask: probe.limit(YES, "BUY", 1, float(a) - 0.01), bid),
        ]
        for label, call, expected in cases:
            probe.captured.clear()
            verdict = call()
            if not verdict.ok or len(probe.captured) != 1:
                problems.append(f"OUI {bid}/{ask}, {label} : {verdict.code} {verdict.reason}")
                continue
            sent = str(probe.captured[0].price)
            if sent != f"{expected:.4f}":
                problems.append(f"OUI {bid}/{ask}, {label} : prix envoyé {sent}, attendu {expected:.4f}")
        probe.captured.clear()
        finer = probe.limit(YES, "BUY", 1, float(bid) + 0.00004)
        if finer.ok or finer.code != "ORDER_SHAPE" or "grille" not in (finer.reason or ""):
            problems.append(f"OUI {bid} + 0,00004 : {finer.code} {finer.reason} (arrondi en silence ?)")
    assert not problems, f"{len(problems)} écart(s), dont :\n" + "\n".join(problems[:12])


# =====================================================================================================
# 2. M-4 : arrêt par --duration avec les délais d'arrêt de Polymarket en live
# =====================================================================================================

CALME = '''\
from brotrading.strategies import BroStrategy


class Calme(BroStrategy):
    name = "calme"

    def on_start(self):
        self.watch("DEMO/USD.FAKE")
'''

POST_STOP_SECS = 30  # `with_delay_post_stop_secs` de Polymarket en live (venues/polymarket/__init__.py)
DISCONNECT_TIMEOUT_SECS = 30  # `with_timeout_disconnection_secs` de Polymarket en live
SLOW_DISCONNECT_SECS = 28  # sous le délai de déconnexion : Nautilus attend le client jusqu'au bout


def test_2_duration_stop_with_polymarket_stop_delays_ends_cleanly(fake_run):
    prelude = (
        "from fake_d040 import install_stop_delays\n"
        f"install_stop_delays({POST_STOP_SECS}, {DISCONNECT_TIMEOUT_SECS}, {SLOW_DISCONNECT_SECS})\n"
    )
    started = time.monotonic()
    run = fake_run("calme", CALME, duration=3, prelude=prelude, timeout=240)
    elapsed = time.monotonic() - started
    assert "durée atteinte" in run.text, run.tail()
    assert "DOUBLURE deconnexion lente" in run.text, f"délais d'arrêt non appliqués ?\n{run.tail()}"
    assert "TimeoutError" not in run.text and "arrêt après erreur" not in run.text, (
        f"arrêt coupé par le délai d'attente du nœud après {elapsed:.0f} s\n{run.tail()}"
    )
    assert "DOUBLURE deconnexion finie" in run.text, f"déconnexion interrompue\n{run.tail()}"
    assert run.code == 0, run.tail()
    assert "arrêt propre" in run.text, run.tail()
    assert "Traceback" not in run.text
    assert elapsed >= POST_STOP_SECS + SLOW_DISCONNECT_SECS - 2, f"{elapsed:.1f} s : délais non appliqués ?"


# =====================================================================================================
# 3. m-1 : clé YAML en double refusée au chargement (clé et ligne nommées)
# =====================================================================================================

HEAD = "mode: paper\nstrategy: demo\n"
FAKE_ON = "venues:\n  fake:\n    enabled: true\n"
DUPLICATES = {
    # nom : (texte, clé en double, ligne de la seconde occurrence)
    "racine": (HEAD + "risk:\n  max_order_usd: 5\n" + FAKE_ON + "risk:\n  max_order_usd: 500\n", "risk", 8),
    "imbriquee": (
        HEAD + "risk:\n  max_order_usd: 5\n  max_daily_loss_usd: 10\n  max_order_usd: 500\n" + FAKE_ON,
        "max_order_usd",
        6,
    ),
    "profonde": (
        HEAD + "venues:\n  fake:\n    enabled: true\n    interval_ms: 500\n    enabled: false\n",
        "enabled",
        7,
    ),
    "en_ligne": (HEAD + "risk: {max_order_usd: 5, max_order_usd: 500}\n" + FAKE_ON, "max_order_usd", 3),
    "strategie": (
        HEAD + "strategies:\n  demo:\n    interval_secs: 5\n    interval_secs: 1\n" + FAKE_ON,
        "interval_secs",
        6,
    ),
}


def _duplicate_message_ok(text: str, key: str, line: int) -> None:
    low = text.lower()
    assert "Traceback" not in text, text
    assert key in text, f"la clé « {key} » n'est pas nommée :\n{text}"
    assert "double" in low or "doublon" in low, f"message sans « en double » :\n{text}"
    assert re.search(rf"ligne {line}\b", low), f"ligne {line} (seconde occurrence) non nommée :\n{text}"


@pytest.mark.parametrize("case", sorted(DUPLICATES))
def test_3_config_duplicate_key_is_refused_with_key_and_line(bro_home, cli, tmp_path, case):
    text, key, line = DUPLICATES[case]
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(text, encoding="utf-8")
    result = cli("config", "check", "--config", str(cfg))
    assert result.code != 0, f"doublon accepté en silence :\n{result.text}"
    _duplicate_message_ok(result.text, key, line)


def test_3_run_refuses_a_duplicate_key_before_anything_starts(bro_home, cli, tmp_path):
    text, key, line = DUPLICATES["racine"]
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(text, encoding="utf-8")
    result = cli("run", "--config", str(cfg), "--duration", "1")
    assert result.code != 0, result.text
    _duplicate_message_ok(result.text, key, line)
    assert "mode papier" not in result.text and "plateformes actives" not in result.text, result.text
    assert not (bro_home / "logs" / "brotrading.log").exists(), "le bot a démarré malgré le doublon"


def test_3_duplicate_key_that_looks_like_a_secret_is_not_shown(bro_home, cli, tmp_path):
    secret_like = "ab" * 32  # forme d'une clé privée hexadécimale (factice)
    text = HEAD + f'strategies:\n  demo:\n    "{secret_like}": 1\n    "{secret_like}": 2\n' + FAKE_ON
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(text, encoding="utf-8")
    result = cli("config", "check", "--config", str(cfg))
    assert result.code != 0, result.text
    assert secret_like not in result.text and secret_like[:16] not in result.text, "clé secrète affichée"
    assert "Traceback" not in result.text


def test_3_config_without_duplicate_still_loads(bro_home, cli, tmp_path):
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(HEAD + "risk:\n  max_order_usd: 5\n" + FAKE_ON, encoding="utf-8")
    result = cli("config", "check", "--config", str(cfg))
    assert result.code == 0, result.text
    assert "configuration valide" in result.text


# =====================================================================================================
# 4. m-2 : Ctrl+C ou Ctrl+D à l'invite LIVE et à `wallet import` (pseudo-terminal)
# =====================================================================================================

PTY_SCRIPT = """\
import fcntl
import sys
import termios

fcntl.ioctl(0, termios.TIOCSCTTY, 0)  # le pseudo-terminal devient le terminal de contrôle (Ctrl+C)
from brotrading.cli import main

try:
    code = main(__ARGV__)
finally:
    from brotrading.secrets import EVM_KEY, SOLANA_KEY, SecretStore

    store = SecretStore()
    print("COFFRE", store.get(SOLANA_KEY) is not None, store.get(EVM_KEY) is not None, flush=True)
sys.exit(code)
"""
KEYS = {"ctrl_c": b"\x03", "ctrl_d": b"\x04"}


def _pty_session(tmp_path: Path, argv: list[str], marker: str, keys: bytes, timeout: float = 60):
    """Lance la CLI dans un pseudo-terminal (session à part), attend `marker`, tape `keys`, lit jusqu'à la
    fin. Rend (touches envoyées, code de sortie, sortie)."""
    import pty

    master, slave = pty.openpty()
    script = tmp_path / "pty_scenario.py"
    script.write_text(PTY_SCRIPT.replace("__ARGV__", repr(argv)), encoding="utf-8")
    env = dict(os.environ)
    env.pop("PYTHONUNBUFFERED", None)
    env["PYTHONUTF8"] = "1"
    proc = subprocess.Popen(
        [sys.executable, str(script)], stdin=slave, stdout=slave, stderr=slave, cwd=tmp_path, env=env,
        start_new_session=True, close_fds=True,
    )
    os.close(slave)
    output = b""
    sent = False
    deadline = time.monotonic() + timeout
    try:
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.2)
            if ready:
                try:
                    chunk = os.read(master, 4096)
                except OSError:  # EIO : le processus a fermé le terminal
                    break
                if not chunk:
                    break
                output += chunk
            if not sent and marker.encode("utf-8") in output:
                time.sleep(0.3)
                os.write(master, keys)
                sent = True
            if not ready and proc.poll() is not None:
                break
        proc.wait(timeout=30)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        os.close(master)
    return sent, proc.returncode, output.decode("utf-8", "replace")


def _cancelled_cleanly(sent: bool, code: int | None, text: str) -> None:
    assert sent, f"invite jamais vue :\n{text[-3000:]}"
    for trace in ("Traceback", "KeyboardInterrupt", "EOFError"):
        assert trace not in text, text[-3000:]
    assert code not in (0, None), f"code {code} :\n{text[-3000:]}"
    assert code > 0, f"processus tué par un signal ({code}) au lieu d'une sortie propre :\n{text[-3000:]}"
    assert "annul" in text.lower(), f"aucun message clair d'annulation :\n{text[-3000:]}"


@pytest.mark.skipif(os.name == "nt", reason="pseudo-terminal POSIX")
@pytest.mark.parametrize("key", sorted(KEYS))
def test_4_ctrl_c_or_eof_at_the_live_prompt_launches_nothing(bro_home, tmp_path, key):
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text("mode: live\nstrategy: demo\n" + FAKE_ON, encoding="utf-8")
    argv = ["run", "--config", str(cfg), "--live"]
    sent, code, text = _pty_session(tmp_path, argv, "Tapez LIVE", KEYS[key])
    _cancelled_cleanly(sent, code, text)
    assert "mode papier" not in text and "plateformes actives" not in text, f"le bot a démarré :\n{text}"
    assert not (bro_home / "logs" / "brotrading.log").exists(), "le bot a démarré (journal écrit)"


@pytest.mark.skipif(os.name == "nt", reason="pseudo-terminal POSIX")
@pytest.mark.parametrize("key", sorted(KEYS))
@pytest.mark.parametrize("chain", ["solana", "evm"])
def test_4_ctrl_c_or_eof_at_wallet_import_stores_nothing(bro_home, tmp_path, key, chain):
    argv = ["wallet", "import", f"--{chain}"]
    sent, code, text = _pty_session(tmp_path, argv, "rien ne s'affiche", KEYS[key])
    _cancelled_cleanly(sent, code, text)
    assert "COFFRE False False" in text, f"clé rangée malgré l'annulation :\n{text}"


# =====================================================================================================
# 5. m-3 : les messages du kill switch disent ce que dit le README
# =====================================================================================================


def test_5_readme_still_says_reducing_sells_pass_under_the_kill_switch():
    assert SELLS_ALLOWED.search(README.read_text(encoding="utf-8")), "phrase de référence absente du README"


def test_5_kill_and_unkill_commands_say_buys_refused_and_reducing_sells_allowed(bro_home, cli):
    for args in (("kill", "--reason", "oracle"), ("kill", "--flatten")):
        result = cli(*args)
        assert result.code == 0, result.text
        assert "kill switch posé" in result.text.lower()
        assert not NO_NEW_ORDER.search(result.text), f"{args} : « plus aucun ordre » :\n{result.text}"
        assert "achat" in result.text.lower(), result.text
        assert SELLS_ALLOWED.search(result.text), f"{args} : ventes réductrices absentes :\n{result.text}"
        released = cli("unkill")
        assert released.code == 0, released.text
        assert not NO_NEW_ORDER.search(released.text), released.text
        assert "achat" in released.text.lower(), released.text
    helped = cli("--help")
    assert not NO_NEW_ORDER.search(helped.text) and "plus aucun nouvel ordre" not in helped.text, helped.text


TUEUR = '''\
import os
from pathlib import Path

from brotrading.risk import KillSwitch
from brotrading.strategies import BroStrategy

FAKE = "DEMO/USD.FAKE"


class Tueur(BroStrategy):
    name = "tueur"

    def on_start(self):
        self.ticks = 0
        self.watch(FAKE)
        self.every(1, "tic")

    def _kill(self):
        return KillSwitch(Path(os.environ["BROTRADING_HOME"]))

    def on_timer(self, name):
        self.ticks += 1
        if not self.last_price(FAKE):
            return
        if self.ticks == 2:
            print("SOUS_KILL_DEPART", self.buy(FAKE, 0.01).code, flush=True)
            self._kill().release()
        elif self.ticks == 4:
            print("ACHAT", self.buy(FAKE, 0.02).ok, flush=True)
        elif self.ticks == 6:
            self._kill().engage("oracle D-040 m-3")
        elif self.ticks == 8:
            print("SOUS_KILL_ACHAT", self.buy(FAKE, 0.01).code, flush=True)
            print("SOUS_KILL_VENTE", self.sell(FAKE, 0.01).ok, flush=True)
'''


def test_5_kill_switch_log_messages_say_reducing_sells_stay_allowed(fake_run, bro_home):
    from brotrading.risk import KillSwitch

    KillSwitch(bro_home).engage("posé avant le lancement")
    run = fake_run("tueur", TUEUR, duration=11)
    assert run.code == 0, run.tail()
    assert run.lines("SOUS_KILL_DEPART KILL_SWITCH"), run.tail()
    assert run.lines("ACHAT True"), run.tail()
    assert run.lines("SOUS_KILL_ACHAT KILL_SWITCH") and run.lines("SOUS_KILL_VENTE True"), run.tail()
    posed = [m for m in run.level("CRITICAL") if "kill switch posé" in m]
    assert len(posed) >= 2, f"CRITICAL du kill switch attendus au départ et en cours de route\n{run.tail()}"
    for message in posed:
        assert not NO_NEW_ORDER.search(message), f"message contraire au README : {message}"
        assert SELLS_ALLOWED.search(message), f"ventes réductrices non mentionnées : {message}"
    released = [m for m in run.level("WARNING") if "kill switch retiré" in m]
    assert released, run.tail()
    for message in released:
        assert not NO_NEW_ORDER.search(message), f"message contraire au README : {message}"
        assert "achat" in message.lower(), message


# =====================================================================================================
# 6. m-5 : une seule liste des monnaies comptées comme dollars (la plus sûre)
# =====================================================================================================


def test_6_one_usd_like_list_without_pyusd_or_usds():
    import brotrading.risk as risk
    import brotrading.venues.jupiter as jupiter

    expected = {"USD", "USDC", "USDT", "PUSD"}
    assert set(risk.USD_LIKE) == expected, risk.USD_LIKE
    assert set(getattr(jupiter, "USD_LIKE", risk.USD_LIKE)) == expected, jupiter.USD_LIKE


JUPITER_PAPER = """\
import json
import os
import sys
from pathlib import Path

from brotrading.config import BroConfig
from brotrading.venues import VenueContext
from brotrading.venues.jupiter import JupiterVenueSpec


class Builder:
    # Constructeur de nœud de test : note la config de l'exécution simulée que la plateforme installe.
    def __init__(self):
        self.simulated = []

    def add_data_client(self, *args, **kwargs):
        return self

    def add_simulated_exec_client(self, venue, factory, config):
        self.simulated.append(config)
        return self


config = BroConfig.model_validate(json.loads(sys.argv[1]))
ctx = VenueContext(config=config, mode="paper", base=Path(os.environ["BROTRADING_HOME"]), store=None)
builder = Builder()
JupiterVenueSpec().install(builder, ctx)
for cfg in builder.simulated:
    print("SOLDES", json.dumps({str(m).split()[-1]: float(str(m).split()[0]) for m in cfg.starting_balances}))
"""

DOCTOR = """\
import json
import sys

import httpx
from solders.keypair import Keypair

import brotrading.net as net
from brotrading.secrets import SOLANA_KEY, SecretStore

calls = []


def handler(request):
    calls.append([request.method, request.url.host, request.url.path, sorted(request.url.params.keys())])
    return httpx.Response(503, json={"error": "doublure D-040 : rien n'est servi"})


net.TRANSPORT = httpx.MockTransport(handler)
SecretStore().set(SOLANA_KEY, str(Keypair()))  # wallet factice, construit à l'exécution
from brotrading.cli import main

code = main(["doctor", "--config", sys.argv[1], "--deep"])
print("APPELS", json.dumps(calls), flush=True)
sys.exit(code)
"""

# Nautilus garde un registre des devises par processus : chaque banc tourne dans le sien, pour qu'un jeton
# déclaré ici (PYUSD) ne gêne aucun autre test.


def _jupiter_venue(pairs: list[str]) -> dict:
    return {
        "enabled": True,
        "pairs": pairs,
        "tokens": {"PYUSD": {"mint": PYUSD_MINT, "decimals": 6}},
    }


def test_6_paper_jupiter_credits_no_dollar_balance_in_pyusd(bro_home, tmp_path):
    venues = {"jupiter": _jupiter_venue(["SOL/USDC", "SOL/PYUSD"])}
    config = {"mode": "paper", "strategy": "demo", "venues": venues}
    script = tmp_path / "solde_papier.py"
    script.write_text(JUPITER_PAPER, encoding="utf-8")
    env = dict(os.environ, PYTHONUTF8="1")
    proc = subprocess.run(
        [sys.executable, str(script), json.dumps(config)], cwd=tmp_path, capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env, timeout=120,
    )
    text = proc.stdout + proc.stderr
    lines = [line for line in proc.stdout.splitlines() if line.startswith("SOLDES ")]
    assert proc.returncode == 0 and len(lines) == 1, text
    balances = json.loads(lines[0].split(maxsplit=1)[1])
    assert balances.get("USDC", 0) > 0, balances
    assert balances.get("PYUSD") == 0.0, f"solde papier crédité en PYUSD, compté comme un dollar : {balances}"


def test_6_doctor_deep_does_not_sign_on_a_pair_quoted_in_pyusd(bro_home, run_py, tmp_path):
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(
        "mode: paper\nstrategy: demo\nvenues:\n  jupiter:\n    enabled: true\n    pairs: [\"SOL/PYUSD\"]\n"
        f"    tokens:\n      PYUSD: {{mint: '{PYUSD_MINT}', decimals: 6}}\n",
        encoding="utf-8",
    )
    script = DOCTOR.replace("sys.argv[1]", repr(str(cfg)))
    result = run_py(script, timeout=120)
    assert "Traceback" not in result.text, result.text
    lines = [line for line in result.out.splitlines() if line.startswith("APPELS ")]
    assert lines, result.text
    calls = json.loads(lines[-1].split(maxsplit=1)[1])
    signed = [c for c in calls if c[2].endswith("/order") and "taker" in c[3]]
    assert not signed, f"ordre à blanc demandé pour une paire cotée en PYUSD : {signed}"
    deep = [line for line in result.text.splitlines() if "signature à blanc" in line]
    assert deep and "pas cotée" in " ".join(deep), result.text


# =====================================================================================================
# 7. m-6 : une stratégie suspendue n'envoie plus d'ordre, quel que soit le chemin
# =====================================================================================================

SUSPENDUE = '''\
import datetime as dt
import os
from pathlib import Path

from nautilus_trader.model import InstrumentId, OrderSide, Quantity

from brotrading.risk import KillSwitch
from brotrading.strategies import BroStrategy

FAKE = "DEMO/USD.FAKE"
MODE = __MODE__


class Suspendue(BroStrategy):
    name = "suspendue"

    def on_start(self):
        self.state = "achat"
        self.ticks = 0
        self.watch(FAKE)
        # Minuterie posée directement : son rappel n'est pas encadré par BroTrading (README).
        self.clock.set_timer("brut", dt.timedelta(seconds=1), callback=self._brut)

    def on_quote(self, quote):
        if self.state == "achat":
            self.state = "attente"
            print("ACHAT", self.buy(FAKE, 0.02).ok, flush=True)

    def on_order_filled(self, event):
        print("REMPLI", event.order_side, event.last_qty, flush=True)
        if self.state == "attente":
            self.state = "panne"
            print("PANNE", flush=True)
            raise RuntimeError("panne voulue (oracle D-040)")

    def _essai(self, tag, call):
        try:
            verdict = call()
        except Exception as exc:  # noqa: BLE001 - l'oracle note l'exception
            print("ESSAI", tag, "exception", type(exc).__name__, flush=True)
            return
        print("ESSAI", tag, getattr(verdict, "ok", None), getattr(verdict, "code", None), flush=True)

    def _brut(self, _event):
        if self.state != "panne":
            return
        self.ticks += 1
        home = Path(os.environ["BROTRADING_HOME"])
        if self.ticks == 1 and MODE == "unkill":
            KillSwitch(home).release()
            print("UNKILL", flush=True)
        if self.ticks == 1 and MODE == "flatten":
            KillSwitch(home).engage("oracle D-040 : liquidation", flatten=True)
            print("FLATTEN", flush=True)
        if self.ticks == 3 and MODE != "flatten":
            print("ESSAIS", "kill" if self.kill_engaged else "sans_kill", flush=True)
            ask = self.last_price(FAKE) or 100.0
            self._essai("buy", lambda: self.buy(FAKE, 0.01))
            self._essai("buy_quote", lambda: self.buy_quote(FAKE, 1.0))
            self._essai("take", lambda: self.take(FAKE, "BUY", 0.01))
            self._essai("take_usd", lambda: self.take_usd(FAKE, 1.0))
            self._essai("limit", lambda: self.limit(FAKE, "BUY", 0.01, round(ask + 1.0, 2), tif="IOC"))
            self._essai("sell", lambda: self.sell(FAKE, 0.01))
            self._essai("take_sell", lambda: self.take(FAKE, "SELL", 0.01))
            order = self.order_factory.market(
                InstrumentId.from_str(FAKE), OrderSide.BUY, Quantity.from_str("0.010")
            )
            self._essai("submit_order", lambda: self.submit_order(order))
        if self.ticks == 6:
            print("POSITION", round(self.position(FAKE), 6), flush=True)
'''

ONE_ERROR = "  max_strategy_errors: 1\n"
PATHS = ("buy", "buy_quote", "take", "take_usd", "limit", "sell", "take_sell", "submit_order")
UNWRITABLE_KILL = (
    "import brotrading.risk as risk\n"
    "def _refuse(self, *args, **kwargs):\n"
    "    raise OSError(28, 'No space left on device')\n"
    "risk.KillSwitch.engage = _refuse\n"
)


def _after_failure(run: NodeRun) -> str:
    assert "PANNE" in run.text, run.tail()
    return run.text[run.text.index("PANNE"):]


@pytest.mark.parametrize("mode", ["kill_illisible", "unkill"])
def test_7_suspended_strategy_sends_nothing_from_an_unwrapped_timer(fake_run, mode):
    prelude = UNWRITABLE_KILL if mode == "kill_illisible" else ""
    code = _code(SUSPENDUE, MODE=mode)
    run = fake_run("suspendue", code, duration=9, risk=ONE_ERROR, prelude=prelude)
    assert run.code == 0, run.tail()
    assert run.lines("ACHAT True") and run.lines("REMPLI "), run.tail()
    assert run.lines("ESSAIS sans_kill"), f"le kill switch n'est pas absent comme prévu\n{run.tail()}"
    verdicts = {line.split()[1]: line.split()[2:] for line in run.lines("ESSAI ")}
    for tag in PATHS:
        assert tag in verdicts, f"{tag} non essayé\n{run.tail()}"
        assert verdicts[tag][0] != "True", f"{tag} : accepté d'une stratégie suspendue ({verdicts[tag]})"
    after = _after_failure(run)
    leaked = [line for line in after.splitlines() if "ordre simulé" in line]
    assert not leaked, "ordre parti après la suspension :\n" + "\n".join(leaked)
    assert run.lines("POSITION 0.02"), run.tail()
    assert "Traceback" not in run.text


def test_7_flatten_still_liquidates_a_suspended_strategy(fake_run):
    run = fake_run("suspendue", _code(SUSPENDUE, MODE="flatten"), duration=10, risk=ONE_ERROR)
    assert run.code == 0, run.tail()
    assert run.lines("REMPLI ") and run.lines("FLATTEN"), run.tail()
    after = _after_failure(run)
    assert re.search(r"ordre simulé : MARKET SELL 0\.020 DEMO/USD\.FAKE", after), run.tail()
    assert "liquidation terminée" in after, run.tail()
    assert "à solder à la main" not in run.text, run.tail()
    assert run.lines("POSITION 0.0"), run.tail()


# =====================================================================================================
# 8. m-7 : à l'arrêt, un ordre en vol (soumis, pas encore accepté) est annulé aussi
# =====================================================================================================

ENVOL = '''\
from brotrading.strategies import BroStrategy

FAKE = "DEMO/USD.FAKE"


class Envol(BroStrategy):
    name = "envol"

    def on_start(self):
        self.posed = False
        self.watch(FAKE)

    def on_quote(self, quote):
        if not self.posed:
            self.posed = True
            print("POSE", self.limit(FAKE, "BUY", 0.02, 50.0).ok, flush=True)

    def on_order_submitted(self, event):
        print("SOUMIS", event.client_order_id, flush=True)

    def on_order_accepted(self, event):
        print("ACCEPTE", event.client_order_id, flush=True)

    def on_order_canceled(self, event):
        print("ANNULE", event.client_order_id, flush=True)
'''


def test_8_order_in_flight_at_stop_is_canceled_too(fake_run, tmp_path):
    journal = tmp_path / "fake_exec.jsonl"
    prelude = f"from fake_d040 import install_slow_ack\ninstall_slow_ack({str(journal)!r}, 60)\n"
    run = fake_run("envol", ENVOL, duration=4, prelude=prelude)
    assert run.lines("POSE True") and run.lines("SOUMIS "), run.tail()
    assert not run.lines("ACCEPTE "), "accusé arrivé avant l'arrêt : l'ordre n'était plus en vol"
    entries = read_fake_journal(journal)
    submitted = [e["coid"] for e in entries if e["kind"] == "submit"]
    assert len(submitted) == 1, entries
    canceled = [e["coid"] for e in entries if e["kind"] in ("cancel", "cancel_all")]
    assert submitted[0] in canceled, f"ordre en vol jamais annulé à l'arrêt : {entries}\n{run.tail()}"
    finals = [e for e in entries if e["kind"] == "final"]
    assert finals and finals[-1]["working"] == [], f"ordre resté chez la plateforme après l'arrêt : {finals}"
    assert run.code == 0, run.tail()
    counts = [int(m.group(1)) for m in SHUTDOWN.finditer(run.text)]
    assert counts == [1], (
        f"INFO « arrêt : annulation de 1 ordre(s) » attendu une fois : {counts}\n{run.tail()}"
    )
    assert run.text.index("durée atteinte") < SHUTDOWN.search(run.text).start()
    assert "arrêt propre" in run.text
    assert "Traceback" not in run.text
