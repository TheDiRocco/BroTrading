"""Clients HTTP de BroTrading (httpx), créés en un seul endroit (D-021).

`TRANSPORT` vaut `None` en usage normal : le réseau réel, avec le proxy du système s'il y en a un, pour
les hôtes externes. Un hôte de bouclage (`localhost`, `127.0.0.0/8`, `::1`) est toujours joint en direct,
jamais par le proxy du système (D-037, M-4) : sous Windows, httpx lit le proxy du registre sans sa liste
d'exclusion, et un service local (Firecrawl auto-hébergé) partirait au proxy, clé comprise.

Les oracles branchent une doublure `httpx.MockTransport` dans `TRANSPORT` ; rien d'autre n'est propre aux
tests.
"""

from __future__ import annotations

import ipaddress
from typing import Any

import httpx

from brotrading import __version__

TRANSPORT: Any = None
USER_AGENT = f"brotrading/{__version__}"
_LOOPBACK_PATTERNS = ("all://localhost", "all://127.0.0.1", "all://[::1]")


def is_loopback(host: str | None) -> bool:
    """`localhost` (ou un nom en `.localhost`), une adresse de `127.0.0.0/8` ou `::1`."""
    name = (host or "").strip().strip("[]").rstrip(".").lower()
    if not name:
        return False
    if name == "localhost" or name.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def _kwargs(base_url: str, headers: dict[str, str] | None, timeout: float) -> dict[str, Any]:
    merged = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    merged.update(headers or {})
    kwargs: dict[str, Any] = {"base_url": base_url, "headers": merged, "timeout": timeout}
    if TRANSPORT is not None:
        kwargs["transport"] = TRANSPORT
    # Montage sans proxy (None = transport direct) pour les hôtes de bouclage : plus précis que les montages
    # de proxy (`http://`, `https://`) tirés de l'environnement ou du registre, il passe avant eux.
    mounts: dict[str, None] = dict.fromkeys(_LOOPBACK_PATTERNS)
    host = httpx.URL(base_url).host if base_url else ""
    if is_loopback(host):
        mounts[f"all://[{host}]" if ":" in host else f"all://{host}"] = None
    kwargs["mounts"] = mounts
    return kwargs


def async_client(
    base_url: str = "", headers: dict[str, str] | None = None, timeout: float = 15.0
) -> httpx.AsyncClient:
    return httpx.AsyncClient(**_kwargs(base_url, headers, timeout))


def client(base_url: str = "", headers: dict[str, str] | None = None, timeout: float = 15.0) -> httpx.Client:
    """Client synchrone, pour le travail fait hors de la boucle du nœud (pools, doctor)."""
    return httpx.Client(**_kwargs(base_url, headers, timeout))
