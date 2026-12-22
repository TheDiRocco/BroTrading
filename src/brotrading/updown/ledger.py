"""Grand livre des tours : un fichier JSONL, ajouts seulement. Il fait foi pour la preuve et le rapport.

Par tour : `decision` (écrite **avant** tout ordre : un tour décidé ne se rejoue jamais, même après un
redémarrage), `order` (un ordre va partir), puis `bet` (l'achat fait, aux montants réels) ou `miss` (rien
d'acheté), et `outcome` (l'issue publiée). Un `order` resté sans suite compte comme un achat fait.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from brotrading.updown.rounds import SIDES


class LedgerError(Exception):
    """Grand livre impossible à écrire : aucun ordre ne doit partir."""


@dataclass(frozen=True)
class Bet:
    who: str
    side: str
    price: float
    contracts: float
    stake: float
    fee: float

    @property
    def cost(self) -> float:
        return self.stake + self.fee

    def pnl(self, outcome: str | None) -> float | None:
        """Gain net en dollars ; 0 si le tour est annulé ; None tant que l'issue manque."""
        if outcome == "annulé":
            return 0.0
        if outcome not in SIDES:
            return None
        return (self.contracts if outcome == self.side else 0.0) - self.cost


@dataclass
class RoundRecord:
    start: int
    decision: dict[str, Any] | None = None
    bets: dict[str, Bet] = field(default_factory=dict)
    outcome: str | None = None


class Ledger:
    def __init__(self, path: Path, *, sync: bool = True) -> None:
        self.path = path
        self.rounds: dict[int, RoundRecord] = {}
        self.damaged = 0  # lignes illisibles, ignorées
        self._awaiting: set[int] = set()  # tours décidés sans issue : relus à chaque instant par la stratégie
        self._sync = sync
        self._ragged = (
            False  # le fichier ne finit pas par un retour à la ligne : une coupure en pleine écriture
        )
        try:
            text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
        except OSError as exc:
            raise LedgerError(f"grand livre illisible ({path.name}) : {exc.strerror or exc}") from None
        self._ragged = bool(text) and not text.endswith("\n")
        for line in text.splitlines():
            try:
                self._apply(json.loads(line))
            except (ValueError, KeyError, TypeError):
                self.damaged += 1

    def _apply(self, event: dict[str, Any]) -> None:
        kind, start = event["type"], int(event["round"])
        record = self.rounds.setdefault(start, RoundRecord(start))
        if kind == "decision":
            # L'instantané reste dans le fichier : en mémoire, des mois de tours pèseraient trop lourd.
            record.decision = {key: value for key, value in event.items() if key != "snapshot"}
            if record.outcome is None:
                self._awaiting.add(start)
        elif kind == "miss":
            record.bets.pop(str(event["who"]), None)
        elif kind in ("order", "bet"):
            values = (float(event[k]) for k in ("price", "contracts", "stake", "fee"))
            record.bets[str(event["who"])] = Bet(str(event["who"]), str(event["side"]), *values)
        elif kind == "outcome":
            record.outcome = str(event["outcome"])
            self._awaiting.discard(start)

    def append(self, event: dict[str, Any]) -> None:
        line = json.dumps(event, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(("\n" if self._ragged else "") + line + "\n")
                handle.flush()
                if self._sync:
                    os.fsync(handle.fileno())
        except OSError as exc:
            self._ragged = True  # une partie de la ligne a pu être écrite : la suivante commencera à la ligne
            raise LedgerError(f"grand livre impossible à écrire ({exc.strerror or exc})") from None
        self._ragged = False
        self._apply(event)

    def decided(self, start: int) -> bool:
        record = self.rounds.get(start)
        return record is not None and record.decision is not None

    def awaiting(self) -> list[int]:
        """Tours décidés dont l'issue n'est pas connue, avec ou sans pari."""
        return sorted(self._awaiting)

    def unsettled(self) -> list[int]:
        """Tours avec au moins un pari et sans issue connue."""
        return [s for s, r in sorted(self.rounds.items()) if r.bets and r.outcome not in (*SIDES, "annulé")]
