"""SOL Up ou Down, 15 minutes, chez Jupiter : un LLM corrige le prix du marché, ou s'abstient.

Règle, mesures et porte de preuve : `docs/STRATEGIE_UPDOWN.md`. Un tour, sur le fil du nœud, sans attente :

1. à `decide_at_secs`, les données et le LLM sont lus dans un thread (`_think`) ;
2. à la réponse, la décision est écrite au grand livre **avant** tout ordre (`_decide`) ;
3. papier : l'achat se fait au prix demandé `paper_delay_secs` plus tard, s'il reste sous le maximum
   (`_enter`), comme le robot de Jupiter qui remplit un ordre après sa signature ; réel : l'ordre part tout
   de suite, avec un prix maximal et une échéance ;
4. à la publication de l'issue, le tour est réglé (`_settle`).

Une panne (LLM, bourse, disque) est une abstention : jamais une exception, jamais un arrêt.

En plus, et sans effet sur ce qui précède, les flux d'achat et de vente de SOL chez Jupiter sont notés juste
avant chaque décision (`_flow`, U-D15) : une étude dira s'ils prédisent quelque chose.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import queue
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from nautilus_trader.model import InstrumentId
from pydantic import Field, model_validator

from brotrading.pool import DaemonPool
from brotrading.signals.hub import WarnWindow, printable
from brotrading.strategies.base import BroParams, BroStrategy
from brotrading.updown import clock
from brotrading.updown.consult import consult
from brotrading.updown.decision import (
    FAIR,
    LLM,
    REVERSAL,
    RULE_VERSION,
    Choice,
    Rule,
    fee_usd,
    filled_price,
)
from brotrading.updown.decision import choices as decide
from brotrading.updown.flow import flow_path, read_flow, save_flow
from brotrading.updown.ledger import Ledger, LedgerError
from brotrading.updown.prices import DataError, PriceFeed
from brotrading.updown.proof import cumulative, gate, stakes_lost
from brotrading.updown.rounds import SIDES, Quotes, Round, RoundBoard, fetch_outcome
from brotrading.updown.snapshot import PROMPT_VERSION, Snapshot, build

if TYPE_CHECKING:
    from brotrading.config import BroConfig

log = logging.getLogger("brotrading.updown")

TICK_SECS = 0.5
QUOTE_AGE_SECS = 20.0  # sans clé, un carnet est lu toutes les 2 à 4 s
QUOTE_WAIT_SECS = 10.0
FLOW_LEAD_SECS = 20.0  # les flux sont demandés ce temps avant la décision : sans clé, 1 requête par 2 s
FEE_TOLERANCE_USD = 0.01  # Jupiter arrondit au cent supérieur, parfois deux fois
MUTE_ALERT = 4
WHO = LLM
RESOLVE_OLD_SECS = 300.0  # intervalle entre deux relectures des issues qui manquent
MAX_RESOLVED = 60  # tours relus à chaque fois, les plus récents d'abord


class UpDownParams(BroParams):
    stake_usd: float = Field(5, ge=5, le=100)
    decide_at_secs: int = Field(120, ge=60, le=600)
    enter_before_secs: int = Field(240, ge=90, le=720)
    max_shift: float = Field(0.06, gt=0, le=0.15)  # correction maximale du prix du marché par le LLM
    max_gap: float = Field(0.15, gt=0, le=0.5)  # au-delà, la réponse du LLM est jugée aberrante
    margin: float = Field(0.01, ge=0, le=0.2)
    fee_rate: float = Field(0.07, ge=0, le=0.2)
    max_bets_per_day: int = Field(12, ge=1, le=96)
    paper_delay_secs: float = Field(20, ge=5, le=60)  # à zéro, le papier serait trop beau
    require_proof: bool = True
    stop_after_stakes: float = Field(15, gt=0, le=100)  # réel : arrêt définitif à cette perte cumulée

    @model_validator(mode="after")
    def _window(self) -> UpDownParams:
        if self.enter_before_secs < self.decide_at_secs + self.paper_delay_secs + 10:
            raise ValueError("enter_before_secs doit laisser au LLM et au délai du papier le temps de finir")
        return self


def settings_key(params: UpDownParams, llm_label: str) -> str:
    """Empreinte de tout ce qui change une décision : un nouveau réglage est un nouveau test."""
    names = ("stake_usd", "decide_at_secs", "enter_before_secs", "max_shift", "max_gap", "margin", "fee_rate",
             "paper_delay_secs")  # fmt: skip
    parts = {name: getattr(params, name) for name in names}
    versions = {"prompt": PROMPT_VERSION, "rule": RULE_VERSION, "llm": llm_label}
    text = json.dumps({**parts, **versions}, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def rule_of(params: UpDownParams) -> Rule:
    return Rule(params.stake_usd, params.max_shift, params.margin, params.fee_rate, params.max_gap)


def ledger_path(base: Path, mode: str) -> Path:
    return base / "updown" / f"{'live' if mode == 'live' else 'paper'}.jsonl"


@dataclass
class _Thought:
    """Ce qu'un thread rend au fil du nœud."""

    start: int
    snapshot: Snapshot | None = None
    llm: dict[str, Any] = field(default_factory=dict)
    model: str | None = None
    problem: str | None = None


