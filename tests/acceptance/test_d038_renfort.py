"""D-038 : renfort tiré de la relecture indépendante du lot 7b (doctor et sondes).

Contrat testé (registre, D-038) :
- M-1 : `probe kalshi` pose sa question (« oui ») hors de toute boucle asyncio, par `brotrading.probe._ask` ;
  un Ctrl+C à la question n'envoie rien (code 1, sans trace) ; un Ctrl+C après l'envoi de l'ordre
  l'annule quand même, le dit, et rend le code 1, sans trace ;
- m1 : `doctor --deep` demande au plus 10 USD, quel que soit `probe_amount` ; une première paire cotée
  hors USDC ou USDT donne `[À FAIRE]`, sans ordre demandé ;
- m2 : `venues.jupiter.pairs: []` donne `[À FAIRE]` (« venues.jupiter.pairs »), avec ou sans `--deep`,
  jamais une trace ;
- m3 : `doctor --deep` et `probe kalshi` lisent en un seul essai : une erreur 5xx répond vite, sans
  nouvel essai ;
- m4 : l'ordre de `probe kalshi` est `post_only` (il ne peut pas être rempli) ;
- m5 : après une création ambiguë, `probe kalshi` cherche l'ordre par son `client_order_id` : trouvé, il
  est annulé ; absent, la sonde dit qu'aucun ordre n'a été créé, sans annulation ;
- m6 : un marché absent de la démo (404) donne un message qui parle de la démo et de `--ticker`, sans
  ordre ;
- m9 : les montants des sondes s'écrivent avec une virgule ;
- m10 : `VenueContext.has_secret` lit la variable d'environnement quand le coffre manque.

Bancs : ceux de l'oracle gelé IT-16 (`test_it16_doctor.py`), réutilisés tels quels.
"""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_it16_doctor as it16  # noqa: E402

kd = it16.kd
DEEP_NAMES = it16.DEEP_NAMES


@pytest.fixture(autouse=True)
def _no_real_network(monkeypatch):
    for name in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "http_proxy", "all_proxy"):
        monkeypatch.setenv(name, it16.DEAD_PROXY)
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    import brotrading.venues.polymarket as polymarket

    saved = dict(polymarket.ENDPOINTS)
    polymarket.ENDPOINTS.clear()
    yield
    polymarket.ENDPOINTS.clear()
    polymarket.ENDPOINTS.update(saved)


@pytest.fixture
def bench(bro_home, cli, tmp_path, monkeypatch) -> it16.Bench:
    return it16.Bench(bro_home, cli, tmp_path, monkeypatch)


def _no_trace(text: str) -> None:
    assert "Traceback" not in text, text[-3000:]


# --- doctor ------------------------------------------------------------------------------------------


def test_m1_deep_asks_for_at_most_ten_usd_whatever_probe_amount(bench):
    bench.wallet(solana=True, evm=False)
    bench.env("jupiter_api_key", bench.jupiter_key)
    cfg = bench.config({"jupiter": {"enabled": True, "pairs": ["SOL/USDC"], "probe_amount": 500}})
    run = bench.doctor(cfg, "--deep")
    _no_trace(run.text)
    orders = [e for e in run.j("jupiter") if e["kind"] == "order"]
    assert orders, run.j("jupiter")
    for entry in orders:
        assert 0 < it16._usd(entry["params"]) <= 10, entry["params"]
    assert it16._line(run.checks, DEEP_NAMES)[0] == "OK", run.text


def test_m1_deep_with_a_first_pair_not_quoted_in_usd_is_a_todo_without_any_order(bench):
    bench.wallet(solana=True, evm=False)
    bench.env("jupiter_api_key", bench.jupiter_key)
    cfg = bench.config({"jupiter": {"enabled": True, "pairs": ["USDC/SOL"]}})
    run = bench.doctor(cfg, "--deep")
    _no_trace(run.text)
    status, detail = it16._line(run.checks, DEEP_NAMES)
    assert status == "À FAIRE" and "USDC" in detail, run.text
    assert not [e for e in run.j("jupiter") if e["kind"] == "order"], run.j("jupiter")
    assert run.code == 1, run.text


