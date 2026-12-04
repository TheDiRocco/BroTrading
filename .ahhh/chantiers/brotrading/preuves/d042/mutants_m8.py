"""Relecture D-042 : rejoue test_m8 (-k m8) avec une plateforme simulée et un mutant de write_durably.

Usage (python -c "$(cat ce_fichier)" <plateforme>-<mutant>) ; plateforme : posix | win ; aucun fichier
du dépôt n'est modifié, le mutant est posé en mémoire avant pytest.main.
"""

import os
import stat
import sys

mode = sys.argv[1]
platform, mutant = mode.split("-", 1)
events: list[str] = []
real_fsync = os.fsync
real_replace = os.replace


def rec_fsync(fd):
    events.append("dir" if stat.S_ISDIR(os.fstat(fd).st_mode) else "file")
    return real_fsync(fd)


def rec_replace(a, b):
    events.append("replace")
    return real_replace(a, b)


os.fsync = rec_fsync
os.replace = rec_replace
if platform == "win":
    del os.O_DIRECTORY

import brotrading.risk as risk  # noqa: E402
import brotrading.venues.inflight as inflight  # noqa: E402


def _dir_sync(path):
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _tmp(path, text, sync=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        if sync:
            os.fsync(fh.fileno())
    return tmp


def no_dir(path, text):  # oublie la synchronisation du dossier
    os.replace(_tmp(path, text), path)


def no_file(path, text):  # oublie la synchronisation du fichier, garde celle du dossier
    os.replace(_tmp(path, text, sync=False), path)
    _dir_sync(path)


def always_dir(path, text):  # synchronise le dossier même sans O_DIRECTORY
    os.replace(_tmp(path, text), path)
    _dir_sync(path)


def nothing(path, text):  # aucune synchronisation
    os.replace(_tmp(path, text, sync=False), path)


def dir_before_replace(path, text):  # dossier synchronisé AVANT le remplacement (inutile)
    tmp = _tmp(path, text)
    _dir_sync(path)
    os.replace(tmp, path)


def file_after_replace(path, text):  # remplacement d'abord, fsync du fichier ensuite (contenu non garanti)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fh = tmp.open("w", encoding="utf-8")
    fh.write(text)
    fh.flush()
    os.replace(tmp, path)
    os.fsync(fh.fileno())
    fh.close()
    if hasattr(os, "O_DIRECTORY"):
        _dir_sync(path)


MUTANTS = {
    "orig": None,
    "nodir": no_dir,
    "nofile": no_file,
    "alwaysdir": always_dir,
    "nothing": nothing,
    "dirbeforereplace": dir_before_replace,
    "fileafterreplace": file_after_replace,
}
fn = MUTANTS[mutant]
if fn is not None:
    risk.write_durably = fn
    inflight.write_durably = fn

import pytest  # noqa: E402

rc = pytest.main(["tests/acceptance/test_d027_renfort.py", "-q", "-p", "no:cacheprovider", "-k", "m8"])
print(f"### {mode}: rc={int(rc)} ({'PASS' if rc == 0 else 'FAIL'}) O_DIRECTORY={hasattr(os, 'O_DIRECTORY')} "
      f"evenements={events}")
