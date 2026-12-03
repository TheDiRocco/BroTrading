"""IT-20 (lot 5, CA-7) : exécution Kalshi en live, contre une doublure (D-026).

- Ordre V2 `POST /portfolio/events/orders` : `side` bid/ask du carnet OUI, `price` OUI en chaîne à
  4 décimales (acheter NON à q = `ask` 1 − q), `count` en chaîne (2 décimales au plus), `exchange_index`
  du marché, `subaccount` 0, `client_order_id` ; `take` = IOC, vente IOC avec `reduce_only` ;
  `limit` = GTC. Fills lus par `GET /portfolio/fills?order_id=…`, dédoublonnés sur `fill_id`, au prix de
  l'instrument (`no_price_dollars` pour NON), frais `fee_cost`.
- Position longue seulement par instrument : pas de vente au-delà du tenu, pas d'achat du côté opposé
  d'une position tenue ; refus avant tout envoi, en papier comme en live.
- I4 : un seul `POST` par ordre ; une issue ambiguë se résout par `GET /portfolio/orders` sur le
  `client_order_id` (trouvé = suivi ; absent = rejet ; lecture impossible = kill switch, CRITICAL).
  Un refus certain (400, 401, 403, 409, 429) est un rejet net, sans kill switch.
- Un ordre à la fois (O-109) ; arrêt pendant un envoi = statut inconnu, kill switch.
- Sous kill switch : achats refusés, ventes permises (liquidation par IOC `reduce_only`).
- L'identifiant de clé et la clé privée n'apparaissent jamais.

Doublure : `tests/fixtures/kalshi/kalshi_double.py` (vérifie chaque signature avec la clé publique).
Aucun appel réseau réel, aucune vraie clé.
"""

from __future__ import annotations

import re
import sys
import uuid
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "kalshi"
sys.path.insert(0, str(FIXTURES))

from kalshi_double import DEMO_HOST, PROD_HOST, SHARD, TICKER, read_journal  # noqa: E402

YES = f"{TICKER}-YES.KALSHI"
NO = f"{TICKER}-NO.KALSHI"

CONFIG = """\
mode: {mode}
strategy: suite
risk:
  max_order_usd: 40
venues:
  kalshi:
    enabled: true
    markets: [{ticker}]
    poll_secs: 0.5
    max_requests_per_sec: 50
{key_line}"""

SUITE_STRATEGY = """\
import os
from pathlib import Path

from brotrading.risk import KillSwitch
from brotrading.strategies import BroStrategy

STEPS = __STEPS__
IIDS = {"YES": "__YES__", "NO": "__NO__"}


class Suite(BroStrategy):
    name = "suite"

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
        print("SOLDES", sorted(self.balances("KALSHI").items()), flush=True)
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
                KillSwitch(Path(os.environ["BROTRADING_HOME"])).engage("oracle", flatten=step[1])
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
            if kind == "burst":
                for _ in range(step[4]):
                    verdict = self.take(iid, side, qty)
                    print("ETAPE", self._i, "burst", "ok" if verdict.ok else verdict.code, flush=True)
                    if verdict.ok:
                        self._tag()
                return
            if kind == "take":
                verdict = self.take(iid, side, qty)
            else:
                verdict = self.limit(iid, side, qty, step[4])
            outcome = "ok" if verdict.ok else f"{verdict.code} {verdict.reason}"
            print("ETAPE", self._i, kind, which, side, qty, outcome, flush=True)
            if verdict.ok:
                self._tag()
                return
            self._i += 1
        print("FIN", round(self.position(IIDS["YES"]), 6), round(self.position(IIDS["NO"]), 6), flush=True)

    def _step(self, event):
        return self._step_of.get(str(event.client_order_id))

    def on_order_accepted(self, event):
        step = self._step(event)
        if step is not None and step < len(STEPS) and STEPS[step][0] == "limit":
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

    def on_order_rejected(self, event):
        print("REJETE", self._step(event), event.reason, flush=True)
        self._advance(self._step(event))

    def on_order_denied(self, event):
        print("REFUSE", self._step(event), event.reason, flush=True)
        self._advance(self._step(event))
"""


