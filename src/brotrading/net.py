"""Clients HTTP de BroTrading (httpx), créés en un seul endroit (D-021).

`TRANSPORT` vaut `None` en usage normal : le réseau réel, avec le proxy du système s'il y en a un.
Les oracles y branchent une doublure `httpx.MockTransport` ; rien d'autre n'est propre aux tests.
"""

from __future__ import annotations

from typing import Any

import httpx

from brotrading import __version__

TRANSPORT: Any = None
USER_AGENT = f"brotrading/{__version__}"


def async_client(
    base_url: str = "", headers: dict[str, str] | None = None, timeout: float = 15.0
) -> httpx.AsyncClient:
    merged = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    merged.update(headers or {})
    kwargs: dict[str, Any] = {"base_url": base_url, "headers": merged, "timeout": timeout}
    if TRANSPORT is not None:
        kwargs["transport"] = TRANSPORT
    return httpx.AsyncClient(**kwargs)


def client(base_url: str = "", headers: dict[str, str] | None = None, timeout: float = 15.0) -> httpx.Client:
    """Client synchrone, pour le travail fait hors de la boucle du nœud (pools, doctor)."""
    merged = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    merged.update(headers or {})
    kwargs: dict[str, Any] = {"base_url": base_url, "headers": merged, "timeout": timeout}
    if TRANSPORT is not None:
        kwargs["transport"] = TRANSPORT
    return httpx.Client(**kwargs)
