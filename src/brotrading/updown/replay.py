"""Rejeu : le LLM décide sur des tours passés, avec le même instantané et la même règle qu'en direct.

Les tours (1er novembre au 21 décembre 2026) sont livrés avec le bot : `data/LICENCE.md`. Un instantané rejoué
ne contient que des minutes terminées à la décision ; les bougies longues sont recomposées depuis ces minutes.
Le résultat va dans un grand livre à part : il n'ouvre jamais la porte du réel.
"""

from __future__ import annotations

import bisect
import gzip
import json
import random
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from importlib.resources import files
from itertools import accumulate
from typing import Any

from brotrading.llm import Llm
from brotrading.updown.consult import consult
from brotrading.updown.decision import LLM, Choice, Rule, choices, fee_usd, filled_price
from brotrading.updown.ledger import Ledger
from brotrading.updown.prices import Candle, MarketView, assemble
from brotrading.updown.rounds import ROUND_SECS, Quotes
from brotrading.updown.snapshot import BARS, Snapshot, build

DECIDE_AT = 120
HISTORY_SECS = (BARS + 2) * 3600  # de quoi faire `BARS` bougies d'une heure
SEED = 20261222  # même ordre de tirage à chaque fois : 500 tours contiennent les 300 premiers
WORKERS = 6
MAX_FAILURES = 8  # échecs de suite avant d'arrêter : une mauvaise clé ne doit pas brûler tout le tirage


@dataclass(frozen=True)
class Past:
    start: int
    up_won: bool
    quotes: Quotes
    later: dict[str, float]  # prix demandé 20 s après, par côté


@dataclass(frozen=True)
class History:
    source: str
    rounds: list[Past]
    candles: dict[str, list[Candle]]  # minutes, par actif

    @classmethod
    def load(cls) -> History:
        packed = files("brotrading.updown").joinpath("data/sol15m.json.gz").read_bytes()
        raw = json.loads(gzip.decompress(packed))
        candles = {asset: _candles(columns) for asset, columns in raw["candles"].items()}
        return cls(raw["source"], _rounds(raw["rounds"]), candles)

    def snapshot(self, past: Past, fee_rate: float) -> Snapshot:
        now = past.start + DECIDE_AT
        frames: dict[tuple[str, int], tuple[Candle, ...]] = {}
        price = {}
        for asset, minutes in self.candles.items():
            low, high = (
                bisect.bisect_left(minutes, ts, key=lambda c: c.ts) for ts in (now - HISTORY_SECS, now - 59)
            )
            found = assemble({60: minutes[low:high]}, now)
            frames.update({(asset, secs): rows for secs, rows in found.items()})
            price[asset] = found[60][-1].close
        return build(past.start, now, MarketView("rejeu", now, frames, price), past.quotes, fee_rate)


def _candles(columns: dict[str, Any]) -> list[Candle]:
    scale = columns["scale"]
    rows = zip(accumulate(columns["ts"]), columns["open"], columns["high"], columns["low"],
               accumulate(columns["close"]), columns["volume"], strict=True)  # fmt: skip
    return [
        Candle(60 * ts, (c + o) / scale, (c + h) / scale, (c + low) / scale, c / scale, float(v))
        for ts, o, h, low, c, v in rows
    ]


def _rounds(columns: dict[str, list[int]]) -> list[Past]:
    names = ("up_won", "bid", "ask", "ask_down", "ask_later", "ask_down_later", "depth", "depth_down")
    found = []
    for start, *values in zip(accumulate(columns["start"]), *(columns[name] for name in names), strict=True):
        won, bid, ask, ask_down, later, later_down, depth, depth_down = values
        sizes = (depth, depth_down, depth, depth_down)
        quotes = Quotes(bid / 1000, ask / 1000, ask / 1000, ask_down / 1000, *sizes)
        after = {"up": later / 1000, "down": later_down / 1000}
        found.append(Past(start * ROUND_SECS, bool(won), quotes, after))
    return found


def drawn(history: History, count: int) -> list[Past]:
    """Les `count` premiers tours d'un tirage toujours identique."""
    order = list(history.rounds)
    random.Random(SEED).shuffle(order)  # noqa: S311 - tirage d'étude, pas de sécurité
    return order[:count]


def run(
    history: History,
    todo: list[Past],
    llm: Llm,
    rule: Rule,
    settings: str,
    ledger: Ledger,
    say: Callable[[str], None],
) -> str | None:
    """Fait décider le LLM sur `todo` et remplit le grand livre. Rend la raison d'un arrêt anticipé, ou None.
    Un tour sans réponse n'est pas gardé : il sera redemandé à la prochaine reprise."""

    def ask(past: Past) -> tuple[Past, Snapshot, dict[str, Any], str | None]:
        snapshot = history.snapshot(past, rule.fee_rate)
        return past, snapshot, *consult(llm, snapshot)

    failures, done, reason = 0, 0, None
    with ThreadPoolExecutor(WORKERS) as pool:
        for k in range(0, len(todo), WORKERS):
            for past, snapshot, reply, model in pool.map(ask, todo[k : k + WORKERS]):
                if "p_up" not in reply:
                    failures, reason = failures + 1, reply["error"]
                    continue
                failures, done = 0, done + 1
                _record(ledger, past, snapshot, reply, model, rule, settings)
            if failures and ("budget" in str(reason) or failures >= MAX_FAILURES):
                return reason
            if done and done % 60 < WORKERS:
                say(f"  {done} tours sur {len(todo)}")
    return reason if not done else None


def _record(
    ledger: Ledger,
    past: Past,
    snapshot: Snapshot,
    reply: dict[str, Any],
    model: str | None,
    rule: Rule,
    settings: str,
) -> None:
    decided: dict[str, Choice] = choices(rule, snapshot, reply["p_up"], None, past.quotes)
    ledger.append({
        "type": "decision", "round": past.start, "settings": settings, "model": model,
        "market": snapshot.market, "fair": snapshot.fair, "llm": reply,
        "choices": {who: {"side": c.side, "edge": round(c.edge, 5)} for who, c in decided.items()},
    })  # fmt: skip
    for who, choice in decided.items():
        price = filled_price(choice, past.later[choice.side]) if choice.side else None
        if price is None:
            continue
        contracts = rule.stake_usd / price
        ledger.append({
            "type": "bet", "round": past.start, "who": who, "side": choice.side, "price": price,
            "contracts": round(contracts, 6), "stake": rule.stake_usd,
            "fee": fee_usd(contracts, price, rule.fee_rate),
        })  # fmt: skip
    ledger.append({"type": "outcome", "round": past.start, "outcome": "up" if past.up_won else "down"})


__all__ = ["LLM", "History", "Past", "drawn", "run"]