class KalshiRun:
    def __init__(self, result, journal, key_id, pem, home):
        self.result = result
        self.text = result.text
        self.low = result.text.lower()
        self.entries = journal
        self.key_id = key_id
        self.pem = pem
        self.home = home

    def kind(self, *kinds: str) -> list[dict]:
        return [e for e in self.entries if e["kind"] in kinds]

    def posts(self) -> list[dict]:
        return self.kind("create_order")

    def bodies(self) -> list[dict]:
        return [e["body"] for e in self.posts()]

    def lines(self, prefix: str) -> list[str]:
        return [line for line in self.text.splitlines() if line.startswith(prefix)]

    def fills(self, step: int | None = None) -> list[tuple[str, str, float, float, str]]:
        """(instrument, sens, quantité, prix, frais) des lignes REMPLI, pour une étape ou toutes."""
        rows = []
        for line in self.lines("REMPLI "):
            parts = line.split()
            if step is not None and parts[1] != str(step):
                continue
            rows.append((parts[2], parts[3], float(parts[4]), float(parts[5]), " ".join(parts[6:])))
        return rows

    def step_line(self, step: int) -> str:
        found = [line for line in self.lines("ETAPE ") if line.split()[1] == str(step)]
        assert found, self.text[-4000:]
        return found[0]

    def final(self) -> tuple[float, float]:
        lines = self.lines("FIN ")
        assert lines, self.text[-4000:]
        _, yes, no = lines[-1].split()
        return float(yes), float(no)

    @property
    def kill_engaged(self) -> bool:
        from brotrading.risk import KillSwitch

        return KillSwitch(self.home).engaged


def _pem_body_lines(pem: str) -> list[str]:
    return [line for line in pem.splitlines() if line and not line.startswith("-----")]


@pytest.fixture
def kalshi_live(bro_home, run_py, tmp_path):
    def _run(steps: list, plan: dict | None = None, duration: int = 12, mode: str = "live") -> KalshiRun:
        (tmp_path / "strategies").mkdir(exist_ok=True)
        code = SUITE_STRATEGY.replace("__STEPS__", repr(steps)).replace("__YES__", YES).replace("__NO__", NO)
        (tmp_path / "strategies" / "suite.py").write_text(code, encoding="utf-8")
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
        cfg.write_text(CONFIG.format(mode=mode, ticker=TICKER, key_line=key_line), encoding="utf-8")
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
            "from kalshi_double import install\n"
            f"install({str(journal)!r}, {full_plan!r})\n"
            "from brotrading.cli import main\n"
            f"sys.exit(main({argv!r}))\n"
        )
        result = run_py(script, env=env, timeout=180)
        return KalshiRun(result, read_journal(journal), key_id, pem, bro_home)

    return _run


def _sane(run: KalshiRun) -> None:
    """Invariants de toute course : corps valides, signatures justes, un POST par ordre, aucun secret."""
    assert not [e for e in run.posts() if e.get("outcome") == "invalide"], [
        e for e in run.posts() if e.get("outcome") == "invalide"
    ]
    assert not run.kind("auth_refusee")
    counts = Counter(body["client_order_id"] for body in run.bodies())
    assert not counts or max(counts.values()) == 1, counts
    assert {e["host"] for e in run.entries} <= {DEMO_HOST}  # environment: demo par défaut
    log_file = run.home / "logs" / "brotrading.log"
    for text in (run.text, log_file.read_text(encoding="utf-8") if log_file.exists() else ""):
        assert run.key_id not in text
        for line in _pem_body_lines(run.pem):
            assert line not in text
    assert "Traceback" not in run.text


