"""`brotrading markets <plateforme> <recherche>` : trouver ce qu'on peut trader, et le déclarer.

Jupiter : Tokens V2 `/search` (symbole, nom ou mint) ; affiche symbole, nom, mint et décimales,
puis l'extrait de config à coller pour trader le jeton contre USDC.

Jupiter Prediction : `/events/search`, puis les marchés de chaque événement ; affiche `marketId`,
statut, prix d'achat et de vente des deux côtés, puis l'extrait de config et les instruments. La clé
d'API est exigée : sans elle, rien n'est appelé.

Kalshi : marchés ouverts (`GET /markets?status=open`, en production, sans clé ni signature), pages
suivies par `cursor` (5 au plus), filtrés sur le ticker et les titres ; affiche ticker, prix d'achat et
de vente du OUI, titre, puis l'extrait de config et les instruments.

Polymarket : Gamma `GET /public-search` (public, sans clé), marchés ouverts seulement (`active`, non
`closed`, `acceptingOrders`) ; pour chaque issue, son prix et son `instrument_id` copiable
(`<condition_id>-<jeton>.POLYMARKET`, jeton tiré de `positionIds` en protocole v2 et de `clobTokenIds`
en v1 ; les autres versions sont écartées), puis l'extrait de config (D-029).

Une clé d'API que la plateforme renverrait dans un message d'erreur est masquée à l'affichage (m4).
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable

SUPPORTED = ("jupiter", "jupiter-predict", "kalshi", "polymarket")
GAMMA_URL = "https://gamma-api.polymarket.com"
MAX_RESULTS = 10


def _config_key(symbol: str, mint: str) -> str:
    key = re.sub(r"[^A-Za-z0-9]", "", symbol).upper()[:16]
    return key or mint[:8].upper()


async def _search_jupiter(query: str, api_key: str | None) -> list[dict]:
    from brotrading.venues.jupiter.http import JupiterHttp

    http = JupiterHttp(api_key)
    try:
        return await http.search(query)
    finally:
        await http.aclose()


async def _search_predict(query: str, api_key: str) -> list[tuple[dict, list[dict]]]:
    from brotrading.venues.jupiter_predict.http import PredictHttp

    http = PredictHttp(api_key)
    try:
        found = []
        for event in (await http.search_events(query))[:MAX_RESULTS]:
            markets = event.get("markets")
            if not isinstance(markets, list) or not markets:
                markets = await http.event_markets(str(event.get("eventId", "")))
            found.append((event, [m for m in markets if isinstance(m, dict)]))
        return found
    finally:
        await http.aclose()


def _usd(pricing: dict, key: str) -> str:
    from decimal import Decimal, InvalidOperation

    try:
        return f"{(Decimal(int(pricing[key])) / Decimal(1_000_000)).normalize():f}"
    except (KeyError, TypeError, ValueError, InvalidOperation):
        return "?"


def _run_predict(query: str, api_key: str, out: Callable[[str], None]) -> int:
    from brotrading.venues.jupiter.http import JupiterError
    from brotrading.venues.jupiter_predict.instruments import instrument_id

    try:
        found = asyncio.run(_search_predict(query, api_key))
    except JupiterError as exc:
        out(f"erreur : recherche Jupiter Prediction impossible : {exc}")
        return 1
    if not found:
        out(f"aucun événement Jupiter Prediction pour « {query} »")
        return 0
    out(f"Marchés Jupiter Prediction pour « {query} » (prix en USD par contrat, achat / vente) :")
    tradable: list[str] = []
    for event, markets in found:
        meta = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
        out(f"  {meta.get('title') or event.get('eventId')} ({event.get('eventId')})")
        for market in markets:
            market_id = str(market.get("marketId", ""))
            pricing = market.get("pricing") if isinstance(market.get("pricing"), dict) else {}
            status = str(market.get("status", "?"))
            out(
                f"    {market_id:<16} {status:<9} OUI {_usd(pricing, 'buyYesPriceUsd')} / "
                f"{_usd(pricing, 'sellYesPriceUsd')}  NON {_usd(pricing, 'buyNoPriceUsd')} / "
                f"{_usd(pricing, 'sellNoPriceUsd')}  {str(market.get('title', ''))[:60]}"
            )
            if status == "open" and market_id and market_id not in tradable:
                tradable.append(market_id)
    if tradable:
        shown = tradable[:MAX_RESULTS]
        out("")
        out("Pour trader ces marchés ouverts, ajoutez dans brotrading.yaml :")
        out("  venues:")
        out("    jupiter_predict:")
        out("      enabled: true")
        out(f"      markets: [{', '.join(shown)}]")
        out(f"Instruments : {', '.join(instrument_id(m, side) for m in shown for side in (True, False))}")
        out("Un achat engage au moins 5 USD ; un marché gagnant s'encaisse dans jup.ag.")
    return 0


async def _search_kalshi(query: str) -> tuple[list[dict], int]:
    from brotrading.venues.kalshi.http import PROD_URL, SEARCH_PAGES, KalshiHttp

    http = KalshiHttp(PROD_URL)  # données publiques : ni clé ni signature
    wanted = query.lower()
    found: list[dict] = []
    pages = 0
    cursor: str | None = None
    try:
        while pages < SEARCH_PAGES:
            rows, cursor = await http.markets_page(cursor)
            pages += 1
            for market in rows:
                text = " ".join(
                    str(market.get(key) or "")
                    for key in ("ticker", "event_ticker", "title", "yes_sub_title", "no_sub_title")
                )
                if wanted in text.lower():
                    found.append(market)
            if not cursor or len(found) >= MAX_RESULTS:
                break
        return found[:MAX_RESULTS], pages
    finally:
        await http.aclose()


def _run_kalshi(query: str, out: Callable[[str], None]) -> int:
    from brotrading.venues.kalshi.http import SEARCH_PAGES, KalshiError
    from brotrading.venues.kalshi.instruments import instrument_id

    try:
        found, pages = asyncio.run(_search_kalshi(query))
    except KalshiError as exc:
        out(f"erreur : recherche Kalshi impossible : {exc}")
        return 1
    if not found:
        more = f" (au plus {SEARCH_PAGES} pages lues)" if pages >= SEARCH_PAGES else ""
        out(f"aucun marché Kalshi ouvert pour « {query} »{more}")
        return 0
    out(f"Marchés Kalshi ouverts pour « {query} » (USD par contrat OUI, achat / vente) :")
    tickers: list[str] = []
    for market in found:
        ticker = str(market.get("ticker", ""))
        ask, bid = market.get("yes_ask_dollars") or "?", market.get("yes_bid_dollars") or "?"
        title = str(market.get("title") or market.get("yes_sub_title") or "")[:70]
        out(f"  {ticker:<28} OUI {ask} / {bid}  {title}")
        if ticker and ticker not in tickers:
            tickers.append(ticker)
    out("")
    out("Pour trader ces marchés, ajoutez dans brotrading.yaml :")
    out("  venues:")
    out("    kalshi:")
    out("      enabled: true")
    out(f"      markets: [{', '.join(tickers)}]")
    out(f"Instruments : {', '.join(instrument_id(t, side) for t in tickers for side in (True, False))}")
    out("Prix de l'instantané de Kalshi. En live, les ordres vont à la démo tant que")
    out("venues.kalshi.environment ne vaut pas production.")
    return 0


class PolymarketSearchError(RuntimeError):
    """Recherche Gamma impossible (message en français)."""


def _json_list(value: object) -> list:
    """Champ Gamma en liste : vraie liste, ou texte JSON d'une liste (`outcomes`, `clobTokenIds`…)."""
    import json

    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            return []
        return parsed if isinstance(parsed, list) else []
    return []


