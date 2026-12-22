"""UD-05 : la règle de décision, fonctions pures.

Le LLM corrige le prix du marché de 6 points au plus ; on n'achète que si l'avantage reste positif après
le prix demandé, les frais (arrondis au cent supérieur) et la marge ; sinon on s'abstient.
"""

from __future__ import annotations

import pytest


def _rule(**changes):
    from brotrading.updown.decision import Rule

    return Rule(**{"stake_usd": 5.0, "max_shift": 0.06, "margin": 0.01, "fee_rate": 0.07, **changes})


@pytest.mark.parametrize(
    "contracts, price, rate, expected",
    [
        (100, 0.25, 0.07, 1.32),
        (100, 0.40, 0.07, 1.68),
        (1, 0.01, 0.07, 0.01),
        (100, 0.10, 0.07, 0.63),
        (10, 0.50, 0.07, 0.18),
        (10, 0.50, 0.0, 0.0),
    ],
)
def test_frais_de_la_grille_jupiter(contracts, price, rate, expected):
    """Valeurs du tableau de developers.jup.ag/docs/prediction (22 décembre 2026)."""
    from brotrading.updown.decision import fee_usd

    assert fee_usd(contracts, price, rate) == pytest.approx(expected)


def test_le_llm_est_borne():
    from brotrading.updown.decision import blend

    assert blend(0.50, 0.99, 0.06) == pytest.approx(0.56)
    assert blend(0.50, 0.01, 0.06) == pytest.approx(0.44)
    assert blend(0.50, 0.53, 0.06) == pytest.approx(0.53)
    assert blend(0.97, 1.0, 0.06) <= 0.99


def test_avantage_insuffisant_abstention():
    choice = _rule().choose(p_up=0.54, ask_up=0.52, ask_down=0.50)
    assert choice.side is None and choice.edge < 0 and "avantage" in choice.reason


def test_avantage_net_positif_achat_du_bon_cote():
    choice = _rule().choose(p_up=0.60, ask_up=0.52, ask_down=0.50)
    # 0,60 − 0,52 − frais (0,17 USD pour 9,6 contrats) − 1 point de marge
    assert choice.side == "up" and choice.price == 0.52
    assert choice.edge == pytest.approx(0.60 - 0.52 - 0.17 / (5 / 0.52) - 0.01, abs=2e-3)
    down = _rule().choose(p_up=0.40, ask_up=0.52, ask_down=0.50)
    assert down.side == "down" and down.edge == pytest.approx(0.60 - 0.50 - 0.18 / 10 - 0.01, abs=2e-3)


def test_prix_maximal_annule_juste_l_avantage():
    rule = _rule()
    choice = rule.choose(p_up=0.60, ask_up=0.52, ask_down=0.50)
    assert choice.max_price > choice.price
    assert rule.choose(0.60, choice.max_price, 0.99).side == "up"
    assert rule.choose(0.60, round(choice.max_price + 0.002, 3), 0.99).side is None


@pytest.mark.parametrize("ask_up, ask_down", [(None, None), (0.0, 1.0), (float("nan"), 0.5), (0.97, 0.04)])
def test_prix_absents_ou_extremes_refuses(ask_up, ask_down):
    assert _rule().choose(p_up=0.5, ask_up=ask_up, ask_down=ask_down).side is None


@pytest.mark.parametrize("p", [None, float("nan"), -0.1, 1.2])
def test_probabilite_invalide_refusee(p):
    assert _rule().choose(p_up=p, ask_up=0.5, ask_down=0.5).side is None


def test_retour_a_la_moyenne():
    from brotrading.updown.decision import reversal

    assert reversal(1.4) == "down" and reversal(-1.4) == "up"
    assert reversal(0.8) is None and reversal(None) is None
