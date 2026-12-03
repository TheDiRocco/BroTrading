"""D-036 : renfort tiré de la relecture indépendante du lot 6 (Polymarket) et de O-134 (D-027).

Contrat testé (registre, D-036) :
- A (M-1) : `modify_order`, `modify_orders` et `submit_order_list` ne transmettent rien, quels que soient
  leurs arguments : verdict refusé `ORDER_SHAPE`, WARN qui dit d'annuler puis de passer un nouvel ordre
  (pour une liste : les ordres un par un) ; l'ordre d'origine reste tel quel. Papier et live, toutes
  plateformes, kill switch posé ou non ;
- B (M-2) : à l'arrêt (fin de `--duration`, Ctrl+C), les ordres ouverts de la stratégie sont annulés sur
  toutes les plateformes avant l'arrêt du nœud, avec l'INFO « arrêt : annulation de N ordre(s)
  ouvert(s) » quand N > 0 ;
- C (M-2) : le kill switch annule tous les ordres ouverts des instruments concernés, quelle que soit la
  stratégie qui les a passés (`EXTERNAL` compris) ;
- D (m-1) : un prix à cours limité plus fin que la précision de l'instrument est refusé (« hors de la
  grille »), jamais arrondi en silence ;
- E (m-2) : un achat Polymarket marchand (prix ≥ prix vendeur de la dernière cotation), toute durée,
  engage au moins 1 pUSD ;
- F (m-3) : `polymarket setup` s'arrête (code 1) quand le SDK classe le signataire en clé de session ;
- G (m-4) : `polymarket setup` range les identifiants et avertit quand une variable
  `BROTRADING_POLYMARKET_*` masque le coffre (le nom, jamais la valeur) ;
- H (m-7) : gardes (le code d'avant D-036 les passe déjà) : frais papier, ventes en vol ;
- I (m-8, O-134) : expiration d'une transaction Jupiter Prediction sur deux lectures successives d'un
  statut absent, la hauteur lue juste avant dépassant `lastValidBlockHeight` de plus de 5 blocs ;
  `processed` n'est ni atterri ni absent ; sans issue au bout de `CHAIN_WAIT_MAX_SECS`, statut inconnu.

Bancs :
- papier : `brotrading run` en sous-processus contre le faux serveur Polymarket (doublure gelée étendue
  par `tests/fixtures/polymarket/polymarket_d036.py` : marché à frais, grille de 0,0001), avec FAKE ;
- CLI dans le processus : `polymarket setup` sur la doublure du SDK (`polymarket_double.py`, gelée) ;
- adaptateur Jupiter Prediction sans nœud, sur `tests/fixtures/jupiter_predict/jupiter_predict_d036.py`.

L'ordre étranger du point C est passé par l'API de base de Nautilus (`Strategy.submit_order`) avec un
`StrategyId` qui n'est pas celui de la stratégie (`EXTERNAL`, comme un ordre réconcilié au démarrage
live, et `AUTRE-001`) : il est dans le cache et au repos dans la Sandbox.

Aucun appel réseau réel, aucune vraie clé (valeurs factices construites à l'exécution).
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from solders.keypair import Keypair

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
POLY = FIXTURES / "polymarket"
PREDICT = FIXTURES / "jupiter_predict"
sys.path.insert(0, str(POLY))
sys.path.insert(0, str(PREDICT))

from jupiter_predict_d036 import PredictDoubleD036  # noqa: E402
from jupiter_predict_double import MARKET_ID  # noqa: E402
from jupiter_predict_double import read_journal as read_predict_journal  # noqa: E402
from polymarket_d036 import FEE_YES, MICRO_YES, fee  # noqa: E402
from polymarket_double import (  # noqa: E402
    API_KEY,
    API_PASSPHRASE,
    API_SECRET,
    DERIVED_KEY,
    DERIVED_PASSPHRASE,
    DERIVED_SECRET,
    FINE_YES,
    MAIN_YES,
    expect_signer,
    read_journal,
    sdk_transport_class,
)

FAKE = "DEMO/USD.FAKE"
EVM_KEY = "0x" + "4c" * 32  # clé de test, construite à l'exécution
NAMES = ("polymarket_api_key", "polymarket_api_secret", "polymarket_passphrase")
L2_VARIABLES = (
    "BROTRADING_POLYMARKET_API_KEY",
    "BROTRADING_POLYMARKET_API_SECRET",
    "BROTRADING_POLYMARKET_PASSPHRASE",
)
SHUTDOWN = re.compile(r"arrêt : annulation de (\d+) ordre\(s\) ouvert\(s\)", re.IGNORECASE)


# =====================================================================================================
# Banc papier : `brotrading run` en sous-processus, faux serveur Polymarket, FAKE en plus si demandé
# =====================================================================================================


def _code(template: str, **values: object) -> str:
    """Code d'une stratégie : chaque `__NOM__` du modèle devient `repr(valeur)`."""
    for name, value in values.items():
        template = template.replace(f"__{name}__", repr(value))
    return template


def _paper_config(strategy: str, instruments: list[str], fake: bool) -> str:
    listed = ", ".join(f'"{i}"' for i in instruments)
    text = (
        f"mode: paper\nstrategy: {strategy}\nrisk:\n  max_order_usd: 20\n"
        "paper:\n  starting_balance_usd: 1000\nvenues:\n"
    )
    if fake:
        text += "  fake:\n    enabled: true\n"
    return text + f"  polymarket:\n    enabled: true\n    instruments: [{listed}]\n"


def _scenario(journal: Path, argv: list[str]) -> str:
    return (
        "import sys\n"
        f"sys.path.insert(0, {str(POLY)!r})\n"
        "from polymarket_d036 import install_venue\n"
        f"install_venue({str(journal)!r}, {{}})\n"
        "from brotrading.cli import main\n"
        f"sys.exit(main({argv!r}))\n"
    )


class PaperRun:
    def __init__(self, code: int, text: str) -> None:
        self.code = code
        self.text = text

    def lines(self, prefix: str) -> list[str]:
        return [line for line in self.text.splitlines() if line.startswith(prefix)]

    def level(self, name: str) -> list[str]:
        """Lignes du journal de BroTrading à ce niveau (« WARNING », « INFO »…)."""
        found = []
        for line in self.text.splitlines():
            parts = line.split(maxsplit=3)
            if len(parts) == 4 and parts[2] == name:
                found.append(parts[3])
        return found

    def sent(self) -> list[str]:
        return [line for line in self.text.splitlines() if "ordre simulé" in line]

    def residual_orders(self) -> list[str]:
        """Ordres encore ouverts quand le nœud s'arrête (« Residual … Order(… », journal de Nautilus)."""
        return [line for line in self.text.splitlines() if "Residual" in line and "Order(" in line]

    def tail(self) -> str:
        return self.text[-6000:]


