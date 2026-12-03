"""Garde de risque : kill switch (fichier `KILL`), RiskGuard avant chaque ordre, PnL du jour."""

from __future__ import annotations

import datetime as dt
import fnmatch
import json
import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from brotrading.config import RiskConfig
from brotrading.paths import kill_path
from brotrading.verdict import ACCEPTED, Verdict, refused


class KillSwitch:
    """Fichier `<données>/KILL` (JSON : raison, liquidation, heure). Lu à chaque ordre et par le nœud."""

    def __init__(self, data_dir: str | os.PathLike[str]) -> None:
        self.path = kill_path(Path(data_dir))

    def engage(self, reason: str = "manuel", flatten: bool = False) -> None:
        """Pose le kill switch. Les secrets connus du journal sont masqués dans la raison (O-068).

        Lève `OSError` si le fichier ne peut pas être écrit : l'appelant le dit à l'humain.
        """
        from brotrading.logs import mask

        now = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
        payload = {"reason": mask(str(reason)), "flatten": flatten, "at": now}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def release(self) -> None:
        self.path.unlink(missing_ok=True)

    @property
    def engaged(self) -> bool:
        return self.path.exists()

    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    @property
    def reason(self) -> str | None:
        return self._read().get("reason") if self.engaged else None

    @property
    def flatten(self) -> bool:
        return bool(self._read().get("flatten")) if self.engaged else False


# --- RiskGuard ------------------------------------------------------------------------------------

log = logging.getLogger("brotrading.risk")

USD_LIKE = frozenset({"USD", "USDC", "USDT", "PUSD"})
REFUSAL_LOG_EVERY_SECS = 5.0


@dataclass(frozen=True)
class OrderIntent:
    """Ce que le RiskGuard voit d'un ordre : instrument, sens, valeur en USD (None si inconnue)."""

    instrument_id: str
    side: str
    notional_usd: float | None
    strategy: str
    reduces_exposure: bool = False


class RiskGuard:
    """Contrôle chaque ordre avant le marché, dans cet ordre (D-017) :

    1. kill switch ;
    2. liste blanche (`risk.whitelist`, motifs glob) ;
    3. valeur en USD connue ;
    4. plafond par ordre (`risk.max_order_usd`) ;
    5. perte du jour, réalisé + latent (`risk.max_daily_loss_usd`).

    Un ordre qui réduit l'exposition passe le kill switch, la liste blanche et la perte du jour,
    mais garde le plafond par ordre et l'exigence d'une valeur en USD.
    """

    def __init__(self, config: RiskConfig, kill: KillSwitch, pnl_today: Callable[[], float]) -> None:
        self.config = config
        self.kill = kill
        self.pnl_today = pnl_today
        self._last_logged: dict[tuple[str, str], float] = {}

    def check(self, intent: OrderIntent) -> Verdict:
        verdict = self._check(intent)
        if not verdict.ok:
            self._log_refusal(intent, verdict)
        return verdict

    def _check(self, intent: OrderIntent) -> Verdict:
        reduces = intent.reduces_exposure
        if not reduces and self.kill.engaged:
            return refused("KILL_SWITCH", f"kill switch posé ({self.kill.reason or 'sans raison'})")
        if not reduces and not self._whitelisted(intent.instrument_id):
            return refused("NOT_WHITELISTED", f"{intent.instrument_id} absent de risk.whitelist")
        if intent.notional_usd is None:
            return refused("NO_USD_PRICE", f"valeur en USD inconnue pour {intent.instrument_id}")
        if intent.notional_usd > self.config.max_order_usd:
            return refused(
                "MAX_ORDER_USD",
                f"{intent.notional_usd:.2f} USD > plafond par ordre {self.config.max_order_usd:g} USD",
            )
        if not reduces:
            pnl = self.pnl_today()
            if pnl <= -self.config.max_daily_loss_usd:
                return refused(
                    "DAILY_LOSS",
                    f"perte du jour {pnl:.2f} USD, limite -{self.config.max_daily_loss_usd:g} USD",
                )
        return ACCEPTED

    def _whitelisted(self, instrument_id: str) -> bool:
        return any(fnmatch.fnmatchcase(instrument_id, pattern) for pattern in self.config.whitelist)

    def _log_refusal(self, intent: OrderIntent, verdict: Verdict) -> None:
        key = (verdict.code or "?", intent.instrument_id)
        now = time.monotonic()
        last = self._last_logged.get(key)
        level = logging.WARNING if last is None or now - last >= REFUSAL_LOG_EVERY_SECS else logging.DEBUG
        if level == logging.WARNING:
            self._last_logged[key] = now
        log.log(
            level,
            "ordre refusé (%s) : %s %s, stratégie %s : %s",
            verdict.code,
            intent.side,
            intent.instrument_id,
            intent.strategy,
            verdict.reason,
        )


# --- PnL du jour ----------------------------------------------------------------------------------


SAVE_WARN_EVERY_SECS = 60.0


