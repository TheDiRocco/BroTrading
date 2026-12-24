"""UD-07 : la stratégie `updown` joue des tours complets en papier, API doublées, horloge accélérée.

- Une décision par tour, écrite au grand livre avant l'ordre ; au plus un achat du LLM par tour.
- Le papier achète au prix demandé après le délai d'exécution ; au-delà du prix maximal, rien.
- Tout échec est une abstention : le bot continue, le kill switch n'est pas posé.
- Après un redémarrage, un tour déjà décidé n'est pas rejoué et les paris en attente sont réglés.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "updown"
sys.path.insert(0, str(FIXTURES))

from updown_double import read_journal  # noqa: E402

KEY = "cle-doublure-" + os.urandom(12).hex()
CONFIG = """\
strategy: updown
{strategies}
risk:
  max_order_usd: 5
venues:
  jupiter_predict:
    enabled: true
    series: [sol-15m]
    poll_secs: 0.2
    max_requests_per_sec: 50
llm:
  resource: {resource}
  deployment: mon-claude
"""


class Partie:
    def __init__(self, result, home: Path, journal: list[dict]) -> None:
        self.code, self.text, self.home, self.journal = result.code, result.text, home, journal
        path = home / "updown" / "paper.jsonl"
        lines = path.read_text("utf-8").splitlines() if path.exists() else []
        self.events = [json.loads(line) for line in lines]
        self.killed = (home / "KILL").exists()

    def of(self, kind: str, **match) -> list[dict]:
        return [e for e in self.events if e["type"] == kind and all(e.get(k) == v for k, v in match.items())]

    @property
    def orders(self) -> list[str]:
        return re.findall(r"ordre simulé : .*", self.text)

    @property
    def calls(self) -> list[dict]:
        return [e for e in self.journal if e["host"].endswith("azure.com")]


@pytest.fixture
def partie(bro_home, run_py, tmp_path):
    def _run(
        plan: dict, duration: int = 27, params: str = "", resource: str = "ma-ressource", speed: float = 90.0
    ):
        # Fenêtre d'entrée large (4 s réelles) : une machine de CI lente ne doit pas la manquer.
        strategies = f"strategies:\n  updown: {{{params or 'enter_before_secs: 480'}}}"
        (tmp_path / "c.yaml").write_text(
            CONFIG.format(strategies=strategies, resource=resource), encoding="utf-8"
        )
        journal = tmp_path / "journal.jsonl"
        journal.unlink(missing_ok=True)
        script = (
            f"import sys\nsys.path.insert(0, {str(FIXTURES)!r})\nfrom updown_double import install\n"
            f"install({str(journal)!r}, {plan!r}, {speed})\nfrom brotrading.cli import main\n"
            f"sys.exit(main(['run', '--config', 'c.yaml', '--duration', '{duration}']))\n"
        )
        result = run_py(script, env={"BROTRADING_AZURE_FOUNDRY_API_KEY": KEY}, timeout=110)
        found = Partie(result, bro_home, read_journal(journal))
        assert found.code == 0, found.text
        kept = "".join(p.read_text("utf-8", "replace") for p in bro_home.rglob("*") if p.is_file())
        assert KEY not in found.text and KEY not in kept, "la clé ne s'écrit nulle part"
        return found

    return _run


def test_deux_tours_joues_gagne_puis_perdu(partie):
    """Le LLM annonce 60 % : retenu 55 % (borne), acheté à 0,50 ; un tour gagné, un tour perdu."""
    found = partie({"llm": 0.60, "outcomes": ["up", "down"]})
    decisions, bets, outcomes = found.of("decision"), found.of("bet", who="llm"), found.of("outcome")
    assert len(decisions) >= 2 and len(bets) >= 2 and [o["outcome"] for o in outcomes[:2]] == ["up", "down"]
    first = decisions[0]
    assert first["market"] == pytest.approx(0.49) and first["llm"]["p_up"] == 0.60
    assert first["model"] == "claude-doublure" and first["llm"]["cost_usd"] == pytest.approx(0.018)
    assert first["choices"]["llm"]["side"] == "up" and first["snapshot"]["tour"]["ecoule_s"] >= 120
    order = [e["type"] for e in found.events if e["round"] == first["round"]]
    assert order.index("decision") < order.index("bet") < order.index("outcome")
    assert (bets[0]["side"], bets[0]["price"], bets[0]["fee"]) == ("up", 0.50, 0.18)
    assert len(found.orders) == len({b["round"] for b in found.of("bet", who="llm")}), "un ordre par tour"
    assert "-0-YES.JUPPRED" in found.orders[0]
    sent = found.calls[0]
    assert 120 <= sent["t"] <= 200 and sent["body"]["model"] == "mon-claude"
    assert (
        not found.killed and re.search(r"réglé.*gagné", found.text) and re.search(r"réglé.*perdu", found.text)
    )


def test_le_llm_suit_le_marche_abstention_et_temoins(partie):
    found = partie({"llm": 0.49, "outcomes": ["up"]}, duration=17)
    assert found.of("decision") and not found.orders and not found.of("bet", who="llm")
    assert found.of("outcome"), "l'issue est gardée même sans pari : elle sert à la calibration"
    assert "abstention" in found.text
    fair = found.of("decision")[0]["fair"]
    witness = found.of("bet", who="valeur")
    assert bool(witness) == (abs(fair - 0.49) > 0.05), "le témoin joue la même règle avec la juste valeur"


def test_acheter_down_prend_le_second_marche(partie):
    found = partie({"llm": 0.38, "outcomes": ["down"]}, duration=17)
    bet = found.of("bet", who="llm")[0]
    assert (
        bet["side"] == "down" and bet["price"] == pytest.approx(0.52) and "-1-YES.JUPPRED" in found.orders[0]
    )


# Le prix change 1 s réelle après la réponse du LLM, et l'achat vient 2 s réelles après la décision. Lié à la
# réponse et non à l'horloge, le changement tombe entre les deux même si les lectures durent (U-D14).
DELAI = {"duration": 16, "speed": 30.0, "params": "enter_before_secs: 480, paper_delay_secs: 60"}


def test_prix_parti_pendant_le_delai_rien_n_est_achete(partie):
    found = partie({"llm": 0.60, "book_after_llm": [30, 0.58, 0.60]}, **DELAI)
    assert found.of("decision")[0]["choices"]["llm"]["side"] == "up"
    assert not found.orders and found.of("miss", who="llm") and "non rempli" in found.text


def test_papier_achete_au_prix_d_apres_le_delai(partie):
    found = partie({"llm": 0.60, "book_after_llm": [30, 0.46, 0.48]}, **DELAI)
    assert found.of("decision")[0]["choices"]["llm"]["price"] == 0.50, "décidé avant le changement de prix"
    assert found.of("bet", who="llm")[0]["price"] == 0.48, "rempli au prix du moment"


@pytest.mark.parametrize(
    "answer, word",
    [
        ("timeout", "délai"),
        ("500", "HTTP 500"),
        ("refus", "refus"),
        ("charabia", "inexploitable"),
        (0.95, "aberrante"),
    ],
)
def test_reponse_ratee_abstention_sans_arret(partie, answer, word):
    found = partie({"llm": answer}, duration=8)
    assert word in found.text and not found.orders and not found.killed
    assert found.of("decision"), "le tour est consommé : aucun second appel"
    assert len(found.calls) == len(found.of("decision"))


def test_quatre_tours_muets_alertent(partie):
    found = partie({"llm": "500"}, duration=28, speed=200)
    assert re.search(r"4 tours de suite sans réponse", found.text) and not found.killed


def test_bourses_en_panne_abstention(partie):
    found = partie({"coinbase": "503", "llm": 0.60}, duration=8)
    assert "données" in found.text and not found.orders and not found.calls and not found.killed


def test_llm_en_retard_apres_la_fenetre(partie):
    found = partie({"llm": 0.60, "llm_delay": 200}, duration=8, params="enter_before_secs: 240")
    assert found.calls and not found.orders and "fenêtre" in found.text


def test_plafond_de_paris_par_jour(partie):
    found = partie({"llm": 0.60}, params="max_bets_per_day: 1, enter_before_secs: 480")
    assert len(found.of("decision")) >= 2 and len(found.orders) == 1 and "paris par jour" in found.text


def test_redemarrage_pas_de_second_ordre_et_paris_en_attente_regles(partie):
    first = partie({"llm": 0.60, "outcomes": ["up"]}, duration=6)
    assert len(first.orders) == 1 and not first.of("outcome")
    start = first.of("bet", who="llm")[0]["round"]
    # Un pari d'un lancement plus ancien, dont l'issue est publiée depuis.
    old = start - 2700
    path = first.home / "updown" / "paper.jsonl"
    kept = [{**e, "round": old} for e in first.events if e["round"] == start and e["type"] != "outcome"]
    kept[0]["markets"] = [f"POLY-{old // 900}-0", f"POLY-{old // 900}-1"]
    with path.open("a", encoding="utf-8") as handle:
        handle.writelines(json.dumps(e) + "\n" for e in kept)
    second = partie({"llm": 0.60, "outcomes": ["up"]}, duration=17)
    assert not [o for o in second.orders if f"POLY-{start // 900}-" in o], "tour déjà décidé"
    outcomes = {e["round"]: e["outcome"] for e in second.of("outcome")}
    assert outcomes[old] == "up" and outcomes[start] == "up"
    assert len(second.of("decision", round=start)) == 1


def test_vieille_issue_pas_encore_publiee_est_relue(partie, bro_home):
    """U-O27 : au redémarrage, la première lecture ne suffit pas toujours."""
    from brotrading.updown.ledger import Ledger

    old = (int(__import__("time").time()) // 900 + 96) * 900 - 1800
    ledger = Ledger(bro_home / "updown" / "paper.jsonl")
    markets = [f"POLY-{old // 900}-{side}" for side in (0, 1)]
    ledger.append({"type": "decision", "round": old, "markets": markets, "llm": {}})
    ledger.append({"type": "bet", "round": old, "who": "llm", "side": "up", "price": 0.5, "contracts": 10,
                   "stake": 5, "fee": 0.1})  # fmt: skip
    found = partie({"llm": 0.49, "outcomes": ["up"], "late": 3}, duration=8)
    assert found.of("outcome", round=old), found.text


def test_sans_llm_configure_le_bot_mesure_quand_meme(partie):
    found = partie({}, duration=10, resource="''")
    assert found.of("decision") and not found.orders and not found.calls and "llm.resource" in found.text
