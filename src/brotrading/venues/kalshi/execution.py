"""Exécution Kalshi en live (D-026) : ordres à cours limité V2, un envoi à la fois.

1. Contrôles avant l'acceptation, sans attente : kill switch (achats refusés, ventes permises), état
   du compte connu, instrument déclaré, ordre LIMIT en contrats, durée IOC, GTC ou FOK, marché
   `active` et prix OUI sur la grille `price_ranges` du marché (relus à la connexion puis toutes les
   60 s). Sinon l'ordre est rejeté et rien ne part.
2. Corps V2 `POST /portfolio/events/orders` : `side` bid/ask du carnet OUI, `price` OUI à 4 décimales
   (acheter NON à q = `ask` 1 − q), `count` à 2 décimales, `exchange_index` du marché, `subaccount` 0,
   `client_order_id` = identifiant Nautilus ; `reduce_only` pour une vente IOC.
3. Trace `<données>/inflight/kalshi.json`, puis **un seul** `POST` :
   - refus certain (HTTP 400, 401, 403, 404, 409, 422, 429) : rejet net, rien n'a été créé ;
   - réponse lisible avec `order_id` : l'ordre est suivi ;
   - issue ambiguë (réseau, délai, 5xx, réponse illisible, autre code) : **aucun nouvel envoi** ;
     `GET /portfolio/orders?ticker=…` cherche le `client_order_id`. Trouvé : suivi. Absent de deux
     lectures réussies : rejet. Lecture impossible au délai : statut inconnu, kill switch, CRITICAL,
     plus aucun ordre Kalshi (I4).
4. Suivi à chaque intervalle : `GET /portfolio/orders/{id}`, nouveaux fills par
   `GET /portfolio/fills?order_id=…`, dédoublonnés sur `fill_id`, au prix de l'instrument
   (`no_price_dollars` pour NON), frais `fee_cost` en USD. `canceled` après les fills = annulation.
5. Annulation : `DELETE /portfolio/events/orders/{id}` ; l'identité de la réponse n'est pas crue,
   l'état est relu par `GET /portfolio/orders/{id}`.
Un ordre arrivé pendant un envoi est rejeté net (O-109) ; l'arrêt pendant un envoi laisse un statut
inconnu (kill switch). Ni l'identifiant de clé ni la clé n'apparaissent dans un message.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from dataclasses import dataclass, field
from decimal import ROUND_DOWN, ROUND_UP, Decimal
from pathlib import Path
from typing import Any

from nautilus_trader.live.clients import ExecutionClient
from nautilus_trader.model import (
    AccountBalance,
    Currency,
    LiquiditySide,
    Money,
    Price,
    Quantity,
    TradeId,
    VenueOrderId,
)

from brotrading.logs import mask
from brotrading.redact import mask_secrets
from brotrading.risk import KillSwitch
from brotrading.venues.inflight import InflightTrace
from brotrading.venues.kalshi.data import SharedKalshiHttp, describe_status
from brotrading.venues.kalshi.http import KalshiError, KalshiHttp, Reply
from brotrading.venues.kalshi.instruments import (
    ONE,
    book_side,
    dec,
    instrument_id,
    on_grid,
    parse,
    price_str,
    size_str,
    yes_price,
)

log = logging.getLogger("brotrading.kalshi")

VENUE_KEY = "kalshi"
ID_CHARS = 36
BALANCE_REFRESH_SECS = 60.0
RESOLVE_FIRST_SECS = 1.0
RESOLVE_EVERY_SECS = 1.5
RESOLVE_SECS = 6.0
ABSENT_READS = 2
FILLS_RECHECK_SECS = 3.0
CERTAIN_REFUSALS = frozenset({400, 401, 403, 404, 409, 422, 429})
TIF = {"IOC": "immediate_or_cancel", "GTC": "good_till_canceled", "FOK": "fill_or_kill"}
CENT = Decimal("0.01")


class Refused(Exception):
    """L'ordre ne part pas (ou Kalshi l'a refusé à coup sûr) : rien n'a été créé."""


class Unresolved(Exception):
    """L'issue d'un envoi ne peut pas être établie."""


@dataclass
class Tracked:
    order: Any
    kalshi_id: str
    ticker: str
    is_yes: bool
    shard: int
    quantity: Decimal
    fill_ids: set[str] = field(default_factory=set)
    filled: Decimal = Decimal(0)
    closed: bool = False
    fills_read_at: float = 0.0
    lag_warned: bool = False


