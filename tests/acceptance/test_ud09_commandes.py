"""UD-09 : `brotrading updown init`, `check`, `report` et `replay`.

- `check` fait tout ce que fait un tour, une fois, et n'achète rien ; `--order` fait construire un ordre à
  Jupiter pour lire ses frais et son prix plafond, sans jamais le signer.
- `replay` fait décider le LLM sur des tours passés livrés avec le bot : coût annoncé, plafonné, reprise,
  aucune donnée postérieure à la décision, aucun effet sur la porte du réel.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pytest
from solders.keypair import Keypair

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "updown"
sys.path.insert(0, str(FIXTURES))

from updown_double import read_journal  # noqa: E402

KEY = "cle-doublure-" + os.urandom(12).hex()


@pytest.fixture
def commande(bro_home, run_py, tmp_path):
    def _run(
        *argv: str,
        plan: dict | None = None,
        elapsed: float = 130,
        env: dict | None = None,
        live: bool = False,
    ):
        journal = tmp_path / "journal.jsonl"
        for old in tmp_path.glob("journal.jsonl*"):
            old.unlink()
        module, call = ("updown_live_double", "install_live") if live else ("updown_double", "install")
        extra = ", {}" if live else ""
        script = (
            f"import sys\nsys.path.insert(0, {str(FIXTURES)!r})\nimport {module} as doublure\n"
            f"double = doublure.{call}({str(journal)!r}, {plan or {}!r}{extra}, 1.0)\n"
            f"double._virtual0 += {elapsed}\n"
            "from brotrading.cli import main\n"
            f"sys.exit(main({['updown', *argv]!r}))\n"
        )
        secrets = {"BROTRADING_AZURE_FOUNDRY_API_KEY": KEY, **(env or {})}
        result = run_py(script, env=secrets, timeout=110)
        assert KEY not in result.text
        return result, read_journal(journal), read_journal(Path(str(journal) + ".ordres"))

    return _run


@pytest.fixture
def config(tmp_path, cli, bro_home):
    assert cli("updown", "init", "--config", str(tmp_path / "updown.yaml")).code == 0
    path = tmp_path / "updown.yaml"
    text = path.read_text("utf-8")
    path.write_text(
        text.replace('resource: ""', "resource: ma-ressource").replace(
            'deployment: ""', "deployment: mon-claude"
        ),
        encoding="utf-8",
    )
    return path


# --- init -------------------------------------------------------------------------------------------


def test_init_ecrit_une_config_papier_valide(config, cli):
    result = cli("config", "check", "--config", str(config))
    assert result.code == 0 and "papier" in result.text and "updown" in result.text
    assert cli("updown", "init", "--config", str(config)).code == 2, "jamais écrasée sans --force"


# --- check ------------------------------------------------------------------------------------------


def test_check_montre_un_tour_complet_sans_rien_acheter(commande, config):
    result, journal, _ = commande("check", plan={"llm": 0.60})
    text = result.text
    assert result.code == 0, text
    for piece in ("tour", "marché 49 %", "LLM 60 %", "RSI 1 min à 61", "Up", "0,018 $", "aucun ordre"):
        assert piece in text, piece
    assert all(e["method"] == "GET" or e["host"].endswith("azure.com") for e in journal)


def test_check_dit_ce_qui_ne_va_pas(commande, config):
    result, _, _ = commande("check", plan={"llm": "500"})
    assert result.code == 1 and "HTTP 500" in result.text
    result, _, _ = commande("check", plan={"no_round": True})
    assert result.code == 1 and "aucun tour SOL" in result.text


def test_check_en_fin_de_tour_dit_d_attendre(commande, config):
    result, journal, _ = commande("check", elapsed=870)
    assert result.code == 1 and "prochain tour" in result.text
    assert not [e for e in journal if e["host"].endswith("azure.com")], "aucun appel payant pour rien"


def test_check_order_lit_les_frais_sans_signer(commande, config):
    env = {
        "BROTRADING_SOLANA_PRIVATE_KEY": str(Keypair()),
        "BROTRADING_JUPITER_API_KEY": "jup-" + os.urandom(9).hex(),
    }
    result, _, orders = commande("check", "--order", plan={"llm": 0.60}, env=env, live=True)
    assert result.code == 0, result.text
    assert [e["kind"] for e in orders] == ["create_order"], "construit, jamais envoyé"
    assert (
        re.search(r"frais annoncés par Jupiter : 0,05 \$", result.text)
        and "prix plafond 0,5025" in result.text
    )
    assert "jamais signé" in result.text and all(v not in result.text for v in env.values())


# --- report -----------------------------------------------------------------------------------------


def test_report_sans_tour(commande, config):
    result, _, _ = commande("report")
    assert result.code == 0 and "aucun tour" in result.text


# --- replay -----------------------------------------------------------------------------------------


def test_replay_mesure_puis_reprend_sans_repayer(commande, config, bro_home):
    result, journal, _ = commande("replay", "--rounds", "12", "--yes", plan={"llm": 0.62})
    assert result.code == 0, result.text
    calls = [e for e in journal if e["host"].endswith("azure.com")]
    assert len(calls) == 12 and len(calls) == len(journal), "aucun autre site que Foundry"
    assert "12 tours décidés" in result.text and "Brier" in result.text and "indication" in result.text
    files = list((bro_home / "updown").glob("replay-*.jsonl"))
    assert len(files) == 1 and not (bro_home / "updown" / "paper.jsonl").exists()
    again, journal, _ = commande("replay", "--rounds", "15", "--yes", plan={"llm": 0.62})
    assert len(journal) == 3 and "15 tours décidés" in again.text


def test_replay_annonce_le_cout_et_demande_accord(commande, config):
    result, journal, _ = commande("replay", "--rounds", "1000")
    assert (
        result.code == 2 and re.search(r"1000 appels, environ \d+ \$", result.text) and "--yes" in result.text
    )
    assert not journal


def test_replay_s_arrete_au_budget(commande, config):
    result, journal, _ = commande("replay", "--rounds", "40", "--max-usd", "0.20", "--yes", plan={"llm": 0.5})
    assert result.code == 0 and "budget" in result.text and 3 <= len(journal) <= 12


def test_replay_arrete_net_si_la_cle_est_mauvaise(commande, config):
    result, journal, _ = commande("replay", "--rounds", "60", "--yes", plan={"llm": "500"})
    assert result.code == 1 and "HTTP 500" in result.text and len(journal) <= 20


# --- jeu de données ---------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def history():
    from brotrading.updown.replay import History

    return History.load()


def test_jeu_livre_complet_et_credite(history):
    import brotrading.updown.replay as replay

    assert len(history.rounds) > 4_800 and "CC BY 4.0" in history.source
    licence = Path(replay.__file__).parent / "data" / "LICENCE.md"
    assert "keydata.shop" in licence.read_text("utf-8")


def test_aucune_fuite_du_futur(history):
    """Toutes les minutes postérieures à la décision sont remplacées par n'importe quoi : même instantané."""
    from dataclasses import replace

    past = history.rounds[1234]
    before = history.snapshot(past, 0.07).text()
    cut = past.start + 120
    spoiled = {
        asset: [c if c.ts + 60 <= cut else replace(c, open=9e9, high=9e9, low=1e-9, close=9e9) for c in rows]
        for asset, rows in history.candles.items()
    }
    assert replace(history, candles=spoiled).snapshot(past, 0.07).text() == before


def test_le_jeu_est_aligne(history):
    """Un décalage d'un tour se verrait : juste valeur et marché prévoient ce tour-ci, pas le suivant."""
    sample = history.rounds[::12]
    after = [p.up_won for p in history.rounds[1::12]]
    snaps = [history.snapshot(p, 0.07) for p in sample]

    def brier(values, outcomes):
        pairs = list(zip(values, outcomes, strict=False))
        return sum((v - won) ** 2 for v, won in pairs) / len(pairs)

    truth = [p.up_won for p in sample]
    for values in ([s.fair for s in snaps], [s.market for s in snaps]):
        assert brier(values, truth) < 0.24 < 0.25 < brier(values, after)


def test_une_decision_rejouee_suit_la_regle_du_direct(history):
    from brotrading.updown.decision import Rule, choices

    past = history.rounds[100]
    snap = history.snapshot(past, 0.07)
    found = choices(Rule(), snap, 0.5, None, past.quotes)
    assert set(found) == {"llm", "valeur", "retour"}
    assert json.loads(snap.text())["tour"]["ecoule_s"] == 120
