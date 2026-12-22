"""UD-01 : les tours SOL 15 min de Jupiter, trouvés et suivis pendant que le bot tourne.

- `venues.jupiter_predict.series: [sol-15m]` : aucun identifiant à déclarer, aucune clé en papier.
- Un tour = deux instruments, `<marché 0>-YES` (Up) et `<marché 1>-YES` (Down) ; ils naissent en route.
- Un seul carnet donne les deux côtés ; le prix publié sert vraiment le montant demandé.
- À la publication de l'issue, la position est réglée à 1 ou 0 ; un tour annulé n'est pas réglé.
- Pas de tour SOL, ou règle du marché changée : aucun instrument, un avertissement, jamais un autre marché.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "updown"
sys.path.insert(0, str(FIXTURES))

from updown_double import RULES, UpDownDouble, read_journal  # noqa: E402

BEGIN = 1_797_967_800


def _event(start: int = BEGIN, **changes) -> dict:
    market = {"openTime": start - 86_400, "closeTime": start + 900, "rulesPrimary": RULES, "status": "open"}
    event = {
        "beginAt": str(start),
        "metadata": {"slug": f"sol-updown-15m-{start}"},
        "markets": [
            {**market, "marketId": "POLY-7-0", "title": "Up"},
            {**market, "marketId": "POLY-7-1", "title": "Down"},
        ],
    }
    return {**event, **changes}


# --- lecture stricte des tours ----------------------------------------------------------------------


def test_un_tour_bien_forme_est_lu():
    from brotrading.updown.rounds import parse_rounds

    rounds, problems = parse_rounds([_event()], "sol-15m")
    assert not problems and len(rounds) == 1
    found = rounds[0]
    assert (found.start, found.end) == (BEGIN, BEGIN + 900)
    assert (
        found.instrument("up") == "POLY-7-0-YES.JUPPRED"
        and found.instrument("down") == "POLY-7-1-YES.JUPPRED"
    )


@pytest.mark.parametrize(
    "event",
    [
        _event(metadata={"slug": f"btc-updown-15m-{BEGIN}"}),
        _event(metadata={"slug": f"sol-updown-5m-{BEGIN}"}),
        _event(beginAt=str(BEGIN + 60)),
        _event(beginAt="bientôt"),
        _event(markets=[]),
        _event(markets=[{**m, "title": "Up"} for m in _event()["markets"]]),
        _event(markets=[{**m, "closeTime": BEGIN + 300} for m in _event()["markets"]]),
        _event(markets=[{**m, "marketId": "../ordre"} for m in _event()["markets"]]),
        {"n'importe": "quoi"},
    ],
)
def test_tout_autre_evenement_est_ecarte(event):
    from brotrading.updown.rounds import parse_rounds

    assert parse_rounds([event], "sol-15m")[0] == []


def test_regle_du_marche_changee_est_signalee_et_refusee():
    from brotrading.updown.rounds import parse_rounds

    markets = [
        {**m, "rulesPrimary": "Resolves to the last trade price on an exchange."} for m in _event()["markets"]
    ]
    rounds, problems = parse_rounds([_event(markets=markets)], "sol-15m")
    assert rounds == [] and "règle" in problems[0]


# --- carnet -----------------------------------------------------------------------------------------


def test_un_carnet_donne_les_deux_cotes_au_prix_vraiment_servi():
    from brotrading.updown.rounds import read_book

    book = {
        "yes_dollars": [["0.5000", 100], ["0.5200", 4], ["0.5300", 3]],
        "no_dollars": [["0.4000", 100], ["0.4400", 2], ["0.4500", 5]],
    }
    quotes = read_book(book, min_usd=5.0)
    assert (quotes.bid, quotes.ask) == (pytest.approx(0.53), pytest.approx(0.55))
    # Up : 5 contrats à 0,55 (2,75 USD), 2 à 0,56 (1,12), puis 0,60 : il faut aller à 0,60 pour 5 USD.
    assert quotes.ask_up == pytest.approx(0.60)
    # Down : 3 à 0,47 (1,41), 4 à 0,48 (1,92), puis 0,50.
    assert quotes.ask_down == pytest.approx(0.50)
    assert quotes.depth_up == pytest.approx(2.75 + 1.12 + 60)


@pytest.mark.parametrize(
    "book",
    [
        None,
        {},
        {"yes_dollars": [], "no_dollars": [["0.4", 5]]},
        {"yes_dollars": [["0.6", 50]], "no_dollars": [["0.5", 50]]},
        {"yes_dollars": [["x", 1]], "no_dollars": [["0.4", 5]]},
    ],
)
def test_carnet_vide_croise_ou_illisible_pas_de_prix(book):
    from brotrading.updown.rounds import read_book

    assert read_book(book, min_usd=5.0) is None


def test_carnet_trop_mince_pas_de_prix_d_achat():
    from brotrading.updown.rounds import read_book

    quotes = read_book({"yes_dollars": [["0.50", 100]], "no_dollars": [["0.48", 2]]}, min_usd=5.0)
    assert quotes.ask_up is None and quotes.ask_down == pytest.approx(0.50)


# --- configuration ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value, word", [("[btc-15m]", "sol-15m"), ("[sol-5m]", "sol-15m"), ("sol-15m", "liste")]
)
def test_seule_la_serie_sol_15m_est_permise(cli, bro_home, tmp_path, value, word):
    path = tmp_path / "c.yaml"
    path.write_text(
        f"strategy: demo\nvenues:\n  jupiter_predict:\n    enabled: true\n    series: {value}\n", "utf-8"
    )
    result = cli("config", "check", "--config", str(path))
    assert result.code == 2 and word in result.text


# --- le nœud, pour de vrai ----------------------------------------------------------------------------

JOUEUR = """\
from brotrading.strategies import BroStrategy


