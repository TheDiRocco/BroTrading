"""D-032 : renfort tiré de la relecture indépendante du lot 5 (Kalshi).

Constats couverts :
- M1 (issue ambiguë, D-026 corrigée par D-024) : rien n'est parti (échec de connexion, signature
  impossible) = rejet net immédiat ; a pu partir (délai, 5xx, accusé illisible ou d'un autre ordre) =
  recherche par `client_order_id` (pagination ou `min_ts`) pendant au moins 30 s, créneau et trace
  gardés : trouvé = suivi, sans second ordre ; jamais visible = statut inconnu (kill switch, CRITICAL) ;
- M2 : 409 et 404 relus : trouvé = suivi ; absent de deux lectures = rejet net, « HTTP 409 » gardé ;
- M3 : liquidation, une tranche par plateforme et par tour, en tournant ; un IOC de liquidation annulé
  sans fill compte comme un échec ; deux positions dont la première est sans contrepartie ;
- M4 : (a) à l'arrêt, ordres au repos annulés (DELETE confirmé par lecture) et dernier suivi, sinon WARN ;
  (b) position Kalshi comparée au registre au démarrage : CRITICAL, achats refusés sur ce marché ;
  (c) l'adaptateur refuse une vente au-delà de la position Kalshi (nette des ventes en vol et au repos)
  et un achat du côté opposé, même sous kill switch ;
- mineurs m1 à m4, m6 à m8, m11, m12 (m3 : positions illisibles seulement, voir le test) ; papier ≠ live
  (prix hors grille refusé, WARN au démarrage) ;
- oracles des mutants survivants de la relecture : M07, M13, M14, M15, M20, M21, M24, M25, M26, M30, M32.

Deux bancs :
- un nœud live (ou papier) complet en sous-processus, sur la doublure dérivée `kalshi_d032.py` ;
- un adaptateur d'exécution sans nœud (vrai client HTTP sur la même doublure, événements Nautilus
  enregistrés), pour m1, m4 et la signature impossible.

Doublure : `tests/fixtures/kalshi/kalshi_d032.py`, sous-classe de la doublure gelée (inchangée).
Aucun appel réseau réel, aucune vraie clé.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import sys
import time
import uuid
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "kalshi"
sys.path.insert(0, str(FIXTURES))

from kalshi_d032 import KalshiDoubleD032  # noqa: E402
from kalshi_double import DEMO_HOST, OTHER, PROD_HOST, TICKER, read_journal  # noqa: E402

YES = f"{TICKER}-YES.KALSHI"
NO = f"{TICKER}-NO.KALSHI"
OTHER_YES = f"{OTHER}-YES.KALSHI"
BUSY = "déjà en cours"
FLATTEN_MAX_FAILURES = 3  # D-024 : trois rejets de suite arrêtent la liquidation d'un instrument
RESOLVE_WINDOW_SECS = 30  # D-032 M1 : recherche, créneau et trace gardés au moins 30 s
# Identifiant d'ordre Nautilus laissé par une session précédente du même bot (trader BROTRADING-001).
BOT_COID = "O-20261202-235959-001-001-7"

CONFIG = """\
mode: {mode}
strategy: renfort
log_level: {log_level}
risk:
  max_order_usd: 40
venues:
  kalshi:
    enabled: true
    markets: [{markets}]
    poll_secs: 0.5
    max_requests_per_sec: 50
{key_line}"""

RENFORT_STRATEGY = """\
import os
import sys
from pathlib import Path

from nautilus_trader.model import InstrumentId, OrderSide, Price, Quantity, TimeInForce
from nautilus_trader.trading import Strategy

from brotrading.risk import KillSwitch
from brotrading.strategies import BroStrategy

STEPS = __STEPS__
IIDS = __IIDS__
TIFS = {"GTC": TimeInForce.GTC, "IOC": TimeInForce.IOC}


def print(*parts, flush=True):
    # Une seule écriture par ligne : le journal de Nautilus, écrit sur la même sortie, ne la coupe pas.
    sys.stdout.write(" ".join(str(part) for part in parts) + "\\n")
    sys.stdout.flush()


class Renfort(BroStrategy):
    name = "renfort"

    def on_start(self):
        self._i = -1
        self._ticks = 0
        self._clock_ticks = 0
        self._step_of = {}
        self._advanced = set()
        self._started = False
        for iid in IIDS.values():
            self.watch(iid)
        self.every(1, "tic")

    def _begin(self):
        if not self._started:
            self._started = True
            self._next()

    def on_quote(self, quote):
        self._begin()

    def on_timer(self, name):
        self._clock_ticks += 1
        if self._clock_ticks >= 4:
            self._begin()
        if 0 <= self._i < len(STEPS) and STEPS[self._i][0] == "wait":
            self._ticks += 1
            if self._ticks >= STEPS[self._i][1]:
                self._advance(self._i)

    def _tag(self):
        orders = list(self.cache.orders())
        if orders:
            newest = max(orders, key=lambda o: o.ts_init)
            self._step_of.setdefault(str(newest.client_order_id), self._i)

    def _advance(self, step):
        if step is not None and step == self._i and step not in self._advanced:
            self._advanced.add(step)
            self._next()

    def _raw(self, iid, side, qty, price, tif):
        order = self.order_factory.limit(
            InstrumentId.from_str(iid),
            OrderSide.SELL if side == "SELL" else OrderSide.BUY,
            Quantity.from_str(str(qty)),
            Price.from_str(f"{price:.4f}"),
            time_in_force=TIFS[tif],
        )
        self._step_of[str(order.client_order_id)] = self._i
        Strategy.submit_order(self, order)  # chemin direct : ni règles ni RiskGuard de BroTrading (O-074)

    def _next(self):
        self._i += 1
        while self._i < len(STEPS):
            step = STEPS[self._i]
            kind = step[0]
            if kind == "wait":
                self._ticks = 0
                print("ETAPE", self._i, "wait", flush=True)
                return
            if kind == "kill":
                KillSwitch(Path(os.environ["BROTRADING_HOME"])).engage("oracle D-032", flatten=step[1])
                print("ETAPE", self._i, "kill", flush=True)
                self._i += 1
                continue
            if kind == "cancel":
                orders = list(self.cache.orders_open())
                print("ETAPE", self._i, "cancel", len(orders), flush=True)
                for order in orders:
                    self._step_of[str(order.client_order_id)] = self._i
                    self.cancel_order(order)
                if orders:
                    return
                self._i += 1
                continue
            which, side, qty = step[1], step[2], step[3]
            iid = IIDS[which]
            if kind == "raw":
                print("ETAPE", self._i, "raw", which, side, qty, "envoye", flush=True)
                self._raw(iid, side, qty, step[4], step[5])
                return
            if kind == "take":
                verdict = self.take(iid, side, qty)
            else:
                verdict = self.limit(iid, side, qty, step[4], step[5] if len(step) > 5 else "GTC")
            outcome = "ok" if verdict.ok else f"{verdict.code} {verdict.reason}"
            print("ETAPE", self._i, kind, which, side, qty, outcome, flush=True)
            if verdict.ok:
                self._tag()
                return
            self._i += 1
        print("FIN", *[round(self.position(iid), 6) for iid in IIDS.values()], flush=True)

    def _step(self, event):
        return self._step_of.get(str(event.client_order_id))

    def _resting_kind(self, step):
        if step is None or step >= len(STEPS):
            return False
        kind = STEPS[step][0]
        if kind == "limit":
            return (STEPS[step][5] if len(STEPS[step]) > 5 else "GTC") == "GTC"
        return kind == "raw" and STEPS[step][5] == "GTC"

    def on_order_accepted(self, event):
        step = self._step(event)
        if self._resting_kind(step):
            self._advance(step)

    def on_order_filled(self, event):
        step = self._step(event)
        print("REMPLI", step, event.instrument_id, event.order_side, float(event.last_qty),
              float(event.last_px), event.commission, flush=True)
        order = self.cache.order(event.client_order_id)
        if order is not None and order.is_closed:
            self._advance(step)

    def on_order_canceled(self, event):
        print("ANNULE", self._step(event), event.instrument_id, flush=True)
        self._advance(self._step(event))

    def on_order_cancel_rejected(self, event):
        print("ANNUL_REFUSEE", self._step(event), event.reason, flush=True)
        self._advance(self._step(event))

    def on_order_rejected(self, event):
        print("REJETE", self._step(event), event.reason, flush=True)
        self._advance(self._step(event))

    def on_order_denied(self, event):
        print("REFUSE", self._step(event), event.reason, flush=True)
        self._advance(self._step(event))

    def on_stop(self):
        print("POSITIONS", *[f"{iid}={round(self.position(iid), 6)}" for iid in IIDS.values()], flush=True)