def _count_ok(body: dict, expected: str) -> None:
    assert re.fullmatch(r"[0-9]+(\.[0-9]{1,2})?", body["count"]), body
    assert Decimal(body["count"]) == Decimal(expected), body


def _common_fields(body: dict) -> None:
    assert body["ticker"] == TICKER
    assert body["subaccount"] == 0
    assert body["exchange_index"] == SHARD  # le shard du marché, pas 0 par défaut
    assert body["self_trade_prevention_type"] == "taker_at_cross"
    assert isinstance(body["client_order_id"], str) and body["client_order_id"]
    assert re.fullmatch(r"0\.[0-9]{4}", body["price"]), body
    for legacy in ("action", "type", "yes_price", "no_price"):
        assert legacy not in body


# --- chemin nominal --------------------------------------------------------------------------------


def test_take_on_yes_and_no_maps_sides_prices_and_fills(kalshi_live):
    steps = [
        ("take", "YES", "BUY", 10),
        ("take", "YES", "SELL", 10),
        ("take", "NO", "BUY", 10),
        ("take", "NO", "SELL", 10),
    ]
    run = kalshi_live(steps, duration=14)
    assert run.result.code == 0, run.text[-4000:]
    bodies = run.bodies()
    assert len(bodies) == 4, run.text[-4000:]
    for body in bodies:
        _common_fields(body)
        _count_ok(body, "10")
        assert body["time_in_force"] == "immediate_or_cancel"  # `take` : jamais au repos (N12)
    # (side, price, reduce_only) : OUI à 0,44 / 0,41 ; NON à 0,59 = ask 0,41 ; NON à 0,56 = bid 0,44.
    assert [(b["side"], b["price"], bool(b.get("reduce_only"))) for b in bodies] == [
        ("bid", "0.4400", False),
        ("ask", "0.4100", True),
        ("ask", "0.4100", False),
        ("bid", "0.4400", True),
    ]
    fills = [run.fills(step) for step in range(4)]
    assert [len(f) for f in fills] == [1, 1, 1, 1], run.text[-4000:]
    expected = [
        (YES, "BUY", 0.44, "0.18"),
        (YES, "SELL", 0.41, "0.17"),
        (NO, "BUY", 0.59, "0.17"),
        (NO, "SELL", 0.56, "0.18"),
    ]
    for (iid, side, px, fee), [(f_iid, f_side, f_qty, f_px, f_fee)] in zip(expected, fills, strict=True):
        assert (f_iid, f_side, f_qty) == (iid, side, 10.0)
        assert f_px == pytest.approx(px)  # NON au prix NON, pas au prix OUI
        assert fee in f_fee and "USD" in f_fee
    assert run.final() == (0.0, 0.0)
    assert len([line for line in run.text.splitlines() if "ordre rempli" in line]) == 4
    order_ids = {e["order_id"] for e in run.kind("order")}
    assert order_ids  # état relu par GET /portfolio/orders/{id}
    first_post = run.posts()[0]["t"]
    assert all(e["params"].get("order_id") for e in run.kind("fills") if e["t"] > first_post)  # par ordre
    assert not run.kill_engaged
    _sane(run)


def test_limit_rests_partially_filled_then_cancel_is_confirmed_by_a_read(kalshi_live):
    steps = [("limit", "YES", "BUY", 50, 0.44), ("wait", 2), ("cancel",)]
    run = kalshi_live(steps, {"cancels": ["wrong_identity"]}, duration=12)
    assert run.result.code == 0, run.text[-4000:]
    [body] = run.bodies()
    _common_fields(body)
    _count_ok(body, "50")
    assert body["time_in_force"] == "good_till_canceled" and not body.get("reduce_only")
    assert (body["side"], body["price"]) == ("bid", "0.4400")
    fills = run.fills()
    assert [(f[0], f[1], f[2]) for f in fills] == [(YES, "BUY", 35.5)], run.text[-4000:]
    [cancel] = run.kind("cancel_order")
    assert cancel["order_id"] == "ord-0001"
    assert cancel["params"].get("subaccount") == "0"
    assert cancel["params"].get("exchange_index") == str(SHARD)
    assert cancel["params"].get("market_ticker") == TICKER
    # La réponse d'annulation parle d'un autre ordre (défaut documenté) : l'état est relu.
    reads = [e for e in run.kind("order") if e["order_id"] == "ord-0001" and e["t"] > cancel["t"]]
    assert reads, run.entries
    assert len(run.lines("ANNULE ")) == 1
    assert run.final() == (35.5, 0.0)
    assert not run.kill_engaged
    _sane(run)


