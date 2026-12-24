"""UD-17 : TradingView sert à valider BroTrading, jamais à le faire tourner (U-D17).

La règle, gardée par le code :
- mode réel refusé si les alertes TradingView sont branchées, ou avec la stratégie qui les suit ;
- rien de ce qui trade n'importe la validation, ni ne connaît une adresse de TradingView ;
- nos indicateurs se règlent sous `ta`, hors de la section `tradingview` (ancien emplacement accepté).

L'outil, `brotrading validate` : chaque indicateur faussé d'un rien est vu, seul ; un export coupé, d'un autre
format ou sans le script est traité ou refusé clairement ; les prix et les tours joués sont contrôlés aussi.

Exports de test : bougies inventées, passées dans `docs/tradingview/brotrading.pine` par PineTS 0.13.2, un
interpréteur Pine indépendant. Ce n'est pas TradingView : le premier vrai export reste à faire par l'humain.
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import io
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
import yaml

import brotrading.net as net
from brotrading import validation

ROOT = Path(__file__).resolve().parents[2]
EXPORTS = ROOT / "tests" / "fixtures" / "validation"
GUIDE = "docs/VALIDATION_TRADINGVIEW.md"
MINUTE, QUARTER = "COINBASE_SOLUSD, 1.csv", "COINBASE_SOLUSD, 15.csv"


def _rows(name: str) -> list[dict[str, str]]:
    source = {MINUTE: "sol_1m.csv.gz", QUARTER: "sol_15m.csv.gz"}[name]
    return list(csv.DictReader(io.StringIO(gzip.decompress((EXPORTS / source).read_bytes()).decode())))


@pytest.fixture
def valider(tmp_path):
    """Écrit un export, éventuellement retouché, et le valide sans réseau. Rend (code, texte)."""

    def _run(name=QUARTER, change=None, online=False, ledger=None, symbol=None, bom=False):
        rows = _rows(name)
        rows = change(rows) or rows if change else rows
        out = io.StringIO()
        writer = csv.DictWriter(out, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        path = tmp_path / name
        path.write_text(("\ufeff" if bom else "") + out.getvalue(), encoding="utf-8")
        said: list[str] = []
        journal = tmp_path / "paper.jsonl"
        if ledger is not None:
            journal.write_text("".join(json.dumps(event) + "\n" for event in ledger), encoding="utf-8")
        code = validation.validate([path], symbol, journal, online, said.append, said.append)
        return code, "\n".join(said)

    return _run


# --- La règle ---------------------------------------------------------------------------------------------

LIVE = """\
mode: live
strategy: {strategy}
venues:
  jupiter:
    enabled: true
    pairs: [SOL/USDC]
    rpc_url: https://rpc.doublure.test
tradingview:
  webhook:
    enabled: {webhook}
