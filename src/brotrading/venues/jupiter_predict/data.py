"""Données Jupiter Prediction : instruments par `GET /markets/{id}`, cotations à intervalle.

Série de tours (`series: [sol-15m]`, U-D02) : `_roll` trouve le tour en cours et le suivant, et crée leurs
instruments pendant que le nœud tourne ; `_poll_round` lit un carnet, celui de « Up », pour les deux côtés du
seul tour en cours ; `_resolve` publie l'issue (`InstrumentClose` à 1 ou 0), que le simulateur règle ;
`_flow` lit les flux de SOL quand la stratégie les demande (U-D15).

Une lecture du marché et une du carnet par intervalle donnent les cotations des deux côtés (D-023) :
- prix (`pricing`, micro-USD) : OUI offre `sellYesPriceUsd`, demande `buyYesPriceUsd` ; NON :
  `sellNoPriceUsd`, `buyNoPriceUsd`. Un prix absent ou nul : pas de cotation pour ce côté ;
- tailles (carnet, `yes_dollars` et `no_dollars`, offres d'achat par prix croissants) : taille offerte
  OUI = meilleure offre OUI ; taille demandée OUI = meilleure offre NON (vendre OUI, c'est acheter
  NON) ; symétrique pour NON. Sans carnet lisible : 1 000 contrats, taille nominale (le Sandbox
  refuse un ordre face à une taille nulle).
"""

from __future__ import annotations

import asyncio
import logging
import time
from decimal import Decimal, InvalidOperation
from typing import Any

from nautilus_trader.live.clients import MarketDataClient
from nautilus_trader.live.providers import InstrumentProvider
from nautilus_trader.model import (
    InstrumentClose,
    InstrumentCloseType,
    InstrumentId,
    Price,
    Quantity,
    QuoteTick,
)

from brotrading.updown import clock
from brotrading.updown.rounds import SERIES, SIDES, Round, RoundBoard, parse_rounds, read_book, read_outcome
from brotrading.venues.jupiter.http import JupiterError
from brotrading.venues.jupiter.rpc import SOL_MINT
from brotrading.venues.jupiter_predict.http import PredictHttp
from brotrading.venues.jupiter_predict.instruments import build_instruments, decimal_str, from_micro, parse

log = logging.getLogger("brotrading.jupiter_predict")
WARN_EVERY_SECS = 60.0
NOMINAL_SIZE = Decimal(1000)
ROLL_SECS = 5.0  # intervalle entre deux recherches de tour, tant que le tour en cours ou le suivant manque
RESOLVE_SECS = 5.0
RESOLVE_AFTER_SECS = 15.0  # l'issue paraît environ 18 s après la fin
RESOLVE_GIVE_UP_SECS = 3600.0
FLOW_SECS = 0.25  # attente entre deux regards sur la demande de la stratégie : aucune requête


class SharedPredictHttp:
    """Un seul client par nœud : données et exécution partagent le quota de la clé."""

    def __init__(self, api_key: str | None, max_requests_per_sec: float | None) -> None:
        self.round_markets: set[str] = set()  # marchés des tours, connus en route par les données
        self._api_key = api_key
        self._rate = max_requests_per_sec
        self._http: PredictHttp | None = None
        self._users = 0

    @property
    def current(self) -> PredictHttp | None:
        return self._http

    def acquire(self) -> PredictHttp:
        if self._http is None:
            self._http = PredictHttp(self._api_key, max_requests_per_sec=self._rate)
        self._users += 1
        return self._http

    async def release(self) -> None:
        self._users = max(0, self._users - 1)
        if self._users == 0 and self._http is not None:
            http, self._http = self._http, None
            await http.aclose()


class PredictInstrumentProvider(InstrumentProvider):
    def __init__(self, config: Any, markets: list[str], shared: SharedPredictHttp) -> None:
        super().__init__(config)
        self._markets = markets
        self._shared = shared

    async def load_all_async(self, filters: dict | None = None) -> None:
        http = self._shared.current
        if http is None:
            return
        for market_id in self._markets:
            try:
                market = await http.market(market_id)
            except JupiterError as exc:
                why = "introuvable" if exc.status == 404 else str(exc)
                log.warning("marché Jupiter Prediction %s ignoré : %s", market_id, why)
                continue
            status = market.get("status")
            if status not in (None, "open"):
                log.warning(
                    "marché Jupiter Prediction %s : statut « %s », pas de trading attendu", market_id, status
                )
            for instrument in build_instruments({**market, "marketId": market_id}):
                self.add(instrument)