def test_duplicated_fills_are_counted_once(kalshi_live):
    steps = [("limit", "YES", "BUY", 20, 0.44), ("wait", 3)]
    run = kalshi_live(steps, {"dup_fills": True, "fill_caps": ["6"]}, duration=10)
    assert run.result.code == 0, run.text[-4000:]
    fills = run.fills()
    assert [(f[0], f[1], f[2]) for f in fills] == [(YES, "BUY", 6.0)], run.text[-4000:]
    assert len(run.kind("fills")) >= 2  # relus plusieurs fois, listés en double à chaque fois
    assert run.final() == (6.0, 0.0)
    _sane(run)


# --- position longue seulement ---------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["live", "paper"])
def test_opposite_side_and_oversell_are_refused_before_any_order(kalshi_live, mode):
    steps = [
        ("take", "YES", "BUY", 10),
        ("take", "NO", "BUY", 5),
        ("take", "YES", "SELL", 15),
        ("limit", "NO", "BUY", 5, 0.5),
        ("take", "YES", "SELL", 10),
    ]
    run = kalshi_live(steps, duration=12, mode=mode)
    assert run.result.code == 0, run.text[-4000:]
    for step in (1, 2, 3):
        assert "ORDER_SHAPE" in run.step_line(step), run.step_line(step)
    assert [(f[0], f[1], f[2]) for f in run.fills()] == [(YES, "BUY", 10.0), (YES, "SELL", 10.0)]
    assert run.final() == (0.0, 0.0)
    if mode == "live":
        assert [(b["side"], b["price"]) for b in run.bodies()] == [("bid", "0.4400"), ("ask", "0.4100")]
    else:
        assert run.posts() == [] and not [e for e in run.entries if e["signed"]]
        assert {e["host"] for e in run.entries} <= {PROD_HOST}
    assert not run.kill_engaged
    if mode == "live":
        _sane(run)


# --- refus avant l'envoi ----------------------------------------------------------------------------


def test_off_grid_price_is_refused_before_sending(kalshi_live):
    # 0,415 n'est pas au centime ; NON à 0,555 donnerait 0,445 sur le carnet OUI.
    steps = [("limit", "YES", "BUY", 5, 0.415), ("limit", "NO", "BUY", 5, 0.555), ("take", "YES", "BUY", 5)]
    run = kalshi_live(steps, duration=10)
    assert run.result.code == 0, run.text[-4000:]
    assert len(run.bodies()) == 1 and run.bodies()[0]["price"] == "0.4400"
    refusals = [
        line for line in run.text.splitlines() if line.startswith(("REJETE", "REFUSE", "ETAPE 0", "ETAPE 1"))
    ]
    assert sum("grille" in line for line in refusals) >= 2, refusals
    assert not run.kill_engaged
    _sane(run)


def test_closed_market_is_refused_before_sending(kalshi_live):
    run = kalshi_live([("limit", "YES", "BUY", 5, 0.44)], {"closed": [TICKER]}, duration=9)
    assert run.result.code == 0, run.text[-4000:]
    assert run.posts() == []
    refusals = [line for line in run.text.splitlines() if line.startswith(("REJETE", "REFUSE", "ETAPE 0"))]
    assert any(re.search(r"closed|fermé|inactif", line) for line in refusals), run.text[-4000:]
    assert not run.kill_engaged
    _sane(run)