@dataclass
class _Entry:
    round: Round
    choices: dict[str, Choice]
    at: float


def _summary(choice: Choice) -> dict[str, Any]:
    return {"side": choice.side, "edge": round(choice.edge, 5), "price": choice.price,
            "max_price": choice.max_price, "reason": choice.reason}  # fmt: skip


def _hours(start: int) -> str:
    return "–".join(time.strftime("%H:%M", time.localtime(start + k)) for k in (0, 900))


def _points(value: float) -> str:
    return f"{value * 100:.0f} %"


class UpDown(BroStrategy):
    name = "updown"
    description = "SOL Up ou Down 15 min chez Jupiter, décidé par un LLM (Microsoft Foundry), papier d'abord"
    Params = UpDownParams

    @classmethod
    def check_start(cls, mode: str, params: BroParams, config: BroConfig, base: Path) -> str | None:
        assert isinstance(params, UpDownParams)
        if not config.venues.jupiter_predict.enabled or not config.venues.jupiter_predict.series:
            return "il faut `venues.jupiter_predict` avec `enabled: true` et `series: [sol-15m]`"
        if params.stake_usd > config.risk.max_order_usd:
            limit = config.risk.max_order_usd
            return f"mise de {params.stake_usd:g} USD au-dessus de risk.max_order_usd ({limit:g})"
        if mode != "live":
            return None
        try:
            # Un pari en attente ne bloque pas le lancement : seul le bot en marche peut lire son issue.
            lost = stakes_lost(Ledger(ledger_path(base, "live")), pending=False)
            state = gate(Ledger(ledger_path(base, "paper")), settings_key(params, config.llm.label))
        except LedgerError as exc:
            return str(exc)
        if lost >= params.stop_after_stakes:
            return (
                f"arrêt définitif : perte réelle cumulée de {lost:.1f} mises, limite "
                f"{params.stop_after_stakes:g}. Retour au papier (docs/STRATEGIE_UPDOWN.md, §7)"
            )
        if params.require_proof and not state.open:
            return (
                f"mode réel refusé : {state.reason}. Laissez tourner le papier, ou mesurez avec "
                "`brotrading updown replay`. Pour passer outre à vos risques : `require_proof: false`"
            )
        return None

    # --- vie de la stratégie --------------------------------------------------------------------------

    def on_start(self) -> None:
        params = self.params
        assert isinstance(params, UpDownParams)
        self.rule = rule_of(params)
        self.board: RoundBoard = self.services.rounds or RoundBoard()
        self._base = Path(self.services.data_dir or ".")
        self.ledger = Ledger(ledger_path(self._base, self.mode))
        self._llm = self.services.llm
        self._settings = settings_key(params, self._llm.label if self._llm else "")
        self._inbox: queue.Queue[_Thought] = queue.Queue()
        self._pool = DaemonPool(2, "brotrading-updown")  # les vieilles issues ne retardent pas une décision
        self._feed = PriceFeed()
        self._watched: set[int] = set()
        self._flow_asked: set[int] = set()
        self._flow_errors = WarnWindow(log, "tour(s) sans flux", window=3600.0)
        self._asked: set[int] = set()
        self._entry: _Entry | None = None
        self._ordered: dict[str, tuple[int, Choice]] = {}  # instrument -> (tour, choix) d'un ordre envoyé
        self._mute = 0
        self._proven = None
        self._errors = WarnWindow(log, "erreur(s) de la stratégie updown", window=60.0)
        problem = self._llm.problem() if self._llm else "aucun LLM fourni"
        if problem:
            log.warning("le LLM ne sera pas appelé, seuls les témoins jouent : %s", problem)
        else:
            self._pool.submit(self._llm.warm)
        if self.ledger.damaged:
            log.warning("%d ligne(s) illisible(s) dans %s", self.ledger.damaged, self.ledger.path)
        if self.mode == "live":
            state = gate(Ledger(ledger_path(self._base, "paper")), self._settings)
            self._proven = state.model if state.open else None
            if not state.open:
                log.warning("ARGENT RÉEL SANS PREUVE D'AVANTAGE (%s) : votre choix explicite", state.reason)
        self._next_resolve, self._resolving = 0.0, False
        self.every(TICK_SECS, "tour")

    def on_stop(self) -> None:
        self._pool.close()

    def on_timer(self, name: str) -> None:
        try:
            self._tick(clock.now())
        except LedgerError as exc:
            self._entry = None
            self._errors.warn("%s : aucun ordre", exc)
        except Exception as exc:  # noqa: BLE001 - une panne est une abstention, pas une erreur qui arrête le bot
            self._entry = None
            self._errors.warn("tour abandonné : %s: %s", type(exc).__name__, printable(exc, 200))
            log.debug("détail", exc_info=True)

    def _tick(self, now: float) -> None:
        params = self.params
        self._settle()
        self._reread_old(now)
        while not self._inbox.empty():
            self._decide(self._inbox.get_nowait(), now)
        if self._entry is not None:
            self._enter(now)
        found = self.board.current(now)
        if found is None or not self._watch_round(found):
            return
        elapsed = now - found.start
        self._flow(found, now)
        if found.start in self._asked or not params.decide_at_secs <= elapsed < params.enter_before_secs:
            return
        if self.ledger.decided(found.start):
            self._asked.add(found.start)
            return
        if self._quotes(found, now) is None:
            return  # le tour reste ouvert à la décision jusqu'à la fin de la fenêtre
        self._asked.add(found.start)
        if self.kill_engaged:
            log.info("tour %s : kill switch posé, aucun appel au LLM", _hours(found.start))
            return
        if not self._pool.submit(lambda: self._inbox.put(self._think(found))):
            log.warning("tour %s : lecture impossible à lancer, abstention", _hours(found.start))

    def _flow(self, found: Round, now: float) -> None:
        """Demande les flux de SOL peu avant la décision, puis les note. Ne lève jamais : ce n'est qu'une
        mesure. Lus après l'heure de décider, ils sont jetés : l'étude croirait que le bot les avait."""
        start, decide_at = found.start, found.start + self.params.decide_at_secs
        try:
            if start not in self._flow_asked and decide_at - FLOW_LEAD_SECS <= now < decide_at:
                self._flow_asked.add(start)
                self.board.flow_wanted = start
            reading = self.board.flows.pop(start, None)
            if reading is None:
                return
            if isinstance(reading, str):
                problem = reading
            elif reading[0] >= decide_at:
                problem = "réponse arrivée trop tard"
            elif (flow := read_flow(reading[1])) is None:
                problem = "réponse sans les volumes de SOL"
            else:
                save_flow(flow_path(self._base), start, reading[0], flow)
                return
        except Exception as exc:  # noqa: BLE001 - disque plein, donnée imprévue
            problem = f"{type(exc).__name__}: {printable(exc, 200)}"
        self._flow_errors.warn("tour %s : flux de SOL non enregistrés (%s) ; aucun effet sur les paris",
                               _hours(start), problem)  # fmt: skip

    def _watch_round(self, found: Round) -> bool:
        if found.start in self._watched:
            return True
        ids = [InstrumentId.from_str(found.instrument(side)) for side in SIDES]
        if any(self.cache.instrument(iid) is None for iid in ids):
            return False
        for iid in ids:
            self.watch(str(iid))
        self._watched.add(found.start)
        return True

    def _quotes(self, found: Round, now: float) -> Quotes | None:
        quotes = self.board.quotes.get(found.start)
        return quotes if quotes is not None and now - quotes.at <= QUOTE_AGE_SECS else None

    # --- 1. lire et demander (hors du fil du nœud) -----------------------------------------------------

    def _fresh_quotes(self, found: Round, since: float) -> Quotes:
        """Attend un carnet lu après `since`. Une cote plus vieille que le prix de SOL donnerait au LLM une
        avance que le marché n'avait pas eu le temps de prendre : le bilan le flatterait."""
        deadline = time.monotonic() + QUOTE_WAIT_SECS
        while time.monotonic() < deadline and not self._pool.closed:
            quotes = self.board.quotes.get(found.start)
            if quotes is not None and quotes.at >= since:
                return quotes
            time.sleep(0.05)
        raise DataError("aucun carnet récent chez Jupiter")

    def _think(self, found: Round) -> _Thought:
        thought = _Thought(found.start)
        try:
            now = clock.now()
            view = self._feed.fetch(now)
            quotes = self._fresh_quotes(found, now)
            thought.snapshot = build(found.start, now, view, quotes, self.rule.fee_rate)
        except DataError as exc:
            thought.problem = f"données de marché : {exc}"
            return thought
        except Exception as exc:  # noqa: BLE001 - donnée imprévue : abstention
            thought.problem = f"données de marché : {type(exc).__name__}"
            return thought
        thought.llm, thought.model = consult(self._llm, thought.snapshot)
        return thought

    # --- 2. décider -----------------------------------------------------------------------------------

    def _decide(self, thought: _Thought, now: float) -> None:
        found = self.board.rounds[thought.start]
        quotes = self._quotes(found, now)
        choices = self._choices(thought, quotes)
        snapshot, reply = thought.snapshot, thought.llm
        self.ledger.append({
            "type": "decision", "round": found.start, "at": round(now, 1), "settings": self._settings,
            "model": thought.model, "markets": [found.up, found.down], "problem": thought.problem,
            "market": snapshot.market if snapshot else None, "fair": snapshot.fair if snapshot else None,
            "llm": reply, "snapshot": snapshot.data if snapshot else None,
            "choices": {who: _summary(choice) for who, choice in choices.items()},
        })  # fmt: skip
        self._report_decision(found, thought, choices[WHO])
        if "p_up" in reply:
            self._mute = 0
        elif self._llm is not None and self._llm.problem() is None:
            self._mute += 1
            if self._mute == MUTE_ALERT:
                log.warning(
                    "%d tours de suite sans réponse exploitable du LLM : vérifiez `brotrading doctor`",
                    self._mute,
                )
        playing = {who: choice for who, choice in choices.items() if choice.side}
        if playing:
            self._entry = _Entry(found, playing, now)
            if self.mode == "live" and WHO in playing:
                self._order(self._entry, playing.pop(WHO), now)

    def _choices(self, thought: _Thought, quotes: Quotes | None) -> dict[str, Choice]:
        if thought.snapshot is None or quotes is None:
            why = Choice(None, 0.0, reason=thought.problem or "plus de cotation fraîche")
            return dict.fromkeys((WHO, FAIR, REVERSAL), why)
        choices = decide(
            self.rule, thought.snapshot, thought.llm.get("p_up"), thought.llm.get("error"), quotes
        )
        if choices[WHO].side:
            refusal = self._refusal(thought)
            if refusal:
                choices[WHO] = Choice(None, choices[WHO].edge, choices[WHO].price, reason=refusal)
        return choices

    def _refusal(self, thought: _Thought) -> str | None:
        """Ce qui interdit un achat du LLM alors que la règle le voudrait."""
        params = self.params
        day = dt.datetime.fromtimestamp(thought.start, dt.UTC).date()
        today = sum(
            1 for start, record in self.ledger.rounds.items()
            if WHO in record.bets and dt.datetime.fromtimestamp(start, dt.UTC).date() == day
        )  # fmt: skip
        if today >= params.max_bets_per_day:
            return f"plafond de {params.max_bets_per_day} paris par jour atteint"
        if self.mode != "live":
            return None
        if params.require_proof and thought.model != self._proven:
            return f"le modèle qui répond ({printable(thought.model)}) n'est pas celui de la preuve"
        lost = stakes_lost(self.ledger, pending=True)
        if lost >= params.stop_after_stakes:
            return f"arrêt définitif : perte réelle cumulée de {lost:.1f} mises, issues en attente comprises"
        return None

    def _report_decision(self, found: Round, thought: _Thought, choice: Choice) -> None:
        parts = []
        if thought.snapshot:
            parts = [
                f"marché {_points(thought.snapshot.market)}",
                f"juste valeur {_points(thought.snapshot.fair)}",
            ]
        if "p_up" in thought.llm:
            parts.insert(1, f"LLM {_points(thought.llm['p_up'])} ({thought.llm['confidence']})")
        what = f"achat {choice.side.capitalize()}" if choice.side else "abstention"
        log.info(
            "tour %s : %s → %s (%s)",
            _hours(found.start),
            ", ".join(parts) or "sans données",
            what,
            choice.reason,
        )
        for reason in thought.llm.get("reasons", ()):
            log.info("  · %s", reason)

    # --- 3. entrer ------------------------------------------------------------------------------------

    def _enter(self, now: float) -> None:
        """Papier (et témoins en réel) : attend le délai, puis achète au prix du moment."""
        entry = self._entry
        assert entry is not None
        if now - entry.at < self.params.paper_delay_secs:
            return
        self._entry = None
        late = now - entry.round.start >= self.params.enter_before_secs
        quotes = self._quotes(entry.round, now)
        for who, choice in entry.choices.items():
            ask = quotes.ask_of(choice.side) if quotes and choice.side else None
            price = filled_price(choice, ask)
            if late:
                self._miss(entry.round, who, "fenêtre d'entrée passée")
            elif price is None:
                self._miss(entry.round, who, f"non rempli : prix parti à {ask if ask is not None else '?'}")
            elif who == WHO and self.mode != "live":
                self._order(entry, replace(choice, price=price), now)
            else:
                self._append_bet(entry.round, who, replace(choice, price=price))

    def _order(self, entry: _Entry, choice: Choice, now: float) -> None:
        found, params = entry.round, self.params
        if now - found.start >= params.enter_before_secs:
            self._miss(found, WHO, "fenêtre d'entrée passée")
            return
        instrument = found.instrument(choice.side or "")
        # Trace écrite avant l'envoi : si la suite se perd (panne, disque plein), le pari compte quand même.
        self._append_bet(found, WHO, choice, kind="order")
        self._ordered[instrument] = (found.start, choice)
        # À la publication de l'issue, le simulateur règle la position à 1 ou 0.
        self.subscribe_instrument_close(InstrumentId.from_str(instrument))
        price = choice.price or 0.0
        fee = fee_usd(params.stake_usd / price, price, params.fee_rate)
        verdict = self.take_usd(
            instrument,
            params.stake_usd,
            max_price=choice.max_price,
            expires=found.start + params.enter_before_secs,
            max_fee=round(fee + FEE_TOLERANCE_USD, 2),
        )
        if not verdict.ok:
            self._ordered.pop(instrument, None)
            self._miss(found, WHO, f"ordre refusé ({verdict.code})")

    def on_order_filled(self, event: Any) -> None:
        sent = self._ordered.pop(str(event.instrument_id), None)
        if sent is None or "BUY" not in str(event.order_side).upper():
            return
        start, choice = sent
        found = self.board.rounds[start]
        try:
            if self.mode != "live":
                self._append_bet(found, WHO, choice)
                return
            price, contracts = float(str(event.last_px)), float(str(event.last_qty))
            fee = float(str(event.commission).split()[0])
            self._append_bet(found, WHO, replace(choice, price=price), contracts, fee)
        except LedgerError as exc:
            log.critical("achat fait mais non noté (%s) : il est compté au prix prévu", exc)
        outcome = self.ledger.rounds[start].outcome
        if outcome is not None:  # l'issue a paru avant le remplissage (U-O24)
            self._settle_position(start, outcome)

    def on_order_rejected(self, event: Any) -> None:
        self._lost_order(event)

    def on_order_denied(self, event: Any) -> None:
        self._lost_order(event)

    def _lost_order(self, event: Any) -> None:
        sent = self._ordered.pop(str(event.instrument_id), None)
        if sent is not None:
            try:
                why = f"ordre rejeté : {printable(event.reason, 200)}"
                self._miss(self.board.rounds[sent[0]], WHO, why)
            except LedgerError as exc:
                log.error("rejet non noté (%s) : le pari reste compté comme fait", exc)

    def _append_bet(
        self, found: Round, who: str, choice: Choice, contracts: float | None = None,
        fee: float | None = None, kind: str = "bet",
    ) -> None:  # fmt: skip
        """Pari au prix du choix. Sans montants réels : la mise de la règle et les frais de la grille."""
        price = choice.price or 0.0
        if contracts is None:
            contracts = self.params.stake_usd / price
        if fee is None:
            fee = fee_usd(contracts, price, self.rule.fee_rate)
        self.ledger.append({
            "type": kind, "round": found.start, "who": who, "side": choice.side, "price": round(price, 6),
            "contracts": round(contracts, 6), "stake": round(price * contracts, 6), "fee": round(fee, 6),
        })  # fmt: skip

    def _miss(self, found: Round, who: str, reason: str) -> None:
        self.ledger.append({"type": "miss", "round": found.start, "who": who, "reason": reason})
        if who == WHO:
            log.info("tour %s : aucun achat (%s)", _hours(found.start), reason)

    # --- 4. régler ------------------------------------------------------------------------------------

    def _settle(self) -> None:
        for start in self.ledger.awaiting():
            outcome = self.board.outcomes.get(start)
            if outcome not in (*SIDES, "annulé"):
                continue
            self._settle_position(start, outcome)  # d'abord : sans effet si on la rejoue
            self.ledger.append({"type": "outcome", "round": start, "outcome": outcome})
            bet = self.ledger.rounds[start].bets.get(WHO)
            if bet is None:
                continue
            gain = bet.pnl(outcome) or 0.0
            word = "annulé" if outcome == "annulé" else ("gagné" if gain > 0 else "perdu")
            log.info(
                "tour %s réglé : %s, pari %s, %+.2f USD ; cumul %+.2f USD",
                _hours(start), outcome, word, gain, cumulative(self.ledger),
            )  # fmt: skip

    def _settle_position(self, start: int, outcome: str) -> None:
        """Réel : Nautilus ferme la position sans prévenir le registre du PnL (U-O01) ; le tenir juste ici
        fait compter les paris perdus dans la limite du jour. Papier : le simulateur l'a fait."""
        if self.mode != "live":
            return
        decision = self.ledger.rounds[start].decision or {}
        for side, market in zip(SIDES, decision.get("markets") or (), strict=False):
            instrument = f"{market}-YES.JUPPRED"
            held = self.position(instrument)
            if held > 0:
                bet = self.ledger.rounds[start].bets.get(WHO)
                refund = bet.price if bet else 0.0
                payout = refund if outcome == "annulé" else float(side == outcome)
                if refund:  # achat d'un jour précédent : la perte se mesure depuis le prix payé (U-O27)
                    self._bro_pnl.mark(instrument, refund)
                self._bro_pnl.on_fill(instrument, "SELL", held, payout)

    def _reread_old(self, now: float) -> None:
        """Relit régulièrement les issues que le connecteur ne suit pas : tours d'un lancement précédent, ou
        publiés après plus d'une heure."""
        if self._resolving or time.monotonic() < self._next_resolve:
            return
        self._next_resolve = time.monotonic() + RESOLVE_OLD_SECS
        followed = {s for s in self.board.rounds if self.board.outcomes.get(s) != "inconnue"}
        waiting = [s for s in self.ledger.awaiting() if s + 930 < now and s not in followed][-MAX_RESOLVED:]
        if waiting:
            self._resolving = self._pool.submit(lambda: self._resolve_old(waiting))

    def _resolve_old(self, starts: list[int]) -> None:
        """Lit ces issues une à une, au débit permis sans clé (dans un thread)."""
        try:
            self._read_outcomes(starts)
        finally:
            self._resolving = False

    def _read_outcomes(self, starts: list[int]) -> None:
        for start in reversed(starts):
            markets = (self.ledger.rounds[start].decision or {}).get("markets")
            if not markets or self._pool.closed:
                continue
            outcome = fetch_outcome(str(markets[0]))
            if outcome is not None:
                self.board.outcomes[start] = outcome
