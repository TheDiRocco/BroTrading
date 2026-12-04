"""Doublure Polymarket pour le renfort D-036 : extension de `polymarket_double.py` (gelée, non modifiée).

`install_venue(journal, plan)` ajoute deux marchés au faux serveur de la doublure gelée, puis le démarre :
- FEE (v1, pas 0,01, minimum 5 parts) : marché à frais, `feeSchedule` de Gamma (`exponent` 1, `rate` 0,08,
  `takerOnly`), `feesEnabled`, `feeType`. Formes tirées de Nautilus rc10
  (`crates/adapters/polymarket/src/http/models.rs`, `FeeSchedule`) et de la doc rc10 (« Fees ») :
  frais preneur = parts × `rate` × (p × (1 − p))^`exponent`. Carnet OUI : 0,48 / 0,50 (100 et 100) ;
- MICRO (v1, pas 0,0001, minimum 5 parts) : grille la plus fine de Polymarket (précision 4). Carnet OUI :
  0,2995 / 0,3005.

L'extension se fait à l'exécution, dans le processus du scénario seulement : les marchés et carnets
s'ajoutent aux tables de la doublure gelée, et son `_book` est enveloppé pour rendre l'identifiant de
condition des nouveaux jetons. Le plan est celui de la doublure gelée (`missing`, `books`).

Aucun appel réseau réel, aucune vraie clé.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import polymarket_double as pmd  # noqa: E402

# Identifiants de condition construits à l'exécution (forme d'une clé EVM, mais publics).
FEE_COND = "0x" + "fee0" * 16
MICRO_COND = "0x" + "a11a" * 16
FEE_YES_TOKEN = "33333333333333333333333333333333333333333333333333333333333333333333333333"
FEE_NO_TOKEN = "44444444444444444444444444444444444444444444444444444444444444444444444444"
MICRO_YES_TOKEN = "55555555555555555555555555555555555555555555555555555555555555555555555555"
MICRO_NO_TOKEN = "66666666666666666666666666666666666666666666666666666666666666666666666666"

FEE_YES = pmd.iid(FEE_COND, FEE_YES_TOKEN)
FEE_NO = pmd.iid(FEE_COND, FEE_NO_TOKEN)
MICRO_YES = pmd.iid(MICRO_COND, MICRO_YES_TOKEN)
MICRO_NO = pmd.iid(MICRO_COND, MICRO_NO_TOKEN)

FEE_RATE = 0.08
FEE_EXPONENT = 1

FEE_MARKET = pmd._market(
    FEE_COND,
    "Will the BroTrading fee test market resolve Yes?",
    "v1",
    [FEE_YES_TOKEN, FEE_NO_TOKEN],
    None,
    0.01,
    "brotrading-fee-test-market",
    prices=("0.49", "0.51"),
)
FEE_MARKET.update(
    {
        "feeSchedule": {"exponent": FEE_EXPONENT, "rate": FEE_RATE, "takerOnly": True, "rebateRate": 0},
        "feesEnabled": True,
        "feeType": "crypto_fees",
    }
)
MICRO_MARKET = pmd._market(
    MICRO_COND,
    "Will the BroTrading micro-tick test market resolve Yes?",
    "v1",
    [MICRO_YES_TOKEN, MICRO_NO_TOKEN],
    None,
    0.0001,
    "brotrading-micro-tick-test-market",
    prices=("0.3", "0.7"),
)

NEW_BOOKS = {
    FEE_YES_TOKEN: ("0.48", "100", "0.50", "100"),
    FEE_NO_TOKEN: ("0.50", "100", "0.52", "100"),
    MICRO_YES_TOKEN: ("0.2995", "100", "0.3005", "100"),
    MICRO_NO_TOKEN: ("0.6995", "100", "0.7005", "100"),
}
_CONDITIONS = {
    FEE_YES_TOKEN: FEE_COND,
    FEE_NO_TOKEN: FEE_COND,
    MICRO_YES_TOKEN: MICRO_COND,
    MICRO_NO_TOKEN: MICRO_COND,
}


def fee(shares: float, price: float) -> float:
    """Frais preneur attendus d'un fill sur FEE (formule de la doc rc10)."""
    return shares * FEE_RATE * (price * (1 - price)) ** FEE_EXPONENT


def _extend() -> None:
    if any(m is FEE_MARKET for m in pmd.VENUE_MARKETS):
        return
    pmd.VENUE_MARKETS.extend([FEE_MARKET, MICRO_MARKET])
    pmd.BOOKS.update(NEW_BOOKS)
    frozen_book = pmd._book

    def book(token: str, books: dict[str, Any]) -> dict[str, Any]:
        event = frozen_book(token, books)
        event["market"] = _CONDITIONS.get(token, event["market"])
        return event

    pmd._book = book


def install_venue(journal: str | Path, plan: dict[str, Any] | None = None) -> dict[str, str]:
    """Faux serveur de la doublure gelée, avec les marchés FEE et MICRO en plus. Rend les adresses."""
    _extend()
    return pmd.install_venue(journal, plan)