@pytest.mark.parametrize("deep", [False, True], ids=["sans_deep", "deep"])
def test_m2_empty_jupiter_pairs_is_a_todo_never_a_trace(bench, deep):
    bench.wallet(solana=True, evm=False)
    cfg = bench.config({"jupiter": {"enabled": True, "pairs": []}})
    run = bench.doctor(cfg, *(["--deep"] if deep else []))
    _no_trace(run.text)
    status, detail = it16._line(run.checks, "jupiter")
    assert status == "À FAIRE" and "venues.jupiter.pairs" in detail, run.text
    if deep:
        assert it16._line(run.checks, DEEP_NAMES)[0] != "OK", run.text
    assert run.code == 1, run.text
    assert not run.router.of("jupiter"), run.router.calls


def test_m3_deep_reads_once_and_answers_fast_on_a_server_error(bench):
    bench.wallet(solana=True, evm=False)
    cfg = it16._deep_config(bench)
    started = time.monotonic()
    run = bench.doctor(cfg, "--deep", faults={"jupiter_order": 503})
    elapsed = time.monotonic() - started
    _no_trace(run.text)
    status, detail = it16._line(run.checks, DEEP_NAMES)
    assert status == "INDISPONIBLE" and detail, run.text
    with_taker = [c for c in run.router.of("jupiter") if c["params"].get("taker")]
    assert len(with_taker) == 1, f"{len(with_taker)} demandes d'ordre : un seul essai attendu"
    assert elapsed < 8, f"{elapsed:.1f} s : la lecture a été retentée"
    assert "/swap/v2/order : /swap/v2/order" not in run.text


# --- probe kalshi -----------------------------------------------------------------------------------


def _kinds(run) -> list[str]:
    return [e["kind"] for e in run.j("kalshi")]


def _probe_without_escape(bench, cfg, **kwargs):
    """Un Ctrl+C simulé ne doit jamais sortir de la sonde : sinon pytest s'arrêterait avec lui."""
    try:
        return bench.probe_kalshi(cfg, **kwargs)
    except KeyboardInterrupt:
        pytest.fail("Ctrl+C sorti de `probe kalshi` sans être traité (trace et rien d'annulé)")


def test_m1_question_is_asked_outside_any_event_loop(bench, monkeypatch):
    import asyncio

    import brotrading.probe as probe

    seen = []

    def ask(prompt: str) -> str:
        try:
            asyncio.get_running_loop()
            seen.append("dans une boucle")
        except RuntimeError:
            seen.append("hors boucle")
        return "oui\n"

    monkeypatch.setattr(probe, "_ask", ask)
    cfg = it16._kalshi_config(bench)
    run = bench.probe_kalshi(cfg, stdin="")
    _no_trace(run.text)
    assert seen == ["hors boucle"], seen
    assert run.code == 0, run.text
    assert [o["status"] for o in run.double._orders.values()] == ["canceled"]


def test_m1_ctrl_c_at_the_question_sends_nothing(bench, monkeypatch):
    import brotrading.probe as probe

    def ask(prompt: str) -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr(probe, "_ask", ask)
    cfg = it16._kalshi_config(bench)
    run = _probe_without_escape(bench, cfg, stdin="")
    _no_trace(run.text)
    assert run.code == 1, run.text
    assert not {"create_order", "cancel_order"} & set(_kinds(run)), _kinds(run)


