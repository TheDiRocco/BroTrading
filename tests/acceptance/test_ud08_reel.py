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
        duration: int = 15,
        params: str = "require_proof: false, max_bets_per_day: 1",
        loss: float = 25,
    ):
        if "enter_before_secs" not in params:  # 4 s réelles : une machine de CI lente ne doit pas la manquer
            params = ", ".join(filter(None, (params, "enter_before_secs: 480")))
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
    settings = settings_key(UpDownParams(**(params or {"enter_before_secs": 480})), "mon-claude/medium")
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
    window = "require_proof: false, enter_before_secs: 240"
    found = reel({"llm": 0.60, "orders_delay": 150}, duration=8, params=window)
    assert found.kind("create_order") and not found.kind("execute") and "échéance" in found.text
    assert not found.killed


def test_ordre_en_attente_suivi_jusqu_a_la_fin_du_tour(reel):
    """`fill_timeout_secs` vaut 1 s : avant, l'ordre devenait « statut inconnu » et tout s'arrêtait."""
    found = reel({"llm": 0.60, "outcomes": ["up"]}, {"fill_after": 3}, duration=16)
    assert not found.killed and [b for b in found.of("bet") if b["who"] == "llm"], found.text


# --- pertes -----------------------------------------------------------------------------------------


def test_un_pari_perdu_compte_dans_la_limite_du_jour(reel):
    found = reel({"llm": 0.60, "outcomes": ["down"]}, duration=18, loss=4, params="require_proof: false")
    assert len(found.kind("execute")) == 1, "le second achat est refusé"
    assert "DAILY_LOSS" in found.text and not found.killed
    day = next((found.home / "pnl").glob("20*.json"))
    assert json.loads(day.read_text("utf-8"))["realized_usd"] == pytest.approx(-5.0, abs=0.02)
    assert json.loads((found.home / "pnl" / "positions.json").read_text("utf-8")) == {}, "position soldée"


def test_perte_reglee_apres_un_redemarrage(reel):
    first = reel({"llm": 0.60, "outcomes": ["down"]}, duration=6)
    assert len(first.kind("execute")) == 1 and not first.of("outcome")
    second = reel({"llm": 0.49, "outcomes": ["down"]}, duration=17)
    assert second.of("outcome") and not second.kind("execute")
    assert json.loads((second.home / "pnl" / "positions.json").read_text("utf-8")) == {}


@pytest.mark.parametrize(
    "tags", [["max_price=abc"], ["max_price=1.5"], ["max_price=nan"], ["expires=hier"], ["max_fee=-1"]]
)
def test_limite_illisible_refuse_l_ordre(tags):
    from brotrading.venues.jupiter_predict.execution import Refused, order_limits

    with pytest.raises(Refused):
        order_limits(tags)


def test_limites_lues_sur_l_ordre():
    from brotrading.venues.jupiter_predict.execution import order_limits

    empty = order_limits(None)
    assert empty == order_limits(["autre"]) and (empty.max_price, empty.expires, empty.max_fee) == (None,) * 3
    found = order_limits(["max_price=0.55", "expires=1797968040.0", "max_fee=0.19"])
    assert (float(found.max_price), found.expires, float(found.max_fee)) == (0.55, 1_797_968_040.0, 0.19)


# --- défauts trouvés à la relecture finale (U-O22 à U-O29) -------------------------------------------


def test_un_marche_illisible_ne_bloque_pas_les_autres_reglements(reel):
    """U-O22 : 404 durable sur le premier tour ; le second, perdu, doit être réglé."""
    found = reel(
        {"llm": 0.60, "outcomes": ["down"], "broken": [0]}, duration=26, params="require_proof: false"
    )
    settled = [e["round"] for e in found.of("outcome")]
    bets = sorted({b["round"] for b in found.of("bet") if b["who"] == "llm"})
    assert len(bets) >= 2 and settled == [bets[1]], found.text


def test_arret_demande_pendant_la_preparation_rien_ne_part(reel):
    """U-O23 : l'ordre se construisait encore pendant les dix secondes d'arrêt du nœud."""
    late = "require_proof: false, enter_before_secs: 720"
    found = reel({"llm": 0.60, "orders_delay": 360}, duration=4, params=late)
    assert found.kind("create_order") and not found.kind("execute"), found.text


def test_ordre_rempli_pendant_l_arret_garde_sa_trace(reel):
    """U-O23 : la stratégie arrêtée n'apprend pas le remplissage ; le lancement suivant doit s'en souvenir."""
    first = reel({"llm": 0.60}, {"fill_after": 5}, duration=4)
    assert len(first.kind("execute")) == 1
    assert (first.home / "inflight" / "jupiter_predict.json").exists(), first.text
    again = reel({"llm": 0.60}, duration=4)
    assert again.killed and not again.kind("create_order")


@pytest.mark.parametrize("plan, trades", [({"fee_bps": 2000}, {}), ({}, {"orders": ["price:0"]})])
def test_frais_excessifs_ou_plafond_nul_rien_n_est_signe(reel, plan, trades):
    """U-O25 : 1 $ de frais sur 5 $ ; prix plafond annoncé à 0."""
    found = reel({"llm": 0.60, **plan}, trades, duration=9)
    assert found.kind("create_order") and not found.kind("execute") and not found.killed, found.text