"""


@pytest.mark.parametrize("strategy, webhook", [("demo", "true"), ("tv_signal", "false")])
def test_le_reel_refuse_tradingview(bro_home, run_py, tmp_path, strategy, webhook):
    from solders.keypair import Keypair

    (tmp_path / "brotrading.yaml").write_text(LIVE.format(strategy=strategy, webhook=webhook), "utf-8")
    script = """
        import sys, httpx
        import brotrading.net as net

        def coupe(request):
            print("APPEL RÉSEAU", request.url.host)
            raise httpx.ConnectError("aucun appel attendu")

        net.TRANSPORT = httpx.MockTransport(coupe)
        from brotrading.cli import main
        sys.exit(main(["run", "--config", "brotrading.yaml", "--live", "--duration", "2"]))
    """
    env = {
        "BROTRADING_SOLANA_PRIVATE_KEY": str(Keypair()),
        "BROTRADING_JUPITER_API_KEY": "jup-doublure-" + os.urandom(12).hex(),
        "BROTRADING_TRADINGVIEW_WEBHOOK_SECRET": os.urandom(16).hex(),
        "BROTRADING_I_UNDERSTAND_LIVE": "yes",
    }
    result = run_py(script, env=env, timeout=110)
    assert result.code == 2, result.text
    assert "TradingView" in result.text and "valider" in result.text and GUIDE in result.text
    assert "APPEL RÉSEAU" not in result.text and "à l'écoute" not in result.text


@pytest.mark.parametrize("mode, status", [("paper", "OK"), ("live", "À FAIRE")])
def test_doctor_previent_avant_le_reel(monkeypatch, mode, status):
    from brotrading.config import BroConfig
    from brotrading.doctor import _webhook

    monkeypatch.setattr("brotrading.doctor._secret", lambda *_: "x" * 20)
    config = BroConfig(strategy="demo", mode=mode, tradingview={"webhook": {"enabled": True}})
    found = _webhook(config, None)
    assert found.status == status and ("valider" in found.detail) == (mode == "live"), found


def test_ce_qui_trade_ignore_tradingview():
    code = (
        "import sys, pkgutil, importlib, brotrading, brotrading.strategies.builtin as b\n"
        "import brotrading.app, brotrading.node, brotrading.venues, brotrading.updown.commands\n"
        "[importlib.import_module(f'{b.__name__}.{m.name}') for m in pkgutil.iter_modules(b.__path__)]\n"
        "sys.exit('brotrading.validation' in sys.modules)\n"
    )
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT, timeout=100).returncode == 0
    for path in (ROOT / "src").rglob("*.py"):
        assert not re.search(r"tradingview\.com|tradingview_ta|tvdatafeed", path.read_text("utf-8")), path


def test_les_indicateurs_se_reglent_hors_de_la_section_tradingview(tmp_path):
    from pydantic import ValidationError

    from brotrading.config import EXAMPLE_YAML, BroConfig, load_config

    new = BroConfig(strategy="demo", ta={"interval": "4h"})
    old = BroConfig(strategy="demo", tradingview={"ta": {"interval": "4h"}})
    assert new.ta.interval == old.ta.interval == old.tradingview.ta.interval == "4h"
    with pytest.raises(ValidationError, match="ne gardez que"):
        BroConfig(strategy="demo", ta={"interval": "4h"}, tradingview={"ta": {"interval": "1h"}})
    assert BroConfig(**old.model_dump()) == old, "une configuration relue reste la même"
    (tmp_path / "x.yaml").write_text(EXAMPLE_YAML, "utf-8")
    example = load_config(tmp_path / "x.yaml")
    written = yaml.safe_load(EXAMPLE_YAML)
    assert "ta" in written and "ta" not in written["tradingview"] and example.ta.exchange == "AUTO"
    assert example.tradingview.webhook.enabled is False


def test_le_noeud_lit_la_section_ta():
    assert "TaProvider.from_config(config.ta)" in (ROOT / "src/brotrading/node.py").read_text("utf-8")


@pytest.mark.parametrize(
    "name", ["README.md", "CLAUDE.md", "docs/UPDOWN.md", "docs/STRATEGIE_UPDOWN.md", "docs/PLANNING.md"]
)
def test_chaque_document_dit_la_regle(name):
    text = " ".join((ROOT / name).read_text("utf-8").split())
    assert re.search(r"TradingView[^.]{0,120}valid[^.]{0,120}jamais", text), f"règle absente de {name}"
    assert "VALIDATION_TRADINGVIEW.md" in text, name


def test_le_readme_ne_presente_plus_tradingview_comme_une_source():
    text = " ".join((ROOT / "README.md").read_text("utf-8").split())
    assert "Il reçoit les alertes de" not in text and "lit son analyse technique" not in text
    assert "tradingview.ta" not in text.replace("ancien emplacement, `tradingview.ta`", "")


# --- Le script Pine ----------------------------------------------------------------------------------------


def test_le_script_pine_donne_tout_ce_que_l_outil_compare():
    script = (ROOT / "docs" / "tradingview" / "brotrading.pine").read_text("utf-8")
    titles = re.findall(r'^plot\(.*?"(BRO [^"]+)"', script, re.M)
    others = ("volume", "VWAP", "volume_x_moy20", "prix_a_battre")
    wanted = {"BRO " + name for name in (*validation.WARMUP, *others)}
    assert script.startswith("//@version=6") and len(titles) == len(set(titles)) <= 64
    assert set(titles) == wanted and set(_rows(MINUTE)[0]) >= wanted
    assert "strategy(" not in script and "alert" not in script, "le script ne doit rien envoyer"


# --- 1 et 2 : les formules ---------------------------------------------------------------------------------


@pytest.mark.parametrize("name", [MINUTE, QUARTER])
def test_un_export_juste_passe(valider, name):
    code, text = valider(name)
    assert code == 0 and "Tout colle" in text and "ÉCART" not in text, text
    judged = re.search(r"ok : \d+ sur \d+ \((.+)\)", text)[1]
    short = re.search(r"non jugés, .+ : (.+?)\. ", text)[1]
    # Un lissage trop court, ou un VWAP dont la journée commence avant l'export, ne se juge pas, et c'est dit.
    assert short == ("EMA100, EMA200, VWAP" if name == MINUTE else "EMA100, EMA200")
    assert {"RSI", "ADX", "MACD.signal", "EMA50"} <= set(judged.split(", "))
    assert ("VWAP" in judged, "prix_a_battre" in judged) == (name == QUARTER, name == MINUTE)
    assert "ok : 9 sur 9 (RSI14, " in text


SHIFTS = {
    "prix": lambda value, close: value + close * 3e-6, "100": lambda value, _: value + 0.02,
    "x": lambda value, _: value + 0.02,
}  # fmt: skip
JUDGED = {name: scale for name, (_, scale) in validation.WARMUP.items() if name not in ("EMA100", "EMA200")}


@pytest.mark.parametrize(
    "name, scale", [*JUDGED.items(), ("VWAP", "prix"), ("volume_x_moy20", "x"), ("prix_a_battre", "prix")]
)
def test_un_indicateur_fausse_d_un_rien_est_vu_seul(valider, name, scale):
    def change(rows):
        for row in rows:
            if row["BRO " + name] != "NaN":
                row["BRO " + name] = repr(SHIFTS[scale](float(row["BRO " + name]), float(row["close"])))

    code, text = valider(MINUTE if name == "prix_a_battre" else QUARTER, change)
    formulas = text.split("Ce que reçoit Claude")[0]
    assert code == 1 and re.findall(r"ÉCART : ([^,]+),", formulas) == [name], text


def test_une_valeur_que_nous_n_avons_pas_est_un_ecart(valider, monkeypatch):
    real = validation.bourses.analyse

    def sans_rsi(candles):
        found = real(candles)
        found["indicators"]["RSI"] = None
        return found

    monkeypatch.setattr(validation.bourses, "analyse", sans_rsi)
    code, text = valider()
    assert code == 1 and "ÉCART : RSI, jusqu'à absent" in text, text


def test_ce_que_recoit_claude_est_juge_a_part(valider, monkeypatch):
    real = validation.calc.summary
    monkeypatch.setattr(validation.calc, "summary", lambda rows: {**real(rows), "ADX14": 99.0})
    code, text = valider()
    assert code == 1 and re.findall(r"ÉCART : ([^,]+),", text) == ["ADX14"], text


def test_claude_est_juge_sur_les_bougies_du_direct(valider, monkeypatch):
    real, sizes = validation.calc.summary, set()
    monkeypatch.setattr(validation.calc, "summary", lambda rows: sizes.add(len(rows)) or real(rows))
    valider()
    from brotrading.updown.snapshot import BARS

    assert sizes == {BARS}


def test_un_export_qui_commence_en_cours_de_route_ne_fait_pas_de_faux_ecart(valider):
    """TradingView calcule depuis plus loin que ce qu'il exporte : les premières bougies ne se jugent pas."""
    code, text = valider(change=lambda rows: rows[70:])
    assert code == 0 and "ADX" in text and "ÉCART" not in text, text