def _price(pricing: dict[str, Any], key: str) -> Decimal | None:
    try:
        value = from_micro(pricing.get(key))
    except (TypeError, ValueError, InvalidOperation):
        return None
    return value if 0 < value < 1 else None


def _best_size(levels: Any) -> Decimal:
    """Taille de la meilleure offre (dernier niveau, prix croissants), ou la taille nominale."""
    if not isinstance(levels, list) or not levels:
        return NOMINAL_SIZE
    best = levels[-1]
    try:
        size = Decimal(str(best[1]))
    except (TypeError, ValueError, IndexError, InvalidOperation):
        return NOMINAL_SIZE
    return size if size > 0 else NOMINAL_SIZE


def quotes(pricing: dict[str, Any], book: dict[str, Any] | None) -> dict[bool, tuple[Decimal, ...]]:
    """{côté OUI : (offre, demande, taille offerte, taille demandée)} pour les côtés cotables."""
    yes_size = _best_size(book.get("yes_dollars")) if book else NOMINAL_SIZE
    no_size = _best_size(book.get("no_dollars")) if book else NOMINAL_SIZE
    found: dict[bool, tuple[Decimal, ...]] = {}
    sides = {
        True: ("sellYesPriceUsd", "buyYesPriceUsd", yes_size, no_size),
        False: ("sellNoPriceUsd", "buyNoPriceUsd", no_size, yes_size),
    }
    for is_yes, (bid_key, ask_key, bid_size, ask_size) in sides.items():
        bid, ask = _price(pricing, bid_key), _price(pricing, ask_key)
        if bid is not None and ask is not None:
            found[is_yes] = (bid, ask, bid_size, ask_size)
    return found