def _write_paper(tmp_path: Path, strategy: str, code: str, instruments: list[str], fake: bool) -> Path:
    (tmp_path / "strategies").mkdir(exist_ok=True)
    (tmp_path / "strategies" / f"{strategy}.py").write_text(code, encoding="utf-8")
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(_paper_config(strategy, instruments, fake), encoding="utf-8")
    return cfg


@pytest.fixture
def paper(bro_home, run_py, tmp_path):
    def _run(
        strategy: str, code: str, instruments: list[str], *, fake: bool = False, duration: int = 8
    ) -> PaperRun:
        cfg = _write_paper(tmp_path, strategy, code, instruments, fake)
        argv = ["run", "--config", str(cfg), "--duration", str(duration)]
        result = run_py(_scenario(tmp_path / "polymarket.jsonl", argv), timeout=150)
        return PaperRun(result.code, result.text)

    return _run


# =====================================================================================================
# A (M-1) : modify_order, modify_orders et submit_order_list ne transmettent rien
# =====================================================================================================

MODIF = '''\
import os
from pathlib import Path

from nautilus_trader.model import ClientOrderId, InstrumentId, OrderSide, Price, Quantity

from brotrading.risk import KillSwitch
from brotrading.strategies import BroStrategy

YES = __YES__
FAKE = __FAKE__


def essai(tag, call):
    try:
        verdict = call()
    except Exception as exc:  # noqa: BLE001 - l'oracle note l'exception
        print("MODIF", tag, "exception", type(exc).__name__, flush=True)
        return
    print("MODIF", tag, getattr(verdict, "ok", None), getattr(verdict, "code", None), flush=True)


class Modif(BroStrategy):
    name = "modif"

    def on_start(self):
        self.posed = False
        self.phase = 0
        self.ticks = 0
        self.ids = {}
        self.watch(YES)
        self.watch(FAKE)
        self.every(1, "tic")

    def on_quote(self, quote):
        if not self.posed and self.last_price(YES) and self.last_price(FAKE):
            self.posed = True
            print("POSE", self.limit(YES, "BUY", 10, 0.20).ok, self.limit(FAKE, "BUY", 0.02, 50.0).ok,
                  flush=True)

    def on_order_accepted(self, event):
        print("ACCEPTE", event.client_order_id, flush=True)

    def on_order_updated(self, event):
        print("MAJ", event.client_order_id, event.quantity, event.price, flush=True)

    def on_order_filled(self, event):
        print("REMPLI", event.client_order_id, flush=True)

    def _fake_order(self, price):
        return self.order_factory.limit(
            InstrumentId.from_str(FAKE), OrderSide.BUY, Quantity.from_str("0.010"), Price.from_str(price)
        )

    def _etat(self, tag):
        for order in sorted(self.cache.orders(), key=lambda o: o.ts_init):
            status = str(order.status).rsplit(".", 1)[-1]
            print("ETAT", tag, order.instrument_id, status, order.quantity, order.price, flush=True)

    def _first(self, orders):
        for order in sorted(orders, key=lambda o: o.ts_init):
            self.ids.setdefault(str(order.instrument_id), order.client_order_id)
        yes_id, fake_id = self.ids[YES], self.ids[FAKE]
        forty = Quantity.from_str("40")
        essai("quantite", lambda: self.modify_order(yes_id, quantity=forty))
        essai("prix", lambda: self.modify_order(yes_id, price=Price.from_str("0.2500")))
        essai("sans_changement", lambda: self.modify_order(yes_id))
        essai("ordre", lambda: self.modify_order(self.cache.order(yes_id), quantity=forty))
        essai("texte", lambda: self.modify_order(str(yes_id), quantity=forty))
        essai("fake", lambda: self.modify_order(fake_id, price=Price.from_str("51.00")))
        essai("inconnu", lambda: self.modify_order(ClientOrderId("O-INCONNU-1"), quantity=forty))
        essai("plusieurs", lambda: self.modify_orders([(yes_id, Quantity.from_str("20"), None, None)]))
        essai("plusieurs_vide", lambda: self.modify_orders([]))
        essai("liste", lambda: self.submit_order_list([self._fake_order("49.00"), self._fake_order("48.00")]))
        try:
            bracket = self.order_factory.bracket(
                InstrumentId.from_str(FAKE), OrderSide.BUY, Quantity.from_str("0.010"),
                tp_price=Price.from_str("150.00"), sl_trigger_price=Price.from_str("60.00"),
            )
        except Exception as exc:  # noqa: BLE001
            print("BRACKET", type(exc).__name__, flush=True)
        else:
            essai("liste_bracket", lambda: self.submit_order_list(bracket))

    def on_timer(self, name):
        self.ticks += 1
        orders = list(self.cache.orders())
        if self.phase == 0:
            if len(orders) >= 2 and all("ACCEPTED" in str(o.status) for o in orders):
                self.phase, self.ticks = 1, 0
                self._first(orders)
        elif self.phase == 1 and self.ticks >= 2:
            self.phase, self.ticks = 2, 0
            self._etat("avant")
            KillSwitch(Path(os.environ["BROTRADING_HOME"])).engage("oracle D-036 : modification sous kill")
            forty = Quantity.from_str("40")
            essai("kill_quantite", lambda: self.modify_order(self.ids[YES], quantity=forty))
            essai("kill_plusieurs", lambda: self.modify_orders([(self.ids[YES], forty, None, None)]))
            essai("kill_liste", lambda: self.submit_order_list([self._fake_order("47.00")]))
        elif self.phase == 2 and self.ticks >= 2:
            self.phase = 3
            self._etat("apres")
            essai("annule", lambda: self.modify_order(self.ids[YES], quantity=Quantity.from_str("40")))
'''

MODIF_TAGS = (
    "quantite",
    "prix",
    "sans_changement",
    "ordre",
    "texte",
    "fake",
    "inconnu",
    "plusieurs",
    "plusieurs_vide",
    "liste",
    "liste_bracket",
    "kill_quantite",
    "kill_plusieurs",
    "kill_liste",
    "annule",
)


def _etat(run: PaperRun, tag: str) -> dict[str, tuple[str, str, str]]:
    rows = {}
    for line in run.lines(f"ETAT {tag} "):
        _, _, iid, status, qty, price = line.split()
        rows[iid] = (status, qty, price)
    return rows


