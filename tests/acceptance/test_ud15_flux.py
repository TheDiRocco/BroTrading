"""UD-15 : à chaque tour, les flux d'achat et de vente de SOL chez Jupiter sont enregistrés, pour étude.

- Une lecture par tour, toujours **avant** la décision : arrivée après, elle est jetée. Une étude ne peut donc
  pas profiter d'une information que le bot n'aurait pas eue.
- Claude ne les voit pas, et ni la règle, ni la consigne, ni l'empreinte des réglages ne changent : la preuve
  en cours n'est pas remise à zéro.
- Une panne (Jupiter, réponse, disque) ne change ni la décision, ni le pari, ni la lecture du carnet.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import sys
import time
from pathlib import Path

import httpx
import pytest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "updown"
sys.path.insert(0, str(FIXTURES))

import flux_double as flux  # noqa: E402
from updown_double import read_journal  # noqa: E402

AZURE_KEY, JUPITER_KEY = ("cle-" + os.urandom(12).hex() for _ in range(2))
CONFIG = """\
strategy: updown
strategies:
  updown: {enter_before_secs: 480}
risk:
  max_order_usd: 5
venues:
  jupiter_predict:
    enabled: true
    series: [sol-15m]
    poll_secs: 0.2
    max_requests_per_sec: 50
llm:
  resource: ma-ressource
  deployment: mon-claude