class PredictDataClient(MarketDataClient):
    def __init__(
        self,
        *,
        markets: list[str],
        shared: SharedPredictHttp,
        poll_secs: float,
        board: RoundBoard | None = None,
        depth_usd: float = 10.0,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._board = board  # None : aucune série suivie
        self._closes: set[str] = set()  # instruments dont la stratégie attend l'issue
        self._depth_usd = depth_usd
        self._markets = list(markets)
        self._shared = shared
        self._http: PredictHttp | None = None
        self._poll_secs = poll_secs
        self._tasks: dict[str, Any] = {}
        self._subscribed: set[str] = set()
        self._last_warning: dict[str, float] = {}

    async def _connect(self) -> None:
        if self.instrument_provider is None:
            raise RuntimeError("JUPPRED : fournisseur d'instruments absent")
        self._http = self._shared.acquire()
        await self.instrument_provider.initialize()
        for instrument in self.instrument_provider.list_all():
            self._handle_instrument(instrument)
        if self._board is not None:
            for loop in (self._roll, self._poll_round, self._resolve, self._flow):
                self._tasks[loop.__name__] = self.create_task(
                    self._forever(loop, self._board), name=f"juppred-{loop.__name__}"
                )

    async def _disconnect(self) -> None:
        for task in self._tasks.values():
            task.cancel()
        self._tasks.clear()
        if self._http is not None:
            self._http = None
            await self._shared.release()

    def _known(self, instrument_id: Any) -> tuple[str, bool] | None:
        found = parse(str(instrument_id))
        if found is None or self.instrument_provider is None:
            return None
        if self.instrument_provider.find(InstrumentId.from_str(str(instrument_id))) is None:
            return None
        return found

    async def _subscribe_quotes(self, command: Any) -> None:
        for instrument_id in command.instrument_ids:
            found = self._known(instrument_id)
            if found is None:
                continue
            self._subscribed.add(str(instrument_id))
            market_id = found[0]
            if market_id in self._shared.round_markets:
                continue  # `_poll_round` lit le tour en cours
            if market_id not in self._tasks:
                self._tasks[market_id] = self.create_task(self._poll(market_id), name=f"juppred-{market_id}")

    async def _unsubscribe_quotes(self, command: Any) -> None:
        for instrument_id in command.instrument_ids:
            self._subscribed.discard(str(instrument_id))

    async def _subscribe_instrument_close(self, command: Any) -> None:
        self._closes.update(str(iid) for iid in command.instrument_ids)

    async def _unsubscribe_instrument_close(self, command: Any) -> None:
        self._closes.difference_update(str(iid) for iid in command.instrument_ids)

    # --- série de tours ------------------------------------------------------------------------------

    async def _forever(self, step: Any, board: RoundBoard) -> None:
        """Répète une étape ; une erreur est signalée, jamais fatale."""
        while True:
            try:
                delay = await step(board)
            except asyncio.CancelledError:
                raise
            except JupiterError as exc:
                self._warn(SERIES, str(exc))
                delay = ROLL_SECS
            except Exception as exc:  # noqa: BLE001 - réponse imprévue : on relit plus tard
                self._warn(SERIES, f"{type(exc).__name__}: {exc}")
                delay = ROLL_SECS
            await asyncio.sleep(delay)

    async def _roll(self, board: RoundBoard) -> float:
        now = clock.now()
        start = int(now // 900) * 900
        if self._http is None or (start in board.rounds and start + 900 in board.rounds):
            return ROLL_SECS
        asset, _, tag = SERIES.partition("-")
        rounds, problems = parse_rounds(await self._http.timed_events(asset, tag))
        for problem in problems:
            self._warn(f"{SERIES} (règle)", problem)
        for found in rounds:
            if found.start in (start, start + 900) and found.start not in board.rounds:
                self._add_round(found)
                board.rounds[found.start] = found
        if start not in board.rounds and not problems:
            self._warn(f"{SERIES} (tour)", "aucun tour SOL de 15 min en cours chez Jupiter : aucun ordre")
        return ROLL_SECS

    def _add_round(self, found: Round) -> None:
        for side in SIDES:
            market = {
                "marketId": found.market(side),
                "title": f"SOL {side} {found.start}",
                "openTime": found.start - 86_400,
                "closeTime": found.end,
            }
            self._shared.round_markets.add(found.market(side))
            instrument = build_instruments(market)[0]  # OUI seulement : Jupiter ne cote pas NON ici
            self.instrument_provider.add(instrument)  # type: ignore[union-attr]
            self._handle_instrument(instrument)

    async def _poll_round(self, board: RoundBoard) -> float:
        started = time.monotonic()
        found = board.current(clock.now())
        if found is None or self._http is None or not self._wanted(found):
            return min(self._poll_secs, 1.0)
        quotes = read_book(await self._http.orderbook(found.up), self._depth_usd, clock.now())
        if quotes is not None and clock.now() < found.end:
            board.quotes[found.start] = quotes
            self._publish(found.instrument("up"), quotes.bid, quotes.ask_up, quotes.depth_up)
            bid = round(1 - quotes.ask, 6)
            self._publish(found.instrument("down"), bid, quotes.ask_down, quotes.depth_down)
        return max(self._poll_secs - (time.monotonic() - started), 0.05)

    def _wanted(self, found: Round) -> bool:
        return any(found.instrument(side) in self._subscribed for side in SIDES)

    def _publish(self, iid: str, bid: float, ask: float | None, depth_usd: float) -> None:
        if ask is None or iid not in self._subscribed:
            return
        size = Quantity.from_str(decimal_str(Decimal(str(depth_usd)) / Decimal(str(ask))))
        now = self.clock.timestamp_ns()
        self._handle_data(QuoteTick(
            instrument_id=InstrumentId.from_str(iid),
            bid_price=Price.from_str(decimal_str(Decimal(str(bid)))),
            ask_price=Price.from_str(decimal_str(Decimal(str(ask)))),
            bid_size=size,
            ask_size=size,
            ts_event=now,
            ts_init=now,
        ))

    async def _resolve(self, board: RoundBoard) -> float:
        now = clock.now()
        for start, found in list(board.rounds.items()):
            waiting = now - found.end
            if start in board.outcomes or waiting < RESOLVE_AFTER_SECS or self._http is None:
                continue
            outcome = await self._outcome(found)
            if outcome is None and waiting > RESOLVE_GIVE_UP_SECS:
                outcome = "inconnue"
                log.error("issue du tour %s toujours inconnue après une heure : vérifiez sur jup.ag", start)
            if outcome is None:
                continue
            board.outcomes[start] = outcome
            if outcome == "annulé":
                log.warning("tour %s annulé par Jupiter : pari remboursé, position simulée non réglée", start)
            if outcome in SIDES:
                for side in SIDES:
                    if found.instrument(side) in self._closes:
                        self._close(found.instrument(side), won=side == outcome)
        return RESOLVE_SECS

    async def _flow(self, board: RoundBoard) -> float:
        """Lit une fois les flux de SOL pour le tour demandé. Un échec est rendu à la stratégie."""
        start, board.flow_wanted = board.flow_wanted, None
        if start is None or self._http is None:
            return FLOW_SECS
        try:
            token = await self._http.token(SOL_MINT)
            board.flows[start] = (clock.now(), token)
        except JupiterError as exc:
            board.flows[start] = str(exc)
        except Exception as exc:  # noqa: BLE001 - réponse imprévue : une mesure en moins, rien d'autre
            board.flows[start] = type(exc).__name__
        return FLOW_SECS

    async def _outcome(self, found: Round) -> str | None:
        """Issue d'un tour, ou None. Un marché illisible n'empêche pas de régler les suivants (U-O22)."""
        if not self._wanted(found):
            return "ignoré"
        try:
            return read_outcome(await self._http.market(found.up))  # type: ignore[union-attr]
        except JupiterError as exc:
            self._warn(f"{SERIES} (issue de {found.start})", str(exc))
            return None

    def _close(self, iid: str, *, won: bool) -> None:
        now = self.clock.timestamp_ns()
        price = Price.from_str("1.000000" if won else "0.000000")
        self._handle_data(
            InstrumentClose(InstrumentId.from_str(iid), price, InstrumentCloseType.CONTRACT_EXPIRED, now, now)
        )

    def _warn(self, key: str, message: str) -> None:
        now = time.monotonic()
        level = (
            logging.WARNING
            if now - self._last_warning.get(key, -WARN_EVERY_SECS) >= WARN_EVERY_SECS
            else logging.DEBUG
        )
        if level == logging.WARNING:
            self._last_warning[key] = now
        log.log(level, "cotation Jupiter Prediction indisponible pour %s : %s", key, message)

    async def _read(self, market_id: str) -> dict[bool, tuple[Decimal, ...]] | None:
        if self._http is None:
            return None
        market = await self._http.market(market_id)
        pricing = market.get("pricing") if isinstance(market.get("pricing"), dict) else {}
        try:
            book = await self._http.orderbook(market_id)
        except JupiterError as exc:
            if exc.status != 404:
                self._warn(f"{market_id} (carnet)", f"{exc} ; taille nominale")
            book = None
        return quotes(pricing, book)

    async def _poll(self, market_id: str) -> None:
        while True:
            started = time.monotonic()
            try:
                found = await self._read(market_id)
            except asyncio.CancelledError:
                raise
            except JupiterError as exc:
                self._warn(market_id, str(exc))
                found = None
            except Exception as exc:  # noqa: BLE001 - une cotation ratée ne doit pas arrêter le nœud
                self._warn(market_id, f"{type(exc).__name__}: {exc}")
                found = None
            for is_yes, (bid, ask, bid_size, ask_size) in (found or {}).items():
                iid = f"{market_id}-{'YES' if is_yes else 'NO'}.JUPPRED"
                if iid not in self._subscribed:
                    continue
                now = self.clock.timestamp_ns()
                self._handle_data(
                    QuoteTick(
                        instrument_id=InstrumentId.from_str(iid),
                        bid_price=Price.from_str(decimal_str(bid)),
                        ask_price=Price.from_str(decimal_str(ask)),
                        bid_size=Quantity.from_str(decimal_str(bid_size)),
                        ask_size=Quantity.from_str(decimal_str(ask_size)),
                        ts_event=now,
                        ts_init=now,
                    )
                )
            elapsed = time.monotonic() - started
            await asyncio.sleep(max(self._poll_secs - elapsed, 0.05))