# --- I4 : envoi ambigu ------------------------------------------------------------------------------


@pytest.mark.parametrize("outcome", ["timeout_found", "500_found", "garbage_found"])
def test_ambiguous_post_that_reached_kalshi_is_found_by_client_order_id(kalshi_live, outcome):
    run = kalshi_live([("take", "YES", "BUY", 10)], {"posts": [outcome]}, duration=10)
    assert run.result.code == 0, run.text[-4000:]
    [post] = run.posts()
    lists = [e for e in run.kind("orders_list") if e["t"] > post["t"]]
    assert lists and lists[0]["params"].get("ticker") == TICKER, run.entries
    assert [(f[0], f[1], f[2]) for f in run.fills()] == [(YES, "BUY", 10.0)], run.text[-4000:]
    assert not run.lines("REJETE")
    assert run.final() == (10.0, 0.0)
    assert not run.kill_engaged
    _sane(run)


@pytest.mark.parametrize("outcome", ["timeout_lost", "500_lost"])
def test_ambiguous_post_that_never_arrived_is_rejected_then_trading_goes_on(kalshi_live, outcome):
    run = kalshi_live(
        [("take", "YES", "BUY", 10), ("take", "YES", "BUY", 5)], {"posts": [outcome]}, duration=12
    )
    assert run.result.code == 0, run.text[-4000:]
    posts = run.posts()
    assert len(posts) == 2, run.text[-4000:]
    between = [e for e in run.kind("orders_list") if posts[0]["t"] < e["t"] < posts[1]["t"]]
    assert len(between) >= 2  # absent de deux lectures réussies avant de conclure
    assert [line.split()[1] for line in run.lines("REJETE")] == ["0"], run.text[-4000:]
    assert [(f[0], f[1], f[2]) for f in run.fills()] == [(YES, "BUY", 5.0)]
    assert not run.kill_engaged
    _sane(run)


@pytest.mark.parametrize(
    "plan",
    [
        {"posts": ["500_lost"], "lists": ["500"] * 200},
        {"posts": ["timeout_found"], "lists": ["neterr"] * 200},
    ],
    ids=["liste-500", "liste-injoignable"],
)
def test_unresolvable_post_engages_the_kill_switch(kalshi_live, plan):
    run = kalshi_live([("take", "YES", "BUY", 10), ("take", "YES", "BUY", 5)], plan, duration=12)
    assert run.result.code == 0, run.text[-4000:]
    assert len(run.posts()) == 1  # jamais de second ordre après un statut inconnu
    assert run.kill_engaged
    assert "CRITICAL" in run.text
    assert "statut inconnu" in run.low
    assert "ordre rempli" not in run.low
    _sane(run)


# --- refus certains : rejet net, sans kill switch ---------------------------------------------------


@pytest.mark.parametrize(
    "outcome, marker",
    [
        ("400:insufficient_balance", "insufficient_balance"),
        ("401", "401"),
        ("403", "403"),
        ("409", "409"),
        ("429", "429"),
    ],
)
def test_definitive_refusal_is_rejected_without_kill(kalshi_live, outcome, marker):
    run = kalshi_live(
        [("take", "YES", "BUY", 10), ("take", "YES", "BUY", 5)], {"posts": [outcome]}, duration=10
    )
    assert run.result.code == 0, run.text[-4000:]
    assert len(run.posts()) == 2, run.text[-4000:]  # le second ordre part : le bot continue
    rejects = run.lines("REJETE")
    assert len(rejects) == 1 and rejects[0].split()[1] == "0", run.text[-4000:]
    assert marker in rejects[0]
    assert [(f[0], f[1], f[2]) for f in run.fills()] == [(YES, "BUY", 5.0)]
    assert not run.kill_engaged
    _sane(run)


# --- un ordre à la fois, arrêt pendant un envoi -----------------------------------------------------


