"""Sondes de bout en bout (IT-16, D-033, D-035) : `probe kalshi` (démo) et `probe polymarket` (lecture).

`probe kalshi`, sur la **démo** de Kalshi seulement (production refusée, code 2, sans requête) :
1. lecture du statut de la plateforme, du marché (son `exchange_index`) et du solde, signée ;
2. plan affiché : achat d'**1 contrat** OUI au prix le plus bas (0,01 $), ordre limite GTC qui reste au
   carnet ;
3. confirmation : il faut taper exactement `oui` ; sinon rien n'est envoyé (code 1) ;
4. l'ordre est envoyé, relu, annulé, puis relu « annulé » (code 0).

`probe polymarket`, en lecture seule : le client du SDK officiel (`SecureClient.create`) avec la clé EVM,
les identifiants L2 rangés et le `funder` de la config. Une garde posée sur le transport du SDK
(`polymarket.clients.secure.SyncTransport`, tel qu'il est au moment de l'appel) refuse toute requête
autre que GET **avant** l'envoi : identifiants inactifs (le SDK voudrait en créer) ou wallet non déployé
(le SDK voudrait le déployer) arrêtent la sonde, avec le conseil `brotrading polymarket setup`.

Aucun secret affiché : clés, identifiants et PEM passent au masque avant tout message.
"""

from __future__ import annotations

import asyncio
import sys
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

CONFIRM = "oui"
PROBE_PRICE = Decimal("0.01")  # prix le plus bas de la grille Kalshi : l'ordre reste au carnet
MAX_ORDERS_COUNTED = 1000
READ_TIMEOUT = 10.0  # secondes, un seul essai par lecture (D-038, m3)

Out = Callable[[str], None]


def _ask(prompt: str) -> str:
    print(prompt, end="", flush=True)
    line = sys.stdin.readline() if sys.stdin is not None else ""
    return line


def _clean(text: object) -> str:
    from brotrading.logs import mask
    from brotrading.redact import mask_secrets

    return mask(mask_secrets(str(text)))


def _prepare(config_path: str, err: Out):
    from brotrading.app import prepare
    from brotrading.config import ConfigError

    try:
        return prepare(config_path).config
    except ConfigError as exc:
        err(f"erreur : {_clean(exc)}")
        return None


def _store():
    from brotrading.secrets import SecretStore, SecretStoreError

    try:
        return SecretStore(), None
    except SecretStoreError as exc:
        return None, str(exc)


def _secret(store, name: str) -> str | None:
    import os

    from brotrading.secrets import SecretStoreError, env_name

    if store is None:
        return os.environ.get(env_name(name)) or None
    try:
        value = store.get(name)
    except SecretStoreError:
        return None
    return value.get_secret_value() if value is not None else None


# --- probe kalshi ----------------------------------------------------------------------------------------


def _masked(write: Out) -> Out:
    """Toute sortie des sondes passe par le masque des secrets (D-038, m11)."""
    return lambda text: write(_clean(text))


def _comma(value: Decimal) -> str:
    return f"{value:.2f}".replace(".", ",")