def test_a_modify_and_order_lists_send_nothing_in_paper(paper):
    """Papier, Polymarket et FAKE, kill switch posé ou non : rien ne part, l'ordre reste tel quel."""
    run = paper(
        "modif", _code(MODIF, YES=MAIN_YES, FAKE=FAKE), [MAIN_YES], fake=True, duration=10
    )
    assert run.code == 0, run.tail()
    assert run.lines("POSE True True"), run.tail()
    verdicts = {line.split()[1]: line.split(maxsplit=2)[2] for line in run.lines("MODIF ")}
    for tag in MODIF_TAGS:
        assert verdicts.get(tag) == "False ORDER_SHAPE", (
            f"{tag} : verdict {verdicts.get(tag)!r} au lieu d'un refus ORDER_SHAPE\n{run.tail()}"
        )
    assert not run.lines("MAJ "), f"une modification a été transmise : {run.lines('MAJ ')}"
    assert len(run.lines("ACCEPTE ")) == 2, f"un ordre d'une liste a été transmis\n{run.tail()}"
    assert not run.lines("REMPLI "), run.tail()
    assert len(run.sent()) == 2, run.sent()
    before = _etat(run, "avant")
    assert before.get(MAIN_YES) == ("ACCEPTED", "10.000000", "0.2000"), before
    assert before.get(FAKE) == ("ACCEPTED", "0.020", "50.00"), before
    after = _etat(run, "apres")
    assert after.get(MAIN_YES) == ("CANCELED", "10.000000", "0.2000"), after  # annulé par le kill, intact
    warnings = [w.lower() for w in run.level("WARNING")]
    assert any("annul" in w and re.search(r"nouv(el|eau)", w) for w in warnings), (
        f"aucun WARN qui dise d'annuler puis de passer un nouvel ordre\n{warnings[-10:]}"
    )
    assert "Traceback" not in run.text


class _StubCache:
    """Cache d'une stratégie hors nœud : vide."""

    def order(self, *_args, **_kwargs):
        return None

    def orders(self, *_args, **_kwargs):
        return []

    def orders_open(self, *_args, **_kwargs):
        return []

    def instrument(self, *_args, **_kwargs):
        return None

    def quote(self, *_args, **_kwargs):
        return None

    def __getattr__(self, _name):
        return lambda *args, **kwargs: None