def test_orders_arriving_during_a_slow_post_are_rejected_net(kalshi_live):
    run = kalshi_live([("burst", "YES", "BUY", 5, 3)], {"posts": ["slow:3"]}, duration=10)
    assert run.result.code == 0, run.text[-4000:]
    assert len(run.posts()) == 1
    rejects = run.lines("REJETE")
    assert len(rejects) == 2 and all("en cours" in line for line in rejects), run.text[-4000:]
    assert [(f[0], f[1], f[2]) for f in run.fills()] == [(YES, "BUY", 5.0)]
    assert not run.kill_engaged
    _sane(run)


def test_stop_during_a_post_leaves_an_unknown_status_and_the_kill_switch(kalshi_live):
    run = kalshi_live([("take", "YES", "BUY", 10)], {"posts": ["slow:60"]}, duration=7)
    assert run.result.code == 0, run.text[-4000:]
    assert len(run.posts()) == 1
    assert run.kill_engaged
    assert "CRITICAL" in run.text
    assert "ordre rempli" not in run.low
    _sane(run)


# --- kill switch -------------------------------------------------------------------------------------


def test_kill_switch_with_flatten_sells_by_reduce_only_ioc_and_refuses_buys(kalshi_live):
    steps = [("take", "YES", "BUY", 10), ("kill", True), ("wait", 4), ("take", "YES", "BUY", 5)]
    run = kalshi_live(steps, duration=14)
    assert run.result.code == 0, run.text[-4000:]
    bodies = run.bodies()
    assert len(bodies) == 2, run.text[-4000:]
    flatten = bodies[1]
    assert (flatten["side"], flatten["price"], flatten["time_in_force"]) == (
        "ask",
        "0.4100",
        "immediate_or_cancel",
    )
    assert flatten["reduce_only"] is True
    _count_ok(flatten, "10")
    assert run.step_line(3).split()[6] != "ok"  # achat refusé sous kill switch
    assert run.final() == (0.0, 0.0)
    assert run.kill_engaged
    _sane(run)


def test_kill_switch_without_flatten_still_allows_a_sell(kalshi_live):
    steps = [
        ("take", "YES", "BUY", 10),
        ("kill", False),
        ("wait", 2),
        ("take", "YES", "BUY", 5),
        ("take", "YES", "SELL", 10),
    ]
    run = kalshi_live(steps, duration=14)
    assert run.result.code == 0, run.text[-4000:]
    assert [(b["side"], b["price"]) for b in run.bodies()] == [("bid", "0.4400"), ("ask", "0.4100")]
    assert run.step_line(4).split()[6] == "ok"  # vente permise sous kill switch
    assert run.final() == (0.0, 0.0)
    _sane(run)


# --- état du compte et réconciliation ---------------------------------------------------------------


def test_account_balance_positions_and_resting_orders_are_read_at_start(kalshi_live):
    plan = {
        "positions": {TICKER: "-4.00"},
        "resting": [{"ticker": TICKER, "side": "bid", "price": "0.3000", "count": "5"}],
    }
    run = kalshi_live([], plan, duration=8)
    assert run.result.code == 0, run.text[-4000:]
    soldes = run.lines("SOLDES")
    assert soldes and "('USD', 250.0)" in soldes[-1], soldes[-1:]  # balance_dollars, pas les cents
    assert run.kind("balance") and run.kind("positions") and run.kind("orders_list")
    logged = [
        line for line in run.text.splitlines() if NO in line and "4" in line and "position" in line.lower()
    ]
    assert logged, run.text[-4000:]  # net −4 = 4 contrats NON
    resting = [line for line in run.text.splitlines() if "ord-0001" in line]
    assert resting and any("WARN" in line.upper() for line in resting), run.text[-4000:]
    assert run.posts() == [] and run.kind("cancel_order") == []  # un ordre externe n'est pas touché
    assert not run.kill_engaged
    _sane(run)