def _name(value: Any) -> str:
    return str(getattr(value, "name", value)).upper().rsplit(".", 1)[-1]


def _usd(amount: Decimal, rounding: str) -> Money:
    return Money.from_str(f"{amount.quantize(CENT, rounding=rounding):f} USD")


class KalshiExecutionClient(ExecutionClient):
    def __init__(
        self,
        *,
        markets: list[str],
        shared: SharedKalshiHttp,
        poll_secs: float,
        data_dir: Path,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._orders_cache = kwargs.get("cache")
        self._markets = list(markets)
        self._shared = shared
        self._http: KalshiHttp | None = None
        self._poll_secs = poll_secs
        self._kill = KillSwitch(data_dir)
        self._trace = InflightTrace(data_dir, VENUE_KEY)
        self._shards: dict[str, int] = {}
        self._market_info: dict[str, dict[str, Any]] = {}
        self._halted: str | None = None
        self._stopping = False
        self._busy = False
        self._current: Any = None
        self._inflight: str | None = None
        self._accepted: set[str] = set()
        self._unknowns: set[str] = set()
        self._tracked: dict[str, Tracked] = {}
        self._cancel_wanted: set[str] = set()
        self._account_ready = False
        self._sync_lock = asyncio.Lock()
        self._tasks: list[Any] = []
        self._order_task: Any = None

    def __repr__(self) -> str:
        return f"KalshiExecutionClient({self._http!r})"

    # --- connexion et état du compte ---------------------------------------------------------------

    def _shard_list(self) -> list[int]:
        return sorted(set(self._shards.values())) or [0]

    async def _load_markets(self) -> None:
        """Statut, grille de prix et shard de chaque marché, relus à chaque rafraîchissement du solde."""
        for ticker in self._markets:
            try:
                market = await self._http.market(ticker)  # type: ignore[union-attr]
            except KalshiError as exc:
                log.debug("marché Kalshi %s illisible : %s", ticker, exc)
                continue
            self._remember(ticker, market)

    async def _refresh_balances(self) -> bool:
        if self._http is None:
            return False
        try:
            values = []
            for shard in self._shard_list():
                body = await self._http.balance(shard)
                dollars = dec(body.get("balance_dollars"))
                if dollars is None:
                    cents = dec(body.get("balance"))
                    if cents is None:
                        raise KalshiError("solde absent de la réponse")
                    dollars = cents / 100
                values.append(dollars)
        except KalshiError as exc:
            level = logging.WARNING if self._account_ready else logging.ERROR
            suffix = "" if self._account_ready else " ; aucun ordre tant que l'état du compte n'est pas connu"
            log.log(level, "solde Kalshi illisible : %s%s", exc, suffix)
            return False
        total = min(values)  # un solde par shard : le plus petit, jamais surestimé
        money = _usd(max(total, Decimal(0)), ROUND_DOWN)
        usd = Currency.from_str("USD")
        self.generate_account_state(
            balances=[AccountBalance(money, Money(0, usd), money)],
            margins=[],
            reported=True,
            ts_event=self.clock.timestamp_ns(),
        )
        if not self._account_ready:
            log.info("solde Kalshi (%s) : USD %s", self._http.host, f"{total.normalize():f}")
        self._account_ready = True
        return True

    async def _log_positions(self) -> None:
        rows: list[dict] = []
        try:
            for shard in self._shard_list():
                rows += await self._http.positions(shard)  # type: ignore[union-attr]
        except KalshiError as exc:
            log.warning("positions Kalshi illisibles : %s", exc)
            return
        shown = 0
        for row in rows:
            net = dec(row.get("position_fp"))
            ticker = str(row.get("ticker") or "?")
            if net is None or net == 0:
                continue
            shown += 1
            iid = instrument_id(ticker, net > 0)
            where = "" if ticker in self._markets else " (marché hors de venues.kalshi.markets)"
            log.info("position Kalshi : %s, %s contrats%s", iid, f"{abs(net).normalize():f}", where)
        if not shown:
            log.info("aucune position Kalshi")

    async def _log_resting(self) -> None:
        rows: list[dict] = []
        try:
            for shard in self._shard_list():
                rows += await self._http.resting_orders(shard)  # type: ignore[union-attr]
        except KalshiError as exc:
            log.warning("ordres au repos Kalshi illisibles : %s", exc)
            return
        for row in rows:
            log.warning(
                "ordre au repos sur Kalshi %s (%s, %s, %s contrats restants à %s USD le OUI) : passé hors de "
                "cette session, BroTrading n'y touche pas ; annulez-le sur kalshi.com s'il n'est plus voulu",
                row.get("order_id"),
                row.get("ticker"),
                row.get("book_side") or row.get("side"),
                row.get("remaining_count_fp"),
                row.get("yes_price_dollars"),
            )

    async def _refresh_loop(self) -> None:
        while True:
            await asyncio.sleep(BALANCE_REFRESH_SECS if self._account_ready else 5.0)
            await self._load_markets()
            await self._refresh_balances()

    async def _track_loop(self) -> None:
        while True:
            await asyncio.sleep(self._poll_secs)
            for track in list(self._tracked.values()):
                try:
                    await self._sync(track)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001 - le suivi d'un ordre ne doit pas arrêter le nœud
                    log.warning(
                        "suivi de l'ordre Kalshi %s : %s: %s", track.kalshi_id, type(exc).__name__, exc
                    )

    async def _connect(self) -> None:
        self._http = self._shared.acquire()
        self._check_trace()
        await self._load_markets()
        await self._refresh_balances()
        await self._log_positions()
        await self._log_resting()
        self._tasks = [
            self.create_task(self._refresh_loop(), name="kalshi-solde"),
            self.create_task(self._track_loop(), name="kalshi-suivi"),
        ]

    def _check_trace(self) -> None:
        """Un ordre envoyé avant un arrêt, sans issue connue : kill switch (D-024, O-096)."""
        pending = self._trace.read()
        if pending is None:
            return
        coid = pending.get("client_order_id") or "?"
        self._halted = f"ordre {coid} non résolu avant le dernier arrêt"
        self._engage(f"ordre Kalshi non résolu avant le dernier arrêt ({coid})")
        log.critical(
            "un ordre Kalshi envoyé avant le dernier arrêt n'a pas d'issue connue (client_order_id %s) : "
            "kill switch posé, aucun ordre. Vérifiez vos ordres sur kalshi.com, supprimez %s, puis "
            "`brotrading unkill`.",
            coid,
            self._trace.path,
        )

    async def _disconnect(self) -> None:
        self._stopping = True
        if self._inflight is not None and self._current is not None:
            self._unknown(self._current, "arrêt du nœud pendant l'envoi de l'ordre")
        for task in [self._order_task, *self._tasks]:
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        self._order_task, self._tasks = None, []
        if self._http is not None:
            self._http = None
            await self._shared.release()

    # --- rapports de réconciliation : chaque ordre est suivi depuis son envoi ------------------------

    async def _generate_order_status_report(self, command: Any) -> Any:
        return None

    async def _generate_order_status_reports(self, command: Any) -> list:
        return []

    async def _generate_fill_reports(self, command: Any) -> list:
        return []

    async def _generate_position_status_reports(self, command: Any) -> list:
        return []

    async def _query_account(self, command: Any) -> None:
        await self._refresh_balances()

    async def _query_order(self, command: Any) -> None:
        track = self._tracked.get(str(command.client_order_id))
        if track is not None:
            await self._sync(track)

    async def _modify_order(self, command: Any) -> None:
        order = self._order_of(command)
        if order is not None:
            self.generate_order_modify_rejected(
                order,
                self._venue_id(order),
                "Kalshi : modification d'ordre non prise en charge",
                self.clock.timestamp_ns(),
            )

    # --- envoi -------------------------------------------------------------------------------------

    def _reject(self, order: Any, reason: str) -> None:
        reason = mask(mask_secrets(reason))
        log.warning("ordre Kalshi rejeté : %s", reason)
        self.generate_order_rejected(order, reason, self.clock.timestamp_ns(), False)

    @staticmethod
    def _venue_id(order: Any) -> VenueOrderId:
        """Identifiant stable de l'ordre côté Nautilus ; l'`order_id` de Kalshi est journalisé."""
        return VenueOrderId(str(order.client_order_id)[:ID_CHARS])

    def _accept(self, order: Any) -> None:
        key = str(order.client_order_id)
        if key in self._accepted:
            return
        self._accepted.add(key)
        self.generate_order_accepted(order, self._venue_id(order), self.clock.timestamp_ns())

    async def _submit_order(self, command: Any) -> None:
        """Un envoi à la fois : un ordre arrivé pendant un envoi est rejeté, jamais mis en file (O-109)."""
        order = command.order
        self.generate_order_submitted(order)
        if self._busy:
            self._reject(order, "un ordre Kalshi est déjà en cours d'envoi : un seul à la fois")
            return
        try:
            prepared = self._prepare(order)
        except Refused as exc:
            self._reject(order, str(exc))
            return
        self._busy, self._current, self._inflight = True, order, None
        self._accept(order)  # visible tout de suite comme ouvert (O-091)
        self._order_task = self.create_task(self._run_order(order, prepared), name="kalshi-ordre")

    async def _run_order(self, order: Any, prepared: dict[str, Any]) -> None:
        track: Tracked | None = None
        try:
            track = await self._send(order, prepared)
        except Refused as exc:
            self._reject(order, str(exc))
        except Unresolved as exc:
            self._unknown(order, str(exc))
        except asyncio.CancelledError:
            if self._inflight is not None:
                self._unknown(order, "arrêt du nœud pendant l'envoi de l'ordre")
            else:
                with contextlib.suppress(Exception):
                    self._reject(order, "arrêt du nœud avant l'envoi de l'ordre")
            raise
        except Exception as exc:  # noqa: BLE001 - une erreur ne doit jamais faire oublier un envoi
            if self._inflight is not None:
                self._unknown(order, f"erreur interne après l'envoi ({type(exc).__name__})")
            else:
                log.error("envoi Kalshi interrompu avant le POST : %s: %s", type(exc).__name__, exc)
                self._reject(order, f"erreur interne avant envoi : {type(exc).__name__}")
        finally:
            self._busy, self._current, self._inflight = False, None, None
        if track is None:
            return
        try:
            await self._sync(track, fills=True)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - le suivi reprendra à l'intervalle suivant
            log.warning(
                "première lecture de l'ordre Kalshi %s : %s: %s", track.kalshi_id, type(exc).__name__, exc
            )
        if str(order.client_order_id) in self._cancel_wanted and not track.closed:
            await self._cancel(track)

    async def _market(self, ticker: str) -> dict[str, Any]:
        try:
            market = await self._http.market(ticker)  # type: ignore[union-attr]
        except KalshiError as exc:
            raise Refused(f"marché {ticker} illisible : {exc}") from None
        self._remember(ticker, market)
        return market

    def _remember(self, ticker: str, market: dict[str, Any]) -> None:
        self._market_info[ticker] = market
        self._shards[ticker] = int(market.get("exchange_index") or 0)

    def _prepare(self, order: Any) -> dict[str, Any]:
        """Contrôles sans attente, avant l'acceptation : un refus arrive avant tout autre ordre."""
        if self._halted is not None:
            raise Refused(f"exécution Kalshi arrêtée : {self._halted}")
        if self._stopping:
            raise Refused("arrêt en cours : aucun nouvel ordre")
        buying = _name(order.side) == "BUY"
        if self._kill.engaged and buying:  # une vente réduit une position tenue : la liquidation passe
            raise Refused("kill switch posé : aucun achat")
        if not self._account_ready or self._http is None:
            raise Refused("état du compte Kalshi inconnu : aucun ordre")
        found = parse(str(order.instrument_id))
        if found is None or found[0] not in self._markets:
            raise Refused(f"instrument non déclaré dans venues.kalshi.markets : {order.instrument_id}")
        ticker, is_yes = found
        if _name(order.order_type) != "LIMIT":
            raise Refused("Kalshi n'accepte que des ordres à cours limité (take ou limit)")
        if order.is_quote_quantity:
            raise Refused("une quantité Kalshi s'exprime en contrats")
        tif = TIF.get(_name(order.time_in_force))
        if tif is None:
            raise Refused(f"durée {_name(order.time_in_force)} non prise en charge (IOC, GTC ou FOK)")
        quantity = dec(order.quantity) or Decimal(0)
        if quantity <= 0 or quantity % CENT != 0:
            raise Refused(f"quantité {order.quantity} : contrats au centième attendus")
        price = dec(order.price) or Decimal(0)
        if not ONE > price > 0:
            raise Refused(f"prix {order.price} hors de ]0 ; 1[")
        prepared = {
            "ticker": ticker,
            "is_yes": is_yes,
            "buying": buying,
            "tif": tif,
            "quantity": quantity,
            "price": price,
            "yes_px": yes_price(is_yes, price),
        }
        market = self._market_info.get(ticker)
        if market is not None:
            self._check_market(market, prepared)
        return prepared

    def _check_market(self, market: dict[str, Any], prepared: dict[str, Any]) -> None:
        ticker, price, yes_px = prepared["ticker"], prepared["price"], prepared["yes_px"]
        status = market.get("status")
        if status not in ("active", "open"):
            raise Refused(f"marché {ticker} inactif : statut {describe_status(status)}, aucun ordre")
        allowed, step = on_grid(market, yes_px)
        if not allowed:
            shown = price_str(price) + ("" if prepared["is_yes"] else f" (OUI {price_str(yes_px)})")
            raise Refused(f"prix {shown} hors de la grille de prix du marché {ticker} (pas {step})")

    async def _send(self, order: Any, prepared: dict[str, Any]) -> Tracked | None:
        if self._http is None:
            raise Refused("client Kalshi fermé : aucun ordre")
        ticker, is_yes, buying = prepared["ticker"], prepared["is_yes"], prepared["buying"]
        tif, quantity, price = prepared["tif"], prepared["quantity"], prepared["price"]
        yes_px = prepared["yes_px"]
        if ticker not in self._market_info:  # lecture ratée à la connexion : relue maintenant
            self._check_market(await self._market(ticker), prepared)
        shard = self._shards.get(ticker, 0)
        coid = str(order.client_order_id)
        payload: dict[str, Any] = {
            "ticker": ticker,
            "side": book_side(is_yes, buying),
            "count": size_str(quantity),
            "price": price_str(yes_px),
            "time_in_force": tif,
            "self_trade_prevention_type": "taker_at_cross",
            "subaccount": 0,
            "exchange_index": shard,
            "client_order_id": coid,
        }
        if order.is_reduce_only and tif == TIF["IOC"]:
            payload["reduce_only"] = True
        if order.is_post_only and tif == TIF["GTC"]:
            payload["post_only"] = True
        # Derniers contrôles juste avant la trace et l'envoi (m1).
        if self._stopping:
            raise Refused("arrêt en cours : ordre non envoyé")
        if self._kill.engaged and buying:
            raise Refused("kill switch posé : aucun achat")
        self._trace.write(
            client_order_id=coid,
            ticker=ticker,
            side=payload["side"],
            count=payload["count"],
            price=payload["price"],
            host=self._http.host,
        )
        self._inflight = coid  # à partir d'ici, un échec n'est plus un simple rejet
        reply = await self._http.create_order(payload)
        outcome = self._classify(reply)
        if outcome == "definitive":
            self._inflight = None  # Kalshi n'a rien créé
            self._trace.clear()
            raise Refused(f"ordre refusé par Kalshi (HTTP {reply.status} : {reply.error or '?'})")
        if outcome == "ok":
            kalshi_id = str(reply.body["order_id"])
        else:
            why = reply.error or (f"HTTP {reply.status}" if reply.status else "pas de réponse")
            if reply.status is not None and reply.status < 300:
                why = f"HTTP {reply.status}, réponse illisible"
            log.warning(
                "issue ambiguë de l'envoi Kalshi (%s) : pas de nouvel envoi, recherche de l'ordre par son "
                "client_order_id %s",
                why,
                coid,
            )
            kalshi_id = await self._resolve(coid, ticker, shard)
            if kalshi_id is None:
                self._inflight = None
                self._trace.clear()
                raise Refused(f"ordre absent de Kalshi après une issue ambiguë ({why}) : rien n'a été créé")
        self._inflight = None
        self._trace.clear()
        track = Tracked(order, kalshi_id, ticker, is_yes, shard, quantity)
        self._tracked[coid] = track
        log.info(
            "ordre Kalshi %s pris en compte : %s %s contrats de %s à %s",
            kalshi_id,
            "achat" if buying else "vente",
            payload["count"],
            instrument_id(ticker, is_yes),
            price_str(price),
        )
        return track

    @staticmethod
    def _classify(reply: Reply) -> str:
        """« ok », « definitive » (rien n'a été créé) ou « ambiguous »."""
        status = reply.status
        if status is None or status >= 500:
            return "ambiguous"
        if 200 <= status < 300:
            order_id = reply.body.get("order_id") if reply.readable else None
            return "ok" if isinstance(order_id, str) and order_id else "ambiguous"
        if status in CERTAIN_REFUSALS:
            return "definitive"
        return "ambiguous"

    async def _resolve(self, coid: str, ticker: str, shard: int) -> str | None:
        """`order_id` de l'ordre trouvé par son `client_order_id`, None s'il est absent de deux lectures
        réussies ; `Unresolved` si aucune conclusion avant `RESOLVE_SECS`."""
        deadline = time.monotonic() + RESOLVE_SECS
        absent = 0
        last = "aucune lecture"
        await asyncio.sleep(RESOLVE_FIRST_SECS)
        while True:
            reply = await self._http.orders_for(ticker, shard)  # type: ignore[union-attr]
            rows = reply.body.get("orders") if reply.status == 200 and reply.readable else None
            if isinstance(rows, list):
                for row in rows:
                    if isinstance(row, dict) and row.get("client_order_id") == coid and row.get("order_id"):
                        log.info("ordre Kalshi retrouvé par son client_order_id : %s", row["order_id"])
                        return str(row["order_id"])
                absent += 1
                if absent >= ABSENT_READS:
                    return None
                last = "ordre absent d'une lecture"
            else:
                last = reply.error or f"HTTP {reply.status}"
            if time.monotonic() >= deadline:
                raise Unresolved(f"liste des ordres illisible ({last})")
            await asyncio.sleep(RESOLVE_EVERY_SECS)

    # --- suivi des ordres --------------------------------------------------------------------------

    async def _sync(self, track: Tracked, fills: bool = False) -> None:
        """Relit l'ordre, émet ses nouveaux fills puis, s'il est clos, son annulation."""
        async with self._sync_lock:
            if track.closed or self._http is None:
                return
            reply = await self._http.order(track.kalshi_id)
            row = reply.body.get("order") if reply.status == 200 and reply.readable else None
            if not isinstance(row, dict):
                log.debug("ordre Kalshi %s illisible : %s", track.kalshi_id, reply.error or reply.status)
                return
            status = str(row.get("status") or "")
            count = dec(row.get("fill_count_fp")) or Decimal(0)
            recheck = track.filled > 0 and time.monotonic() - track.fills_read_at >= FILLS_RECHECK_SECS
            if fills or count > track.filled or recheck:
                await self._read_fills(track)
            if track.filled >= track.quantity:
                self._close(track)
                log.info(
                    "ordre Kalshi %s exécuté en entier : %s contrats de %s",
                    track.kalshi_id,
                    f"{track.filled.normalize():f}",
                    instrument_id(track.ticker, track.is_yes),
                )
                return
            if status in ("canceled", "executed"):
                if track.filled < count:  # fills pas encore listés : relus à l'intervalle suivant
                    if not track.lag_warned:
                        track.lag_warned = True
                        log.warning("ordre Kalshi %s clos, fills pas encore tous listés", track.kalshi_id)
                    return
                self._close(track)
                now = self.clock.timestamp_ns()
                self.generate_order_canceled(track.order, self._venue_id(track.order), now)
                log.info(
                    "ordre Kalshi %s annulé (%s contrats remplis sur %s)",
                    track.kalshi_id,
                    f"{track.filled.normalize():f}",
                    f"{track.quantity.normalize():f}",
                )

    def _close(self, track: Tracked) -> None:
        track.closed = True
        self._tracked.pop(str(track.order.client_order_id), None)
        self._cancel_wanted.discard(str(track.order.client_order_id))

    async def _read_fills(self, track: Tracked) -> None:
        reply = await self._http.fills_for(track.kalshi_id, track.shard)  # type: ignore[union-attr]
        rows = reply.body.get("fills") if reply.status == 200 and reply.readable else None
        if not isinstance(rows, list):
            log.debug("fills Kalshi de %s illisibles : %s", track.kalshi_id, reply.error or reply.status)
            return
        track.fills_read_at = time.monotonic()
        usd = Currency.from_str("USD")
        for row in reversed(rows):  # du plus ancien au plus récent
            if not isinstance(row, dict) or row.get("order_id") != track.kalshi_id:
                continue
            fill_id = str(row.get("fill_id") or "")
            if not fill_id or fill_id in track.fill_ids:
                continue
            qty = dec(row.get("count_fp"))
            yes_px = dec(row.get("yes_price_dollars"))
            px = yes_px if track.is_yes else dec(row.get("no_price_dollars"))
            if px is None and yes_px is not None and not track.is_yes:
                px = ONE - yes_px
            if qty is None or qty <= 0 or px is None or not ONE > px > 0:
                log.warning("fill Kalshi %s illisible, ignoré", fill_id)
                continue
            room = track.quantity - track.filled
            if qty > room:
                log.warning("fill Kalshi %s au-delà de la quantité de l'ordre : borné à %s", fill_id, room)
                qty = room
            track.fill_ids.add(fill_id)
            if qty <= 0:
                continue
            track.filled += qty
            fee = dec(row.get("fee_cost")) or Decimal(0)
            self.generate_order_filled(
                track.order,
                self._venue_id(track.order),
                None,
                TradeId(fill_id[:ID_CHARS]),
                Quantity.from_str(size_str(qty)),
                Price.from_str(price_str(px)),
                usd,
                _usd(fee, ROUND_UP),
                LiquiditySide.TAKER if row.get("is_taker", True) else LiquiditySide.MAKER,
                self.clock.timestamp_ns(),
            )

    # --- annulation --------------------------------------------------------------------------------

    def _order_of(self, command: Any) -> Any:
        try:
            return self._orders_cache.order(command.client_order_id) if self._orders_cache else None
        except Exception:  # noqa: BLE001 - ordre absent du cache
            return None

    async def _cancel_order(self, command: Any) -> None:
        coid = str(command.client_order_id)
        track = self._tracked.get(coid)
        if track is not None:
            await self._cancel(track)
            return
        if self._current is not None and str(self._current.client_order_id) == coid:
            self._cancel_wanted.add(coid)  # annulé dès que l'envoi est résolu
            log.info("annulation demandée pendant l'envoi de %s : elle suivra la prise en compte", coid)
            return
        log.debug("annulation Kalshi : ordre %s inconnu ou déjà clos", coid)

    async def _cancel_all_orders(self, command: Any) -> None:
        wanted = str(getattr(command, "instrument_id", "") or "")
        for track in list(self._tracked.values()):
            if not wanted or str(track.order.instrument_id) == wanted:
                await self._cancel(track)

    async def _cancel(self, track: Tracked) -> None:
        if track.closed or self._http is None:
            return
        reply = await self._http.cancel_order(track.kalshi_id, track.ticker, track.shard)
        if reply.status != 200:
            log.warning(
                "annulation de l'ordre Kalshi %s : %s ; état relu",
                track.kalshi_id,
                reply.error or f"HTTP {reply.status}",
            )
        # La réponse peut parler d'un autre ordre (défaut documenté) : l'état est relu.
        await self._sync(track, fills=True)
        if not track.closed:
            self.generate_order_cancel_rejected(
                track.order,
                self._venue_id(track.order),
                f"annulation non confirmée par Kalshi ({reply.error or f'HTTP {reply.status}'})",
                self.clock.timestamp_ns(),
            )

    # --- kill switch et statut inconnu -------------------------------------------------------------

    def _engage(self, reason: str) -> None:
        try:
            self._kill.engage(reason)
        except OSError as exc:
            log.critical("kill switch impossible à poser (%s) : exécution Kalshi arrêtée en mémoire", exc)

    def _unknown(self, order: Any, why: str) -> None:
        key = str(order.client_order_id)
        self._halted = f"statut inconnu de l'ordre {key}"
        if key in self._unknowns:
            return
        self._unknowns.add(key)
        # L'ordre reste ouvert (accepté, sans fill) : la stratégie ne le croit ni rempli ni rejeté.
        self._accept(order)
        self._engage(f"statut inconnu d'un ordre Kalshi ({key}) : {why}")
        log.critical(
            "statut inconnu de l'ordre Kalshi %s (%s) : kill switch posé, aucun nouvel ordre Kalshi. "
            "Vérifiez vos ordres sur kalshi.com, supprimez %s, puis `brotrading unkill`.",
            key,
            why,
            self._trace.path,
        )