def polymarket_outcomes(market: dict) -> list[tuple[str, str, str]]:
    """(issue, prix, instrument_id) d'un marché Gamma ouvert et négociable ; liste vide sinon."""
    from brotrading.config import POLYMARKET_INSTRUMENT

    if market.get("active") is not True or market.get("closed") is not False:
        return []
    if market.get("acceptingOrders") is not True:
        return []
    version = market.get("version")
    if version == "v2":
        tokens = _json_list(market.get("positionIds"))
    elif version == "v1":
        tokens = _json_list(market.get("clobTokenIds"))
    else:
        return []  # protocole inconnu ou absent : Nautilus l'écarte aussi
    names = _json_list(market.get("outcomes"))
    prices = _json_list(market.get("outcomePrices"))
    condition = str(market.get("conditionId", ""))
    rows = []
    for index, token in enumerate(tokens):
        instrument = f"{condition}-{token}.POLYMARKET"
        if not POLYMARKET_INSTRUMENT.fullmatch(instrument):
            return []
        name = str(names[index]) if index < len(names) else f"issue {index + 1}"
        price = str(prices[index]) if index < len(prices) else "?"
        rows.append((name, price, instrument))
    return rows


async def _search_polymarket(query: str) -> list[dict]:
    from brotrading import net

    client = net.async_client(GAMMA_URL)  # données publiques : aucune clé
    try:
        try:
            params = {"q": query, "limit_per_type": str(MAX_RESULTS)}
            response = await client.get("/public-search", params=params)
        except Exception as exc:  # noqa: BLE001 - réseau : message clair, sans trace
            raise PolymarketSearchError(f"erreur réseau ({type(exc).__name__})") from None
        if response.status_code != 200:
            raise PolymarketSearchError(f"HTTP {response.status_code}")
        try:
            body = response.json()
        except ValueError:
            raise PolymarketSearchError("réponse qui n'est pas du JSON") from None
    finally:
        await client.aclose()
    events = body.get("events") if isinstance(body, dict) else None
    markets: list[dict] = []
    for event in events if isinstance(events, list) else []:
        rows = event.get("markets") if isinstance(event, dict) else None
        if isinstance(rows, list):
            markets.extend(m for m in rows if isinstance(m, dict))
    return markets


