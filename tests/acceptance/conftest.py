"""Dossier personnel isolé pour tous les tests : le verrou de wallet y vit hors Windows (U-D13), et rien ne
doit s'écrire dans le vrai `~/.brotrading` de l'humain."""

from __future__ import annotations

import pytest


@pytest.fixture(scope="session", autouse=True)
def _foyer_isole(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HOME", str(tmp_path_factory.mktemp("foyer")))
        yield
