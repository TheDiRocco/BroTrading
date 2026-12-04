"""Choix du mode : papier par défaut ; le live exige trois consentements (PLANNING I1)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

CONSENT_ENV = "BROTRADING_I_UNDERSTAND_LIVE"
CONFIRM_WORD = "LIVE"


@dataclass
class ModeDecision:
    mode: str
    warnings: list[str] = field(default_factory=list)
    banner: str | None = None


def live_banner(details: str = "") -> str:
    lines = [
        "=" * 64,
        "ATTENTION : MODE LIVE, ARGENT RÉEL.",
        "Les ordres seront envoyés aux plateformes avec vos clés.",
    ]
    if details:
        lines.append(details)
    lines.append("=" * 64)
    return "\n".join(lines)


def resolve_mode(
    config_mode: str,
    live_flag: bool,
    env: Mapping[str, str],
    confirm: Callable[[str], bool] | None,
    banner: str = "",
) -> ModeDecision:
    """Live seulement si `mode: live`, `--live`, et une confirmation (variable ou saisie)."""
    wants_live = config_mode == "live"
    if not wants_live and not live_flag:
        return ModeDecision("paper")
    if wants_live and not live_flag:
        warning = "la configuration demande le live mais `--live` est absent : mode papier"
        return ModeDecision("paper", [warning])
    if not wants_live:
        return ModeDecision("paper", ["`--live` ignoré : la configuration est en `mode: paper`"])
    text = live_banner(banner)
    if env.get(CONSENT_ENV) == "yes":
        return ModeDecision("live", banner=text)
    if confirm is not None:
        if confirm(text):
            return ModeDecision("live", banner=text)
        return ModeDecision("paper", ["confirmation du live refusée : mode papier"], banner=text)
    return ModeDecision(
        "paper",
        [f"confirmation du live absente (saisie de « {CONFIRM_WORD} » ou {CONSENT_ENV}=yes) : mode papier"],
        banner=text,
    )