class DailyPnl:
    """Registre du PnL du jour en USD : réalisé (gardé sur disque) + latent (positions au dernier prix).

    Le réalisé du jour est écrit dans `<données>/pnl/AAAA-MM-JJ.json` (UTC), pour qu'un redémarrage
    n'efface pas la perte déjà subie. Seuls les instruments cotés en USD (ou USDC, USDT, PUSD) comptent.

    Avec `keep_positions` (le live), les positions, leur coût moyen et le dernier prix sont gardés dans
    `<données>/pnl/positions.json` : après un redémarrage, la perte latente compte encore et une vente
    est jugée sur ce qui est vraiment détenu (O-066). En papier, le simulateur repart de zéro, le
    registre aussi.

    Un disque qui refuse l'écriture n'arrête rien : un avertissement, et le registre reste en mémoire.
    """

    def __init__(self, data_dir: str | os.PathLike[str] | None = None, keep_positions: bool = False) -> None:
        self._dir = Path(data_dir) / "pnl" if data_dir is not None else None
        self._keep = keep_positions and self._dir is not None
        self._day = self._today()
        self._realized = self._load()
        self._positions: dict[str, tuple[float, float]] = {}  # instrument -> (quantité signée, coût moyen)
        self._marks: dict[str, float] = {}
        self._last_warning = float("-inf")
        if self._keep:
            self._load_positions()

    @staticmethod
    def _today() -> str:
        return dt.datetime.now(dt.UTC).date().isoformat()

    def _file(self) -> Path | None:
        return self._dir / f"{self._day}.json" if self._dir is not None else None

    def _load(self) -> float:
        path = self._file()
        if path is None or not path.exists():
            return 0.0
        try:
            return float(json.loads(path.read_text(encoding="utf-8")).get("realized_usd", 0.0))
        except (OSError, ValueError, AttributeError):
            return 0.0

    def _positions_file(self) -> Path | None:
        return self._dir / "positions.json" if self._dir is not None else None

    def _load_positions(self) -> None:
        path = self._positions_file()
        if path is None or not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            log.warning("positions gardées illisibles (%s) : %s ; registre vide", path, exc)
            return
        for instrument_id, entry in (data.items() if isinstance(data, dict) else []):
            try:
                qty, cost = float(entry["qty"]), float(entry["cost"])
                mark = entry.get("mark")
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            if qty:
                self._positions[str(instrument_id)] = (qty, cost)
                if mark is not None:
                    self._marks[str(instrument_id)] = float(mark)

    @staticmethod
    def _write(path: Path, payload: object) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, path)

    def _save(self) -> None:
        path = self._file()
        if path is None:
            return
        try:
            self._write(path, {"realized_usd": round(self._realized, 6)})
            positions = self._positions_file()
            if self._keep and positions is not None:
                self._write(positions, {
                    iid: {"qty": qty, "cost": cost, "mark": self._marks.get(iid)}
                    for iid, (qty, cost) in self._positions.items()
                    if qty
                })
        except OSError as exc:
            now = time.monotonic()
            if now - self._last_warning >= SAVE_WARN_EVERY_SECS:
                self._last_warning = now
                log.warning("sauvegarde du PnL impossible (%s) : %s ; le registre reste en mémoire",
                            path.parent, exc.strerror or exc)

    def _roll(self) -> None:
        today = self._today()
        if today != self._day:
            self._day, self._realized = today, 0.0

    def position(self, instrument_id: str) -> float:
        return self._positions.get(instrument_id, (0.0, 0.0))[0]

    def positions(self) -> dict[str, float]:
        """Quantité signée de chaque instrument détenu (ou vendu à découvert)."""
        return {iid: qty for iid, (qty, _) in self._positions.items() if qty}

    def on_fill(self, instrument_id: str, side: str, qty: float, price: float, fee_usd: float = 0.0) -> None:
        self._roll()
        signed = qty if side.upper() == "BUY" else -qty
        pos, cost = self._positions.get(instrument_id, (0.0, 0.0))
        realized = -fee_usd
        if pos == 0 or (pos > 0) == (signed > 0):
            new_pos = pos + signed
            cost = (abs(pos) * cost + qty * price) / abs(new_pos) if new_pos else 0.0
        else:
            closed = min(abs(signed), abs(pos))
            realized += closed * (price - cost) * (1 if pos > 0 else -1)
            new_pos = pos + signed
            if new_pos and (new_pos > 0) != (pos > 0):
                cost = price
        self._positions[instrument_id] = (round(new_pos, 12), cost if new_pos else 0.0)
        self._marks[instrument_id] = price
        self._realized += realized
        self._save()

    def mark(self, instrument_id: str, price: float) -> None:
        self._marks[instrument_id] = price

    @property
    def realized(self) -> float:
        self._roll()
        return self._realized

    @property
    def unrealized(self) -> float:
        total = 0.0
        for instrument_id, (pos, cost) in self._positions.items():
            mark = self._marks.get(instrument_id)
            if pos and mark is not None:
                total += pos * (mark - cost)
        return total

    def today(self) -> float:
        return self.realized + self.unrealized
