"""UD-08 : la stratégie `updown` en argent réel, contre des doublures.

- Le lancement est refusé sans preuve d'avantage, ou après une perte cumulée de 15 mises.
- L'ordre porte un prix maximal et une échéance, recontrôlés avant la signature puis avant l'envoi.
- Un ordre en attente est suivi jusqu'à la fin du tour, sans poser le kill switch.
- Un pari perdu compte dans la limite de perte du jour (U-O01).
Aucun ordre réel : clé de wallet jetable, transactions construites et signées localement.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest
from solders.keypair import Keypair

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "updown"
sys.path.insert(0, str(FIXTURES))

from updown_double import read_journal  # noqa: E402

CONFIG = """\
mode: live
strategy: updown
strategies:
  updown: {{{params}}}
risk:
  max_order_usd: 5
  max_daily_loss_usd: {loss}
venues:
  jupiter_predict:
    enabled: true
    series: [sol-15m]
    poll_secs: 0.2
    max_requests_per_sec: 50
    rpc_url: https://rpc.doublure.test
    fill_timeout_secs: 1
llm:
  resource: ma-ressource
  deployment: mon-claude
"""


class Reel:
    def __init__(self, result, home: Path, journal: Path, wallet: str) -> None:
        self.code, self.text, self.home, self.wallet = result.code, result.text, home, wallet
        self.data = read_journal(journal)
        self.trades = read_journal(Path(str(journal) + ".ordres"))
        path = home / "updown" / "live.jsonl"
        self.events = [json.loads(x) for x in path.read_text("utf-8").splitlines()] if path.exists() else []
        self.killed = (home / "KILL").exists()

    def kind(self, kind: str) -> list[dict]:
        return [e for e in self.trades if e.get("kind") == kind]

    def of(self, kind: str) -> list[dict]:
        return [e for e in self.events if e["type"] == kind]


@pytest.fixture
def reel(bro_home, run_py, tmp_path):
    def _run(
        plan: dict,
        trades: dict | None = None,
        duration: int = 13,
        params: str = "require_proof: false, max_bets_per_day: 1",
        loss: float = 25,
    ):
        (tmp_path / "c.yaml").write_text(CONFIG.format(params=params, loss=loss), encoding="utf-8")
        journal, wallet = tmp_path / "journal.jsonl", Keypair()
        for old in tmp_path.glob("journal.jsonl*"):
            old.unlink()
        script = (
            f"import sys\nsys.path.insert(0, {str(FIXTURES)!r})\n"
            "from updown_live_double import install_live\n"
            f"install_live({str(journal)!r}, {plan!r}, {trades or {}!r})\n"
            "from brotrading.cli import main\n"
            f"sys.exit(main(['run', '--config', 'c.yaml', '--live', '--duration', '{duration}']))\n"
        )
        env = {
            "BROTRADING_SOLANA_PRIVATE_KEY": str(wallet),
            "BROTRADING_JUPITER_API_KEY": "jup-doublure-" + os.urandom(12).hex(),
            "BROTRADING_AZURE_FOUNDRY_API_KEY": "az-doublure-" + os.urandom(12).hex(),
            "BROTRADING_I_UNDERSTAND_LIVE": "yes",
        }
        result = run_py(script, env=env, timeout=110)
        for value in list(env.values())[:3]:
            assert value not in result.text
        return Reel(result, bro_home, journal, str(wallet.pubkey()))

    return _run


def _proof(home: Path, model: str = "claude-doublure", params: dict | None = None) -> None:
    """Un grand livre papier gagnant : 300 paris, 7 gagnés sur 10."""
    from brotrading.strategies.builtin.updown import UpDownParams, settings_key
    from brotrading.updown.ledger import Ledger

    ledger = Ledger(home / "updown" / "paper.jsonl", sync=False)
    settings = settings_key(UpDownParams(**(params or {})), "mon-claude/medium")
    for k in range(1, 301):
        start = 900 * k
        ledger.append({"type": "decision", "round": start, "settings": settings, "model": model,
                       "market": 0.5, "fair": 0.5, "llm": {"p_up": 0.6}})  # fmt: skip
        ledger.append({"type": "bet", "round": start, "who": "llm", "side": "up", "price": 0.5,
                       "contracts": 10, "stake": 5, "fee": 0.18})  # fmt: skip
        ledger.append({"type": "outcome", "round": start, "outcome": "up" if k % 10 < 7 else "down"})


# --- porte ------------------------------------------------------------------------------------------


def test_sans_preuve_le_reel_est_refuse_avant_toute_connexion(reel):
    found = reel({"llm": 0.60}, params="", duration=5)
    assert found.code == 2 and "mode réel refusé" in found.text and "aucun pari papier" in found.text
    assert not found.data and not found.trades


def test_avec_preuve_le_reel_part(reel, bro_home):
    _proof(bro_home)
    found = reel({"llm": 0.60, "outcomes": ["up"]}, params="max_bets_per_day: 1")
    assert found.code == 0 and len(found.kind("execute")) == 1, found.text


def test_un_autre_modele_que_celui_de_la_preuve_ne_mise_pas(reel, bro_home):
    _proof(bro_home, model="un-autre-modele")
    found = reel({"llm": 0.60}, params="")
    assert found.of("decision") and not found.kind("create_order") and "celui de la preuve" in found.text


def test_quinze_mises_perdues_arret_definitif(reel, bro_home):
    from brotrading.updown.ledger import Ledger

    ledger = Ledger(bro_home / "updown" / "live.jsonl")
    for k in range(1, 16):
        ledger.append({"type": "decision", "round": 900 * k, "settings": "x", "model": "m", "llm": {}})
        ledger.append({"type": "bet", "round": 900 * k, "who": "llm", "side": "up", "price": 0.5,
                       "contracts": 10, "stake": 5, "fee": 0.1})  # fmt: skip
        ledger.append({"type": "outcome", "round": 900 * k, "outcome": "down"})
    found = reel({"llm": 0.60}, duration=5)
    assert found.code == 2 and "arrêt définitif" in found.text and not found.trades


# --- ordre ------------------------------------------------------------------------------------------


def test_achat_reel_un_seul_envoi_et_montants_reels(reel):
    found = reel({"llm": 0.60, "outcomes": ["up"]})
    assert found.code == 0 and "ARGENT RÉEL SANS PREUVE" in found.text, found.text
    assert len(found.kind("create_order")) == 1 and len(found.kind("execute")) == 1
    bet = found.of("bet")
    mine = next(b for b in bet if b["who"] == "llm")
    assert mine["price"] == pytest.approx(0.50) and mine["fee"] == pytest.approx(0.05)
    assert mine["stake"] == pytest.approx(4.95, abs=0.01) and not found.killed


def test_plafond_au_dessus_du_prix_maximal_rien_n_est_signe(reel):
    found = reel({"llm": 0.60}, {"orders": ["price:600000"]}, duration=9)
    assert found.kind("create_order") and not found.kind("execute") and "prix maximal" in found.text
    assert [e["reason"] for e in found.of("miss") if e["who"] == "llm"] and not found.killed


def test_plafond_sous_le_prix_maximal_accepte_malgre_max_slippage(reel):
    """+ 1,5 centime : trois fois `max_slippage_bps`, mais l'avantage net reste positif."""
    found = reel({"llm": 0.60}, {"orders": ["price:515000"]})
    assert len(found.kind("execute")) == 1, found.text