class Joueur(BroStrategy):
    name = "joueur"

    def on_start(self):
        self.board = self.services.rounds
        self.seen = {}
        self.every(0.05, "tour")

    def on_timer(self, name):
        import brotrading.updown.clock as clock
        now = clock.now()
        found = self.board.current(now)
        if found is None:
            return
        elapsed = now - found.start
        if found.start not in self.seen and elapsed > 60 and self.watch(found.instrument("up")):
            self.watch(found.instrument("down"))
            self.subscribe_close(found)
            self.seen[found.start] = "vu"
            print("TOUR", found.start, found.instrument("up"), flush=True)
        if self.seen.get(found.start) == "vu" and elapsed > 200 and self.last_price(found.instrument("up")):
            self.seen[found.start] = "acheté"
            print("ORDRE", self.buy_quote(found.instrument("up"), 5.0).ok, flush=True)

    def subscribe_close(self, found):
        from nautilus_trader.model import InstrumentId
        for side in ("up", "down"):
            self.subscribe_instrument_close(InstrumentId.from_str(found.instrument(side)))

    def on_quote(self, quote):
        if str(quote.instrument_id) not in self.seen:
            self.seen[str(quote.instrument_id)] = 1
            print("COTE", quote.instrument_id, float(quote.bid_price), float(quote.ask_price), flush=True)

    def on_instrument_close(self, close):
        print("ISSUE", close.instrument_id, float(close.close_price), round(self.pnl_today(), 2),
              {k: round(v, 2) for k, v in self.balances("JUPPRED").items()},
              self.board.outcomes, flush=True)

    def on_order_filled(self, event):
        print("REMPLI", event.instrument_id, float(event.last_px), str(event.commission), flush=True)
