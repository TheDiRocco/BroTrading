"""UD-06 : le grand livre et la porte de preuve.

- Tout est ajouté en fin de fichier et relisible ; une ligne coupée par une panne ne perd pas le reste.
- Sans avantage, la porte s'ouvre à tort dans moins de 5 % des cas, même en regardant tous les jours et même
  en essayant plusieurs réglages.
- Un achat dont l'issue manque compte comme perdu ; un tour annulé compte zéro.
"""

from __future__ import annotations

import random

import pytest


def _bet(
    start: int, price: float = 0.5, who: str = "llm", settings: str = "r1", model: str = "m"
) -> list[dict]:
    fee, contracts = 0.18, 5 / price
    return [
        {
            "type": "decision",
            "round": start,
            "settings": settings,
            "model": model,
            "market": 0.5,
            "fair": 0.5,
            "llm": {"p_up": 0.55, "cost_usd": 0.02},
        },
        {
            "type": "bet",
            "round": start,
            "who": who,
            "side": "up",
            "price": price,
            "contracts": contracts,
            "stake": 5.0,
            "fee": fee,
        },
    ]


def _run(ledger, outcomes: list[str | None], first: int = 900, **kwargs) -> None:
    for k, outcome in enumerate(outcomes):
        for event in _bet(first + 900 * k, **kwargs):
            ledger.append(event)
        if outcome:
            ledger.append({"type": "outcome", "round": first + 900 * k, "outcome": outcome})


# --- grand livre ------------------------------------------------------------------------------------


def test_relecture_apres_coupure(tmp_path):
    from brotrading.updown.ledger import Ledger

    ledger = Ledger(tmp_path / "paper.jsonl")
    _run(ledger, ["up", "down"])
    with ledger.path.open("a", encoding="utf-8") as handle:
        handle.write('{"type": "outcome", "rou')
    again = Ledger(ledger.path)
    assert set(again.rounds) == {900, 1800} and again.rounds[900].outcome == "up" and again.damaged == 1
    again.append({"type": "outcome", "round": 1800, "outcome": "down"})
    assert Ledger(ledger.path).damaged == 1, "la ligne coupée n'avale pas la suivante"


def test_un_tour_decide_le_reste_apres_redemarrage(tmp_path):
    from brotrading.updown.ledger import Ledger

    ledger = Ledger(tmp_path / "p.jsonl")
    ledger.append(_bet(900)[0])
    assert Ledger(ledger.path).decided(900) and not Ledger(ledger.path).decided(1800)


def test_gain_perte_annulation(tmp_path):
    from brotrading.updown.ledger import Ledger

    ledger = Ledger(tmp_path / "p.jsonl")
    _run(ledger, ["up", "down", "annulé", None])
    pnl = [ledger.rounds[900 * k].bets["llm"].pnl(ledger.rounds[900 * k].outcome) for k in (1, 2, 3, 4)]
    assert pnl[:3] == [pytest.approx(10 - 5 - 0.18), pytest.approx(-5.18), 0.0] and pnl[3] is None
    assert ledger.unsettled() == [3600]


def test_ordre_sans_suite_compte_comme_un_achat(tmp_path):
    """Une panne entre l'envoi et le remplissage ne doit pas effacer un pari."""
    from brotrading.updown.ledger import Ledger

    ledger = Ledger(tmp_path / "p.jsonl")
    decision, bet = _bet(900)
    ledger.append(decision)
    ledger.append({**bet, "type": "order"})
    assert Ledger(ledger.path).unsettled() == [900]
    ledger.append({"type": "miss", "round": 900, "who": "llm", "reason": "rejeté"})
    assert not Ledger(ledger.path).rounds[900].bets


def test_ligne_a_moitie_ecrite_n_abime_pas_la_suivante(tmp_path, monkeypatch):
    """U-O29 : disque plein au milieu d'une ligne, puis place retrouvée."""
    import os

    from brotrading.updown.ledger import Ledger, LedgerError

    ledger = Ledger(tmp_path / "p.jsonl")

    def full(_fd):
        with ledger.path.open("r+b") as handle:
            handle.truncate(20)
        raise OSError(28, "disque plein")

    with monkeypatch.context() as patched:
        patched.setattr(os, "fsync", full)
        with pytest.raises(LedgerError):
            ledger.append(_bet(900)[0])
    ledger.append(_bet(1800)[0])
    again = Ledger(ledger.path)
    assert again.decided(1800) and again.damaged == 1


