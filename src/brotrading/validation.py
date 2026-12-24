"""Validation contre TradingView, à la main, hors du bot (U-D17, docs/VALIDATION_TRADINGVIEW.md).

La règle : TradingView sert à vérifier BroTrading, jamais à le faire tourner. Rien de ce qui trade n'importe
ce module, et rien ici n'écrit de donnée que le bot relirait. Aucun appel à TradingView : on lit un fichier
que l'humain a exporté de son graphique, ou on affiche nos valeurs pour qu'il les compare à son écran.

`brotrading validate export.csv` contrôle quatre choses :
1. nos formules, sur les bougies de l'export, face aux colonnes « BRO … » du script Pine ;
2. ce que Claude reçoit, calculé sur 150 bougies seulement ;
3. nos prix : les mêmes bougies relues à la bourse ;
4. sur un export d'une minute, les tours joués en papier : écart au prix à battre et issue.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import math
import re
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from brotrading import net
from brotrading.signals import bourses
from brotrading.updown import indicators as calc
from brotrading.updown.prices import Candle, sane
from brotrading.updown.snapshot import BARS

EXIT_OK, EXIT_ERROR, EXIT_USAGE = 0, 1, 2
PREFIX = "BRO "
INTERVALS = {"1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "2h": 7200, "4h": 14_400, "1d": 86_400}
HISTORY = 2500  # bougies relues avant chaque point de contrôle
POINTS = 60  # points de contrôle, répartis sur l'export
SCREEN_PAGES = 5  # 1 500 bougies chez Coinbase : assez pour la moyenne de 200
CLOSE_PB, CLOSE_SHARE = 1.0, 0.99  # 99 % des clôtures à moins de 1 pb
ROUND_PB, SHARP_PB, ROUND_SHARE = 2.0, 5.0, 0.95

# Indicateur : (bougies nécessaires avant de comparer, échelle). Un lissage exponentiel garde longtemps la
# trace de son départ : trop tôt, on comparerait deux points de départ, pas deux formules.
# « prix » : tolérance de 0,01 point de base du prix ; « 100 » : 0,01 sur une échelle de 0 à 100.
WARMUP: dict[str, tuple[int, str]] = {
    **{f"SMA{n}": (n, "prix") for n in bourses.MAS},
    **{f"EMA{n}": (7 * n, "prix") for n in bourses.MAS},
    "RSI": (250, "100"), "MACD.macd": (190, "prix"), "MACD.signal": (250, "prix"),
    "BB.upper": (20, "prix"), "BB.lower": (20, "prix"), "ATR": (250, "prix"),
    "ADX": (400, "100"), "ADX+DI": (250, "100"), "ADX-DI": (250, "100"),
    "VWMA": (20, "prix"), "CCI20": (21, "100"), "Mom": (21, "prix"),
    "Stoch.K": (21, "100"), "Stoch.D": (21, "100"), "W.R": (21, "100"), "AO": (35, "prix"),
}  # fmt: skip
# Ce que Claude reçoit, et sa tolérance. Valeurs arrondies au dixième ou au centième ; l'EMA 50 sur 150
# bougies porte encore son point de départ (mesuré : 5 pb au plus, en bougies d'une heure).
SEEN = {
    "RSI14": 0.1, "MACD_hist_pb": 0.05, "vs_EMA20_pb": 0.1, "vs_EMA50_pb": 10.0, "BB_pos": 0.02,
    "ATR14_pb": 0.1, "ADX14": 0.2, "DI_plus": 0.1, "DI_moins": 0.1,
}  # fmt: skip


class ExportError(Exception):
    """Export illisible, ou sans les colonnes du script."""


@dataclass(frozen=True)
class Export:
    name: str
    candles: list[Candle]
    values: list[dict[str, float]]  # par bougie : valeurs de TradingView, sans le préfixe
    secs: int
    symbol: str | None  # par exemple COINBASE:SOLUSD


@dataclass(frozen=True)
class Line:
    name: str
    count: int
    worst: float
    allowed: float

    @property
    def ok(self) -> bool:
        return self.worst <= self.allowed


# --- Lecture de l'export -----------------------------------------------------------------------------------


def _number(text: str | None) -> float | None:
    try:
        value = float(text or "")
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _time(text: str) -> int:
    """Secondes Unix, ou date ISO avec son fuseau : les deux choix de la fenêtre d'export."""
    if re.fullmatch(r"\d{9,11}", text):
        return int(text)
    if re.fullmatch(r"\d{12,14}", text):
        return int(text) // 1000
    when = dt.datetime.fromisoformat(text)
    if when.tzinfo is None:
        if len(text) > 10:
            raise ValueError("heure sans fuseau")
        when = when.replace(tzinfo=dt.UTC)  # bougie d'un jour : la date seule
    return int(when.timestamp())