"""


@pytest.fixture
def papier(bro_home, run_py, tmp_path):
    def _run(plan: dict | None = None, duration: int = 24, venue: str = "", speed: float = 90.0):
        (tmp_path / "strategies").mkdir(exist_ok=True)
        (tmp_path / "strategies" / "joueur.py").write_text(JOUEUR, encoding="utf-8")
        (tmp_path / "c.yaml").write_text(
            "strategy: joueur\nvenues:\n  jupiter_predict:\n    enabled: true\n    series: [sol-15m]\n"
            f"    poll_secs: 0.2\n    max_requests_per_sec: 50\n{venue}",
            encoding="utf-8",
        )
        journal = tmp_path / "journal.jsonl"
        script = (
            f"import sys\nsys.path.insert(0, {str(FIXTURES)!r})\nfrom updown_double import install\n"
            f"install({str(journal)!r}, {plan or {}!r}, {speed})\nfrom brotrading.cli import main\n"
            f"sys.exit(main(['run', '--config', 'c.yaml', '--duration', '{duration}']))\n"
        )
        return run_py(script, timeout=100), read_journal(journal)

    return _run


def test_deux_tours_joues_et_regles_sans_cle(papier):
    result, journal = papier({"outcomes": ["up", "down"]})
    text = result.text
    assert result.code == 0, text
    assert all(entry["key"] is None for entry in journal), "aucune clé demandée ni envoyée en papier"
    tours = re.findall(r"^TOUR (\d+) (\S+)$", text, re.M)
    assert len(tours) >= 2 and int(tours[1][0]) == int(tours[0][0]) + 900, text
    quotes = {iid: (float(b), float(a)) for iid, b, a in re.findall(r"^COTE (\S+) (\S+) (\S+)$", text, re.M)}
    first_up = tours[0][1]
    first_down = first_up.replace("-0-YES", "-1-YES")
    assert quotes[first_up] == (0.48, 0.50) and quotes[first_down] == (0.50, 0.52)
    fills = re.findall(r"^REMPLI (\S+) (\S+) (\S+) USDC$", text, re.M)
    bought = next(f for f in fills if f[0] == first_up)
    assert float(bought[1]) == 0.50 and float(bought[2]) == pytest.approx(10 * 0.07 * 0.25, abs=1e-3), "frais"
    assert (first_up, "1.0") in [(f[0], f[1]) for f in fills], "le gagnant est réglé à 1"
    assert (tours[1][1], "0.0") in [(f[0], f[1]) for f in fills], "le perdant est réglé à 0"
    last = re.findall(r"^ISSUE \S+ \S+ (\S+) (\{.*?\}) (\{.*\})$", text, re.M)[-1]
    assert float(last[0]) == pytest.approx(5 - 5 - 0.35, abs=0.02), (
        "gain de 5, perte de 5, deux fois les frais"
    )
    assert json.loads(last[1].replace("'", '"'))["USDC"] == pytest.approx(1000 - 0.35, abs=0.02)
    books = [e for e in journal if "/orderbook/" in e["path"]]
    assert books and all(e["path"].endswith("-0") for e in books), "un seul carnet lu par tour"


def test_un_tour_annule_n_est_pas_regle(papier):
    result, _ = papier({"outcomes": ["cancelled"]}, duration=16)
    assert result.code == 0 and "annulé" in result.text and not re.search(r"^ISSUE", result.text, re.M)


@pytest.mark.parametrize(
    "plan, word", [({"no_round": True}, "aucun tour"), ({"rules": "Resolves to the last price."}, "règle")]
)
def test_sans_tour_valable_rien_n_est_trade(papier, plan, word):
    result, _ = papier(plan, duration=6)
    assert result.code == 0 and word in result.text and "TOUR" not in result.text


def test_route_cachee_absente_la_route_documentee_prend_le_relais(papier):
    result, journal = papier({"timed": "404"}, duration=8)
    assert result.code == 0 and re.search(r"^TOUR", result.text, re.M), result.text
    assert any(e["path"].endswith("/events") and e["query"].get("filter") for e in journal)


def test_la_doublure_suit_l_issue_voulue(tmp_path):
    double = UpDownDouble(tmp_path / "j", {"outcomes": ["down"]})
    assert double.price(double.first + 899) < double.price(double.first - 30)
