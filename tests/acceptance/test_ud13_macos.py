"""UD-13 : BroTrading sur macOS.

- Le verrou « un seul bot réel par wallet » ne vit pas dans le dossier temporaire : macOS y efface chaque nuit
  les fichiers de plus de 3 jours, et un verrou effacé laisse partir un second bot réel sur le même wallet.
- Il reste commun à tous les dossiers de données (O-041).
- Les messages et la config d'exemple valent pour les deux systèmes ; la doc couvre macOS.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

import pytest

from brotrading.lock import AlreadyRunning, InstanceLock, wallet_lock_path

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def foyer(tmp_path, monkeypatch) -> Path:
    home = tmp_path / "foyer"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    return home


@pytest.mark.skipif(os.name == "nt", reason="sous Windows, un fichier verrouillé ne s'efface pas")
def test_le_verrou_du_wallet_n_est_pas_dans_le_dossier_temporaire(foyer, tmp_path, monkeypatch):
    temporaire = tmp_path / "T"
    temporaire.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporaire))
    path = wallet_lock_path("Adresse")
    assert temporaire not in path.parents and foyer in path.parents
    held = InstanceLock(path, "ce wallet").acquire()
    try:
        for found in temporaire.rglob("*"):  # le ménage nocturne de macOS
            found.unlink()
        with pytest.raises(AlreadyRunning):
            InstanceLock(wallet_lock_path("Adresse"), "ce wallet").acquire()
    finally:
        held.release()


def test_le_verrou_du_wallet_est_commun_aux_dossiers_de_donnees(foyer, tmp_path, monkeypatch):
    monkeypatch.setenv("BROTRADING_HOME", str(tmp_path / "a"))
    first = wallet_lock_path("Adresse")
    monkeypatch.setenv("BROTRADING_HOME", str(tmp_path / "b"))
    assert wallet_lock_path("Adresse") == first != wallet_lock_path("Autre")


def test_horloge_decalee_message_pour_tous_les_systemes():
    from brotrading.updown.prices import DataError, MarketView, check

    with pytest.raises(DataError, match="horloge") as caught:
        check(MarketView("coinbase", 0.0, {}, {}, 60.0))
    assert "Windows" not in str(caught.value)


def test_config_d_exemple_pour_tous_les_systemes(bro_home, cli, tmp_path):
    path = tmp_path / "updown.yaml"
    assert cli("updown", "init", "--config", str(path)).code == 0
    assert "Windows" not in path.read_text("utf-8")


def test_la_doc_couvre_macos():
    readme = (ROOT / "README.md").read_text("utf-8")
    section = re.search(r"^## Installation sous macOS\n(.*?)^## ", readme, re.M | re.S)
    assert section, "README : section « Installation sous macOS » absente"
    for piece in ("uv sync --locked", "~/.brotrading", "Trousseau", "caffeinate"):
        assert piece in section.group(1), piece
    guide = (ROOT / "docs" / "UPDOWN.md").read_text("utf-8")
    assert "macOS" in guide and "caffeinate" in guide