# --- Formats ----------------------------------------------------------------------------------------------


def test_les_deux_formats_de_date_et_les_colonnes_en_plus(valider):
    def change(rows):
        for row in rows:
            zone = dt.timezone(dt.timedelta(hours=1))
            row["time"] = dt.datetime.fromtimestamp(int(row["time"]), zone).isoformat()
            row["Volume"], row["RSI"] = "12", "1"  # indicateurs personnels de l'humain, sans rapport

    code, text = valider(change=change, bom=True)
    assert code == 0 and "480 bougies" in text, text


def test_une_cellule_vide_ou_une_bougie_absurde_ne_casse_rien(valider):
    def change(rows):
        rows[200]["BRO RSI"], rows[210]["close"], rows[220]["high"] = "", "", "1"
        rows.reverse()

    code, text = valider(change=change)
    assert "478 bougies" in text and code in (0, 1), text


def _sans_script(rows):
    return [{k: v for k, v in row.items() if not k.startswith("BRO")} for row in rows]


@pytest.mark.parametrize(
    "change, word",
    [
        (_sans_script, "brotrading.pine"),
        (lambda rows: [{"a": "1"}], "pas un export"),
        (lambda rows: [{**row, "time": "2026-12-24T10:00:00"} for row in rows], "fuseau"),
        (lambda rows: rows[:1], "moins de deux"),
    ],
)  # fmt: skip
def test_un_fichier_inutilisable_est_dit_clairement(valider, change, word):
    code, text = valider(change=change)
    assert code == 2 and word in text and "Tout colle" not in text, text