"""


# =====================================================================================================
# Banc : nœud complet en sous-processus
# =====================================================================================================


class Run:
    def __init__(self, result, journal: Path, key_id: str, pem: str, home: Path) -> None:
        self.result = result
        self.text = result.text
        self.low = result.text.lower()
        self.entries = read_journal(journal)
        self.key_id = key_id
        self.pem = pem
        self.home = home
        sigs = Path(f"{journal}.sigs")
        self.signatures = sigs.read_text(encoding="utf-8").split() if sigs.exists() else []
        final = Path(f"{journal}.final.json")
        self.kalshi = json.loads(final.read_text(encoding="utf-8")) if final.exists() else {}
        log_file = home / "logs" / "brotrading.log"
        self.log = log_file.read_text(encoding="utf-8") if log_file.exists() else ""
        self.trace = home / "inflight" / "kalshi.json"

    def kind(self, *kinds: str) -> list[dict]:
        return [e for e in self.entries if e.get("kind") in kinds]

    def posts(self) -> list[dict]:
        return self.kind("create_order")

    def bodies(self) -> list[dict]:
        return [e["body"] for e in self.posts()]

    def lines(self, prefix: str) -> list[str]:
        return [line for line in self.text.splitlines() if line.startswith(prefix)]

    def logged(self, level: str, fragment: str = "") -> list[str]:
        """Lignes du journal console à ce niveau (« INFO », « WARNING », « CRITICAL »…)."""
        return [
            line
            for line in self.text.splitlines()
            if re.match(rf"^\S+ \S+ {level}\b", line) and fragment.lower() in line.lower()
        ]

    def fills(self, step: int | None = None) -> list[tuple[str, str, float, float, str]]:
        rows = []
        for line in self.lines("REMPLI "):
            parts = line.split()
            if step is not None and parts[1] != str(step):
                continue
            rows.append((parts[2], parts[3], float(parts[4]), float(parts[5]), " ".join(parts[6:])))
        return rows

    def step_line(self, step: int) -> str:
        found = [line for line in self.lines("ETAPE ") if line.split()[1] == str(step)]
        assert found, self.tail()
        return found[0]

    def rejected(self, step: int) -> list[str]:
        return [line for line in self.lines("REJETE ") if line.split()[1] == str(step)]

    def final(self) -> dict[str, float]:
        lines = self.lines("POSITIONS ")
        assert lines, self.tail()
        return {k: float(v) for k, v in (item.split("=") for item in lines[-1].split()[1:])}

    def kalshi_net(self, ticker: str = TICKER) -> float:
        return float((self.kalshi.get("positions") or {}).get(ticker, "0"))

    def kalshi_order(self, order_id: str) -> dict:
        found = [o for o in self.kalshi.get("orders", []) if o["order_id"] == order_id]
        assert found, self.kalshi
        return found[0]

    def registry(self) -> dict[str, float]:
        path = self.home / "pnl" / "positions.json"
        if not path.exists():
            return {}
        return {iid: float(v["qty"]) for iid, v in json.loads(path.read_text(encoding="utf-8")).items()}

    @property
    def kill_engaged(self) -> bool:
        from brotrading.risk import KillSwitch

        return KillSwitch(self.home).engaged

    def tail(self) -> str:
        return self.text[-5000:]


def _pem_body_lines(pem: str) -> list[str]:
    return [line for line in pem.splitlines() if line and not line.startswith("-----")]


def _sane(run: Run, live: bool = True) -> None:
    """Invariants de toute course : corps valides, signatures justes, un POST par ordre, aucun secret ni
    aucune signature dans la sortie ou le journal (M30)."""
    assert "Traceback" not in run.text, run.tail()
    if not live:
        return
    assert not [e for e in run.posts() if e.get("outcome") == "invalide"], run.posts()
    assert not run.kind("auth_refusee")
    counts = Counter(body["client_order_id"] for body in run.bodies())
    assert not counts or max(counts.values()) == 1, counts
    assert {e["host"] for e in run.entries} <= {DEMO_HOST}
    assert run.signatures, "aucune requête signée reçue par la doublure"
    for text in (run.text, run.log):
        assert run.key_id not in text
        for line in _pem_body_lines(run.pem):
            assert line not in text
        leaked = [sig for sig in run.signatures if sig in text or sig[:40] in text]
        assert not leaked, "signature KALSHI-ACCESS-SIGNATURE dans la sortie ou le journal"


def _seed_registry(home: Path, positions: dict[str, float]) -> None:
    """Positions gardées par le registre live (`pnl/positions.json`) avant le démarrage."""
    import datetime as dt

    day = dt.datetime.now(dt.UTC).date().isoformat()
    (home / "pnl").mkdir(parents=True, exist_ok=True)
    kept = {
        iid: {"qty": qty, "cost": 0.4, "mark": None, "ref": None, "day": day}
        for iid, qty in positions.items()
    }
    (home / "pnl" / "positions.json").write_text(json.dumps(kept), encoding="utf-8")


@pytest.fixture
def d032(bro_home, run_py, tmp_path):
    def _run(
        steps: list | tuple = (),
        plan: dict | None = None,
        duration: int = 12,
        mode: str = "live",
        iids: dict | None = None,
        markets: str = TICKER,
        log_level: str = "INFO",
    ) -> Run:
        (tmp_path / "strategies").mkdir(exist_ok=True)
        iids = iids or {"YES": YES, "NO": NO}
        code = RENFORT_STRATEGY.replace("__STEPS__", repr(list(steps))).replace("__IIDS__", repr(iids))
        (tmp_path / "strategies" / "renfort.py").write_text(code, encoding="utf-8")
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
        key_line = f"    private_key_path: {key_path}\n" if mode == "live" else ""
        cfg = tmp_path / "brotrading.yaml"
        cfg.write_text(
            CONFIG.format(mode=mode, markets=markets, key_line=key_line, log_level=log_level),
            encoding="utf-8",
        )
        journal = tmp_path / "kalshi.jsonl"
        argv = ["run", "--config", str(cfg), "--duration", str(duration)]
        env = {}
        if mode == "live":
            argv.append("--live")
            env = {"BROTRADING_KALSHI_API_KEY_ID": key_id, "BROTRADING_I_UNDERSTAND_LIVE": "yes"}
        full_plan = dict(plan or {})
        full_plan["public_pem"] = public
        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(FIXTURES)!r})\n"
            "from kalshi_d032 import install\n"
            f"install({str(journal)!r}, {full_plan!r})\n"
            "from brotrading.cli import main\n"
            f"sys.exit(main({argv!r}))\n"
        )
        result = run_py(script, env=env, timeout=240)
        return Run(result, journal, key_id, pem, bro_home)

    return _run


def _lists_between(run: Run, start: float, end: float = float("inf")) -> list[dict]:
    return [e for e in run.kind("orders_list") if start < e["t"] < end]


# =====================================================================================================
# M1 : issue ambiguë
# =====================================================================================================


@pytest.mark.parametrize("outcome", ["late:4", "late500:4"], ids=["delai", "http500"])
def test_m1_order_visible_four_seconds_later_is_followed_without_a_second_order(d032, outcome):
    # Le POST échoue (délai dépassé, 500) mais Kalshi crée l'ordre 4 s plus tard : il est retrouvé et
    # suivi ; l'étape suivante part ensuite, et Kalshi tient exactement ce que le registre compte.
    run = d032([("take", "YES", "BUY", 10), ("take", "YES", "BUY", 5)], {"posts": [outcome]}, duration=16)
    assert run.result.code == 0, run.tail()
    assert not run.rejected(0), f"rejet net d'un ordre créé plus tard : {run.rejected(0)}"
    assert [f[2] for f in run.fills(0)] == [10.0], run.tail()
    assert [f[2] for f in run.fills(1)] == [5.0], run.tail()
    posts = run.posts()
    assert len(posts) == 2, run.tail()
    assert len(_lists_between(run, posts[0]["t"], posts[1]["t"])) >= 3  # absent deux fois, puis trouvé
    assert run.final()[YES] == 15.0 == run.kalshi_net(), (run.final(), run.kalshi)
    assert not run.kill_engaged
    assert not run.trace.exists()
    _sane(run)


@pytest.mark.parametrize("outcome", ["timeout_lost", "500_lost"], ids=["delai", "http500"])
def test_m1_order_never_visible_is_an_unknown_status_after_the_window(d032, outcome):
    # Remplace IT-20 `[timeout_lost]` et `[500_lost]` : après un envoi qui a pu partir, seul un succès
    # conclut. L'ordre reste introuvable : statut inconnu à la fin de la fenêtre, jamais un rejet net.
    steps = [("take", "YES", "BUY", 10), ("take", "YES", "BUY", 5)]
    run = d032(steps, {"posts": [outcome]}, duration=RESOLVE_WINDOW_SECS + 16)
    assert run.result.code == 0, run.tail()
    assert not run.lines("REJETE"), f"rejet net après un envoi qui a pu partir : {run.lines('REJETE')}"
    posts = run.posts()
    assert len(posts) == 1, f"second ordre après un envoi qui a pu partir : {run.bodies()}"
    post = posts[0]
    reads = _lists_between(run, post["t"])
    assert reads and reads[-1]["t"] - post["t"] >= RESOLVE_WINDOW_SECS - 1, [
        e["t"] - post["t"] for e in reads
    ]
    assert run.kill_engaged
    critical = run.logged("CRITICAL", "statut inconnu")
    assert critical, run.tail()
    assert not [line for line in critical if "arrêt du nœud" in line], critical  # conclu avant l'arrêt
    assert run.trace.exists()  # trace gardée : l'issue n'est pas connue
    assert "ordre rempli" not in run.low
    _sane(run)


@pytest.mark.parametrize("outcome", ["connect_error", "connect_timeout"])
def test_m1_connection_failure_is_rejected_at_once_then_trading_goes_on(d032, outcome):
    run = d032([("take", "YES", "BUY", 10), ("take", "YES", "BUY", 5)], {"posts": [outcome]}, duration=10)
    assert run.result.code == 0, run.tail()
    posts = run.posts()
    assert len(posts) == 2, run.tail()
    assert _lists_between(run, posts[0]["t"], posts[1]["t"]) == [], "recherche alors que rien n'est parti"
    assert len(run.rejected(0)) == 1 and not run.rejected(1), run.lines("REJETE")
    assert [(f[0], f[2]) for f in run.fills()] == [(YES, 5.0)]
    assert not run.kill_engaged
    assert not run.trace.exists()
    _sane(run)


def test_m1_found_by_paging_the_order_list(d032):
    # Kalshi liste du plus ancien au plus récent, un ordre par page : l'ordre ambigu est sur la 3e page.
    plan = {
        "posts": ["ok", "ok", "500_found"],
        "lists_oldest_first": True,
        "page_size": 1,
        "fill_caps": ["1", "1", "3"],
    }
    steps = [("take", "YES", "BUY", 1), ("take", "YES", "BUY", 1), ("take", "YES", "BUY", 5)]
    run = d032(steps, plan, duration=12)
    assert run.result.code == 0, run.tail()
    assert not run.lines("REJETE"), run.lines("REJETE")
    assert [f[2] for f in run.fills(2)] == [3.0], run.tail()
    assert run.final()[YES] == 5.0 == run.kalshi_net(), (run.final(), run.kalshi)
    assert not run.kill_engaged
    _sane(run)


def test_mineur_m2_ack_of_another_order_is_resolved_by_its_client_order_id(d032):
    # m2 : l'accusé 201 parle de l'ordre précédent ; l'ordre envoyé (rempli de 3) est cherché et suivi.
    plan = {"posts": ["ok", "wrong_ack"], "fill_caps": ["10", "3"]}
    run = d032([("take", "YES", "BUY", 10), ("take", "YES", "BUY", 5)], plan, duration=12)
    assert run.result.code == 0, run.tail()
    posts = run.posts()
    assert len(posts) == 2 and _lists_between(run, posts[1]["t"]), run.tail()
    assert [f[2] for f in run.fills(1)] == [3.0], run.tail()
    assert run.final()[YES] == 13.0 == run.kalshi_net(), (run.final(), run.kalshi)
    assert not run.kill_engaged
    _sane(run)


def test_m13_resolution_compares_the_client_order_id(d032):
    # Un ordre antérieur existe sur le même ticker et Kalshi liste du plus ancien au plus récent.
    plan = {"posts": ["ok", "500_found"], "lists_oldest_first": True, "fill_caps": ["10", "3"]}
    run = d032([("take", "YES", "BUY", 10), ("take", "YES", "BUY", 5)], plan, duration=12)
    assert run.result.code == 0, run.tail()
    assert [f[2] for f in run.fills(1)] == [3.0], run.tail()
    assert run.final()[YES] == 13.0 == run.kalshi_net(), (run.final(), run.kalshi)
    _sane(run)


# =====================================================================================================
# M2 : 409 et 404
# =====================================================================================================


@pytest.mark.parametrize("outcome", ["409_found", "404_found"])
def test_m2_409_or_404_on_a_created_order_is_followed(d032, outcome):
    run = d032([("take", "YES", "BUY", 10), ("wait", 3)], {"posts": [outcome]}, duration=10)
    assert run.result.code == 0, run.tail()
    assert not run.lines("REJETE"), f"rejet net d'un ordre existant : {run.lines('REJETE')}"
    assert [(f[0], f[2]) for f in run.fills()] == [(YES, 10.0)], run.tail()
    assert run.final()[YES] == 10.0 == run.kalshi_net()
    assert not run.kill_engaged
    _sane(run)


@pytest.mark.parametrize("outcome, marker", [("409", "HTTP 409"), ("404_lost", "HTTP 404")])
def test_m2_409_or_404_without_an_order_is_rejected_after_two_reads(d032, outcome, marker):
    # Un ordre antérieur existe sur le ticker (M13) : seul le `client_order_id` envoyé compte.
    steps = [("take", "YES", "BUY", 10), ("take", "YES", "BUY", 5), ("take", "YES", "BUY", 2)]
    run = d032(steps, {"posts": ["ok", outcome]}, duration=12)
    assert run.result.code == 0, run.tail()
    posts = run.posts()
    assert len(posts) == 3, run.tail()
    assert len(_lists_between(run, posts[1]["t"], posts[2]["t"])) >= 2  # absent de deux lectures
    rejects = run.lines("REJETE")
    assert len(rejects) == 1 and rejects[0].split()[1] == "1" and marker in rejects[0], run.tail()
    assert not run.fills(1), "l'ordre antérieur a été pris pour celui-ci"
    assert [f[2] for f in run.fills()] == [10.0, 2.0]
    assert not run.kill_engaged
    _sane(run)


# =====================================================================================================
# M3 : liquidation
# =====================================================================================================


def test_m3_flatten_sells_the_second_position_when_the_first_has_no_counterparty(d032, bro_home):
    from brotrading.risk import KillSwitch

    _seed_registry(bro_home, {OTHER_YES: 10.0, YES: 10.0})
    KillSwitch(bro_home).engage("oracle D-032 : liquidation", flatten=True)
    plan = {"positions": {OTHER: "10.00", TICKER: "10.00"}, "dry_asks": [OTHER]}
    run = d032([], plan, duration=18, iids={"OTHER": OTHER_YES, "YES": YES}, markets=f"{OTHER}, {TICKER}")
    assert run.result.code == 0, run.tail()
    sells = [b for b in run.bodies() if b["side"] == "ask"]
    dry = [b for b in sells if b["ticker"] == OTHER]
    liquid = [b for b in sells if b["ticker"] == TICKER]
    assert liquid, f"seconde position jamais vendue ({len(dry)} essais sur la première)\n{run.tail()}"
    assert all(b["time_in_force"] == "immediate_or_cancel" and b["reduce_only"] for b in sells)
    assert run.kalshi_net(TICKER) == 0.0 and run.final()[YES] == 0.0, (run.kalshi, run.final())
    assert not [line for line in run.text.splitlines() if "liquidation impossible" in line and YES in line]
    abandoned = [line for line in run.logged("CRITICAL", "liquidation impossible") if OTHER_YES in line]
    assert abandoned, run.tail()  # un IOC annulé sans fill compte comme un échec
    assert len(dry) == FLATTEN_MAX_FAILURES, f"{len(dry)} essais sur la position sans contrepartie"
    assert run.final()[OTHER_YES] == 10.0 == run.kalshi_net(OTHER)
    _sane(run)


# =====================================================================================================
# M4 : positions Kalshi, arrêt, démarrage
# =====================================================================================================


def test_m4a_resting_order_is_cancelled_at_stop_and_confirmed_by_a_read(d032):
    run = d032([("limit", "YES", "BUY", 5, 0.30), ("wait", 2)], duration=8)
    assert run.result.code == 0, run.tail()
    [post] = run.posts()
    cancels = run.kind("cancel_order")
    assert cancels and cancels[0]["order_id"] == "ord-0001", "ordre GTC laissé au repos à l'arrêt"
    assert [e for e in run.kind("order") if e["order_id"] == "ord-0001" and e["t"] > cancels[0]["t"]]
    assert run.kalshi_order("ord-0001")["status"] == "canceled", run.kalshi
    assert not run.logged("WARNING", "resté chez Kalshi"), run.tail()
    _sane(run)


def test_m4a_order_still_resting_after_the_stop_is_reported(d032):
    run = d032([("limit", "YES", "BUY", 5, 0.30), ("wait", 2)], {"cancels": ["500"] * 20}, duration=8)
    assert run.result.code == 0, run.tail()
    [body] = run.bodies()
    assert run.kind("cancel_order"), run.tail()
    warned = run.logged("WARNING", "ordre resté chez Kalshi après l'arrêt")
    assert warned and body["client_order_id"] in warned[0], run.tail()
    _sane(run)


def test_m4a_fill_just_before_the_stop_is_followed_then_caught_at_the_next_start(d032):
    # Le GTC est rempli juste avant son annulation à l'arrêt : le dernier suivi de l'adaptateur voit le
    # fill (l'ordre n'est pas signalé « resté chez Kalshi »). Nautilus ne remet plus d'événement à une
    # stratégie arrêtée : si ce fill n'atteint pas le registre, le démarrage suivant voit l'écart (M4b),
    # le dit en CRITICAL et refuse les achats sur ce marché.
    first = d032([("limit", "YES", "BUY", 5, 0.30), ("wait", 2)], {"fill_before_cancel": True}, duration=8)
    assert first.result.code == 0, first.tail()
    assert first.kind("cancel_order"), "ordre GTC laissé au repos à l'arrêt"
    assert first.kalshi_net() == 5.0, first.kalshi
    assert first.logged("INFO", "exécuté en entier"), first.tail()
    assert not first.logged("WARNING", "resté chez Kalshi"), first.tail()
    _sane(first)
    kept = first.registry().get(YES, 0.0)
    second = d032([("take", "YES", "BUY", 1)], {"positions": {TICKER: "5.00"}}, duration=8)
    assert second.result.code == 0, second.tail()
    if kept != 5.0:
        critical = [line for line in second.logged("CRITICAL") if TICKER in line]
        assert critical, f"registre {kept} alors que Kalshi tient 5, sans CRITICAL : {second.tail()}"
        assert second.rejected(0), "achat permis malgré l'écart entre Kalshi et le registre"
    _sane(second)


def test_m4b_position_gap_at_start_is_critical_and_blocks_buys_on_that_market(d032, bro_home):
    _seed_registry(bro_home, {YES: 10.0})
    plan = {"positions": {TICKER: "5.00"}}
    run = d032([("take", "YES", "BUY", 1), ("take", "YES", "SELL", 5)], plan, duration=10)
    assert run.result.code == 0, run.tail()
    critical = [line.split(None, 3)[3] for line in run.logged("CRITICAL") if TICKER in line]
    assert critical, run.tail()  # message sans l'horodatage : marché, quantité Kalshi, quantité du registre
    assert re.search(r"\b5(\.0+)?\b", critical[0]) and re.search(r"\b10(\.0+)?\b", critical[0]), critical
    assert run.rejected(0), "achat permis malgré l'écart entre Kalshi et le registre"
    assert [(b["side"], b["count"]) for b in run.bodies()] == [("ask", "5.00")], run.bodies()
    assert [(f[0], f[1], f[2]) for f in run.fills(1)] == [(YES, "SELL", 5.0)], run.tail()
    assert run.kalshi_net() == 0.0
    assert not run.kill_engaged
    _sane(run)


def test_m4c_sell_beyond_the_kalshi_position_is_refused_by_the_adapter(d032, bro_home):
    _seed_registry(bro_home, {YES: 10.0})
    plan = {"positions": {TICKER: "4.00"}}
    run = d032([("limit", "YES", "SELL", 10, 0.60), ("take", "YES", "SELL", 4)], plan, duration=10)
    assert run.result.code == 0, run.tail()
    assert run.rejected(0), "vente GTC au-delà de la position Kalshi envoyée"
    assert [(b["side"], b["count"]) for b in run.bodies()] == [("ask", "4.00")], run.bodies()
    assert run.kalshi_net() == 0.0
    _sane(run)


def test_m4c_adapter_nets_sells_in_flight_and_refuses_the_opposite_side(d032, bro_home):
    _seed_registry(bro_home, {YES: 10.0})
    steps = [
        ("raw", "YES", "SELL", 6, 0.60, "GTC"),  # au repos
        ("wait", 2),  # la première vente est au repos chez Kalshi, le créneau d'envoi est libre
        ("raw", "YES", "SELL", 6, 0.60, "GTC"),  # 6 + 6 > 10 tenus chez Kalshi
        ("wait", 1),
        ("raw", "NO", "BUY", 5, 0.50, "GTC"),  # côté opposé d'une position tenue chez Kalshi
    ]
    run = d032(steps, {"positions": {TICKER: "10.00"}}, duration=12)
    assert run.result.code == 0, run.tail()
    assert not run.rejected(0), run.tail()
    assert run.rejected(2) and run.rejected(4), run.lines("REJETE")
    assert not [line for line in run.lines("REJETE") if BUSY in line], run.lines("REJETE")  # pas « en cours »
    assert len(run.posts()) == 1, run.bodies()
    _sane(run)


def test_m4c_refusals_also_hold_under_the_kill_switch(d032):
    # Aucune position chez Kalshi : une vente sous kill switch ne réduit rien, elle est refusée.
    steps = [("kill", False), ("wait", 2), ("raw", "YES", "SELL", 5, 0.41, "IOC")]
    run = d032(steps, duration=9)
    assert run.result.code == 0, run.tail()
    assert run.rejected(2), run.tail()
    assert run.posts() == [], run.bodies()
    _sane(run)


def test_mineur_m3_unreadable_positions_at_start_block_orders(d032):
    # Positions seulement : des ordres au repos illisibles au démarrage laissent passer les ordres, car
    # IT-20 `test_unresolvable_post_engages_the_kill_switch` (gelé) lit toute liste en échec et attend
    # un envoi. Écart à D-032 m3 signalé dans le rapport.
    plan = {"positions_reads": ["400"] * 40}
    run = d032([("take", "YES", "BUY", 5), ("wait", 4), ("take", "YES", "BUY", 5)], plan, duration=12)
    assert run.result.code == 0, run.tail()
    assert run.posts() == [], "ordre envoyé alors que l'état du compte n'est pas connu"
    assert run.rejected(0) and run.rejected(2), run.tail()
    assert run.logged("WARNING") or run.logged("ERROR"), run.tail()
    _sane(run)


def test_mineur_m7_resting_order_of_a_previous_session_is_named_and_left_alone(d032):
    plan = {
        "resting": [{"ticker": TICKER, "side": "bid", "price": "0.2000", "count": "3"}],
        "resting_bot": [
            {"ticker": TICKER, "side": "bid", "price": "0.3000", "count": "5", "client_order_id": BOT_COID}
        ],
    }
    run = d032([], plan, duration=7)
    assert run.result.code == 0, run.tail()
    bot = [line for line in run.logged("WARNING") if "ord-0002" in line]
    assert bot and "laissé par une session précédente de BroTrading" in bot[0], run.tail()
    other = [line for line in run.logged("WARNING") if "ord-0001" in line]
    assert other and "session précédente de BroTrading" not in other[0], other
    assert run.kind("cancel_order") == []  # jamais touchés
    assert not run.kill_engaged
    _sane(run)


# =====================================================================================================
# Oracles des mutants survivants de la relecture
# =====================================================================================================


def test_m14_cancel_refused_by_kalshi_is_not_reported_done(d032):
    steps = [
        ("limit", "YES", "BUY", 5, 0.30),
        ("wait", 2),
        ("cancel",),
        ("wait", 3),
        ("cancel",),
        ("wait", 1),
    ]
    run = d032(steps, {"cancels": ["500"]}, duration=14)
    assert run.result.code == 0, run.tail()
    assert [line.split()[1] for line in run.lines("ANNUL_REFUSEE ")] == ["2"], run.tail()
    assert [line.split()[1] for line in run.lines("ANNULE ")] == ["4"], run.tail()
    assert len(run.kind("cancel_order")) == 2
    assert run.kalshi_order("ord-0001")["status"] == "canceled"
    _sane(run)


def test_m20_trace_at_start_engages_the_kill_switch(d032, bro_home):
    trace = bro_home / "inflight" / "kalshi.json"
    trace.parent.mkdir(parents=True, exist_ok=True)
    trace.write_text(json.dumps({"client_order_id": "O-ancien-d032"}), encoding="utf-8")
    run = d032([("take", "YES", "BUY", 10)], duration=8)
    assert run.posts() == []
    assert run.kill_engaged
    assert [line for line in run.logged("CRITICAL") if "O-ancien-d032" in line], run.tail()
    _sane(run)


def test_m21_sell_is_refused_after_an_unknown_status(d032, bro_home):
    # Statut inconnu laissé par la session précédente (trace) : même une vente, permise sous kill
    # switch, est refusée jusqu'au redémarrage (D-024).
    _seed_registry(bro_home, {YES: 10.0})
    trace = bro_home / "inflight" / "kalshi.json"
    trace.parent.mkdir(parents=True, exist_ok=True)
    trace.write_text(json.dumps({"client_order_id": "O-ancien-d032"}), encoding="utf-8")
    run = d032([("take", "YES", "SELL", 10)], {"positions": {TICKER: "10.00"}}, duration=8)
    assert run.result.code == 0, run.tail()
    assert "ok" in run.step_line(0)  # vente permise par la stratégie sous kill switch
    assert run.rejected(0), run.tail()
    assert run.posts() == []
    _sane(run)


def test_m24_m25_orders_in_flight_count_for_the_long_only_rule(d032):
    steps = [
        ("limit", "YES", "BUY", 5, 0.30),  # achat OUI au repos
        ("take", "NO", "BUY", 5),  # M25 : côté opposé en achat : refusé
        ("cancel",),
        ("take", "YES", "BUY", 10),
        ("limit", "YES", "SELL", 6, 0.60),  # vente au repos
        ("limit", "YES", "SELL", 6, 0.60),  # M24 : 6 + 6 > 10 tenus : refusé
    ]
    run = d032(steps, duration=12)
    assert run.result.code == 0, run.tail()
    assert "ORDER_SHAPE" in run.step_line(1), run.step_line(1)
    assert "ORDER_SHAPE" in run.step_line(5), run.step_line(5)
    assert [(b["side"], b["count"]) for b in run.bodies()] == [
        ("bid", "5.00"),
        ("bid", "10.00"),
        ("ask", "6.00"),
    ], run.bodies()
    _sane(run)


def test_m26_fills_listed_after_canceled_are_counted(d032):
    run = d032([("take", "YES", "BUY", 10), ("wait", 2)], {"fill_caps": ["3"], "fills_hidden_reads": 3})
    assert run.result.code == 0, run.tail()
    assert [f[2] for f in run.fills(0)] == [3.0], run.tail()
    events = [line.split()[0] for line in run.text.splitlines() if line.startswith(("REMPLI ", "ANNULE "))]
    assert events == ["REMPLI", "ANNULE"], events
    assert run.final()[YES] == 3.0 == run.kalshi_net()
    _sane(run)


def test_m07_duplicated_fills_beyond_the_quantity_do_not_close_the_order_early(d032):
    plan = {"dup_fills": True, "fill_caps": ["12"], "fill_later": 3}
    run = d032([("limit", "YES", "BUY", 20, 0.44), ("wait", 6)], plan, duration=12)
    assert run.result.code == 0, run.tail()
    assert sorted(f[2] for f in run.fills(0)) == [8.0, 12.0], run.tail()
    assert run.final()[YES] == 20.0 == run.kalshi_net()
    _sane(run)


def test_m30_signatures_never_reach_the_output_or_the_log_even_in_debug(d032):
    run = d032([("take", "YES", "BUY", 10), ("take", "YES", "SELL", 10)], duration=10, log_level="DEBUG")
    assert run.result.code == 0, run.tail()
    assert len(run.fills()) == 2, run.tail()
    assert len(run.signatures) >= 5
    _sane(run)  # aucune signature reçue par la doublure dans la sortie ni dans brotrading.log


def test_m32_kill_during_a_slow_gtc_post_cancels_the_order(d032):
    steps = [("limit", "YES", "BUY", 5, 0.30), ("wait", 1), ("kill", False), ("wait", 8)]
    run = d032(steps, {"posts": ["slow:3"]}, duration=14)
    assert run.result.code == 0, run.tail()
    assert len(run.posts()) == 1
    cancels = run.kind("cancel_order")
    assert cancels and cancels[0]["t"] > run.posts()[0]["t"], "GTC laissé au repos sous kill switch"
    assert run.lines("ANNULE ")
    _sane(run)


def test_m15_direct_submit_order_buy_under_kill_is_refused_by_the_adapter(d032):
    steps = [("kill", False), ("wait", 2), ("raw", "YES", "BUY", 5, 0.44, "IOC")]
    run = d032(steps, duration=9)
    assert run.result.code == 0, run.tail()
    assert run.rejected(2) and "kill" in run.rejected(2)[0].lower(), run.tail()
    assert run.posts() == []
    _sane(run)


# =====================================================================================================
# Papier ≠ live
# =====================================================================================================


@pytest.mark.parametrize("mode", ["paper", "live"])
def test_off_grid_price_is_refused_by_the_shape_rule_in_paper_as_in_live(d032, mode):
    run = d032([("limit", "YES", "BUY", 5, 0.445), ("wait", 1)], mode=mode, duration=9)
    assert run.result.code == 0, run.tail()
    line = run.step_line(0)
    assert "ORDER_SHAPE" in line and "hors de la grille" in line and "pas 0.01" in line, line
    assert not run.fills(), "rempli alors que Kalshi refuse ce prix"
    assert run.posts() == []
    _sane(run, live=mode == "live")


def test_paper_start_warns_what_is_not_simulated(d032):
    run = d032([], mode="paper", duration=6)
    assert run.result.code == 0, run.tail()
    words = ("frais", "statut du marché", "un ordre à la fois", "profondeur", "oui/non", "règlement", "démo")
    warned = [line for line in run.logged("WARNING") if all(w in line.lower() for w in words)]
    assert warned, run.tail()
    assert {e["host"] for e in run.entries} <= {PROD_HOST}
    _sane(run, live=False)


# =====================================================================================================
# Mineurs (nœud)
# =====================================================================================================


def test_mineur_m6_unreadable_exchange_index_is_a_clear_refusal(d032):
    run = d032([("take", "YES", "BUY", 5)], {"bad_shard": [TICKER]}, duration=9)
    assert run.result.code == 0, run.tail()
    assert run.rejected(0) and "exchange_index" in run.rejected(0)[0], run.tail()
    assert run.posts() == []
    _sane(run)


def test_mineur_m8_adapter_rejection_is_logged_once_as_a_warning(d032):
    run = d032([("limit", "YES", "BUY", 5, 0.44)], {"closed": [TICKER]}, duration=9)
    assert run.result.code == 0, run.tail()
    assert run.rejected(0), run.tail()
    adapter = [line for line in run.text.splitlines() if "ordre Kalshi rejeté" in line]
    assert adapter and all(re.match(r"^\S+ \S+ INFO\b", line) for line in adapter), adapter
    assert len(run.logged("WARNING", "rejeté")) == 1, run.logged("WARNING", "rejeté")
    _sane(run)


def test_mineur_m8_ioc_without_fill_is_logged_as_not_executed(d032):
    run = d032([("take", "YES", "BUY", 5), ("wait", 1)], {"fill_caps": ["0"]}, duration=9)
    assert run.result.code == 0, run.tail()
    assert run.lines("ANNULE "), run.tail()
    assert run.logged("INFO", "non exécuté (IOC)"), run.tail()
    _sane(run)


def test_mineur_m11_fees_keep_the_precision_given_by_kalshi(d032):
    # Deux fills de 0,004 USD de frais chacun : 0,008 USD en tout, pas 0,02 (un centime par fill).
    plan = {"fill_caps": ["6"], "fill_later": 2, "fee_cost": "0.0040"}
    run = d032([("limit", "YES", "BUY", 20, 0.44), ("wait", 5)], plan, duration=11)
    assert run.result.code == 0, run.tail()
    fills = run.fills(0)
    assert len(fills) == 2, run.tail()
    total = sum(float(f[4].split()[0]) for f in fills)
    assert total == pytest.approx(0.01), [f[4] for f in fills]
    _sane(run)


def test_mineur_m12_unknown_status_critical_says_to_restart(d032):
    run = d032([("take", "YES", "BUY", 10)], {"posts": ["slow:60"]}, duration=7)
    assert run.result.code == 0, run.tail()
    assert run.kill_engaged
    critical = run.logged("CRITICAL", "statut inconnu")
    assert critical and all("redémarrez" in line for line in critical), critical
    _sane(run)


# =====================================================================================================
# Banc : adaptateur d'exécution sans nœud (m1, m4, signature impossible)
# =====================================================================================================


class _Clock:
    @staticmethod
    def timestamp_ns() -> int:
        return time.time_ns()


def _bare_init(self, **kwargs) -> None:
    """`ExecutionClient.__init__` sans nœud : cache, horloge et trader seulement."""
    self.cache = kwargs.get("cache")
    self.clock = kwargs.get("clock")
    self.trader_id = kwargs.get("trader_id")


def _instrumented(cls):
    class Instrumented(cls):
        def generate_order_submitted(self, order, *args, **kwargs):
            self.bench_events.append(("submitted", str(order.client_order_id), {}))

        def generate_order_accepted(self, order, *args, **kwargs):
            self.bench_events.append(("accepted", str(order.client_order_id), {}))

        def generate_order_rejected(self, order, reason, *args, **kwargs):
            self.bench_events.append(("rejected", str(order.client_order_id), {"reason": str(reason)}))

        def generate_order_canceled(self, order, *args, **kwargs):
            self.bench_events.append(("canceled", str(order.client_order_id), {}))

        def generate_order_cancel_rejected(self, order, venue_order_id, reason, *args, **kwargs):
            self.bench_events.append(("cancel_rejected", str(order.client_order_id), {"reason": str(reason)}))

        def generate_order_filled(self, order, venue_order_id, venue_position_id, trade_id, last_qty, *a):
            self.bench_events.append(("filled", str(order.client_order_id), {"qty": str(last_qty)}))

        def generate_account_state(self, *args, **kwargs):
            self.bench_events.append(("account", "", {}))

        def create_task(self, coroutine, name="background"):
            return asyncio.get_running_loop().create_task(coroutine, name=name)

    return Instrumented


class _Collect(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


class Bench:
    def __init__(self, client, double: KalshiDoubleD032, journal: Path, home: Path, shared) -> None:
        self.client = client
        self.double = double
        self.journal = journal
        self.home = home
        self.shared = shared
        self.entries: list[dict] = []
        self.records: list[logging.LogRecord] = []
        self.trace_path = home / "inflight" / "kalshi.json"

    def run(self, actions, timeout: float = 60.0) -> Bench:
        client = self.client
        client.bench_events = []

        async def scenario() -> None:
            await client._connect()
            try:
                await actions(self)
            finally:
                await client._disconnect()

        logger = logging.getLogger("brotrading")
        handler, level = _Collect(), logger.level
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
        try:
            asyncio.run(asyncio.wait_for(scenario(), timeout))
        finally:
            logger.removeHandler(handler)
            logger.setLevel(level)
        self.records = handler.records
        self.entries = read_journal(self.journal)
        return self

    async def until(self, predicate, timeout: float = 10.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            await asyncio.sleep(0.05)
        return predicate()

    def of(self, kind: str, order: str | None = None) -> list[dict]:
        return [e[2] for e in self.client.bench_events if e[0] == kind and (order is None or e[1] == order)]

    def rejections(self, order: str | None = None) -> list[str]:
        return [e["reason"].lower() for e in self.of("rejected", order)]

    def kind(self, *kinds: str) -> list[dict]:
        return [e for e in read_journal(self.journal) if e.get("kind") in kinds]

    @property
    def kill_engaged(self) -> bool:
        from brotrading.risk import KillSwitch

        return KillSwitch(self.home).engaged

    def summary(self) -> str:
        kinds = [(e.get("kind"), e.get("outcome")) for e in read_journal(self.journal)]
        logs = [f"{r.levelname} {r.getMessage()}" for r in self.records if r.levelno >= logging.INFO]
        return f"événements={self.client.bench_events}\njournal={kinds}\nlogs={logs[-12:]}"


@pytest.fixture
def bench(tmp_path, monkeypatch):
    from nautilus_trader.live.clients import ExecutionClient
    from nautilus_trader.model import TraderId

    import brotrading.net as net

    monkeypatch.setattr(ExecutionClient, "__init__", _bare_init)

    def _make(plan: dict | None = None) -> Bench:
        from brotrading.venues.kalshi.auth import KalshiSigner
        from brotrading.venues.kalshi.data import SharedKalshiHttp
        from brotrading.venues.kalshi.execution import KalshiExecutionClient
        from brotrading.venues.kalshi.http import DEMO_URL

        home = tmp_path / "donnees"
        home.mkdir()
        journal = tmp_path / "kalshi.jsonl"
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        ).decode()
        public = (
            key.public_key()
            .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
            .decode()
        )
        double = KalshiDoubleD032(journal, {**(plan or {}), "public_pem": public})
        monkeypatch.setattr(net, "TRANSPORT", double.transport())
        shared = SharedKalshiHttp(DEMO_URL, KalshiSigner(str(uuid.uuid4()), pem), 50)
        client = _instrumented(KalshiExecutionClient)(
            markets=[TICKER],
            shared=shared,
            poll_secs=0.5,
            data_dir=home,
            name="KALSHI",
            cache=None,
            clock=_Clock(),
            trader_id=TraderId("BROTRADING-001"),
        )
        return Bench(client, double, journal, home, shared)

    return _make


def _limit(cid: str, side: str, qty: str, price: str, tif: str = "GTC"):
    from nautilus_trader.model import InstrumentId, OrderSide, OrderType, Price, Quantity, TimeInForce

    return SimpleNamespace(
        client_order_id=cid,
        instrument_id=InstrumentId.from_str(YES),
        side=OrderSide.BUY if side == "BUY" else OrderSide.SELL,
        order_type=OrderType.LIMIT,
        time_in_force=TimeInForce.GTC if tif == "GTC" else TimeInForce.IOC,
        quantity=Quantity.from_str(qty),
        price=Price.from_str(price),
        is_quote_quantity=False,
        is_reduce_only=False,
        is_post_only=False,
    )


async def _pause_the_limiter(bench: Bench, seconds: int) -> None:
    """Un 429 avec `Retry-After` sur une lecture met le limiteur commun en pause (jusqu'à 120 s)."""
    bench.double.plan["reads"] = []
    original = bench.double._order_read

    def limited(request, order_id, auth):
        if order_id == "ord-429":
            import httpx

            return httpx.Response(
                429, json={"error": "too many requests"}, headers={"Retry-After": str(seconds)}
            )
        return original(request, order_id, auth)

    bench.double._order_read = limited
    await bench.shared.current.order("ord-429")


def test_mineur_m1_kill_switch_posed_during_the_rate_limiter_wait_stops_the_buy(bench):
    from brotrading.risk import KillSwitch

    made = bench()

    async def actions(b: Bench) -> None:
        await _pause_the_limiter(b, 2)
        await b.client._submit_order(SimpleNamespace(order=_limit("O-ACHAT-1", "BUY", "5", "0.4400", "IOC")))
        await asyncio.sleep(0.3)
        KillSwitch(b.home).engage("oracle D-032 m1")
        await b.until(lambda: b.of("rejected") or b.of("filled"), timeout=8)

    run = made.run(actions)
    assert run.kind("create_order") == [], f"achat envoyé après le kill switch\n{run.summary()}"
    reasons = run.rejections("O-ACHAT-1")
    assert reasons and "kill" in reasons[0], run.summary()
    assert not run.trace_path.exists()


def test_mineur_m1_stop_during_the_rate_limiter_wait_is_not_an_unknown_status(bench):
    made = bench()

    async def actions(b: Bench) -> None:
        await _pause_the_limiter(b, 2)
        await b.client._submit_order(SimpleNamespace(order=_limit("O-ACHAT-1", "BUY", "5", "0.4400", "IOC")))
        await asyncio.sleep(0.3)  # l'arrêt arrive pendant l'attente du limiteur : rien n'est parti

    run = made.run(actions)
    assert run.kind("create_order") == [], run.summary()
    assert not run.kill_engaged, f"faux statut inconnu : rien n'était parti\n{run.summary()}"
    assert run.rejections("O-ACHAT-1"), run.summary()
    assert not run.trace_path.exists()


def test_m1_signing_failure_is_rejected_at_once(bench, monkeypatch):
    # La signature du POST de création échoue (une fois) : rien n'est parti, rejet net immédiat. Les autres
    # signatures marchent, donc une création, une recherche, une relecture, un nouvel essai ou un envoi non
    # signé après l'échec atteindrait la doublure. Seul compte le journal écrit après le repère : la lecture
    # des ordres au repos faite à la connexion (m7, IT-20) le précède.
    from brotrading.venues.kalshi.auth import KalshiSigner

    made = bench()
    sign = KalshiSigner.sign
    failed: list[bytes] = []
    mark: list[int] = []

    async def actions(b: Bench) -> None:
        def broken(self, message):
            if not failed and message.endswith(b"POST/trade-api/v2/portfolio/events/orders"):
                failed.append(message)
                raise ValueError("clé inutilisable (banc D-032)")
            return sign(self, message)

        monkeypatch.setattr(KalshiSigner, "sign", broken)
        mark.append(len(read_journal(b.journal)))
        await b.client._submit_order(SimpleNamespace(order=_limit("O-ACHAT-1", "BUY", "5", "0.4400", "IOC")))
        await b.until(lambda: b.of("rejected") or b.kill_engaged, timeout=8)
        await asyncio.sleep(0.5)

    run = made.run(actions)
    assert failed, "la signature de l'envoi n'a pas été tentée"
    after = read_journal(run.journal)[mark[0] :]
    sent = [e for e in after if e.get("kind") in ("create_order", "orders_list", "order", "auth_refusee")]
    assert sent == [], f"requête d'ordre après une signature impossible\n{run.summary()}"
    assert run.rejections("O-ACHAT-1"), run.summary()
    assert not run.kill_engaged, f"statut inconnu alors que rien n'est parti\n{run.summary()}"
    assert not run.trace_path.exists()


def test_mineur_m4_cancel_order_does_not_wait_for_the_delete(bench):
    made = bench({"cancels": ["slow:2"]})
    elapsed: list[float] = []

    async def actions(b: Bench) -> None:
        order = _limit("O-REPOS-1", "BUY", "5", "0.3000")
        await b.client._submit_order(SimpleNamespace(order=order))
        await b.until(lambda: b.kind("order"), timeout=5)
        started = time.monotonic()
        await b.client._cancel_order(
            SimpleNamespace(client_order_id="O-REPOS-1", instrument_id=order.instrument_id)
        )
        elapsed.append(time.monotonic() - started)
        await b.until(lambda: b.of("canceled", "O-REPOS-1"), timeout=8)

    run = made.run(actions)
    assert elapsed and elapsed[0] < 0.5, f"annulation attendue dans le gestionnaire ({elapsed[0]:.1f} s)"
    assert run.of("canceled", "O-REPOS-1"), run.summary()


def test_mineur_m4_cancel_all_orders_reaches_the_order_being_sent(bench):
    from nautilus_trader.model import InstrumentId

    made = bench({"posts": ["slow:2"]})

    async def actions(b: Bench) -> None:
        await b.client._submit_order(SimpleNamespace(order=_limit("O-REPOS-1", "BUY", "5", "0.3000")))
        await asyncio.sleep(0.3)
        await b.client._cancel_all_orders(SimpleNamespace(instrument_id=InstrumentId.from_str(YES)))
        await b.until(lambda: b.of("canceled", "O-REPOS-1"), timeout=10)

    run = made.run(actions)
    assert run.kind("cancel_order"), f"ordre en vol oublié par l'annulation générale\n{run.summary()}"
    assert run.of("canceled", "O-REPOS-1"), run.summary()
