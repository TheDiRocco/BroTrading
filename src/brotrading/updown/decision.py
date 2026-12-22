"""Règle de décision (docs/STRATEGIE_UPDOWN.md, §3) : fonctions pures, les mêmes en direct et au rejeu."""

from __future__ import annotations

import math
from dataclasses import dataclass

PRICE_MIN, PRICE_MAX = 0.10, 0.90  # hors de ces bornes, un point d'erreur pèse trop : on s'abstient
TICK = 0.001
REVERSAL_SIGMAS = 1.0


def fee_usd(contracts: float, price: float, rate: float) -> float:
    """Frais de Jupiter : taux × contrats × p × (1 − p), arrondis au cent supérieur."""
    return math.ceil(round(rate * contracts * price * (1 - price) * 100, 6)) / 100


def blend(market: float, llm: float, max_shift: float) -> float:
    """Le prix du marché, corrigé par le LLM de `max_shift` au plus."""
    shifted = market + max(-max_shift, min(max_shift, llm - market))
    return max(0.01, min(0.99, shifted))


def reversal(hour_move: float | None) -> str | None:
    """Candidat « retour à la moyenne » : contre le mouvement de l'heure passée, s'il dépasse 1 écart type."""
    if hour_move is None or abs(hour_move) < REVERSAL_SIGMAS:
        return None
    return "down" if hour_move > 0 else "up"


def valid_price(price: float | None) -> bool:
    return price is not None and math.isfinite(price) and PRICE_MIN <= price <= PRICE_MAX


@dataclass(frozen=True)
class Choice:
    side: str | None  # « up », « down » ou None (abstention)
    edge: float  # avantage net par contrat, en dollars (0,01 = 1 point) ; du meilleur côté si abstention
    price: float | None = None
    max_price: float | None = None
    reason: str = ""


@dataclass(frozen=True)
class Rule:
    stake_usd: float = 5.0
    max_shift: float = 0.06
    margin: float = 0.01
    fee_rate: float = 0.07

    def cost(self, price: float) -> float:
        """Prix d'un contrat, frais compris, pour la mise de la règle."""
        contracts = self.stake_usd / price
        return price + fee_usd(contracts, price, self.fee_rate) / contracts

    def edge(self, p_win: float, price: float) -> float:
        return p_win - self.cost(price) - self.margin

    def max_price(self, p_win: float, price: float) -> float:
        """Le prix demandé le plus haut qui laisse un avantage net positif, à partir de `price`."""
        best = price
        while best + TICK <= PRICE_MAX and self.edge(p_win, round(best + TICK, 3)) > 0:
            best = round(best + TICK, 3)
        return best

    def choose(self, p_up: float | None, ask_up: float | None, ask_down: float | None) -> Choice:
        if p_up is None or not math.isfinite(p_up) or not 0 <= p_up <= 1:
            return Choice(None, 0.0, reason="probabilité absente ou invalide")
        found = [
            (self.edge(p_win, ask), side, p_win, ask)
            for side, p_win, ask in (("up", p_up, ask_up), ("down", 1 - p_up, ask_down))
            if ask is not None and valid_price(ask)
        ]
        if not found:
            return Choice(None, 0.0, reason="aucun prix demandé entre 0,10 et 0,90")
        edge, side, p_win, ask = max(found)
        if edge <= 0:
            return Choice(None, edge, ask, reason=f"avantage net insuffisant ({edge * 100:+.1f} points)")
        return Choice(side, edge, ask, self.max_price(p_win, ask), f"avantage net {edge * 100:+.1f} points")