def run_probe_kalshi(config_path: str, ticker: str | None, out: Out, err: Out, ask=None) -> int:
    """Lectures (asyncio), puis la question **hors de toute boucle** (un Ctrl+C y arrive tout de suite),
    puis l'ordre (asyncio). Un Ctrl+C pendant l'ordre n'empêche pas de le chercher et de l'annuler."""
    from brotrading.logs import register_secret
    from brotrading.paths import data_dir
    from brotrading.secrets import KALSHI_API_KEY_ID
    from brotrading.venues import VenueContext
    from brotrading.venues.kalshi import _register, private_key_pem
    from brotrading.venues.kalshi.auth import KalshiKeyError, KalshiSigner
    from brotrading.venues.kalshi.http import DEMO_URL

    out, err = _masked(out), _masked(err)
    ask = ask if ask is not None else _ask  # lu à l'appel : remplaçable
    config = _prepare(config_path, err)
    if config is None:
        return 2
    cfg = config.venues.kalshi
    if cfg.environment != "demo":
        err(
            "erreur : `probe kalshi` ne joue que sur la démo de Kalshi, jamais en production. Mettez "
            "`venues.kalshi.environment: demo`, avec une clé d'API créée sur demo.kalshi.co."
        )
        return 2
    ticker = ticker or (cfg.markets[0] if cfg.markets else None)
    if not ticker:
        err(
            "erreur : aucun marché : `--ticker <ticker>` (pris sur demo.kalshi.co) ou "
            "`venues.kalshi.markets`"
        )
        return 2
    store, problem = _store()
    key_id = _secret(store, KALSHI_API_KEY_ID)
    if key_id is None:
        err(
            "erreur : identifiant de clé d'API Kalshi absent : `brotrading secret set kalshi_api_key_id` "
            "(clé de la démo)" + (f" ; coffre illisible : {problem}" if problem else "")
        )
        return 1
    register_secret(key_id)
    ctx = VenueContext(config=config, mode="live", base=data_dir(), store=store)
    pem, why = private_key_pem(ctx)
    if pem is None:
        err(f"erreur : {why}")
        return 1
    _register(pem)
    try:
        signer = KalshiSigner(key_id, pem)
    except KalshiKeyError as exc:
        err(f"erreur : {exc}")
        return 1

    try:
        reads = asyncio.run(_kalshi_reads(DEMO_URL, signer, ticker))
    except _ProbeError as exc:
        err(f"erreur : {exc}")
        return 1
    except KeyboardInterrupt:
        err("interrompu : aucun ordre n'a été envoyé.")
        return 1
    host, status, shard, dollars, market_state = reads
    out(f"Kalshi, démo ({host}) : trading {'ouvert' if status.get('trading_active') else 'fermé'}.")
    out(f"Solde de démo : {_comma(dollars)} USD." if dollars is not None else "Solde de démo : illisible.")
    if market_state not in (None, "active", "open"):
        out(f"Attention : le marché {ticker} est « {market_state} » ; l'ordre risque d'être refusé.")
    out("")
    out(f"Plan : acheter 1 contrat OUI de {ticker} à 0,01 $ (ordre limite GTC « post only » au prix le plus")
    out("bas : il reste au carnet sans être exécuté), le relire, l'annuler, puis le relire.")
    out("Coût maximal : 0,01 $.")
    try:
        answer = ask(f"Tapez {CONFIRM} pour envoyer cet ordre sur la démo : ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    out("")
    if (answer or "").strip() != CONFIRM:
        err("abandon : aucun ordre n'a été envoyé.")
        return 1
    coid = f"brotrading-probe-{uuid.uuid4().hex[:16]}"
    try:
        return asyncio.run(_kalshi_order_cycle(DEMO_URL, signer, ticker, shard, coid, out, err))
    except KeyboardInterrupt:
        err("interrompu après l'envoi de l'ordre : recherche de l'ordre pour l'annuler…")
        try:
            asyncio.run(_kalshi_cleanup(DEMO_URL, signer, ticker, shard, coid, out, err))
        except (KeyboardInterrupt, Exception) as exc:  # noqa: BLE001 - dernier recours : dire quoi faire
            err(f"annulation impossible ({type(exc).__name__}) : vérifiez sur demo.kalshi.co l'ordre {coid}.")
        return 1


class _ProbeError(Exception):
    """Lecture impossible : la raison, en français, sans secret."""


async def _once_json(http, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Une lecture en un seul essai (D-038, m3) ; rend le JSON, ou lève `_ProbeError`."""
    reply = await http.once("GET", path, params)
    if reply.status == 404:
        raise _ProbeError(f"{path} : introuvable sur la démo de Kalshi (HTTP 404)")
    if reply.status != 200 or not reply.readable:
        why = reply.error or (f"HTTP {reply.status}" if reply.status else "pas de réponse")
        raise _ProbeError(f"lecture impossible sur la démo de Kalshi ({path} : {why})")
    return reply.body


async def _kalshi_reads(base: str, signer, ticker: str):
    from brotrading.venues.kalshi.http import SUBACCOUNT, KalshiHttp

    http = KalshiHttp(base, signer, timeout=READ_TIMEOUT)
    try:
        status = await _once_json(http, "/exchange/status")
        try:
            body = await _once_json(http, f"/markets/{ticker}")
        except _ProbeError as exc:
            if "404" in str(exc):
                raise _ProbeError(
                    f"marché {ticker} absent de la démo de Kalshi : choisissez-en un sur demo.kalshi.co "
                    "(`brotrading markets kalshi` cherche en production), puis `--ticker <ticker>`"
                ) from None
            raise
        market = body.get("market") if isinstance(body.get("market"), dict) else body
        shard = int(market.get("exchange_index") or 0)
        params = {"subaccount": str(SUBACCOUNT), "exchange_index": str(shard)}
        balance = await _once_json(http, "/portfolio/balance", params)
        return http.host, status, shard, _dollars(balance), market.get("status")
    finally:
        await http.aclose()


def _dollars(body: dict[str, Any]) -> Decimal | None:
    from brotrading.venues.kalshi.instruments import dec

    value = dec(body.get("balance_dollars"))
    if value is None:
        cents = dec(body.get("balance"))
        value = cents / 100 if cents is not None else None
    return value


async def _find_by_client_id(http, ticker: str, shard: int, coid: str) -> tuple[str, str] | None:
    """(order_id, statut) de l'ordre dont le `client_order_id` vaut `coid`, ou None (deux lectures)."""
    for _ in range(2):
        reply = await http.orders_for(ticker, shard)
        rows = reply.body.get("orders") if reply.status == 200 and reply.readable else None
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict) and row.get("client_order_id") == coid and row.get("order_id"):
                    return str(row["order_id"]), str(row.get("status") or "")
        await asyncio.sleep(0.5)
    return None


async def _kalshi_order_cycle(
    base: str, signer, ticker: str, shard: int, coid: str, out: Out, err: Out
) -> int:
    from brotrading.venues.kalshi.execution import TIF
    from brotrading.venues.kalshi.http import KalshiHttp
    from brotrading.venues.kalshi.instruments import book_side, price_str, size_str

    http = KalshiHttp(base, signer, timeout=READ_TIMEOUT)
    try:
        payload = {
            "ticker": ticker,
            "side": book_side(True, True),
            "count": size_str(Decimal(1)),
            "price": price_str(PROBE_PRICE),
            "time_in_force": TIF["GTC"],
            "post_only": True,  # jamais rempli : Kalshi refuse plutôt que d'exécuter (m4)
            "self_trade_prevention_type": "taker_at_cross",
            "subaccount": 0,
            "exchange_index": shard,
            "client_order_id": coid,
        }
        reply = await http.create_order(payload)
        order_id = reply.body.get("order_id") if reply.status is not None and reply.status < 300 else None
        if reply.status is not None and 400 <= reply.status < 500:
            why = reply.error or "?"
            err(f"erreur : ordre refusé par Kalshi (HTTP {reply.status} : {why}) ; rien n'a été créé.")
            return 1
        if not order_id:
            why = reply.error or (f"HTTP {reply.status}" if reply.status else "pas de réponse")
            out(f"Réponse de création perdue ({why}) : recherche de l'ordre par son identifiant {coid}…")
            found = await _find_by_client_id(http, ticker, shard, coid)
            if found is None:
                err(f"aucun ordre n'a été créé (introuvable sous l'identifiant {coid}) : rien à annuler.")
                return 1
            order_id = found[0]
        order_id = str(order_id)
        out(f"Ordre envoyé : {order_id}.")
        state = await _order_status(http, order_id)
        out(f"Relu : {state or 'illisible'}.")
        if state == "executed":
            err(f"l'ordre {order_id} a été exécuté à 0,01 $ : vous détenez 1 contrat de démo ; rien à")
            err("annuler.")
            return 1
        return await _cancel_and_check(http, ticker, shard, order_id, out, err)
    finally:
        await http.aclose()


async def _cancel_and_check(http, ticker: str, shard: int, order_id: str, out: Out, err: Out) -> int:
    cancel = await http.cancel_order(order_id, ticker, shard)
    if cancel.status is None or cancel.status >= 300:
        why = cancel.error or (f"HTTP {cancel.status}" if cancel.status else "pas de réponse")
        state = await _order_status(http, order_id)
        if state == "canceled":
            out(f"Ordre {order_id} relu après annulation : annulé.")
            return 0
        err(f"erreur : annulation refusée ({why}), ordre relu « {state or 'illisible'} » : vérifiez l'ordre")
        err(f"{order_id} sur demo.kalshi.co.")
        return 1
    state = await _order_status(http, order_id)
    if state != "canceled":
        shown = state or "illisible"
        err(f"erreur : l'ordre {order_id} est relu « {shown} » après l'annulation : vérifiez-le sur")
        err("demo.kalshi.co.")
        return 1
    out(f"Ordre {order_id} relu après annulation : annulé. L'API de Kalshi répond comme prévu.")
    return 0


async def _kalshi_cleanup(base: str, signer, ticker: str, shard: int, coid: str, out: Out, err: Out) -> None:
    """Après un Ctrl+C pendant l'ordre : le chercher par son identifiant et l'annuler s'il est au carnet."""
    from brotrading.venues.kalshi.http import KalshiHttp

    http = KalshiHttp(base, signer, timeout=READ_TIMEOUT)
    try:
        found = await _find_by_client_id(http, ticker, shard, coid)
        if found is None:
            out(f"Aucun ordre trouvé sous l'identifiant {coid} : rien à annuler.")
            return
        order_id, state = found
        if state in ("canceled", "executed"):
            out(f"Ordre {order_id} trouvé, déjà « {state} » : rien à annuler.")
            return
        await _cancel_and_check(http, ticker, shard, order_id, out, err)
    finally:
        await http.aclose()


async def _order_status(http, order_id: str) -> str | None:
    reply = await http.order(order_id)
    row = reply.body.get("order") if reply.status == 200 and reply.readable else None
    return str(row.get("status") or "") or None if isinstance(row, dict) else None


# --- probe polymarket ------------------------------------------------------------------------------------


class WriteRefused(Exception):
    """Requête non GET arrêtée par la garde de `probe polymarket`, avant l'envoi."""

    def __init__(self, method: str, path: str) -> None:
        super().__init__(f"{method} {path} refusé : la sonde est en lecture seule")
        self.method = method
        self.path = path


def _refuse_non_get(request: Any) -> None:
    """Crochet httpx : seconde garde, au plus près de l'envoi (D-038, m7)."""
    if str(request.method).upper() != "GET":
        raise WriteRefused(str(request.method).upper(), request.url.path)


def _guarded(base: type) -> type:
    class GuardedTransport(base):  # type: ignore[misc, valid-type]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            client = getattr(self, "_client", None)
            hooks = getattr(client, "event_hooks", None)
            if isinstance(hooks, dict):
                hooks.setdefault("request", []).append(_refuse_non_get)
                client.event_hooks = hooks

        def _request(self, method: str, path: str, *args: Any, **kwargs: Any):
            if str(method).upper() != "GET":
                raise WriteRefused(str(method).upper(), path)
            return super()._request(method, path, *args, **kwargs)

    return GuardedTransport


def run_probe_polymarket(config_path: str, out: Out, err: Out) -> int:
    from brotrading.logs import register_secret

    out, err = _masked(out), _masked(err)
    from brotrading.secrets import EVM_KEY, POLYMARKET_API_KEY, POLYMARKET_API_SECRET, POLYMARKET_PASSPHRASE
    from brotrading.wallet import WalletError, evm_address_from_key, normalize_evm_key

    config = _prepare(config_path, err)
    if config is None:
        return 2
    cfg = config.venues.polymarket
    store, problem = _store()
    raw = _secret(store, EVM_KEY)
    if raw is None:
        detail = f" ; coffre illisible : {problem}" if problem else ""
        err(f"erreur : clé privée EVM absente : `brotrading wallet import --evm`{detail}")
        return 1
    try:
        private_key = "0x" + normalize_evm_key(raw)
        signer = evm_address_from_key(private_key)
    except WalletError as exc:
        err(f"erreur : {_clean(exc)}")
        return 1
    for value in (raw, private_key, private_key[2:]):
        register_secret(value)
    names = (POLYMARKET_API_KEY, POLYMARKET_API_SECRET, POLYMARKET_PASSPHRASE)
    values = {name: _secret(store, name) for name in names}
    for value in values.values():
        register_secret(value)
    if any(value is None for value in values.values()):
        err("erreur : identifiants L2 Polymarket absents : lancez `brotrading polymarket setup`.")
        return 1
    if cfg.signature_type == "eoa":
        funder = signer
    elif cfg.funder:
        funder = cfg.funder
    else:
        err(
            "erreur : `venues.polymarket.funder` absent : `brotrading polymarket setup` affiche l'extrait de "
            "config à copier."
        )
        return 1
    out(f"Polymarket : signataire {signer}, type {cfg.signature_type}, funder {funder}.")
    return _polymarket_reads(private_key, funder, values, names, out, err)


def _polymarket_reads(private_key: str, funder: str, values: dict, names: tuple, out: Out, err: Out) -> int:
    import polymarket.clients.secure as secure
    from polymarket import ApiKeyCreds, PolymarketError

    original = secure.SyncTransport
    secure.SyncTransport = _guarded(original)
    client = None
    try:
        creds = ApiKeyCreds(key=values[names[0]], secret=values[names[1]], passphrase=values[names[2]])
        try:
            client = secure.SecureClient.create(private_key=private_key, wallet=funder, credentials=creds)
        except WriteRefused as exc:
            if "/auth/" in exc.path:
                err("erreur : vos identifiants L2 ne sont plus actifs chez Polymarket (le SDK voudrait en")
                err("créer : refusé, la sonde est en lecture seule). Lancez `brotrading polymarket setup`.")
            else:
                err(f"erreur : le portefeuille {funder} n'est pas prêt (le SDK voudrait écrire :")
                err(f"{exc.method} {exc.path}, refusé). Connectez-le sur polymarket.com, puis")
                err("`brotrading polymarket setup`.")
            return 1
        except PolymarketError as exc:
            text = str(exc)
            if "Gasless" in text or "does not exist" in text or "Deposit Wallet" in text:
                err(f"erreur : le portefeuille {funder} n'est pas déployé : connectez-le sur polymarket.com,")
                err("puis `brotrading polymarket setup`.")
            else:
                err(f"erreur : Polymarket : {type(exc).__name__} : {_clean(exc)}")
            return 1
        return _polymarket_report(client, out, err)
    except WriteRefused as exc:
        err(f"erreur : écriture refusée par la garde de la sonde ({exc.method} {exc.path}) : rien n'est")
        err("parti.")
        return 1
    finally:
        secure.SyncTransport = original
        if client is not None:
            client.close()


def _polymarket_report(client, out: Out, err: Out) -> int:
    from polymarket import PolymarketError

    try:
        balance = client.get_balance_allowance(asset_type="COLLATERAL")
        if str(client.wallet_type) == "DEPOSIT_WALLET":
            orders = client.list_wallet_open_orders()
        else:
            orders = client.list_open_orders()
        count = 0
        for _order in orders.iter_items():
            count += 1
            if count >= MAX_ORDERS_COUNTED:
                break
        approvals = client.get_trading_approvals_state()
    except PolymarketError as exc:
        err(f"erreur : lecture impossible chez Polymarket : {type(exc).__name__} : {_clean(exc)}")
        return 1
    pusd = Decimal(balance.balance) / Decimal(10**6)
    out(f"Funder : {client.wallet}.")
    out(f"Solde : {_comma(pusd)} pUSD.")
    more = " ou plus" if count >= MAX_ORDERS_COUNTED else ""
    out(f"Ordres ouverts : {count}{more}.")
    if approvals.is_fully_approved:
        out("Approbations de trading : complètes.")
    else:
        missing = len(approvals.missing.erc20) + len(approvals.missing.erc1155)
        out(f"Approbations de trading : incomplètes ({missing} manquante(s)) ; elles se donnent sur")
        out("polymarket.com.")
    out("Lecture seule : aucune requête autre que GET n'est partie.")
    return 0