def _symbol(name: str) -> str | None:
    found = re.search(r"([A-Z]{3,12})[_:]([A-Z0-9]{4,20})", name)  # « COINBASE_SOLUSD, 15.csv »
    return f"{found[1]}:{found[2]}" if found else None


def read_export(path: Path, symbol: str | None = None) -> Export:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        reason = getattr(exc, "strerror", None) or type(exc).__name__
        raise ExportError(f"{path.name} : fichier illisible ({reason})") from None
    rows = list(csv.DictReader(text.splitlines()))
    columns = {str(name).strip(): name for name in (rows[0] if rows else {}) if name}
    missing = [name for name in ("time", "open", "high", "low", "close") if name not in columns]
    if missing:
        raise ExportError(f"{path.name} : ce n'est pas un export de graphique (colonnes absentes : "
                          f"{', '.join(missing)})")  # fmt: skip
    ours = {name[name.rfind(PREFIX) + len(PREFIX) :]: raw for name, raw in columns.items() if PREFIX in name}
    if "volume" not in ours:
        raise ExportError(f"{path.name} : colonnes « BRO … » absentes. Ajoutez au graphique le script "
                          "docs/tradingview/brotrading.pine, puis exportez de nouveau")  # fmt: skip
    found: dict[int, tuple[Candle, dict[str, float]]] = {}
    for number, row in enumerate(rows, start=2):
        prices = [_number(row[columns[name]]) for name in ("open", "high", "low", "close")]
        values = {name: value for name, raw in ours.items() if (value := _number(row[raw])) is not None}
        try:
            candle = Candle(_time(str(row[columns["time"]]).strip()), *prices, values.get("volume", 0.0))  # type: ignore[arg-type]
            valid = None not in prices and sane(candle)
        except (ValueError, OverflowError, OSError) as exc:
            raise ExportError(f"{path.name}, ligne {number} : date illisible ({exc}). Exportez avec "
                              "l'heure au format UNIX ou ISO") from None  # fmt: skip
        if valid:
            found[candle.ts] = candle, values
    ordered = [found[ts] for ts in sorted(found)]
    if len(ordered) < 2:
        raise ExportError(f"{path.name} : moins de deux bougies lisibles")
    steps = Counter(b[0].ts - a[0].ts for a, b in zip(ordered, ordered[1:], strict=False))
    return Export(path.name, [c for c, _ in ordered], [v for _, v in ordered], steps.most_common(1)[0][0],
                  symbol or _symbol(path.name))  # fmt: skip


def _middle(c: Candle) -> float:
    """Prix moyen d'une minute, comme `MarketView.strike`."""
    return (c.open + c.high + c.low + c.close) / 4


# --- 1. Nos formules, et 2. ce que Claude reçoit ------------------------------------------------------------


def _points(first: int, count: int) -> list[int]:
    """Au plus `POINTS` indices répartis de `first` à la dernière bougie, comprise."""
    if first >= count:
        return []
    span = count - 1 - first
    steps = min(POINTS - 1, span)
    return sorted({first + round(span * k / steps) for k in range(steps + 1)}) if steps else [first]


def _day_is_whole(candles: Sequence[Candle], i: int) -> bool:
    """La journée UTC de la bougie `i` commence dans l'export : le VWAP du jour en dépend."""
    return candles[0].ts <= candles[i].ts // 86_400 * 86_400


class _Tally:
    def __init__(self) -> None:
        self._found: dict[str, tuple[int, float, float]] = {}

    def add(self, name: str, ours: float | None, theirs: float | None, allowed: float) -> None:
        """Retient le plus grand écart rapporté à sa tolérance. Une valeur que nous ne savons pas calculer là
        où TradingView en donne une est un écart."""
        if theirs is None:
            return
        gap = math.inf if ours is None else abs(ours - theirs)
        count, worst, limit = self._found.get(name, (0, 0.0, allowed))
        if gap / allowed > worst / limit:
            worst, limit = gap, allowed
        self._found[name] = count + 1, worst, limit

    def lines(self) -> list[Line]:
        return [Line(name, *values) for name, values in self._found.items()]