def test_garde_rejouee_avant_chaque_essai(monkeypatch):
    """U-O26 : un 429 fait patienter ; l'échéance est relue avant de renvoyer."""
    import asyncio

    import httpx

    import brotrading.net as net
    from brotrading.venues.jupiter_predict.execution import Refused
    from brotrading.venues.jupiter_predict.http import PredictHttp

    sent = []

    def answer(request):
        sent.append(request.url.path)
        return httpx.Response(429, headers={"Retry-After": "0"}, json={})

    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(answer))

    def guard():
        if sent:
            raise Refused("échéance de l'ordre passée")

    async def scenario():
        http = PredictHttp("cle", max_requests_per_sec=50)
        with pytest.raises(Refused):
            await http.execute("tx", {}, "id", guard)
        await http.aclose()

    asyncio.run(scenario())
    assert len(sent) == 1


def _bare(home: Path, start: int = 900):
    """La stratégie réelle sans nœud, avec un tour décidé et un ordre parti."""
    from nautilus_trader.model import StrategyId
    from nautilus_trader.trading import StrategyConfig

    from brotrading.risk import DailyPnl
    from brotrading.strategies.base import BroServices
    from brotrading.strategies.builtin.updown import UpDown, rule_of
    from brotrading.updown.decision import Choice
    from brotrading.updown.ledger import Ledger
    from brotrading.updown.rounds import Round, RoundBoard

    services = BroServices(mode="live", data_dir=home, pnl=DailyPnl(home, keep_positions=True))
    bot = UpDown(StrategyConfig(strategy_id=StrategyId("updown-001")), services=services)
    bot.rule, bot.board = rule_of(bot.params), RoundBoard()
    bot.ledger = Ledger(home / "updown" / "live.jsonl")
    bot.board.rounds[start] = Round(start, "POLY-1-0", "POLY-1-1")
    choice = Choice("up", 0.02, 0.50, 0.52)
    markets = ["POLY-1-0", "POLY-1-1"]
    bot.ledger.append({"type": "decision", "round": start, "markets": markets, "llm": {}})
    bot._ordered = {"POLY-1-0-YES.JUPPRED": (start, choice)}
    return bot


def _filled():
    from types import SimpleNamespace

    amounts = {"last_px": "0.5", "last_qty": "10", "commission": "0.05 USDC"}
    return SimpleNamespace(instrument_id="POLY-1-0-YES.JUPPRED", order_side="BUY", **amounts)


def test_rempli_apres_la_publication_de_l_issue(bro_home):
    """U-O24 : le remplissage arrive quand le tour est déjà réglé."""
    bot = _bare(bro_home)
    bot.board.outcomes[900] = "down"
    bot._settle()
    bot.on_order_filled(_filled())
    assert bot.position("POLY-1-0-YES.JUPPRED") == 0 and bot.pnl_today() == pytest.approx(-5.05)


def test_perte_reglee_le_lendemain_compte_dans_le_jour(bro_home):
    """U-O27 : achat hier, issue lue aujourd'hui."""
    bot = _bare(bro_home)
    bot.on_order_filled(_filled())
    path = bro_home / "pnl" / "positions.json"
    kept = json.loads(path.read_text("utf-8"))
    path.write_text(json.dumps({k: {**v, "day": "2020-01-01"} for k, v in kept.items()}), "utf-8")
    for day in (bro_home / "pnl").glob("20*.json"):
        day.unlink()
    again = _bare(bro_home)
    again.board.outcomes[900] = "down"
    again._settle()
    assert again.pnl_today() == pytest.approx(-5.0)


def _losses(home: Path, count: int, pending: int = 0, stake: float = 5) -> None:
    from brotrading.updown.ledger import Ledger

    ledger = Ledger(home / "updown" / "live.jsonl")
    for k in range(1, count + pending + 1):
        ledger.append({"type": "decision", "round": 900 * k, "settings": "x", "model": "m", "llm": {}})
        ledger.append({"type": "bet", "round": 900 * k, "who": "llm", "side": "up", "price": 0.5,
                       "contracts": 2 * stake, "stake": stake, "fee": 0.1})  # fmt: skip
        if k <= count:
            ledger.append({"type": "outcome", "round": 900 * k, "outcome": "down"})


@pytest.mark.parametrize(
    "stake, count, pending, refused", [(5, 15, 0, True), (6, 15, 0, True), (5, 14, 1, False)]
)
def test_arret_definitif_compte_en_mises_engagees(bro_home, tmp_path, stake, count, pending, refused):
    """U-O28 : changer la mise ne lève pas l'arrêt ; un pari en attente ne le déclenche pas."""
    from brotrading.config import load_config
    from brotrading.strategies.builtin.updown import UpDown, UpDownParams

    _losses(bro_home, count, pending)
    path = tmp_path / "c.yaml"
    text = CONFIG.format(params="", loss=25).replace("max_order_usd: 5", "max_order_usd: 9")
    path.write_text(text, "utf-8")
    params = UpDownParams(stake_usd=stake, require_proof=False)
    reason = UpDown.check_start("live", params, load_config(path), bro_home)
    assert (reason is not None and "arrêt définitif" in reason) is refused
