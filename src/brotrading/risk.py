"""Garde de risque : kill switch (fichier `KILL`), RiskGuard avant chaque ordre, PnL du jour."""

from __future__ import annotations

import datetime as dt
import fnmatch
import json
import logging
import math
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from brotrading.config import RiskConfig
from brotrading.paths import kill_path
from brotrading.verdict import ACCEPTED, Verdict, refused

# Raison d'un rejet d'adaptateur « un seul ordre à la fois » : la plateforme est occupée, rien n'a été
# envoyé. La liquidation réessaie au tour suivant sans compter ce rejet comme un échec (D-027, M1).
BUSY_MARK = "déjà en cours"


def write_durably(path: Path, text: str) -> None:
    """Écrit `path` de façon atomique et durable : fichier temporaire synchronisé, remplacement, puis
    synchronisation du dossier (sans elle, une coupure peut perdre le remplacement)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    if hasattr(os, "O_DIRECTORY"):  # POSIX ; Windows ne synchronise pas un dossier
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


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
        write_durably(self.path, json.dumps(payload, ensure_ascii=False))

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

# Monnaies comptées comme un dollar, partout (RiskGuard, PnL, solde papier, `doctor --deep`) : la liste
# la plus courte, la plus sûre. PYUSD, USDS et les autres n'y comptent pas : un ordre coté dans l'une
# d'elles n'a pas de valeur en USD (NO_USD_PRICE), et le papier n'y crédite rien (D-040, m-5).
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

    Un registre du PnL papier douteux (`DailyPnl.halted`) arrête les ordres papier qui ne réduisent
    pas l'exposition, sans poser le kill switch commun au live (D-027, m11).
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
        halted = getattr(getattr(self.pnl_today, "__self__", None), "halted", None)
        if not reduces and halted:
            return refused("PNL_UNTRUSTED", f"registre du PnL douteux ({halted}) : redémarrage requis")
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


def kept_positions(data_dir: str | os.PathLike[str]) -> dict[str, float]:
    """Quantités gardées par le registre live (`<données>/pnl/positions.json`), lues sans rien modifier.

    Fichier absent ou illisible : {} (le registre le met lui-même de côté et pose le kill switch, O-108).
    Sert à l'adaptateur Kalshi pour comparer ses positions au registre au démarrage (D-032, M4b)."""
    path = Path(data_dir) / "pnl" / "positions.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    found: dict[str, float] = {}
    for iid, entry in data.items():
        try:
            qty = float(entry["qty"])
        except (TypeError, ValueError, KeyError):
            continue
        if math.isfinite(qty) and qty:
            found[str(iid)] = qty
    return found