def check_formulas(export: Export) -> tuple[list[Line], list[str]]:
    """(écarts par indicateur, indicateurs non jugés faute de bougies ou de colonne)."""
    candles, tally = export.candles, _Tally()
    for i in _points(20, len(candles)):
        window = candles[max(0, i + 1 - HISTORY) : i + 1]
        ours = bourses.analyse(window)["indicators"]
        theirs, price = export.values[i], candles[i].close
        allowed = {"prix": price * 1e-6 + 1e-7, "100": 0.01}
        for name, (needed, scale) in WARMUP.items():
            if i + 1 > needed:
                tally.add(name, ours[name], theirs.get(name), allowed[scale])
        if export.secs < 86_400 and _day_is_whole(candles, i):
            tally.add("VWAP", calc.vwap(window), theirs.get("VWAP"), allowed["prix"])
        tally.add("volume_x_moy20", calc.volume_ratio(window), theirs.get("volume_x_moy20"), 0.0051)
    for before, c, theirs in zip(candles, candles[1:], export.values[1:], strict=False):
        if export.secs == 60 and c.ts % 900 == 0 and before.ts == c.ts - 60:  # début d'un tour
            tally.add("prix_a_battre", _middle(before), theirs.get("prix_a_battre"), c.close * 1e-6 + 1e-7)
    lines = tally.lines()
    known = {line.name for line in lines}
    wanted = (*WARMUP, "VWAP") if export.secs < 86_400 else tuple(WARMUP)
    return lines, [name for name in wanted if name not in known]


def _as_seen(theirs: dict[str, float], price: float) -> dict[str, float]:
    """Les valeurs de TradingView, dites comme dans l'instantané de Claude."""
    upper, lower = theirs["BB.upper"], theirs["BB.lower"]
    return {
        "RSI14": theirs["RSI"],
        "MACD_hist_pb": (theirs["MACD.macd"] - theirs["MACD.signal"]) / price * 1e4,
        "vs_EMA20_pb": (price / theirs["EMA20"] - 1) * 1e4,
        "vs_EMA50_pb": (price / theirs["EMA50"] - 1) * 1e4,
        "BB_pos": (2 * price - upper - lower) / (upper - lower) if upper > lower else math.nan,
        "ATR14_pb": theirs["ATR"] / price * 1e4,
        "ADX14": theirs["ADX"],
        "DI_plus": theirs["ADX+DI"],
        "DI_moins": theirs["ADX-DI"],
    }


def check_seen(export: Export) -> list[Line]:
    """`indicators.summary` sur les 150 dernières bougies, comme en direct, face à tout l'historique de
    TradingView."""
    tally = _Tally()
    for i in _points(400, len(export.candles)):
        try:
            theirs = _as_seen(export.values[i], export.candles[i].close)
        except KeyError:
            continue
        ours = calc.summary(export.candles[i + 1 - BARS : i + 1])
        for name, allowed in SEEN.items():
            if not math.isnan(theirs[name]):
                tally.add(name, ours[name], theirs[name], allowed)
    return tally.lines()


# --- 3. Nos prix -------------------------------------------------------------------------------------------


def _get(url: str, params: dict[str, str]) -> Any:
    with net.client(timeout=10) as client:
        response = client.get(url, params=params)
    if response.status_code != 200:
        raise bourses.SourceError(f"HTTP {response.status_code}")
    return response.json()


def _exchange(symbol: str | None) -> tuple[str, str]:
    """(bourse, jeton) d'un symbole de TradingView que le bot sait lire."""
    exchange, _, pair = (symbol or "").upper().partition(":")
    found = re.fullmatch(r"([A-Z0-9]{1,12}?)USD", pair)
    if exchange not in bourses.SOURCES or found is None:
        raise ExportError(f"{symbol or 'symbole inconnu'} : prenez COINBASE:SOLUSD, COINBASE:BTCUSD ou leur "
                          "équivalent KRAKEN, les prix que lit le bot (`--symbol` si le fichier a été "
                          "renommé)")  # fmt: skip
    return exchange, found[1]


def _read(symbol: str | None, interval: str, pages: int, end: float) -> list[Candle]:
    exchange, asset = _exchange(symbol)
    secs, enough = bourses.PLAN[interval]
    try:
        rows = bourses.SOURCES[exchange](_get, asset, secs, max(pages, enough), end)
    except (bourses.SourceError, httpx.HTTPError, ValueError, LookupError, TypeError, StopIteration) as exc:
        raise ExportError(f"{exchange} illisible ({exc or type(exc).__name__})") from None
    return bourses.compose([c for c in rows if sane(c)], interval)