class _Collect(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def _live_probe(home: Path):
    """Stratégie hors nœud en mode live (cache vide) : aucun envoi possible n'y est attendu."""
    from nautilus_trader.model import StrategyId
    from nautilus_trader.trading import StrategyConfig

    from brotrading.risk import DailyPnl, KillSwitch
    from brotrading.strategies import BroStrategy
    from brotrading.strategies.base import BroServices

    class Probe(BroStrategy):
        name = "probe"

        @property
        def cache(self):
            return _StubCache()

    services = BroServices(mode="live", kill=KillSwitch(home), pnl=DailyPnl(home), data_dir=home)
    return Probe(StrategyConfig(strategy_id=StrategyId("probe-001")), services=services)


def _any_arguments():
    from nautilus_trader.model import ClientOrderId, Price, Quantity

    forty = Quantity.from_str("40")
    return [
        ("modify_order", (ClientOrderId("O-1"),), {"quantity": forty}),
        ("modify_order", (ClientOrderId("O-1"),), {"price": Price.from_str("0.50")}),
        ("modify_order", ("O-1",), {}),
        ("modify_order", (None,), {}),
        ("modify_order", (object(),), {"quantity": forty, "price": Price.from_str("0.50")}),
        ("modify_orders", ([(ClientOrderId("O-1"), forty, None, None)],), {}),
        ("modify_orders", ([],), {}),
        ("modify_orders", (), {}),
        ("submit_order_list", (None,), {}),
        ("submit_order_list", ([object(), object()],), {}),
        ("submit_order_list", ("liste",), {"position_id": None, "client_id": None}),
    ]


@pytest.mark.parametrize("kill", [False, True], ids=["sans_kill", "sous_kill"])
def test_a_modify_and_order_lists_are_refused_whatever_the_arguments_in_live(bro_home, kill):
    from brotrading.risk import KillSwitch
    from brotrading.verdict import Verdict

    if kill:
        KillSwitch(bro_home).engage("oracle D-036")
    logger = logging.getLogger("brotrading")
    for method, args, kwargs in _any_arguments():
        strategy = _live_probe(bro_home)  # une stratégie neuve par appel : aucun WARN espacé
        handler, level = _Collect(), logger.level
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
        try:
            verdict = getattr(strategy, method)(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - un refus est un verdict, jamais une exception
            pytest.fail(f"{method}{args} lève {type(exc).__name__} : {exc}")
        finally:
            logger.removeHandler(handler)
            logger.setLevel(level)
        assert isinstance(verdict, Verdict), f"{method}{args} rend {verdict!r}, pas un verdict"
        assert not verdict.ok and verdict.code == "ORDER_SHAPE", f"{method}{args} : {verdict!r}"
        warnings = [r.getMessage().lower() for r in handler.records if r.levelno == logging.WARNING]
        if method == "submit_order_list":
            wanted = [w for w in warnings if re.search(r"un (par|à) un", w)]
            assert wanted, f"{method} : aucun WARN « un par un » ({warnings})"
        else:
            wanted = [w for w in warnings if "annul" in w and re.search(r"nouv(el|eau)", w)]
            assert wanted, f"{method} : aucun WARN « annuler puis nouvel ordre » ({warnings})"


# =====================================================================================================
# B (M-2) : à l'arrêt, les ordres ouverts de la stratégie sont annulés avant l'arrêt du nœud
# =====================================================================================================

ARRET = '''\
from brotrading.strategies import BroStrategy

YES = __YES__
FINE = __FINE__
FAKE = __FAKE__
TAKE = __TAKE__


class Arret(BroStrategy):
    name = "arret"

    def on_start(self):
        self.posed = False
        self.accepted = 0
        for iid in (YES, FINE, FAKE):
            self.watch(iid)

    def on_quote(self, quote):
        if self.posed or not all(self.last_price(iid) for iid in (YES, FINE, FAKE)):
            return
        self.posed = True
        verdicts = [
            self.limit(YES, "BUY", 10, 0.20),
            self.limit(FINE, "BUY", 10, 0.110),
            self.limit(FAKE, "BUY", 0.02, 50.0),
        ]
        if TAKE:
            verdicts.append(self.take(YES, "BUY", 10))  # rempli tout de suite : plus ouvert à l'arrêt
        print("POSE", [v.ok for v in verdicts], flush=True)

    def on_order_accepted(self, event):
        self.accepted += 1
        print("ACCEPTE", event.client_order_id, flush=True)
        if self.accepted == 3:
            print("PRET", flush=True)

    def on_order_filled(self, event):
        print("REMPLI", event.order_side, event.last_qty, event.instrument_id, flush=True)
'''


def _shutdown_counts(text: str) -> list[int]:
    return [int(m.group(1)) for m in SHUTDOWN.finditer(text)]


def test_b_open_orders_are_canceled_at_the_end_of_duration_on_every_platform(paper):
    code = _code(ARRET, YES=MAIN_YES, FINE=FINE_YES, FAKE=FAKE, TAKE=True)
    run = paper("arret", code, [MAIN_YES, FINE_YES], fake=True, duration=7)
    assert run.code == 0, run.tail()
    assert run.lines("POSE [True, True, True, True]"), run.tail()
    assert len(run.lines("REMPLI ")) == 1, run.tail()  # l'achat immédiat : clos, pas compté
    assert _shutdown_counts(run.text) == [3], (
        f"INFO « arrêt : annulation de 3 ordre(s) ouvert(s) » attendu une fois\n{run.tail()}"
    )
    stop = run.text.index("durée atteinte")
    assert SHUTDOWN.search(run.text, stop), "annulation annoncée avant la fin de la durée"
    assert run.residual_orders() == [], (
        "ordres encore ouverts à l'arrêt du nœud (GTC laissés au repos)\n" + "\n".join(run.residual_orders())
    )
    assert "arrêt propre" in run.text
    assert "Traceback" not in run.text


class _Reader:
    """Lit la sortie d'un processus dans un fil, pour attendre une ligne sans bloquer le test."""

    def __init__(self, proc: subprocess.Popen) -> None:
        self.lines: list[str] = []
        self._thread = threading.Thread(target=self._read, args=(proc,), daemon=True)
        self._thread.start()

    def _read(self, proc: subprocess.Popen) -> None:
        for line in proc.stdout:
            self.lines.append(line)

    def wait_for(self, marker: str, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if any(marker in line for line in list(self.lines)):
                return True
            time.sleep(0.05)
        return False

    def text(self) -> str:
        self._thread.join(timeout=10)
        return "".join(self.lines)


@pytest.mark.skipif(os.name == "nt", reason="SIGINT envoyé par signal POSIX")
def test_b_open_orders_are_canceled_on_ctrl_c(bro_home, tmp_path):
    code = _code(ARRET, YES=MAIN_YES, FINE=FINE_YES, FAKE=FAKE, TAKE=False)
    cfg = _write_paper(tmp_path, "arret", code, [MAIN_YES, FINE_YES], fake=True)
    script = tmp_path / "scenario_ctrl_c.py"
    argv = ["run", "--config", str(cfg)]  # sans durée : tourne jusqu'à Ctrl+C
    script.write_text(_scenario(tmp_path / "polymarket.jsonl", argv), encoding="utf-8")
    env = dict(os.environ)
    env.pop("PYTHONUNBUFFERED", None)
    env["PYTHONUTF8"] = "1"
    proc = subprocess.Popen(
        [sys.executable, str(script)], cwd=tmp_path, env=env, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
    )
    reader = _Reader(proc)
    try:
        assert reader.wait_for("PRET", 90), reader.text()[-5000:]
        time.sleep(0.5)
        proc.send_signal(signal.SIGINT)
        proc.wait(timeout=90)
    finally:
        if proc.poll() is None:
            proc.kill()
    text = reader.text()
    assert proc.returncode == 0, text[-5000:]
    assert _shutdown_counts(text) == [3], (
        f"INFO « arrêt : annulation de 3 ordre(s) ouvert(s) » attendu une fois\n{text[-5000:]}"
    )
    residual = [line for line in text.splitlines() if "Residual" in line and "Order(" in line]
    assert residual == [], "ordres encore ouverts après Ctrl+C\n" + "\n".join(residual)
    assert "arrêt propre" in text


# =====================================================================================================
# C (M-2) : le kill switch annule aussi les ordres ouverts d'une autre stratégie (EXTERNAL compris)
# =====================================================================================================

TUEUR = '''\
import os
from pathlib import Path

from nautilus_trader.core import UUID4
from nautilus_trader.model import (
    ClientOrderId,
    InstrumentId,
    LimitOrder,
    OrderSide,
    Price,
    Quantity,
    StrategyId,
    TimeInForce,
)
from nautilus_trader.trading import Strategy

from brotrading.risk import KillSwitch
from brotrading.strategies import BroStrategy

YES = __YES__
FINE = __FINE__


class Tueur(BroStrategy):
    name = "tueur"

    def on_start(self):
        self.step = 0
        self.watch(YES)
        self.watch(FINE)
        self.every(1, "tic")

    def on_quote(self, quote):
        if self.step == 0 and self.last_price(YES) and self.last_price(FINE):
            self.step = 1
            print("ACHAT", self.take(YES, "BUY", 10).ok, flush=True)

    def on_order_filled(self, event):
        print("REMPLI", event.order_side, event.last_qty, event.instrument_id, flush=True)

    def _foreign(self, strategy, iid, coid, price):
        """Ordre d'une autre stratégie, passé par l'API de base de Nautilus (hors de BroTrading)."""
        order = LimitOrder(
            self.trader_id, StrategyId(strategy), InstrumentId.from_str(iid), ClientOrderId(coid),
            OrderSide.BUY, Quantity.from_str("10"), Price.from_str(price), TimeInForce.GTC,
            False, False, False, UUID4(), self.clock.timestamp_ns(),
        )
        Strategy.submit_order(self, order)

    def on_timer(self, name):
        orders = sorted(self.cache.orders(), key=lambda o: o.ts_init)
        rows = [
            (str(o.client_order_id), str(o.strategy_id), str(o.status).rsplit(".", 1)[-1]) for o in orders
        ]
        print("ETAT", rows, "POSITION", round(self.position(YES), 6), flush=True)
        if self.step == 1 and self.position(YES) >= 10:
            self.step = 2
            print("PROPRE", self.limit(FINE, "BUY", 10, 0.110).ok, flush=True)
            self._foreign("EXTERNAL", FINE, "O-EXTERNE-1", "0.111")
            self._foreign("AUTRE-001", YES, "O-AUTRE-1", "0.21")
        elif self.step == 2:
            resting = [o for o in orders if "ACCEPTED" in str(o.status)]
            if len(resting) == 3:
                self.step = 3
                KillSwitch(Path(os.environ["BROTRADING_HOME"])).engage("oracle D-036", flatten=True)
                print("KILL", flush=True)
'''


def test_c_kill_switch_cancels_open_orders_of_every_strategy(paper):
    run = paper("tueur", _code(TUEUR, YES=MAIN_YES, FINE=FINE_YES), [MAIN_YES, FINE_YES], duration=11)
    assert run.code == 0, run.tail()
    assert run.lines("ACHAT True") and run.lines("PROPRE True"), run.tail()
    assert run.lines("KILL"), f"les ordres étrangers ne sont jamais arrivés au repos\n{run.tail()}"
    last = run.lines("ETAT ")[-1]
    for coid, owner in (("O-EXTERNE-1", "EXTERNAL"), ("O-AUTRE-1", "AUTRE-001")):
        assert f"('{coid}', '{owner}', 'CANCELED')" in last, (
            f"ordre {coid} ({owner}) toujours ouvert après le kill switch : {last}"
        )
    own = dict(re.findall(r"\('([^']+)', 'tueur-001', '([A-Z_]+)'\)", last))
    assert "CANCELED" in own.values(), last  # l'ordre au repos de la stratégie elle-même
    # Plus d'ordre ouvert sur POLYMARKET : la liquidation demandée par le kill passe.
    assert "POSITION 0.0" in last, f"position non soldée : {last}"
    assert "liquidation terminée" in run.text, run.tail()
    assert "Traceback" not in run.text


# =====================================================================================================
# D (m-1) : un prix plus fin que la précision de l'instrument est refusé, jamais arrondi
# E (m-2) : un achat Polymarket marchand engage au moins 1 pUSD, toute durée
# =====================================================================================================

PAS = '''\
from brotrading.strategies import BroStrategy

STEPS = __STEPS__
WATCH = __WATCH__


class Pas(BroStrategy):
    name = "pas"

    def on_start(self):
        self.done = False
        for iid in WATCH:
            self.watch(iid)

    def on_quote(self, quote):
        if self.done or not all(self.last_price(iid) for iid in WATCH):
            return
        self.done = True
        for index, (iid, side, qty, price, tif) in enumerate(STEPS):
            verdict = self.limit(iid, side, qty, price, tif=tif)
            outcome = "ok" if verdict.ok else f"{verdict.code} {verdict.reason}"
            print("ETAPE", index, outcome, flush=True)

    def on_order_filled(self, event):
        print("REMPLI", event.instrument_id, event.order_side, event.last_qty, event.last_px, flush=True)
'''


def _steps(run: PaperRun) -> dict[int, str]:
    return {int(line.split()[1]): line.split(maxsplit=2)[2] for line in run.lines("ETAPE ")}


def test_d_finer_price_than_the_grid_is_refused_on_polymarket(paper):
    steps = [
        (MAIN_YES, "BUY", 10, 0.30004, "GTC"),  # 0 : pas 0,01, précision 4 : 5 décimales
        (MICRO_YES, "BUY", 10, 0.30004, "GTC"),  # 1 : pas 0,0001 (l'exemple du contrat)
        (MICRO_YES, "BUY", 10, 0.3001, "GTC"),  # 2 : sur la grille fine : permis (au repos)
        (MAIN_YES, "BUY", 10, 0.3, "GTC"),  # 3 : 0,3 (flottant inexact) : permis (au repos)
    ]
    code = _code(PAS, STEPS=steps, WATCH=[MAIN_YES, MICRO_YES])
    run = paper("pas", code, [MAIN_YES, MICRO_YES], duration=6)
    assert run.code == 0, run.tail()
    found = _steps(run)
    for index in (0, 1):
        outcome = found.get(index, "")
        assert outcome.startswith("ORDER_SHAPE") and "grille" in outcome.lower(), (
            f"étape {index} : {outcome!r} (prix 0.30004 arrondi en silence ?)\n{run.tail()}"
        )
    assert found.get(2) == "ok" and found.get(3) == "ok", found
    sent = run.sent()
    assert len(sent) == 2, sent  # rien d'autre n'est parti
    assert any(MICRO_YES in line and "à 0.3001" in line for line in sent), sent
    assert any(MAIN_YES in line and "à 0.3000" in line for line in sent), sent
    assert not run.lines("REMPLI "), run.tail()
    assert "Traceback" not in run.text


def test_d_finer_price_than_the_precision_is_refused_on_fake_too(paper):
    steps = [
        (FAKE, "BUY", 0.02, 50.004, "GTC"),  # 0 : précision 2
        (FAKE, "BUY", 0.02, 50.01, "GTC"),  # 1 : permis (au repos)
    ]
    code = _code(PAS, STEPS=steps, WATCH=[FAKE])
    run = paper("pas", code, [MAIN_YES], fake=True, duration=5)
    assert run.code == 0, run.tail()
    found = _steps(run)
    outcome = found.get(0, "")
    assert outcome.startswith("ORDER_SHAPE") and "grille" in outcome.lower(), (
        f"FAKE : {outcome!r} (prix 50.004 arrondi en silence ?)\n{run.tail()}"
    )
    assert found.get(1) == "ok", found
    sent = run.sent()
    assert len(sent) == 1 and "à 50.01" in sent[0], sent


def test_e_marketable_polymarket_buy_of_any_duration_commits_at_least_one_pusd(paper):
    # FINE : 0,123 / 0,127, pas 0,001, minimum 5 parts.
    steps = [
        (FINE_YES, "BUY", 5, 0.127, "GTC"),  # 0 : au prix vendeur, 0,635 pUSD : refusé
        (FINE_YES, "BUY", 5, 0.130, "GTC"),  # 1 : au-delà du prix vendeur, 0,65 pUSD : refusé
        (FINE_YES, "BUY", 5, 0.126, "GTC"),  # 2 : sous le prix vendeur (au repos), 0,63 pUSD : permis
        (FINE_YES, "BUY", 8, 0.127, "GTC"),  # 3 : marchand, 1,016 pUSD : permis (rempli)
    ]
    code = _code(PAS, STEPS=steps, WATCH=[FINE_YES])
    run = paper("pas", code, [FINE_YES], duration=6)
    assert run.code == 0, run.tail()
    found = _steps(run)
    for index in (0, 1):
        outcome = found.get(index, "")
        assert outcome.startswith("ORDER_SHAPE") and "pusd" in outcome.lower(), (
            f"étape {index} : {outcome!r} (achat marchand GTC sous 1 pUSD)\n{run.tail()}"
        )
    assert found.get(2) == "ok" and found.get(3) == "ok", found
    assert len(run.sent()) == 2, run.sent()
    fills = run.lines("REMPLI ")
    assert len(fills) == 1 and "BUY 8" in fills[0], fills
    assert "Traceback" not in run.text


# =====================================================================================================
# F (m-3) et G (m-4) : `polymarket setup`
# =====================================================================================================


def _signer() -> str:
    from eth_account import Account

    return Account.from_key(EVM_KEY).address


@pytest.fixture
def setup_env(bro_home, tmp_path, monkeypatch):
    """Installe la doublure du SDK (gelée) ; rend un lanceur qui rend le journal."""
    import polymarket.clients.secure as secure

    journal = tmp_path / "sdk.jsonl"
    journal.write_text("", encoding="utf-8")
    expect_signer(_signer())
    monkeypatch.setenv("BROTRADING_EVM_PRIVATE_KEY", EVM_KEY)

    def _plan(plan: dict | None = None) -> Path:
        monkeypatch.setattr(secure, "SyncTransport", sdk_transport_class(journal, plan or {}))
        return journal

    return _plan


def _vault() -> dict[str, str | None]:
    """Contenu du coffre lui-même, sans les variables d'environnement qui le masquent."""
    from brotrading.secrets import SecretStore

    env = {"BROTRADING_KEYRING": "memory", "BROTRADING_HOME": os.environ["BROTRADING_HOME"]}
    store = SecretStore(env=env)
    values = {}
    for name in NAMES:
        secret = store.get(name)
        values[name] = secret.get_secret_value() if secret else None
    return values


def _calls(journal: Path) -> list[tuple[str, str, str]]:
    return [(e["method"], e["host"], e["path"]) for e in read_journal(journal) if e["kind"] == "sdk"]


def _no_remote_write_beyond_the_key(journal: Path) -> None:
    calls = _calls(journal)
    assert not [c for c in calls if c[2] == "/submit"], calls
    assert not [c for c in calls if "polygon" in c[1] or "rpc" in c[1]], calls
    writes = [c for c in calls if c[0] not in ("GET", "HEAD")]
    assert all(c[2] == "/auth/api-key" for c in writes), writes


def _no_secret_in(text: str) -> None:
    for value in (
        EVM_KEY,
        EVM_KEY[2:],
        API_KEY,
        API_SECRET,
        API_PASSPHRASE,
        DERIVED_KEY,
        DERIVED_SECRET,
        DERIVED_PASSPHRASE,
    ):
        assert value not in text, "secret affiché"
    assert "Traceback" not in text


def _no_snippet(text: str) -> None:
    assert "signature_type:" not in text, f"extrait de config affiché :\n{text}"
    assert 'funder: "' not in text, f"extrait de config affiché :\n{text}"
    assert "brotrading.yaml" not in text, f"extrait de config affiché :\n{text}"


@pytest.mark.parametrize("kind", ["proxy", "safe"])
def test_f_setup_stops_when_the_sdk_sees_a_session_key(setup_env, cli, kind):
    # Un funder qui ne dérive pas du signataire : le SDK classe l'ensemble en SESSION_KEY.
    journal = setup_env()
    funder = "0x" + "ab" * 20
    result = cli("polymarket", "setup", "--signature-type", kind, "--funder", funder, stdin="oui\n")
    assert result.code == 1, result.text
    assert "session" in result.text.lower(), f"message sans mention de la clé de session :\n{result.text}"
    assert _vault() == dict.fromkeys(NAMES), "identifiants rangés malgré la clé de session"
    _no_snippet(result.text)
    _no_remote_write_beyond_the_key(journal)
    _no_secret_in(result.text)


def test_f_setup_still_works_for_a_funder_derived_from_the_signer(setup_env, cli):
    from polymarket._internal.wallet import derive_proxy_wallet_address
    from polymarket.environments import PRODUCTION

    journal = setup_env()
    proxy = derive_proxy_wallet_address(_signer(), PRODUCTION._config.wallet_derivation)
    result = cli("polymarket", "setup", "--signature-type", "proxy", "--funder", str(proxy), stdin="oui\n")
    assert result.code == 0, result.text
    assert "signature_type: proxy" in result.text, result.text
    assert _vault()["polymarket_api_key"] == API_KEY
    _no_remote_write_beyond_the_key(journal)
    _no_secret_in(result.text)


@pytest.mark.parametrize("variable", L2_VARIABLES)
def test_g_setup_stores_and_names_the_variable_that_masks_the_vault(
    setup_env, cli, monkeypatch, caplog, variable
):
    journal = setup_env()
    value = "valeur-env-" + os.urandom(6).hex()  # factice, construite à l'exécution
    monkeypatch.setenv(variable, value)
    with caplog.at_level(logging.WARNING):
        result = cli("polymarket", "setup", stdin="oui\n")
    text = result.text + caplog.text
    assert result.code == 0, text
    assert _vault() == {
        "polymarket_api_key": API_KEY,
        "polymarket_api_secret": API_SECRET,
        "polymarket_passphrase": API_PASSPHRASE,
    }, "identifiants non rangés dans le coffre"
    assert variable in text, f"aucun avertissement ne nomme {variable} :\n{text}"
    assert value not in text, "valeur de la variable affichée"
    for other in L2_VARIABLES:
        if other != variable:
            assert other not in text, f"{other} nommée alors qu'elle n'est pas posée :\n{text}"
    _no_remote_write_beyond_the_key(journal)
    _no_secret_in(text)


# =====================================================================================================
# H (m-7) : gardes, frais papier et ventes en vol
# =====================================================================================================

FRAIS = '''\
from brotrading.strategies import BroStrategy

FEE = __FEE__


class Frais(BroStrategy):
    name = "frais"

    def on_start(self):
        self.step = 0
        self.watch(FEE)
        self.every(1, "tic")

    def on_quote(self, quote):
        if self.step == 0 and self.last_price(FEE):
            self.step = 1
            print("ACHAT", self.take(FEE, "BUY", 10).ok, flush=True)

    def on_order_filled(self, event):
        print("REMPLI", event.order_side, event.last_qty, event.last_px, event.commission, flush=True)
        if self.step == 1:
            self.step = 2
            print("VENTE", self.take(FEE, "SELL", 10).ok, flush=True)
        elif self.step == 2:
            self.step = 3

    def on_timer(self, name):
        if self.step == 3:
            print("BILAN", round(self.position(FEE), 6), round(self.pnl_today(), 6),
                  sorted(self.balances("POLYMARKET").items()), flush=True)
'''


def test_h_paper_fees_are_charged_and_the_pnl_is_net_of_fees(paper):
    """Garde : marché à `feeSchedule` (taux 0,08) ; achat IOC de 10 à 0,50 puis vente IOC à 0,48."""
    run = paper("frais", _code(FRAIS, FEE=FEE_YES), [FEE_YES], duration=6)
    assert run.code == 0, run.tail()
    fills = [line.split() for line in run.lines("REMPLI ")]
    expected = [("BUY", 10.0, 0.50), ("SELL", 10.0, 0.48)]
    assert [(f[1], float(f[2]), float(f[3])) for f in fills] == expected, fills
    buy_fee, sell_fee = fee(10, 0.50), fee(10, 0.48)
    assert [f[5] for f in fills] == ["pUSD", "pUSD"], fills
    assert float(fills[0][4]) == pytest.approx(buy_fee, abs=1e-6), fills[0]  # frais comptés en papier
    assert float(fills[1][4]) == pytest.approx(sell_fee, abs=1e-6), fills[1]
    bilan = run.lines("BILAN ")
    assert bilan, run.tail()
    _, position, pnl, balances = bilan[-1].split(maxsplit=3)
    assert float(position) == 0.0
    assert float(pnl) == pytest.approx(10 * (0.48 - 0.50) - buy_fee - sell_fee, abs=1e-6), bilan[-1]
    balance = float(re.search(r"'pUSD', ([0-9.]+)", balances).group(1))
    assert balance == pytest.approx(1000 - 5.0 + 4.8 - buy_fee - sell_fee, abs=1e-6), bilan[-1]
    assert _shutdown_counts(run.text) == []  # B : rien d'ouvert à l'arrêt, aucun INFO d'annulation
    assert "Traceback" not in run.text


VOL = '''\
from brotrading.strategies import BroStrategy

YES = __YES__


class Vol(BroStrategy):
    name = "vol"

    def on_start(self):
        self.step = 0
        self.watch(YES)
        self.every(1, "tic")

    def on_quote(self, quote):
        if self.step == 0 and self.last_price(YES):
            self.step = 1
            print("ACHAT", self.take(YES, "BUY", 10).ok, flush=True)

    def on_order_filled(self, event):
        print("REMPLI", event.order_side, event.last_qty, flush=True)
        if self.step == 1:
            self.step = 2
            first = self.take(YES, "SELL", 6)
            second = self.take(YES, "SELL", 6)  # la première est encore en vol
            for tag, verdict in (("premiere", first), ("seconde", second)):
                print("VENTE", tag, "ok" if verdict.ok else f"{verdict.code} {verdict.reason}", flush=True)

    def on_timer(self, name):
        if self.step == 2:
            print("POSITION", round(self.position(YES), 6), flush=True)
'''


def test_h_two_chained_ioc_sells_beyond_the_position_refuse_the_second(paper):
    """Garde : 10 parts tenues, deux ventes IOC de 6 enchaînées : la seconde est refusée."""
    run = paper("vol", _code(VOL, YES=MAIN_YES), [MAIN_YES], duration=6)
    assert run.code == 0, run.tail()
    assert run.lines("VENTE premiere ok"), run.tail()
    second = run.lines("VENTE seconde ")
    assert second and "ORDER_SHAPE" in second[0] and "position longue" in second[0], second or run.tail()
    assert run.lines("REMPLI ")[1:] == ["REMPLI SELL 6.000000"], run.lines("REMPLI ")
    assert len(run.sent()) == 2, run.sent()
    assert run.lines("POSITION ")[-1] == "POSITION 4.0", run.lines("POSITION ")
    assert "Traceback" not in run.text


# =====================================================================================================
# I (m-8, O-134) : expiration d'une transaction Jupiter Prediction (adaptateur sans nœud)
# =====================================================================================================

YES_PREDICT = f"{MARKET_ID}-YES.JUPPRED"
RPC_URL = "https://rpc.doublure.test"
PREDICT_KEY = "jup-doublure-d036"  # secret-scan: allow clé factice de la doublure
MARGIN = 5


class _Clock:
    @staticmethod
    def timestamp_ns() -> int:
        return time.time_ns()


class _Quotes:
    """Cotation OUI récente (0,62 / 0,65), vue par l'adaptateur comme le cache du nœud."""

    def quote(self, _instrument_id):
        ts = time.time_ns()
        return SimpleNamespace(bid_price="0.62", ask_price="0.65", ts_event=ts, ts_init=ts)


def _bare_init(self, **kwargs) -> None:
    """`ExecutionClient.__init__` sans nœud : seuls le cache et l'horloge servent à l'adaptateur."""
    self.cache = kwargs.get("cache")
    self.clock = kwargs.get("clock")


def _instrumented(cls):
    class Instrumented(cls):
        def _event(self, kind: str, order, **info) -> None:
            self.bench_events.append((kind, str(order.client_order_id), {**info, "t": time.monotonic()}))

        def generate_order_submitted(self, order, *args, **kwargs):
            self._event("submitted", order)

        def generate_order_accepted(self, order, *args, **kwargs):
            self._event("accepted", order)

        def generate_order_rejected(self, order, reason, *args, **kwargs):
            self._event("rejected", order, reason=str(reason))

        def generate_order_updated(self, order, venue_order_id, quantity, *args, **kwargs):
            self._event("updated", order, qty=str(quantity))

        def generate_order_filled(self, order, venue_order_id, venue_position_id, trade_id, last_qty, *a):
            self._event("filled", order, qty=str(last_qty))

        def generate_account_state(self, *args, **kwargs):
            pass

        def create_task(self, coroutine, name="background"):
            task = asyncio.get_running_loop().create_task(coroutine, name=name)
            self.bench_tasks.append(task)
            return task

    return Instrumented


class ChainBench:
    def __init__(self, client, journal: Path, home: Path, last_valid: int) -> None:
        self.client = client
        self.journal = journal
        self.home = home
        self.last_valid = last_valid
        self.entries: list[dict] = []
        self.records: list[logging.LogRecord] = []
        self.trace_path = home / "inflight" / "jupiter_predict.json"

    def run(self, timeout: float = 90.0) -> ChainBench:
        from nautilus_trader.model import InstrumentId, OrderSide, OrderType, Quantity

        client = self.client
        client.bench_events, client.bench_tasks = [], []
        order = SimpleNamespace(  # achat de 6 USD, au marché
            client_order_id="O-ACHAT-1",
            instrument_id=InstrumentId.from_str(YES_PREDICT),
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=Quantity.from_str("6"),
            is_quote_quantity=True,
        )

        async def scenario() -> None:
            await client._connect()
            try:
                await client._submit_order(SimpleNamespace(order=order))
                busy = [t for t in client.bench_tasks if not t.done() and "sold" not in t.get_name()]
                if busy:
                    await asyncio.wait(busy)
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
        self.entries = read_predict_journal(self.journal)
        return self

    def of(self, kind: str) -> list[dict]:
        return [e[2] for e in self.client.bench_events if e[0] == kind]

    def rejections(self) -> list[dict]:
        return self.of("rejected")

    def rpc(self, method: str, until: float | None = None) -> list[dict]:
        return [
            e
            for e in self.entries
            if e.get("kind") == "rpc" and e.get("rpc_method") == method and (until is None or e["t"] <= until)
        ]

    def status_reads(self, until: float | None = None) -> list[tuple[int | None, str]]:
        """(hauteur lue juste avant, état rendu) de chaque lecture de statut, dans l'ordre."""
        height, reads = None, []
        for e in self.entries:
            if e.get("kind") != "rpc" or (until is not None and e["t"] > until):
                continue
            if e.get("rpc_method") == "getBlockHeight":
                height = e["height"]
            elif e.get("rpc_method") == "getSignatureStatuses":
                reads.append((height, e["state"]))
        return reads

    def messages(self, level: int) -> list[str]:
        return [r.getMessage() for r in self.records if r.levelno == level]

    @property
    def kill_engaged(self) -> bool:
        from brotrading.risk import KillSwitch

        return KillSwitch(self.home).engaged

    def summary(self) -> str:
        reads = self.status_reads()
        logs = [f"{r.levelname} {r.getMessage()}" for r in self.records if r.levelno >= logging.WARNING]
        events = [(e[0], {k: v for k, v in e[2].items() if k != "t"}) for e in self.client.bench_events]
        return (
            f"lastValidBlockHeight={self.last_valid}\nlectures (hauteur, état)={reads}\n"
            f"événements={events}\nlogs={logs[-8:]}"
        )


@pytest.fixture
def chain_bench(tmp_path, monkeypatch):
    from nautilus_trader.live.clients import ExecutionClient

    import brotrading.net as net
    from brotrading.venues.jupiter_predict.data import SharedPredictHttp
    from brotrading.venues.jupiter_predict.execution import PredictExecutionClient

    monkeypatch.setattr(ExecutionClient, "__init__", _bare_init)

    def _make(plan: dict, *, fill_timeout: float = 6.0) -> ChainBench:
        home = tmp_path / "donnees"
        home.mkdir()
        journal = tmp_path / "journal.jsonl"
        double = PredictDoubleD036(journal, plan)
        monkeypatch.setattr(net, "TRANSPORT", double.transport())
        client = _instrumented(PredictExecutionClient)(
            markets=[MARKET_ID],
            shared=SharedPredictHttp(PREDICT_KEY, 50),
            keypair=Keypair(),
            rpc_url=RPC_URL,
            slippage_bps=75,
            fill_timeout_secs=fill_timeout,
            data_dir=home,
            poll_secs=0.5,
            cache=_Quotes(),
            clock=_Clock(),
        )
        return ChainBench(client, journal, home, int(plan["last_valid"]))

    return _make


def _followed_and_filled(run: ChainBench) -> None:
    assert run.rejections() == [], f"rejet net d'une transaction qui a atterri\n{run.summary()}"
    assert len(run.of("filled")) == 1, f"transaction atterrie non suivie jusqu'au fill\n{run.summary()}"
    assert not run.kill_engaged, run.summary()
    assert not run.trace_path.exists(), run.summary()


def _expired_after(run: ChainBench, reads_from: int, reads_to: int) -> None:
    """Rejet net « expirée », seulement après deux lectures successives d'un statut absent, chacune
    après une hauteur au-delà de `lastValidBlockHeight + 5`, et au plus tard peu après."""
    rejected = run.rejections()
    assert len(rejected) == 1 and "expir" in rejected[0]["reason"].lower(), run.summary()
    t_reject = rejected[0]["t"]
    reads = run.status_reads(until=t_reject)
    limit = run.last_valid + MARGIN
    assert len(reads) >= 2 and all(
        height is not None and height > limit and state == "absent" for height, state in reads[-2:]
    ), f"rejet sans deux lectures absentes au-delà de {limit}\n{run.summary()}"
    heights = len(run.rpc("getBlockHeight", until=t_reject))
    assert reads_from <= heights <= reads_to, (
        f"rejet après {heights} lectures de hauteur, attendu {reads_from} à {reads_to}\n{run.summary()}"
    )
    assert run.of("filled") == [], run.summary()
    assert not run.kill_engaged, run.summary()
    assert not run.trace_path.exists(), run.summary()


def test_i_absent_status_at_exactly_the_margin_is_not_an_expiry(chain_bench):
    # Hauteurs 2003, 2004, puis 2005 (= lastValidBlockHeight + 5) à chaque lecture ; atterrie à la 6e.
    plan = {
        "executes": ["failed_landed"],
        "last_valid": 2000,
        "height_start": 2003,
        "height_step": 1,
        "height_max": 2005,
        "statuses": ["absent"] * 5 + ["confirmed"],
    }
    run = chain_bench(plan).run()
    _followed_and_filled(run)
    assert len(run.status_reads()) >= 6, run.summary()


def test_i_one_absent_read_past_the_margin_then_landed_is_landed(chain_bench):
    plan = {
        "executes": ["failed_landed"],
        "last_valid": 3000,
        "height_start": 3006,
        "height_step": 1,
        "statuses": ["absent", "confirmed"],
    }
    run = chain_bench(plan).run()
    _followed_and_filled(run)
    assert len(run.status_reads()) >= 2, run.summary()


def test_i_status_is_read_after_the_height_race(chain_bench):
    # La transaction est visible dès que la chaîne atteint 4007 : un statut lu après la hauteur 4007 la
    # voit ; un statut lu avant cette lecture de hauteur voit encore la chaîne à 4006 (mutant B1).
    plan = {
        "executes": ["failed_landed"],
        "last_valid": 4000,
        "height_start": 4004,
        "height_step": 1,
        "statuses": ["chain"],
        "visible_from": 4007,
    }
    run = chain_bench(plan).run()
    _followed_and_filled(run)


def test_i_processed_then_landed_is_neither_absent_nor_expired(chain_bench):
    # Hauteurs 5001, 5003, 5005, 5007, 5009, 5011 : absente (dans la marge), quatre fois « processed »
    # (deux au-delà de la marge), puis atterrie.
    plan = {
        "executes": ["failed_landed"],
        "last_valid": 5000,
        "height_start": 5001,
        "height_step": 2,
        "statuses": ["absent", "processed", "processed", "processed", "processed", "confirmed"],
    }
    run = chain_bench(plan).run()
    _followed_and_filled(run)
    assert len(run.status_reads()) >= 6, run.summary()


def test_i_processed_then_absent_expires_only_after_two_absent_reads(chain_bench):
    # Hauteurs 6006, 6007, 6008, 6009 (toutes au-delà de la marge) : « processed » deux fois, puis
    # absente deux fois. « processed » n'est pas atterrie (sinon : suivi, puis statut inconnu), ni absente
    # (sinon : rejet dès la 2e lecture).
    plan = {
        "executes": ["failed_lost"],
        "last_valid": 6000,
        "height_start": 6006,
        "height_step": 1,
        "statuses": ["processed", "processed", "absent", "absent"],
    }
    run = chain_bench(plan).run()
    _expired_after(run, 4, 6)


def test_i_expiry_after_fill_timeout_is_a_rejection_only_past_the_height(chain_bench):
    # O-134 : `fill_timeout_secs` 1,5 s ; hauteurs 6999, 7000, … : 7006 à la 8e lecture, 7007 à la 9e.
    plan = {
        "executes": ["failed_lost"],
        "last_valid": 7000,
        "height_start": 6999,
        "height_step": 1,
        "statuses": ["absent"],
    }
    run = chain_bench(plan, fill_timeout=1.5).run()
    _expired_after(run, 9, 11)


def test_i_no_outcome_within_the_injectable_time_limit_is_an_unknown_status(chain_bench, monkeypatch):
    import brotrading.venues.jupiter_predict.execution as execution

    monkeypatch.setattr(execution, "CHAIN_WAIT_MAX_SECS", 3.0)  # limite injectable (O-134)
    # Hauteurs 8002, 8003, 8004, puis 8005 (= lastValidBlockHeight + 5) : jamais au-delà de la marge.
    plan = {
        "executes": ["failed_lost"],
        "last_valid": 8000,
        "height_start": 8002,
        "height_step": 1,
        "height_max": 8005,
        "statuses": ["absent"],
    }
    started = time.monotonic()
    run = chain_bench(plan).run()
    assert run.rejections() == [], f"rejet net sans expiration ni atterrissage\n{run.summary()}"
    assert run.of("filled") == [], run.summary()
    assert run.kill_engaged, f"statut inconnu sans kill switch\n{run.summary()}"
    assert run.messages(logging.CRITICAL), run.summary()
    assert run.trace_path.exists(), "trace effacée alors que l'issue est inconnue"
    assert time.monotonic() - started < 60, "la limite injectée n'a pas été prise"