def test_echeance_passee_pendant_la_preparation_rien_ne_part(reel):
    found = reel({"llm": 0.60, "orders_delay": 150}, duration=10)
    assert found.kind("create_order") and not found.kind("execute") and "échéance" in found.text
    assert not found.killed


def test_ordre_en_attente_suivi_jusqu_a_la_fin_du_tour(reel):
    """`fill_timeout_secs` vaut 1 s : avant, l'ordre devenait « statut inconnu » et tout s'arrêtait."""
    found = reel({"llm": 0.60, "outcomes": ["up"]}, {"fill_after": 3}, duration=14)
    assert not found.killed and [b for b in found.of("bet") if b["who"] == "llm"], found.text


# --- pertes -----------------------------------------------------------------------------------------


def test_un_pari_perdu_compte_dans_la_limite_du_jour(reel):
    found = reel({"llm": 0.60, "outcomes": ["down"]}, duration=16, loss=4, params="require_proof: false")
    assert len(found.kind("execute")) == 1, "le second achat est refusé"
    assert "DAILY_LOSS" in found.text and not found.killed
    day = next((found.home / "pnl").glob("20*.json"))
    assert json.loads(day.read_text("utf-8"))["realized_usd"] == pytest.approx(-5.0, abs=0.02)
    assert json.loads((found.home / "pnl" / "positions.json").read_text("utf-8")) == {}, "position soldée"


def test_perte_reglee_apres_un_redemarrage(reel):
    first = reel({"llm": 0.60, "outcomes": ["down"]}, duration=5)
    assert len(first.kind("execute")) == 1 and not first.of("outcome")
    second = reel({"llm": 0.49, "outcomes": ["down"]}, duration=14)
    assert second.of("outcome") and not second.kind("execute")
    assert json.loads((second.home / "pnl" / "positions.json").read_text("utf-8")) == {}


@pytest.mark.parametrize("tags", [["max_price=abc"], ["max_price=1.5"], ["max_price=nan"], ["expires=hier"]])
def test_limite_illisible_refuse_l_ordre(tags):
    from brotrading.venues.jupiter_predict.execution import Refused, order_limits

    with pytest.raises(Refused):
        order_limits(tags)


def test_limites_lues_sur_l_ordre():
    from brotrading.venues.jupiter_predict.execution import order_limits

    assert order_limits(None) == (None, None) and order_limits(["autre"]) == (None, None)
    price, expires = order_limits(["max_price=0.55", "expires=1797968040.0"])
    assert float(price) == 0.55 and expires == 1_797_968_040.0