"""


class Essai:
    def __init__(self, result, home: Path, journal: list[dict]) -> None:
        self.code, self.text = result.code, result.text
        self.flux_path = home / "updown" / "flux.jsonl"
        self.flux = self._lines(self.flux_path)
        self.events = self._lines(home / "updown" / "paper.jsonl")
        self.killed = (home / "KILL").exists()
        self.read = [e for e in journal if e["path"].startswith("/tokens/")]
        self.asked = [e["body"] for e in journal if e["host"].endswith("azure.com")]

    @staticmethod
    def _lines(path: Path) -> list[dict]:
        return [json.loads(line) for line in path.read_text("utf-8").splitlines()] if path.is_file() else []

    def of(self, kind: str) -> list[dict]:
        return [e for e in self.events if e["type"] == kind]

    @property
    def played(self) -> list[tuple]:
        """Ce que le bot a décidé et acheté, sans les heures ni les numéros de tour."""
        decision, bets = self.of("decision")[0], [b for b in self.of("bet") if b["who"] == "llm"]
        choice = decision["choices"]["llm"]
        return [(choice["side"], choice["price"], choice["max_price"], decision["problem"])] + [
            (b["side"], b["price"], b["contracts"], b["fee"]) for b in bets
        ]


@pytest.fixture
def essai(bro_home, run_py, tmp_path):
    def _run(plan: dict | None = None, duration: int = 9, speed: float = 30.0, **env: str) -> Essai:
        (tmp_path / "c.yaml").write_text(CONFIG, encoding="utf-8")
        journal = tmp_path / "journal.jsonl"
        journal.unlink(missing_ok=True)
        script = (
            f"import sys\nsys.path.insert(0, {str(FIXTURES)!r})\nfrom flux_double import install\n"
            f"install({str(journal)!r}, { {'llm': 0.60, **(plan or {})}!r}, {speed})\n"
            "from brotrading.cli import main\n"
            f"sys.exit(main(['run', '--config', 'c.yaml', '--duration', '{duration}']))\n"
        )
        result = run_py(script, env={"BROTRADING_AZURE_FOUNDRY_API_KEY": AZURE_KEY, **env}, timeout=110)
        found = Essai(result, bro_home, read_journal(journal))
        assert found.code == 0 and found.of("decision"), found.text
        return found

    return _run


NORMAL = [("up", 0.50, 0.522, None), ("up", 0.50, 10.0, 0.18)]


# --- ce qui est enregistré ------------------------------------------------------------------------------


def test_une_lecture_par_tour_avant_la_decision(essai):
    found = essai({"outcomes": ["up", "down"]}, duration=23, speed=60.0)
    decided = {e["round"]: e["at"] for e in found.of("decision")}
    assert len(decided) >= 2 and [line["round"] for line in found.flux] == sorted(decided), found.text
    assert len(found.read) == len(found.flux), "une seule requête par tour"
    assert all(e["query"] == {"query": flux.MINT} and e["path"] == "/tokens/v2/search" for e in found.read)
    for line in found.flux:
        assert line["round"] < line["at"] < line["round"] + 120 <= decided[line["round"]]
        assert line["price"] == 60.52 and line["updated_at"] == "2026-12-24T12:13:20.169938507Z"
        assert set(line["stats"]) == set(flux.PERIODES)
        recent = line["stats"]["5m"]
        assert (recent["buyVolume"], recent["sellVolume"]) == (flux.ACHATS, flux.VENTES)
        assert recent["numNetBuyers"] == flux.ACHETEURS and recent["buyOrganicVolume"] == 19424.92


def test_une_lecture_arrivee_apres_la_decision_est_jetee(essai):
    found = essai({"flux": 130})
    assert found.read and not found.flux, "une étude y lirait une information venue trop tard"
    assert found.played == NORMAL and "trop tard" in found.text


def test_la_cle_jupiter_sert_si_elle_existe_et_ne_s_ecrit_nulle_part(essai):
    found = essai(BROTRADING_JUPITER_API_KEY=JUPITER_KEY)
    assert found.flux and found.read[0]["key"] == JUPITER_KEY, "le quota de la clé, pas celui sans clé"
    assert JUPITER_KEY not in found.text + found.flux_path.read_text("utf-8")


# --- ce qui ne change pas -------------------------------------------------------------------------------


def test_claude_ne_voit_pas_les_flux(essai):
    found = essai()
    assert found.flux and found.asked
    sent = json.dumps(found.asked) + json.dumps([e["snapshot"] for e in found.of("decision")])
    for trace in ("buyVolume", "numNetBuyers", "Organic", str(flux.ACHATS), str(flux.ACHETEURS)):
        assert trace not in sent
    assert found.played == NORMAL


def test_la_preuve_en_cours_n_est_pas_remise_a_zero():
    from brotrading.strategies.builtin.updown import UpDownParams, settings_key

    # Empreintes relevées sur `32e31d2`, avant l'enregistrement des flux.
    assert settings_key(UpDownParams(), "") == "06a6064d2792"
    assert settings_key(UpDownParams(), "FoundryClaude(ma-ressource, mon-claude)") == "1749612ff355"


@pytest.mark.parametrize("panne", ["503", "429", "charabia", "autre", "coupure", "corrompue"])
def test_flux_en_panne_le_bot_joue_pareil(essai, panne):
    found = essai({"flux": panne})
    assert len(found.read) == 1 and not found.flux, "un seul essai : le débit reste au carnet"
    assert found.played == NORMAL and not found.killed
    assert "flux de SOL non enregistrés" in found.text and "tour abandonné" not in found.text
    assert "cotation Jupiter Prediction indisponible" not in found.text, "le carnet, lui, va bien"


def test_disque_en_panne_le_bot_joue_pareil(essai, bro_home):
    (bro_home / "updown" / "flux.jsonl").mkdir(parents=True)
    found = essai()
    assert found.read and found.played == NORMAL and not found.killed
    assert "flux de SOL non enregistrés" in found.text and "tour abandonné" not in found.text


# --- client HTTP ----------------------------------------------------------------------------------------


def _client(monkeypatch, status: int, headers: dict | None = None, rate: float = 50):
    from brotrading import net
    from brotrading.venues.jupiter_predict.http import PredictHttp

    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path.startswith("/tokens/"):
            return httpx.Response(status, json=[flux.jeton()], headers=headers or {})
        return httpx.Response(200, json={"yes_dollars": [], "no_dollars": []})

    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(handler))
    return PredictHttp(None, max_requests_per_sec=rate), seen


@pytest.mark.parametrize("status, headers", [(503, {}), (429, {"Retry-After": "60"})])
def test_une_panne_des_flux_ne_retient_jamais_le_carnet(monkeypatch, status, headers):
    """Même un quota dépassé : si le carnet est concerné, sa propre lecture le dira."""
    from brotrading.venues.jupiter.http import JupiterError

    http, seen = _client(monkeypatch, status, headers)

    async def scenario() -> float:
        with pytest.raises(JupiterError, match=str(status)):
            await http.token(flux.MINT)
        started = time.monotonic()
        await http.orderbook("POLY-1-0")
        await http.aclose()
        return time.monotonic() - started

    waited = asyncio.run(scenario())
    assert seen == ["/tokens/v2/search", "/prediction/v1/orderbook/POLY-1-0"]
    assert waited < 0.4


def test_les_flux_respectent_le_debit_commun(monkeypatch):
    http, seen = _client(monkeypatch, 200, rate=2)

    async def scenario() -> float:
        await http.orderbook("POLY-1-0")
        started = time.monotonic()
        assert (await http.token(flux.MINT))["id"] == flux.MINT
        await http.aclose()
        return time.monotonic() - started

    assert asyncio.run(scenario()) >= 0.4 and len(seen) == 2


# --- lecture stricte ------------------------------------------------------------------------------------


def test_lecture_garde_les_nombres_connus_et_eux_seuls():
    from brotrading.updown.flow import read_flow

    stats = {"buyVolume": 5, "sellVolume": 3.5, "numBuys": True, "numSells": math.nan, "numTraders": "12",
             "priceChange": -0.2, "inconnu": 1, "volumeChange": None}  # fmt: skip
    found = read_flow(flux.jeton(stats5m=stats, stats1h="?", updatedAt=["x"], usdPrice="cher"))
    assert found["stats"]["5m"] == {"buyVolume": 5, "sellVolume": 3.5, "priceChange": -0.2}
    assert set(found["stats"]) == {"5m", "6h", "24h"} and found["price"] is None
    assert found["updated_at"] is None and "name" not in found


@pytest.mark.parametrize(
    "token",
    [
        None,
        [],
        {},
        flux.jeton(id="autre"),
        flux.jeton(stats5m=None),
        flux.jeton(stats5m={"buyVolume": 5}),
        flux.jeton(stats5m={"buyVolume": -1, "sellVolume": 3}),
        flux.jeton(stats5m={"buyVolume": math.inf, "sellVolume": 3}),
    ],
)
def test_lecture_refuse_ce_qui_n_a_pas_les_volumes_de_sol(token):
    from brotrading.updown.flow import read_flow

    assert read_flow(token) is None


def test_une_coupure_en_pleine_ecriture_ne_perd_que_sa_ligne(tmp_path):
    from brotrading.updown.flow import flow_path, read_flow, recorded, save_flow

    path, flow = flow_path(tmp_path), read_flow(flux.jeton())
    save_flow(path, 900, 1000.04, flow)
    with path.open("a", encoding="utf-8") as handle:
        handle.write('{"round":1800,"at":19')  # le PC s'éteint ici
    save_flow(path, 2700, 2800.0, flow)
    assert recorded(path, [900, 1800, 2700, 3600]) == 2
    first = json.loads(path.read_text("utf-8").splitlines()[0])
    assert first["round"] == 900 and first["at"] == 1000.0 and first["stats"] == flow["stats"]


# --- rapport --------------------------------------------------------------------------------------------


def test_le_rapport_dit_combien_de_tours_ont_leurs_flux(bro_home, cli, tmp_path):
    (tmp_path / "c.yaml").write_text(CONFIG, encoding="utf-8")
    folder = bro_home / "updown"
    folder.mkdir(parents=True)
    rounds = [1798110000 + 900 * k for k in range(3)]
    decisions = [{"type": "decision", "round": r, "llm": {}, "settings": "x"} for r in rounds]
    (folder / "paper.jsonl").write_text("".join(json.dumps(d) + "\n" for d in decisions), "utf-8")
    assert "flux" not in cli("updown", "report", "--config", str(tmp_path / "c.yaml")).out
    lines = [json.dumps({"round": r}) for r in (rounds[0], rounds[0], rounds[1], 900)] + ["coupée {", "[]"]
    (folder / "flux.jsonl").write_text("\n".join(lines), "utf-8")
    result = cli("updown", "report", "--config", str(tmp_path / "c.yaml"))
    assert result.code == 0 and "flux de SOL enregistrés pour 2 tours sur 3" in result.out, result.text