class DailyPnl:
    """Registre du PnL du jour en USD : réalisé (gardé sur disque) + latent (positions au dernier prix).

    Le PnL du jour se mesure depuis le début du jour (UTC) : une position ouverte un jour précédent a
    pour référence le dernier prix connu au changement de jour, ou, après un redémarrage un autre jour,
    le premier prix reçu ce jour-là (O-106). Une perte latente d'hier ne bloque donc pas aujourd'hui,
    et un gain d'hier ne masque pas une chute d'aujourd'hui. Une position ouverte aujourd'hui a pour
    référence son prix d'achat moyen.

    Le réalisé du jour est écrit dans `<données>/pnl/AAAA-MM-JJ.json` en live et dans
    `<données>/pnl/paper/AAAA-MM-JJ.json` en papier : les gains simulés ne couvrent pas les pertes
    réelles (O-107). Seuls les instruments cotés en USD (ou USDC, USDT, PUSD) comptent.

    Avec `keep_positions` (le live), les positions, leur coût moyen, leur référence du jour et le dernier
    prix sont gardés dans `<données>/pnl/positions.json` : après un redémarrage, la perte latente compte
    encore et une vente est jugée sur ce qui est vraiment détenu (O-066). En papier, le simulateur repart
    de zéro, le registre aussi.

    Un fichier de positions illisible, ou qui contient une valeur non finie, est mis de côté
    (`positions.json.corrompu-<heure>`) et le kill switch est posé : le registre ne sait plus ce qui est
    détenu (O-108). En papier, le kill switch commun au live n'est pas posé : le registre est marqué
    `halted` et le RiskGuard refuse les ordres papier qui ne réduisent pas l'exposition (D-027, m11).
    Un disque qui refuse l'écriture n'arrête rien : un avertissement, et le registre reste en mémoire.
    """

    def __init__(self, data_dir: str | os.PathLike[str] | None = None, keep_positions: bool = False) -> None:
        self._base = Path(data_dir) if data_dir is not None else None
        self._keep = keep_positions and self._base is not None
        if self._base is None:
            self._dir: Path | None = None
        else:
            self._dir = self._base / "pnl" if self._keep else self._base / "pnl" / "paper"
        self._day = self._today()
        # instrument -> (quantité signée, coût moyen, référence du jour ; None : premier prix du jour)
        self._positions: dict[str, tuple[float, float, float | None]] = {}
        self._marks: dict[str, float] = {}
        self._last_warning = float("-inf")
        self.halted: str | None = None  # papier : registre douteux, ordres non réducteurs refusés
        self._realized = self._load()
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
            value = float(json.loads(path.read_text(encoding="utf-8")).get("realized_usd", 0.0))
        except (OSError, ValueError, AttributeError, TypeError):
            return 0.0
        if not math.isfinite(value):
            self._untrusted(f"réalisé du jour non fini dans {path.name}")
            return 0.0
        return value

    def _positions_file(self) -> Path | None:
        return self._dir / "positions.json" if self._dir is not None else None

    def _load_positions(self) -> None:
        path = self._positions_file()
        if path is None or not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("un objet JSON est attendu")
            entries = {str(iid): self._entry(entry) for iid, entry in data.items()}
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            self._set_aside(path, exc)
            return
        for instrument_id, (qty, cost, mark, ref, day) in entries.items():
            if qty:
                self._positions[instrument_id] = (qty, cost, ref if day == self._day else None)
                if mark is not None:
                    self._marks[str(instrument_id)] = float(mark)

    @staticmethod
    def _entry(entry: dict) -> tuple[float, float, float | None, float | None, str | None]:
        """Une position gardée, vérifiée : toute valeur non finie rend le fichier entier suspect."""
        qty, cost = float(entry["qty"]), float(entry["cost"])
        mark = None if entry.get("mark") is None else float(entry["mark"])
        ref = None if entry.get("ref") is None else float(entry["ref"])
        day = entry.get("day")
        for value in (qty, cost, mark, ref):
            if value is not None and not math.isfinite(value):
                raise ValueError(f"valeur non finie : {value}")
        return qty, cost, mark, ref, (str(day) if day is not None else None)

    def _set_aside(self, path: Path, exc: Exception) -> None:
        stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%S%fZ")
        aside = path.with_name(f"{path.name}.corrompu-{stamp}")
        try:
            os.replace(path, aside)
            where = f"mis de côté dans {aside.name}"
        except OSError as error:
            where = f"impossible à mettre de côté ({error.strerror or error})"
        self._untrusted(f"positions gardées illisibles ({exc}) ; fichier {where}")

    def _untrusted(self, why: str) -> None:
        """Registre douteux : registre vide, message CRITICAL ; kill switch posé en live, arrêt du
        papier seulement en papier (le fichier `KILL` est commun au papier et au live)."""
        if not self._keep:
            self.halted = why
            log.critical(
                "%s : registre du PnL papier vide, ordres papier non réducteurs refusés jusqu'au "
                "redémarrage (le live n'est pas arrêté)",
                why,
            )
            return
        log.critical(
            "%s : registre du PnL vide, kill switch posé ; vérifiez le wallet avant brotrading unkill", why
        )
        if self._base is None:
            return
        try:
            KillSwitch(self._base).engage(f"positions gardées illisibles : {why}")
        except OSError as error:
            log.critical("fichier KILL impossible à écrire (%s)", error.strerror or error)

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
                    iid: {
                        "qty": qty, "cost": cost, "mark": self._marks.get(iid), "ref": ref, "day": self._day
                    }
                    for iid, (qty, cost, ref) in self._positions.items()
                    if qty
                })
        except OSError as exc:
            now = time.monotonic()
            if now - self._last_warning >= SAVE_WARN_EVERY_SECS:
                self._last_warning = now
                log.warning("sauvegarde du PnL impossible (%s) : %s ; le registre reste en mémoire",
                            path.parent, exc.strerror or exc)

    def _roll(self) -> None:
        """Changement de jour : réalisé à zéro, chaque position repart du dernier prix connu."""
        today = self._today()
        if today == self._day:
            return
        self._day, self._realized = today, 0.0
        self._positions = {
            iid: (qty, cost, self._marks.get(iid)) for iid, (qty, cost, _) in self._positions.items()
        }
        self._save()

    def position(self, instrument_id: str) -> float:
        return self._positions.get(instrument_id, (0.0, 0.0, None))[0]

    def positions(self) -> dict[str, float]:
        """Quantité signée de chaque instrument détenu (ou vendu à découvert)."""
        return {iid: qty for iid, (qty, _, _) in self._positions.items() if qty}

    def on_fill(self, instrument_id: str, side: str, qty: float, price: float, fee_usd: float = 0.0) -> None:
        self._roll()
        signed = qty if side.upper() == "BUY" else -qty
        pos, cost, ref = self._positions.get(instrument_id, (0.0, 0.0, None))
        if ref is None:
            ref = price  # position d'un autre jour, sans prix reçu aujourd'hui : ce prix est le premier
        realized = -fee_usd
        if pos == 0 or (pos > 0) == (signed > 0):
            new_pos = pos + signed
            cost = (abs(pos) * cost + qty * price) / abs(new_pos) if new_pos else 0.0
            ref = (abs(pos) * ref + qty * price) / abs(new_pos) if new_pos else 0.0
        else:
            closed = min(abs(signed), abs(pos))
            realized += closed * (price - ref) * (1 if pos > 0 else -1)
            new_pos = pos + signed
            if new_pos and (new_pos > 0) != (pos > 0):
                cost = ref = price
        new_pos = round(new_pos, 12)
        self._positions[instrument_id] = (new_pos, cost if new_pos else 0.0, ref if new_pos else None)
        self._marks[instrument_id] = price
        self._realized += realized
        self._save()

    def mark(self, instrument_id: str, price: float) -> None:
        if not isinstance(price, (int, float)) or not math.isfinite(price) or price <= 0:
            return
        self._roll()
        self._marks[instrument_id] = price
        held = self._positions.get(instrument_id)
        if held is not None and held[0] and held[2] is None:
            self._positions[instrument_id] = (held[0], held[1], price)  # premier prix du jour
            self._save()

    @property
    def realized(self) -> float:
        self._roll()
        return self._realized

    @property
    def unrealized(self) -> float:
        total = 0.0
        for instrument_id, (pos, _, ref) in self._positions.items():
            mark = self._marks.get(instrument_id)
            if pos and mark is not None and ref is not None:
                total += pos * (mark - ref)
        return total

    def today(self) -> float:
        return self.realized + self.unrealized
