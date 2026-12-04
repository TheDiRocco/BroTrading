"""Verdict d'un contrôle d'ordre : accepté, ou refusé avec un code stable et une raison en français."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Verdict:
    ok: bool
    code: str | None = None
    reason: str = ""

    def __bool__(self) -> bool:
        return self.ok


ACCEPTED = Verdict(True)


def refused(code: str, reason: str) -> Verdict:
    return Verdict(False, code, reason)