def test_disque_en_panne_leve_une_erreur(tmp_path):
    from brotrading.updown.ledger import Ledger, LedgerError

    (tmp_path / "p.jsonl").mkdir()
    with pytest.raises(LedgerError):
        Ledger(tmp_path / "p.jsonl").append({"type": "outcome", "round": 1, "outcome": "up"})


# --- porte ------------------------------------------------------------------------------------------


def _returns(rng: random.Random, n: int, p_win: float, price: float = 0.52) -> list[float]:
    return [1 / price - 1 if rng.random() < p_win else -1.0 for _ in range(n)]


def test_sans_avantage_moins_de_5_pour_cent_de_feux_verts():
    from brotrading.updown.proof import capital, threshold

    rng = random.Random(1)
    wrong = sum(max(capital(_returns(rng, 1200, 0.52))) >= threshold(1) for _ in range(300))
    assert wrong / 300 <= 0.05


def test_dix_reglages_sans_avantage_restent_sous_5_pour_cent():
    from brotrading.updown.proof import capital, threshold

    rng = random.Random(2)
    wrong = sum(
        any(max(capital(_returns(rng, 500, 0.52))) >= threshold(k) for k in range(1, 11)) for _ in range(100)
    )
    assert wrong <= 7, "5 % attendus au plus, marge de hasard comprise"
    assert sum(1 / threshold(k) for k in range(1, 5000)) <= 0.05


def test_un_vrai_avantage_ouvre_la_porte():
    from brotrading.updown.proof import capital, threshold

    rng = random.Random(3)
    assert sum(max(capital(_returns(rng, 2500, 0.58))) >= threshold(1) for _ in range(40)) >= 34


def test_porte_ouverte_seulement_avec_preuve_et_200_paris(tmp_path):
    from brotrading.updown.ledger import Ledger
    from brotrading.updown.proof import gate

    ledger = Ledger(tmp_path / "p.jsonl", sync=False)
    _run(ledger, (["up"] * 7 + ["down"] * 3) * 19)
    assert not gate(ledger, "r1").open and "190" in gate(ledger, "r1").reason
    _run(ledger, (["up"] * 7 + ["down"] * 3) * 6, first=900 * 1000)
    found = gate(ledger, "r1")
    assert found.open and found.model == "m" and found.bets == 250


def test_un_autre_reglage_ou_un_autre_modele_repart_de_zero(tmp_path):
    from brotrading.updown.ledger import Ledger
    from brotrading.updown.proof import gate

    ledger = Ledger(tmp_path / "p.jsonl", sync=False)
    _run(ledger, (["up"] * 7 + ["down"] * 3) * 30)
    assert gate(ledger, "r1").open and not gate(ledger, "r2").open
    _run(ledger, ["up"], first=900 * 5000, model="m2")
    after = gate(ledger, "r1")
    assert not after.open and after.bets == 1 and after.trial == 2, "le modèle servi a changé"


def test_paris_sans_issue_comptes_perdus(tmp_path):
    """U-O02 : des pertes qui disparaissent ouvraient la porte à tort."""
    from brotrading.updown.ledger import Ledger
    from brotrading.updown.proof import gate

    ledger = Ledger(tmp_path / "p.jsonl", sync=False)
    _run(ledger, (["up"] * 5 + [None] * 5) * 40)
    found = gate(ledger, "r1")
    assert not found.open and found.bets == 400 and found.net < 0


def test_rapport_compare_le_llm_au_marche(tmp_path):
    from brotrading.updown.ledger import Ledger
    from brotrading.updown.proof import report

    ledger = Ledger(tmp_path / "p.jsonl", sync=False)
    _run(ledger, ["up"] * 60 + ["down"] * 40)
    _run(ledger, ["up"] * 3, first=900 * 900, who="valeur")
    text = report(ledger, "r1")
    for piece in ("llm", "valeur", "100 paris", "Brier", "coût du LLM", "2,06 $", "porte"):
        assert piece in text, piece


def test_rapport_vide_dit_quoi_faire(tmp_path):
    from brotrading.updown.ledger import Ledger
    from brotrading.updown.proof import report

    assert "aucun tour" in report(Ledger(tmp_path / "p.jsonl"), "r1")