def test_un_fichier_absent(tmp_path):
    said: list[str] = []
    code = validation.validate([tmp_path / "rien.csv"], None, tmp_path, False, said.append, said.append)
    assert code == 2 and "illisible" in said[0]


# --- 3 : les prix ------------------------------------------------------------------------------------------


@pytest.fixture
def bourse(monkeypatch):
    """Coinbase rend les bougies de l'export, décalées de `shift` pb ; `status` autre que 200 : panne."""

    def _install(name=QUARTER, shift=0.0, status=200, secs=900):
        rows, seen = _rows(name), []

        def answer(request):
            seen.append(request.url)
            if status != 200:
                return httpx.Response(status)
            query = request.url.params
            low, high = (dt.datetime.fromisoformat(query[k]).timestamp() for k in ("start", "end"))
            body = [
                [int(r["time"]), *(float(r[k]) * (1 + shift / 1e4) for k in ("low", "high", "open", "close")),
                 float(r["BRO volume"])]
                for r in reversed(rows) if low <= int(r["time"]) <= high
            ]  # fmt: skip
            assert query["granularity"] == str(secs)
            return httpx.Response(200, json=body)

        monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(answer))
        return seen

    return _install


@pytest.mark.parametrize("shift, code", [(0.0, 0), (0.5, 0), (3.0, 1)])
def test_nos_prix_sont_relus_a_la_bourse(valider, bourse, shift, code):
    seen = bourse(shift=shift)
    found, text = valider(online=True)
    assert found == code and "Nos prix" in text and ("ÉCART" in text) == bool(code), text
    assert {url.host for url in seen} == {"api.exchange.coinbase.com"}


def test_une_bourse_en_panne_ou_un_autre_symbole_n_est_pas_un_succes(valider, bourse):
    bourse(status=503)
    code, text = valider(online=True)
    assert code == 2 and "HTTP 503" in text and "Tout colle" not in text, text
    code, text = valider(online=True, symbol="BINANCE:SOLUSDT")
    assert code == 2 and "COINBASE:SOLUSD" in text, text