def check_prices(export: Export) -> tuple[int, int, float]:
    """(bougies comparées, clôtures à moins de 1 pb, plus grand écart de clôture en pb). La dernière bougie de
    l'export, sans doute en cours, est écartée."""
    interval = next((name for name, secs in INTERVALS.items() if secs == export.secs), None)
    if interval is None:
        raise ExportError(f"bougies de {export.secs} s : non lues par le bot")
    theirs = {c.ts: c.close for c in export.candles[:-1]}
    ours = _read(export.symbol, interval, 1, export.candles[-1].ts)
    gaps = [abs(c.close / theirs[c.ts] - 1) * 1e4 for c in ours if c.ts in theirs]
    if not gaps:
        raise ExportError("aucune bougie commune : export trop ancien pour cette bourse")
    return len(gaps), sum(gap < CLOSE_PB for gap in gaps), max(gaps)


# --- 4. Les tours joués ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RoundCheck:
    start: int
    outside_pb: float | None  # distance entre l'écart noté et les prix de TradingView à cet instant
    outcome: str | None  # issue notée, si le tour est réglé
    end_pb: float | None  # écart final au prix à battre, d'après TradingView

    @property
    def read_ok(self) -> bool:
        return self.outside_pb is None or self.outside_pb <= ROUND_PB

    @property
    def sharp(self) -> bool:
        """Issue jugeable : réglée, et loin du prix à battre (Chainlink et la bourse diffèrent un peu)."""
        return self.outcome in ("up", "down") and self.end_pb is not None and abs(self.end_pb) >= SHARP_PB

    @property
    def outcome_ok(self) -> bool:
        return not self.sharp or (self.end_pb > 0) == (self.outcome == "up")  # type: ignore[operator]


def _events(ledger: Path) -> tuple[dict[int, dict[str, Any]], dict[int, str]]:
    decisions: dict[int, dict[str, Any]] = {}
    outcomes: dict[int, str] = {}
    try:
        lines = ledger.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {}, {}
    for line in lines:
        try:
            event = json.loads(line)
            if event["type"] == "decision" and event.get("snapshot"):
                decisions[int(event["round"])] = event["snapshot"]["tour"]
            elif event["type"] == "outcome":
                outcomes[int(event["round"])] = str(event["outcome"])
        except (ValueError, KeyError, TypeError):
            continue  # ligne coupée : `Ledger` les compte déjà
    return decisions, outcomes