def test_m1_ctrl_c_after_sending_still_cancels_the_order(bench, monkeypatch):
    from brotrading.venues.kalshi.http import KalshiHttp

    original = KalshiHttp.order
    calls = {"n": 0}

    async def interrupted(self, order_id):
        calls["n"] += 1
        if calls["n"] == 1:  # première relecture, juste après l'envoi : Ctrl+C
            raise KeyboardInterrupt
        return await original(self, order_id)

    monkeypatch.setattr(KalshiHttp, "order", interrupted)
    cfg = it16._kalshi_config(bench)
    run = _probe_without_escape(bench, cfg)
    _no_trace(run.text)
    assert run.code == 1, run.text
    assert "create_order" in _kinds(run) and "cancel_order" in _kinds(run), _kinds(run)
    assert [o["status"] for o in run.double._orders.values()] == ["canceled"]
    assert re.search(r"interromp", run.text, re.IGNORECASE), run.text


def test_m4_probe_order_is_post_only(bench):
    cfg = it16._kalshi_config(bench)
    run = bench.probe_kalshi(cfg)
    assert run.code == 0, run.text
    creates = [e for e in run.j("kalshi") if e["kind"] == "create_order"]
    assert len(creates) == 1 and creates[0]["body"].get("post_only") is True, creates


def test_m5_ambiguous_creation_found_by_its_client_id_is_cancelled(bench):
    cfg = it16._kalshi_config(bench)
    run = bench.probe_kalshi(cfg, plan={"posts": ["timeout_found"]})
    _no_trace(run.text)
    assert [o["status"] for o in run.double._orders.values()] == ["canceled"], run.text
    assert "cancel_order" in _kinds(run), _kinds(run)
    last = run.result.out.strip().splitlines()[-1]
    assert run.code == 0 and "annulé" in last, run.text


def test_m5_ambiguous_creation_not_found_says_no_order_was_created(bench):
    cfg = it16._kalshi_config(bench)
    run = bench.probe_kalshi(cfg, plan={"posts": ["timeout_lost"]})
    _no_trace(run.text)
    assert run.code == 1, run.text
    assert run.double._orders == {} and "cancel_order" not in _kinds(run), _kinds(run)
    assert re.search(r"aucun ordre n'a été créé", run.text, re.IGNORECASE), run.text


def test_m6_market_absent_from_demo_points_to_ticker_without_any_order(bench):
    cfg = it16._kalshi_config(bench)
    run = bench.probe_kalshi(cfg, "--ticker", "KXNOPE-00JAN01-T1")
    _no_trace(run.text)
    assert run.code == 1, run.text
    assert "démo" in run.text.lower() and "--ticker" in run.text, run.text
    assert "create_order" not in _kinds(run)


def test_m3_probe_kalshi_reads_once_on_a_server_error(bench):
    cfg = it16._kalshi_config(bench)
    started = time.monotonic()
    run = bench.probe_kalshi(cfg, plan={"markets": ["500"] * 10})
    elapsed = time.monotonic() - started
    _no_trace(run.text)
    assert run.code == 1, run.text
    assert _kinds(run).count("market") <= 1, _kinds(run)
    assert "create_order" not in _kinds(run)
    assert elapsed < 8, f"{elapsed:.1f} s : la lecture a été retentée"


def test_m9_probe_amounts_use_a_decimal_comma(bench):
    cfg = it16._kalshi_config(bench)
    run = bench.probe_kalshi(cfg)
    assert run.code == 0, run.text
    assert "250,00" in run.result.out, run.text
    assert not re.search(r"\b250\.00\b", run.result.out), run.text


# --- secrets ------------------------------------------------------------------------------------------


def test_m10_has_secret_reads_the_environment_when_the_vault_is_missing(bro_home, monkeypatch):
    from brotrading.config import BroConfig
    from brotrading.secrets import env_name
    from brotrading.venues import VenueContext

    monkeypatch.setenv(env_name("jupiter_api_key"), "jup-env-" + "x" * 8)
    ctx = VenueContext(BroConfig.model_validate({"strategy": "demo"}), "paper", bro_home, None)
    assert ctx.has_secret("jupiter_api_key")
    assert not ctx.has_secret("kalshi_api_key_id")
