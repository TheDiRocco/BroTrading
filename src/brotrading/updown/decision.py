"""Règle de décision (docs/STRATEGIE_UPDOWN.md, §3) : fonctions pures, les mêmes en direct et au rejeu."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from brotrading.updown.rounds import Quotes
    from brotrading.updown.snapshot import Snapshot

LLM, FAIR, REVERSAL = "llm", "valeur", "retour"  # le décideur et ses deux témoins

# À changer avec toute formule d'ici, des indicateurs ou de la juste valeur : la preuve repart de zéro.
RULE_VERSION = "1"
PRICE_MIN, PRICE_MAX = 0.10, 0.90  # hors de ces bornes, un point d'erreur pèse trop : on s'abstient
TICK = 0.001
REVERSAL_SIGMAS = 1.0


def fee_usd(contracts: float, price: float, rate: float) -> float:
    """Frais de Jupiter : taux × contrats × p × (1 − p), arrondis au cent supérieur."""
    return math.ceil(round(rate * contracts * price * (1 - price) * 100, 6)) / 100


def lean(rule: Rule, opinion: float, seen: float, quotes: Quotes) -> Choice:
    """Le choix d'un avis `opinion`, donné quand le marché valait `seen`, aux prix de maintenant.

    La correction (`opinion − seen`, bornée) part du plus défavorable des deux prix, vu ou actuel, et ne joue
    que dans son sens. Un marché qui a bougé pendant la réflexion n'est donc jamais une aubaine, et on ne paie
    jamais plus que l'avis lui-même."""
    shift = max(-rule.max_shift, min(rule.max_shift, opinion - seen))
    if shift > 0:
        return rule.choose(min(seen, quotes.mid) + shift, quotes.ask_up, None)
    if shift < 0:
        return rule.choose(max(seen, quotes.mid) + shift, None, quotes.ask_down)
    return Choice(None, 0.0, reason="d'accord avec le marché")


def reversal(hour_move: float | None) -> str | None:
    """Candidat « retour à la moyenne » : contre le mouvement de l'heure passée, s'il dépasse 1 écart type."""
    if hour_move is None or abs(hour_move) < REVERSAL_SIGMAS:
        return None
    return "down" if hour_move > 0 else "up"


def valid_price(price: float | None) -> bool:
    return price is not None and math.isfinite(price) and PRICE_MIN <= price <= PRICE_MAX


def _points(edge: float) -> str:
    return f"{edge * 100:+.1f} points".replace(".", ",")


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
    max_gap: float = 0.15  # écart au marché au-delà duquel une réponse du LLM est jugée aberrante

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
            return Choice(None, edge, ask, reason=f"avantage net insuffisant : {_points(edge)}")
        return Choice(side, edge, ask, self.max_price(p_win, ask), f"avantage net {_points(edge)}")


def choices(
    rule: Rule, snapshot: Snapshot, p_llm: float | None, error: str | None, quotes: Quotes
) -> dict[str, Choice]:
    """Le choix du LLM et ceux des deux témoins, aux mêmes prix. `quotes` : le marché au moment de décider,
    plus récent que celui de l'instantané."""
    seen = snapshot.market
    found = {FAIR: lean(rule, snapshot.fair, seen, quotes)}
    side = reversal(snapshot.hour_move)
    ask = quotes.ask_of(side) if side else None
    if side and valid_price(ask):
        found[REVERSAL] = Choice(side, 0.0, ask, PRICE_MAX, "contre le mouvement de l'heure")
    else:
        found[REVERSAL] = Choice(None, 0.0, reason="pas de mouvement assez fort")
    if p_llm is None:
        found[LLM] = Choice(None, 0.0, reason=error or "pas de réponse")
    elif abs(p_llm - seen) > rule.max_gap:
        gap = f"{p_llm * 100:.0f} % contre {seen * 100:.0f} % au marché"
        found[LLM] = Choice(None, 0.0, reason=f"réponse aberrante : {gap}")
    else:
        found[LLM] = lean(rule, p_llm, seen, quotes)
    return found


def filled_price(choice: Choice, later: float | None) -> float | None:
    """Prix d'un achat rempli au prix demandé `later`, après le délai d'exécution. None si le prix est parti
    au-delà du maximum : l'ordre n'aurait pas été rempli."""
    if later is None or not valid_price(later) or choice.max_price is None or later > choice.max_price:
        return None
    return later