def check_rounds(export: Export, ledger: Path) -> list[RoundCheck]:
    """Chaque tour décidé que l'export couvre. Le prix lu par le bot peut dater de 30 s : il est cherché dans
    les minutes qui couvrent cet intervalle."""
    minutes = {c.ts: c for c in export.candles[:-1]}
    decisions, outcomes = _events(ledger)

    def mean(ts: int) -> float | None:
        return _middle(minutes[ts]) if ts in minutes else None

    found = []
    for start, tour in sorted(decisions.items()):
        strike, last = mean(start - 60), mean(start + 840)
        if strike is None:
            continue
        outside = None
        try:
            at, noted = start + float(tour["ecoule_s"]), float(tour["ecart_au_prix_a_battre_pb"])
            when = {int(at - 30) // 60 * 60, int(at + 1) // 60 * 60}
            around = [minutes[ts] for ts in when if ts in minutes]
            if around:
                low = math.log(min(c.low for c in around) / strike) * 1e4
                high = math.log(max(c.high for c in around) / strike) * 1e4
                outside = max(0.0, low - noted, noted - high)
        except (KeyError, TypeError, ValueError):
            pass
        found.append(RoundCheck(start, outside, outcomes.get(start),
                                None if last is None else math.log(last / strike) * 1e4))  # fmt: skip
    return found


# --- Affichage ---------------------------------------------------------------------------------------------

Say = Callable[[str], None]


def _fr(value: float, digits: int = 4) -> str:
    return "absent" if math.isinf(value) else f"{value:.{digits}f}".rstrip("0").rstrip(".").replace(".", ",")


def _hour(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.UTC).strftime("%d/%m %H:%M")


def _table(lines: Sequence[Line], out: Say) -> bool:
    """Ce qui colle tient en une ligne ; chaque écart a la sienne."""
    fine = [line.name for line in lines if line.ok]
    if fine:
        out(f"  ok : {len(fine)} sur {len(lines)} ({', '.join(fine)})")
    for line in lines:
        if not line.ok:
            out(f"  ÉCART : {line.name}, jusqu'à {_fr(line.worst)} (toléré {_fr(line.allowed)}), "
                f"sur {line.count} bougies comparées")  # fmt: skip
    return len(fine) == len(lines)


def _rounds(found: list[RoundCheck], out: Say) -> bool:
    read = [r for r in found if r.outside_pb is not None]
    sharp = [r for r in found if r.sharp]
    good = True
    for title, tried, passed in (
        ("écart au prix à battre noté par le bot", read, [r for r in read if r.read_ok]),
        ("issue des tours nets", sharp, [r for r in sharp if r.outcome_ok]),
    ):
        if not tried:
            out(f"  {title} : aucun tour à juger")
            continue
        fine = len(passed) >= ROUND_SHARE * len(tried)
        out(f"  {title} : {len(passed)} sur {len(tried)}  {'ok' if fine else 'ÉCART'}")
        good &= fine
    for r in found:
        if not r.read_ok:
            away = _fr(r.outside_pb or 0, 1)
            out(f"    tour du {_hour(r.start)} UTC : lu à {away} pb des prix du graphique")
        if not r.outcome_ok:
            out(f"    tour du {_hour(r.start)} UTC : réglé « {r.outcome} », le graphique dit "
                f"{_fr(r.end_pb or 0, 1)} pb")  # fmt: skip
    return good


def validate(
    paths: Sequence[Path], symbol: str | None, ledger: Path, online: bool, out: Say, err: Say
) -> int:
    """Contrôle chaque export. 0 : tout colle ; 1 : au moins un écart ; 2 : un fichier n'a pas été jugé."""
    good, compared, failed, partial = True, False, False, False
    for path in paths:
        try:
            export = read_export(path, symbol)
        except ExportError as exc:
            err(f"erreur : {exc}")
            failed = True
            continue
        first, last = export.candles[0].ts, export.candles[-1].ts
        out(f"{export.name} : {len(export.candles)} bougies, du {_hour(first)} au {_hour(last)} UTC")
        lines, short = check_formulas(export)
        out("Nos formules, face à TradingView")
        good &= _table(lines, out)
        compared |= bool(lines)
        partial |= bool(short)
        if short:
            out(f"  non jugés, trop peu de bougies : {', '.join(short)}. Faites défiler le graphique vers la "
                "gauche avant d'exporter")  # fmt: skip
        out(f"Ce que reçoit Claude, calculé sur {BARS} bougies")
        seen = check_seen(export)
        good &= _table(seen, out)
        if not seen:
            out("  pas assez de bougies : il en faut plus de 400")
        if online:
            out("Nos prix, relus à la bourse")
            try:
                count, near, worst = check_prices(export)
                fine = near >= CLOSE_SHARE * count
                out(f"  {near} clôtures sur {count} à moins de 1 pb, plus grand écart {_fr(worst, 2)} pb  "
                    f"{'ok' if fine else 'ÉCART'}")  # fmt: skip
                good &= fine
            except ExportError as exc:
                out(f"  non comparés : {exc}")
                failed = True
        if export.secs == 60 and (rounds := check_rounds(export, ledger)):
            out(f"Tours joués en papier, couverts par l'export : {len(rounds)}")
            good &= _rounds(rounds, out)
        out("")
    if not good:
        out("Au moins un écart : ne passez pas en réel avant de l'avoir expliqué.")
        return EXIT_ERROR
    if failed or not compared:
        err("validation incomplète : ce qui a été comparé colle, mais pas tout (voir plus haut)")
        return EXIT_USAGE
    out("Tout colle, sauf les indicateurs non jugés." if partial else "Tout colle.")
    return EXIT_OK


def on_screen(symbol: str, interval: str, out: Say, err: Say, now: float | None = None) -> int:
    """Nos valeurs sur la dernière bougie close, à comparer à l'œil avec la fenêtre de données."""
    now = time.time() if now is None else now
    try:
        candles = _read(symbol, interval, SCREEN_PAGES, now)
        closed = [c for c in candles if c.ts + INTERVALS[interval] <= now]
        ours = bourses.analyse(closed)["indicators"]
    except (ExportError, ValueError) as exc:
        err(f"erreur : {exc}")
        return EXIT_ERROR
    last = closed[-1]
    here = dt.datetime.fromtimestamp(last.ts).strftime("%H:%M")
    out(f"{symbol.upper()}, {interval} : bougie du {_hour(last.ts)} UTC ({here} sur cette machine), "
        f"clôture {_fr(last.close, 6)}")  # fmt: skip
    out("Sur TradingView : même symbole, même durée, script BRO sur le graphique. Survolez cette bougie et "
        "ouvrez la « Fenêtre de données ».")  # fmt: skip
    values = {name: ours[name] for name, (needed, _) in WARMUP.items() if len(closed) > needed}
    values["VWAP"] = calc.vwap(closed) if _day_is_whole(closed, len(closed) - 1) else None
    values["volume_x_moy20"] = calc.volume_ratio(closed)
    for name, value in values.items():
        if value is not None:
            out(f"  {PREFIX + name:<20} {_fr(value)}")
    return EXIT_OK