def _run_polymarket(query: str, out: Callable[[str], None]) -> int:
    try:
        markets = asyncio.run(_search_polymarket(query))
    except PolymarketSearchError as exc:
        out(f"erreur : recherche Polymarket impossible : {exc}")
        return 1
    found = [(market, polymarket_outcomes(market)) for market in markets]
    found = [(market, rows) for market, rows in found if rows][:MAX_RESULTS]
    if not found:
        out(f"aucun marché Polymarket ouvert pour « {query} »")
        return 0
    out(f"Marchés Polymarket ouverts pour « {query} » (prix indicatifs en pUSD par part) :")
    instruments: list[str] = []
    for market, rows in found:
        minimum = market.get("orderMinSize", "?")
        tick = market.get("orderPriceMinTickSize", "?")
        out(f"  {str(market.get('question') or market.get('slug') or '')[:90]}")
        out(f"    (pas de prix {tick}, achat d'au moins {minimum} parts, fin {market.get('endDate', '?')})")
        for name, price, instrument in rows:
            out(f"    {name[:20]:<20} {price:<8} {instrument}")
            instruments.append(instrument)
    out("")
    out("Pour trader ces issues, ajoutez dans brotrading.yaml :")
    out("  venues:")
    out("    polymarket:")
    out("      enabled: true")
    out("      instruments:")
    for instrument in instruments:
        out(f'        - "{instrument}"')
    out("Un achat immédiat engage au moins 1 pUSD. En live : `brotrading polymarket setup` d'abord.")
    return 0


def run(venue: str, query: str, out: Callable[[str], None]) -> int:
    from brotrading.config import JUPITER_BUILTIN_TOKENS, _nautilus_currency
    from brotrading.logs import mask, register_secret
    from brotrading.secrets import JUPITER_API_KEY, SecretStore, SecretStoreError, env_name
    from brotrading.venues.jupiter.http import JupiterError

    venue = venue.lower().replace("_", "-")
    if venue not in SUPPORTED:
        out(f"erreur : `markets {venue}` n'est pas encore disponible (plateformes : {', '.join(SUPPORTED)})")
        return 2
    raw_out = out

    def out(text: str) -> None:  # une clé renvoyée par l'API n'est jamais affichée (m4)
        raw_out(mask(text))

    if venue == "kalshi":
        return _run_kalshi(query, out)
    if venue == "polymarket":
        return _run_polymarket(query, out)
    try:
        secret = SecretStore().get(JUPITER_API_KEY)
    except SecretStoreError:
        secret = None
    if secret is not None:
        register_secret(secret.get_secret_value())
    if venue == "jupiter-predict":
        if secret is None:
            out(
                f"erreur : la clé d'API Jupiter est exigée (variable {env_name(JUPITER_API_KEY)} ou "
                f"`brotrading secret set {JUPITER_API_KEY}` ; clé gratuite sur portal.jup.ag)"
            )
            return 2
        return _run_predict(query, secret.get_secret_value(), out)
    try:
        found = asyncio.run(_search_jupiter(query, secret.get_secret_value() if secret else None))
    except JupiterError as exc:
        out(f"erreur : recherche Jupiter impossible : {exc}")
        return 1
    if not found:
        out(f"aucun jeton Jupiter pour « {query} »")
        return 0
    out(f"Jetons Jupiter pour « {query} » :")
    rows = []
    for token in found[:MAX_RESULTS]:
        mint = str(token.get("id", ""))
        symbol = str(token.get("symbol", "?"))
        decimals = token.get("decimals")
        verified = " · vérifié" if token.get("isVerified") else ""
        name = str(token.get("name", ""))[:24]
        out(f"  {symbol:<10} {name:<24} mint {mint}  décimales {decimals}{verified}")
        if mint and isinstance(decimals, int):
            rows.append((_config_key(symbol, mint), mint, decimals, bool(token.get("isVerified"))))
    rows.sort(key=lambda row: not row[3])  # les jetons vérifiés d'abord, dans l'ordre de Jupiter
    builtin = {mint: symbol for symbol, (mint, _decimals) in JUPITER_BUILTIN_TOKENS.items()}
    if rows and rows[0][1] in builtin:
        out("")
        out(f"{builtin[rows[0][1]]} est déjà intégré à BroTrading : ajoutez seulement la paire, "
            f"par exemple pairs: [{builtin[rows[0][1]]}/USDC]")
        return 0
    if rows:
        key, mint, decimals, verified = rows[0]
        if key in JUPITER_BUILTIN_TOKENS or _nautilus_currency(key):
            key = (re.sub(r"[^A-Za-z0-9]", "", key)[:12] + re.sub(r"[^A-Za-z0-9]", "", mint)[:4]).upper()
        out("")
        if not verified:
            out("Attention : aucun jeton vérifié par Jupiter pour cette recherche.")
        out("Pour trader le premier contre USDC, ajoutez dans brotrading.yaml :")
        out("  venues:")
        out("    jupiter:")
        out("      tokens:")
        out(f"        {key}: {{mint: {mint}, decimals: {decimals}}}")
        out(f"      pairs: [{key}/USDC]")
        out("Vérifiez le mint sur jup.ag avant de trader : plusieurs jetons peuvent porter le même symbole.")
    return 0
