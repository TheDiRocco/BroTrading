"""La porte de preuve : le réel n'ouvre que si le papier a prouvé un avantage net (stratégie, §6).

Test séquentiel par paris fictifs. Un capital part de 1 et mise une petite part à chaque pari. Sans avantage,
c'est une surmartingale positive : la chance qu'il atteigne un jour `s` est d'au plus `1 / s` (inégalité de
Ville). On peut donc regarder tous les jours sans fausser le test.

Chaque réglage essayé (ou modèle servi) est un nouveau test : le k-ième doit atteindre 20 × k × (k + 1).
La somme des chances d'erreur reste sous 5 %, quel que soit le nombre d'essais.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

from brotrading.updown.decision import FAIR, LLM, REVERSAL
from brotrading.updown.ledger import Ledger, RoundRecord

FRACTIONS = (0.01, 0.02, 0.04, 0.08)
MIN_BETS = 200
GIVE_UP_ROUNDS = 8_000
WHO = LLM


def threshold(trial: int) -> float:
    return 20.0 * trial * (trial + 1)


def capital(returns: Iterable[float]) -> list[float]:
    """Capital fictif après chaque pari, moyenne de plusieurs parts misées. Rendement −1 = tout perdu."""
    logs = [0.0] * len(FRACTIONS)
    path = [1.0]
    for value in returns:
        logs = [total + math.log1p(part * value) for total, part in zip(logs, FRACTIONS, strict=True)]
        path.append(sum(math.exp(total) for total in logs) / len(logs))
    return path


@dataclass(frozen=True)
class Gate:
    open: bool
    reason: str
    bets: int
    net: float
    capital: float
    needed: float
    trial: int
    model: str | None


def _key(record: RoundRecord) -> tuple[str, str]:
    decision = record.decision or {}
    return str(decision.get("settings")), str(decision.get("model"))


def _return(record: RoundRecord, who: str) -> float:
    """Rendement par dollar engagé. Une issue manquante vaut une perte totale (U-O02)."""
    bet = record.bets[who]
    pnl = bet.pnl(record.outcome)
    return -1.0 if pnl is None else pnl / bet.cost


def _records(ledger: Ledger, who: str) -> list[RoundRecord]:
    return [record for _, record in sorted(ledger.rounds.items()) if who in record.bets and record.decision]


def gate(ledger: Ledger, settings: str) -> Gate:
    """État de la porte pour le réglage courant et le dernier modèle qui a répondu avec lui."""
    records = _records(ledger, WHO)
    keys = list(dict.fromkeys(_key(record) for record in records))
    key = next((_key(record) for record in reversed(records) if _key(record)[0] == settings), None)
    if key is None:
        trial = len(keys) + 1
        return Gate(False, "aucun pari papier avec ce réglage", 0, 0.0, 1.0, threshold(trial), trial, None)
    trial, group = keys.index(key) + 1, [record for record in records if _key(record) == key]
    returns = [_return(record, WHO) for record in group]
    now, needed = capital(returns)[-1], threshold(trial)
    net = sum(value * record.bets[WHO].cost for value, record in zip(returns, group, strict=True))
    if len(group) < MIN_BETS:
        reason = f"{len(group)} paris papier sur {MIN_BETS} au moins"
    elif now < needed:
        reason = f"avantage non prouvé : capital de test {now:.2f}, il faut {needed:g}"
    else:
        reason = f"avantage prouvé : capital de test {now:.1f} pour {needed:g}"
    return Gate(len(group) >= MIN_BETS and now >= needed, reason, len(group), net, now, needed, trial, key[1])


def cumulative(ledger: Ledger, who: str = WHO) -> float:
    """Gain net cumulé en dollars, issues manquantes comptées perdues."""
    return sum(_return(record, who) * record.bets[who].cost for record in _records(ledger, who))


def stakes_lost(ledger: Ledger, who: str = WHO, *, pending: bool) -> float:
    """Perte cumulée, en mises réellement engagées à chaque pari : changer la mise n'efface rien. `pending` :
    compte perdus les paris sans issue."""
    total = 0.0
    for record in _records(ledger, who):
        bet = record.bets[who]
        if pending or bet.pnl(record.outcome) is not None:
            total -= _return(record, who) * bet.cost / bet.stake
    return total


def _mean(values: list[float]) -> tuple[float, float]:
    """(moyenne, erreur type)."""
    n = len(values)
    mean = sum(values) / n
    spread = math.sqrt(sum((v - mean) ** 2 for v in values) / max(n - 1, 1) / n)
    return mean, spread


def _fr(value: float, digits: int = 2, sign: bool = False) -> str:
    return f"{value:{'+' if sign else ''}.{digits}f}".replace(".", ",")


REPLAY_NOTE = "Rejeu : une indication, pas une preuve. La porte du réel ne compte que le papier en direct."


def report(ledger: Ledger, settings: str, footer: str | None = "gate") -> str:
    """Bilan lisible. `footer` : « gate » (état de la porte), « replay » (rappel), ou rien."""
    every = [r for _, r in sorted(ledger.rounds.items()) if r.decision]
    decided = [r for r in every if _key(r)[0] == settings]
    others = len(every) - len(decided)
    if not decided:
        text = "aucun tour décidé pour l'instant avec ce réglage : lancez `brotrading run`, puis revenez."
        return text + (f"\n({others} tours faits avec d'autres réglages)" if others else "")
    cost = sum(float((r.decision["llm"] or {}).get("cost_usd") or 0) for r in decided if r.decision)
    answered = sum(1 for r in decided if r.decision and "p_up" in (r.decision["llm"] or {}))
    lines = [
        f"{len(decided)} tours décidés, {answered} avec une réponse du LLM ; coût du LLM : {_fr(cost)} $",
        "",
        "Paris (frais compris)",
    ]
    if others:
        lines.insert(1, f"({others} tours faits avec d'autres réglages ne sont pas comptés ici)")
    for who in (LLM, FAIR, REVERSAL):
        records = [r for r in decided if who in r.bets]
        if not records:
            lines.append(f"  {who:<7} aucun pari")
            continue
        waiting = sum(1 for r in records if r.bets[who].pnl(r.outcome) is None)
        mean, error = _mean([_return(r, who) * 100 for r in records])
        won = sum(1 for r in records if (r.bets[who].pnl(r.outcome) or 0) > 0)
        net = _fr(sum(_return(r, who) * r.bets[who].cost for r in records), sign=True)
        lines.append(
            f"  {who:<7} {len(records)} paris, {won} gagnés, net {net} $ ; "
            f"par dollar misé {_fr(mean, 1, True)} % ± {_fr(1.96 * error, 1)}"
            + (f" ; {waiting} sans issue, comptés perdus" if waiting else "")
        )
    gaps = []
    for r in decided:
        p = (r.decision["llm"] or {}).get("p_up") if r.decision else None
        if p is not None and r.outcome in ("up", "down"):
            won = 1.0 if r.outcome == "up" else 0.0
            gaps.append((r.decision["market"] - won) ** 2 - (p - won) ** 2)  # type: ignore[index]
    lines += ["", "Prévision (score de Brier, plus bas = meilleur)"]
    if gaps:
        mean, error = _mean(gaps)
        verdict = "aussi bien" if not mean else ("mieux" if mean > 0 else "moins bien")
        lines.append(
            f"  le LLM fait {verdict} que le marché : {_fr(mean * 1000, 2, True)} "
            f"millième ± {_fr(1.96 * error * 1000, 2)}, sur {len(gaps)} tours"
        )
        if len(gaps) >= GIVE_UP_ROUNDS and mean <= 0:
            lines.append("  après 8 000 tours, le LLM ne bat pas le marché : l'idée est réfutée, arrêtez.")
    else:
        lines.append("  pas encore d'issue à comparer")
    if footer == "replay":
        lines += ["", REPLAY_NOTE]
    if footer == "gate":
        state = gate(ledger, settings)
        opened = "OUVERTE" if state.open else "fermée"
        lines += ["", f"porte du réel : {opened} ({state.reason} ; réglage n° {state.trial})"]
    if ledger.damaged:
        lines.append(f"{ledger.damaged} ligne(s) illisible(s) ignorée(s) dans {ledger.path.name}")
    return "\n".join(lines)
