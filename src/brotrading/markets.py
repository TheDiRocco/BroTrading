"""`brotrading markets <plateforme> <recherche>` : trouver ce qu'on peut trader, et le déclarer.

Jupiter : Tokens V2 `/search` (symbole, nom ou mint) ; affiche symbole, nom, mint et décimales,
puis l'extrait de config à coller pour trader le jeton contre USDC.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable

SUPPORTED = ("jupiter",)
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


def run(venue: str, query: str, out: Callable[[str], None]) -> int:
    from brotrading.secrets import JUPITER_API_KEY, SecretStore, SecretStoreError
    from brotrading.venues.jupiter.http import JupiterError

    venue = venue.lower()
    if venue not in SUPPORTED:
        out(f"erreur : `markets {venue}` n'est pas encore disponible (plateformes : {', '.join(SUPPORTED)})")
        return 2
    try:
        secret = SecretStore().get(JUPITER_API_KEY)
    except SecretStoreError:
        secret = None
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
            rows.append((_config_key(symbol, mint), mint, decimals))
    if rows:
        key, mint, decimals = rows[0]
        out("")
        out("Pour trader le premier contre USDC, ajoutez dans brotrading.yaml :")
        out("  venues:")
        out("    jupiter:")
        out("      tokens:")
        out(f"        {key}: {{mint: {mint}, decimals: {decimals}}}")
        out(f"      pairs: [{key}/USDC]")
        out("Vérifiez le mint sur jup.ag avant de trader : plusieurs jetons peuvent porter le même symbole.")
    return 0