# --- 4 : les tours joués ------------------------------------------------------------------------------------


def _tours(noted_shift: float = 0.0, flip: bool = False) -> list[dict]:
    """Un journal de tours fidèle à l'export d'une minute, ou faussé."""
    rows = {int(r["time"]): [float(r[k]) for k in ("open", "high", "low", "close")] for r in _rows(MINUTE)}
    events = []
    for start in sorted(ts for ts in rows if ts % 900 == 0 and ts - 60 in rows and ts + 900 in rows):
        strike = sum(rows[start - 60]) / 4
        gap = math.log(rows[start + 120][0] / strike) * 1e4 + noted_shift
        up = sum(rows[start + 840]) / 4 >= strike
        tour = {"ecoule_s": 121, "ecart_au_prix_a_battre_pb": round(gap, 2)}
        events.append({"type": "decision", "round": start, "snapshot": {"tour": tour}})
        events.append({"type": "outcome", "round": start, "outcome": "up" if up != flip else "down"})
    return events


def test_les_tours_justes_passent(valider):
    code, text = valider(MINUTE, ledger=_tours())
    found = re.search(r"noté par le bot : (\d+) sur (\d+)  ok", text)
    assert code == 0 and found and found[1] == found[2] and int(found[1]) >= 25, text
    assert re.search(r"issue des tours nets : (\d+) sur \1  ok", text), text


@pytest.mark.parametrize(
    "kwargs, words", [({"noted_shift": 40.0}, "noté par le bot"), ({"flip": True}, "issue des tours nets")]
)
def test_des_tours_faux_sont_vus(valider, kwargs, words):
    code, text = valider(MINUTE, ledger=_tours(**kwargs))
    assert code == 1 and re.search(rf"{words} : \d+ sur \d+  ÉCART", text), text


def test_un_tour_serre_n_est_pas_juge(valider):
    """Chainlink règle le tour, pas la bourse : à moins de 5 pb du prix à battre, l'issue peut différer."""
    code, text = valider(MINUTE, ledger=_tours())
    played, judged = (int(re.search(rf"{w} : \d+ sur (\d+)", text)[1]) for w in ("le bot", "tours nets"))
    assert code == 0 and 0 < judged < played, text


def test_journal_abime_ou_absent(valider, tmp_path):
    assert valider(MINUTE)[0] == 0
    code, text = valider(MINUTE, ledger=[{"type": "decision"}, {"round": 1}, *_tours()])
    assert code == 0 and "Tours joués" in text


# --- À l'écran, sans export ---------------------------------------------------------------------------------


def test_a_l_ecran_la_derniere_bougie_close(bourse):
    bourse()
    rows, said = _rows(QUARTER), []
    now = int(rows[-1]["time"]) + 60  # la dernière bougie de l'export vient de s'ouvrir
    code = validation.on_screen("COINBASE:SOLUSD", "15m", said.append, said.append, now)
    text, closed = "\n".join(said), rows[-2]
    assert code == 0 and "Fenêtre de données" in text, text
    shown = {k: float(v.replace(",", ".")) for k, v in re.findall(r"BRO (\S+)\s+(-?[\d,]+)$", text, re.M)}
    for name in ("RSI", "EMA50", "MACD.signal", "VWAP", "ADX", "BB.upper"):
        assert shown[name] == pytest.approx(float(closed["BRO " + name]), abs=2e-4), name


def test_la_commande(cli, bourse, bro_home, tmp_path):
    bourse(status=503)
    result = cli("validate", "--interval", "15m")
    assert result.code == 1 and "HTTP 503" in result.text
    path = tmp_path / QUARTER
    path.write_bytes(gzip.decompress((EXPORTS / "sol_15m.csv.gz").read_bytes()))
    assert cli("validate", "--offline", str(path)).code == 0
