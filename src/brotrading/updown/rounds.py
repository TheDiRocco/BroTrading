"""Tours « Up ou Down » tels que Jupiter les donne : lecture stricte des événements, du carnet, de l'issue.

Un tour a deux marchés, « Up » et « Down », chacun acheté du côté OUI. Leurs carnets sont le miroir l'un de
l'autre : un seul est lu. `RoundBoard` relie le connecteur, qui l'écrit, à la stratégie, qui le lit ; tous
deux tournent sur le fil du nœud.
"""

from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from brotrading import net

SERIES = "sol-15m"  # la seule série étudiée (docs/STRATEGIE_UPDOWN.md) : jamais de repli sur une autre
ROUND_SECS = 900
SIDES = ("up", "down")
KEYLESS_PAUSE_SECS = 2.0
_MARKET_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_RULE_WORDS = ("60-second", "TWAP", "SOL/USD", "greater than or equal")


@dataclass(frozen=True)
class Round:
    start: int
    up: str  # identifiants de marché chez Jupiter
    down: str

    @property
    def end(self) -> int:
        return self.start + ROUND_SECS

    def market(self, side: str) -> str:
        return self.up if side == "up" else self.down

    def instrument(self, side: str) -> str:
        return f"{self.market(side)}-YES.JUPPRED"


@dataclass(frozen=True)
class Quotes:
    """Haut du carnet de Up, et prix où le montant demandé est vraiment servi de chaque côté."""

    bid: float  # meilleure offre d'achat de Up
    ask: float  # meilleur prix demandé de Up
    ask_up: float | None
    ask_down: float | None
    depth_up: float  # dollars servis en tout
    depth_down: float
    top_up: float  # dollars servis au meilleur prix
    top_down: float
    at: float = 0.0  # heure de la lecture

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2

    def ask_of(self, side: str) -> float | None:
        return self.ask_up if side == "up" else self.ask_down


def _read_round(event: dict[str, Any], problems: list[str]) -> Round | None:
    start = int(event["beginAt"])
    if start % ROUND_SECS or event["metadata"]["slug"] != f"sol-updown-15m-{start}":
        return None
    sides = {str(m["title"]).lower(): m for m in event["markets"]}
    if set(sides) != set(SIDES) or len(event["markets"]) != 2:
        return None
    for market in sides.values():
        if int(market["closeTime"]) != start + ROUND_SECS or not _MARKET_ID.fullmatch(
            str(market["marketId"])
        ):
            return None
        rule = str(market.get("rulesPrimary") or "")
        if not all(word in rule for word in _RULE_WORDS):
            problems.append(
                "la règle du marché a changé : la stratégie n'a été étudiée que sur la moyenne de 60 s"
            )
            return None
    return Round(start, str(sides["up"]["marketId"]), str(sides["down"]["marketId"]))


def parse_rounds(events: list[dict[str, Any]], series: str = SERIES) -> tuple[list[Round], list[str]]:
    """(tours valides triés, problèmes à signaler). Tout événement qui n'a pas la forme exacte est écarté."""
    if series != SERIES:
        raise ValueError(f"série inconnue : {series}")
    found: dict[int, Round] = {}
    problems: list[str] = []
    for event in events:
        try:
            read = _read_round(event, problems)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if read is not None:
            found[read.start] = read
    return [found[start] for start in sorted(found)], sorted(set(problems))


def _levels(rows: Any) -> list[tuple[float, float]]:
    """(prix, contrats) valides, du meilleur prix au moins bon."""
    found = []
    for row in rows if isinstance(rows, list) else []:
        try:
            price, size = float(row[0]), float(row[1])
        except (TypeError, ValueError, IndexError):
            continue
        if 0 < price < 1 and math.isfinite(size) and size > 0:
            found.append((price, size))
    return sorted(found, reverse=True)


def _served(opposite: list[tuple[float, float]], usd: float) -> tuple[float | None, float]:
    """(prix auquel `usd` dollars sont servis, dollars en tout) quand acheter un côté, c'est prendre les
    offres d'achat de l'autre au prix 1 − p."""
    total, price = 0.0, None
    for bid, size in opposite:
        total += (1 - bid) * size
        if price is None and total >= usd:
            price = round(1 - bid, 6)
    return price, total


def read_book(book: dict[str, Any] | None, min_usd: float, at: float = 0.0) -> Quotes | None:
    """Cotations tirées du carnet du marché « Up ». None s'il est vide d'un côté, croisé ou illisible."""
    if not isinstance(book, dict):
        return None
    yes, no = _levels(book.get("yes_dollars")), _levels(book.get("no_dollars"))
    if not yes or not no:
        return None
    bid, ask = yes[0][0], round(1 - no[0][0], 6)
    if bid >= ask:
        return None
    ask_up, depth_up = _served(no, min_usd)
    ask_down, depth_down = _served(yes, min_usd)
    top_up, top_down = ((1 - side[0][0]) * side[0][1] for side in (no, yes))
    return Quotes(bid, ask, ask_up, ask_down, depth_up, depth_down, top_up, top_down, at)


def read_outcome(market: dict[str, Any], side: str = "up") -> str | None:
    """« up », « down », « annulé », ou None tant que l'issue n'est pas publiée."""
    status, result = market.get("status"), market.get("result")
    if status == "cancelled":
        return "annulé"
    if status != "closed" or result not in ("yes", "no"):
        return None
    return side if result == "yes" else ("down" if side == "up" else "up")


def fetch_outcome(market_id: str) -> str | None:
    """Issue d'un tour passé, lue sans clé ; None si elle n'est pas publiée ou pas lisible. Attend 2 s après
    la lecture : c'est le débit permis sans clé. À appeler hors du fil du nœud."""
    try:
        with net.client("https://api.jup.ag/prediction/v1", timeout=10) as client:
            response = client.get(f"/markets/{market_id}")
        found = read_outcome(response.json()) if response.status_code == 200 else None
    except (httpx.HTTPError, ValueError, AttributeError):
        found = None
    time.sleep(KEYLESS_PAUSE_SECS)
    return found


@dataclass
class RoundBoard:
    rounds: dict[int, Round] = field(default_factory=dict)
    quotes: dict[int, Quotes] = field(default_factory=dict)
    outcomes: dict[int, str] = field(default_factory=dict)
    flow_wanted: int | None = None  # tour dont la stratégie demande les flux ; le connecteur l'efface
    # (heure de la lecture, jeton brut) ou la raison d'un échec
    flows: dict[int, tuple[float, Any] | str] = field(default_factory=dict)

    def current(self, now: float) -> Round | None:
        return self.rounds.get(int(now // ROUND_SECS) * ROUND_SECS)
