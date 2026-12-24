"""UD-11 : après une demande d'arrêt, plus aucun ordre ne part (U-O23, étendu à Jupiter et Kalshi).

Entre l'arrêt de la stratégie et la déconnexion des plateformes, il s'écoule une dizaine de secondes. Un ordre
encore en préparation y partait, et la stratégie, déjà arrêtée, n'apprenait pas son remplissage : le registre
des positions et la limite de perte du jour l'ignoraient.

- Échange Jupiter : `/swap/v2/order` lent, arrêt pendant l'attente : jamais de `/execute`.
- Échange déjà envoyé, confirmé pendant l'arrêt : la trace reste, et le lancement suivant s'en souvient.
- Kalshi : le drapeau est relu juste avant l'envoi, après l'attente du limiteur.
- Le drapeau est relu à chaque essai : après un 429, et avant de renvoyer un échange resté sans réponse. Dans
  ce dernier cas le premier envoi a pu aboutir : statut inconnu, jamais « non envoyé ».
- Un échange rempli n'est jamais annoncé ensuite comme non envoyé.
- Le drapeau est levé dès la demande d'arrêt, avant que le nœud ne prévienne la stratégie (U-D16).
Doublures existantes ; aucun appel réseau, clés jetables.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from solders.keypair import Keypair
from test_d027_renfort import MARKET_ID, predict_buy, predict_sell, swap_buy
from test_d027_renfort import bench as jupiter  # noqa: F401 - banc Jupiter sans nœud
from test_d032_renfort import TICKER, _limit, _pause_the_limiter, bench  # noqa: F401 - banc sans nœud
from test_it08_jupiter_exec import LIVE_CONFIG

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "jupiter"
sys.path.insert(0, str(FIXTURES))

from jupiter_double import read_journal  # noqa: E402

SCRIPT = """\
import asyncio, sys
sys.path.insert(0, {fixtures!r})
import httpx
from jupiter_double import install
import brotrading.net as net

double = install({journal!r}, {{}})


async def lentement(request):
    path = request.url.path
    if path.endswith("/swap/v2/order") and "taker" in request.url.params:
        await asyncio.sleep({order_delay})  # le nœud continue de tourner pendant l'attente
    if path.endswith("/swap/v2/execute"):
        await asyncio.sleep({execute_delay})
    return double.handle(request)


net.TRANSPORT = httpx.MockTransport(lentement)
from brotrading.cli import main

sys.exit(main(["run", "--config", "brotrading.yaml", "--live", "--duration", "{duration}"]))
"""


@pytest.fixture
def echange(bro_home, run_py, tmp_path):
    def _run(order_delay: float = 0, execute_delay: float = 0, duration: int = 4):
        (tmp_path / "brotrading.yaml").write_text(LIVE_CONFIG.format(strategy="demo"), encoding="utf-8")
        journal = tmp_path / "jupiter.jsonl"
        journal.unlink(missing_ok=True)
        script = SCRIPT.format(
            fixtures=str(FIXTURES), journal=str(journal), duration=duration, order_delay=order_delay,
            execute_delay=execute_delay,
        )  # fmt: skip
        env = {
            "BROTRADING_SOLANA_PRIVATE_KEY": str(Keypair()),
            "BROTRADING_JUPITER_API_KEY": "jup-doublure-" + os.urandom(12).hex(),
            "BROTRADING_I_UNDERSTAND_LIVE": "yes",
        }
        result = run_py(script, env=env, timeout=110)
        kinds = [e["kind"] for e in read_journal(journal)]
        return result, kinds, bro_home

    return _run


def test_echange_en_preparation_a_l_arret_rien_n_est_envoye(echange):
    # Ordre demandé vers 0 s, arrêt à 4 s, déconnexion vers 14 s : la réponse tombe au milieu (U-D16).
    result, kinds, home = echange(order_delay=9)
    assert result.code == 0 and "order" in kinds, result.text
    assert "non envoyé" in result.text, result.text
    assert "execute" not in kinds, "swap envoyé après la demande d'arrêt"
    assert not (home / "KILL").exists() and not (home / "inflight" / "jupiter.json").exists()


def test_echange_confirme_pendant_l_arret_garde_sa_trace(echange):
    result, kinds, home = echange(execute_delay=9)  # réponse au milieu de l'arrêt, comme plus haut
    assert result.code == 0 and kinds.count("execute") == 1, result.text
    assert "pendant l'arrêt" in result.text and (home / "inflight" / "jupiter.json").exists()
    again, kinds, _ = echange(duration=3)
    assert (home / "KILL").exists() and "execute" not in kinds, again.text


def test_echange_normal_inchange(echange):
    result, kinds, home = echange(duration=6)
    assert result.code == 0 and kinds.count("execute") >= 2 and "ordre rempli" in result.text
    assert not (home / "KILL").exists() and not (home / "inflight" / "jupiter.json").exists()


@pytest.fixture
def arret():
    from brotrading.stopping import STOPPING

    STOPPING.clear()
    yield STOPPING
    STOPPING.clear()


@pytest.mark.parametrize("demande", ["durée", "signal", "annulation"])
def test_le_drapeau_est_leve_des_la_demande_d_arret(arret, demande):
    """Le nœud prévient la stratégie un peu après : un ordre prêt entre les deux partait encore (U-D16)."""
    import signal

    from brotrading.node import _run, _StopFlag

    vu = []

    async def scenario():
        fini = asyncio.Event()

        class Noeud:
            def handle(self):
                return self

            def stop(self):
                vu.append(arret.is_set())
                fini.set()

            async def run_async(self):
                assert not arret.is_set()
                if demande == "signal":
                    signal.raise_signal(signal.SIGBREAK if os.name == "nt" else signal.SIGTERM)
                await fini.wait()

        flag = _StopFlag()
        task = asyncio.create_task(_run(Noeud(), 0.2 if demande == "durée" else None, flag))
        if demande != "annulation":
            await asyncio.wait_for(task, 10)
            return
        await asyncio.sleep(0.2)
        task.cancel()  # Ctrl+C : asyncio annule la tâche principale
        with pytest.raises(asyncio.CancelledError):
            await task
        vu.append(arret.is_set())

    avant = signal.getsignal(signal.SIGBREAK if os.name == "nt" else signal.SIGTERM)
    try:
        asyncio.run(scenario())
    finally:
        signal.signal(signal.SIGBREAK if os.name == "nt" else signal.SIGTERM, avant)
    assert vu == [True]


@pytest.mark.parametrize("side", ["BUY", "SELL"])
def test_kalshi_relit_le_drapeau_juste_avant_l_envoi(bench, arret, side):  # noqa: F811
    made = bench({"positions": {TICKER: "10.00"}} if side == "SELL" else None)

    async def actions(b) -> None:
        await _pause_the_limiter(b, 2)
        await b.client._submit_order(SimpleNamespace(order=_limit("O-1", side, "5", "0.4400", "IOC")))
        await asyncio.sleep(0.3)
        arret.set()
        await b.until(lambda: b.of("rejected") or b.of("filled"), timeout=8)

    run = made.run(actions)
    assert run.kind("create_order") == [], run.summary()
    assert "arrêt" in run.rejections("O-1")[0], run.summary()
    assert not run.kill_engaged and not run.trace_path.exists()


def test_kalshi_refuse_un_nouvel_ordre_apres_l_arret(bench, arret):  # noqa: F811
    made = bench()

    async def actions(b) -> None:
        arret.set()
        await b.client._submit_order(SimpleNamespace(order=_limit("O-2", "BUY", "5", "0.4400", "IOC")))
        await b.until(lambda: b.of("rejected") or b.of("filled"), timeout=5)

    run = made.run(actions)
    assert run.kind("create_order") == [] and "arrêt" in run.rejections("O-2")[0], run.summary()


# --- Jupiter, sans nœud : chaque instant où l'arrêt peut tomber -----------------------------------------


@pytest.fixture
def essai(jupiter, arret, monkeypatch):  # noqa: F811
    """`regle(genre, n, client)` voit la `n`-ième demande du genre (« ordre », « envoi ») avant la doublure.
    Elle peut rendre une réponse, lever une panne ou poser l'arrêt."""
    import httpx

    import brotrading.net as net

    def _run(venue, order, regle, until=("rejected",), plan=None):
        made = jupiter(venue, plan)
        client, seen = made.client, {"ordre": 0, "envoi": 0}

        async def transport(request):
            path = request.url.path
            kind = None
            if path.endswith("/execute"):
                kind = "envoi"
            elif "taker" in request.url.params or (request.method != "GET" and "/prediction/" in path):
                kind = "ordre"
            if kind:
                seen[kind] += 1
                answer = regle(kind, seen[kind], client)
                if answer is not None:
                    return answer
            return await made.double.ahandle(request)

        monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(transport))

        async def scenario():
            client.bench_events, client.bench_tasks = [], []
            await client._connect()
            await client._submit_order(SimpleNamespace(order=order))
            for _ in range(500):
                await asyncio.sleep(0.02)
                swap = [t for t in client.bench_tasks if "sold" not in t.get_name()]
                if any(made.of(kind) for kind in until) or all(t.done() for t in swap):
                    break
            await client._disconnect()

        asyncio.run(asyncio.wait_for(scenario(), 40))
        return made, seen["envoi"]

    return _run


def _pas_parti(made, posts, expected=0):
    assert posts == expected and not made.of("filled"), made.events
    assert "arrêt" in made.rejections()[0] and not made.kill_engaged and not made.trace_path.exists()


def test_echange_arrete_pendant_l_attente_du_limiteur(essai, arret):
    def regle(kind, n, client):
        if kind == "ordre":
            client._http._executes.pause(0.6)
            asyncio.get_running_loop().call_later(0.3, arret.set)

    _pas_parti(*essai("swap", swap_buy(), regle))


def test_echange_arrete_apres_un_429(essai, arret):
    import httpx

    def regle(kind, n, client):
        if kind == "envoi":
            arret.set()
            return httpx.Response(429, headers={"Retry-After": "0"}, json={})

    _pas_parti(*essai("swap", swap_buy(), regle), expected=1)


@pytest.mark.parametrize("answers", [["panne"], [500], [500, 429]])
def test_echange_sans_reponse_puis_arret_n_est_pas_renvoye(essai, arret, answers):
    import httpx

    def regle(kind, n, client):
        if kind == "envoi" and n <= len(answers):
            if n == len(answers):
                arret.set()
            if answers[n - 1] == "panne":
                raise httpx.ConnectError("réseau coupé")
            return httpx.Response(answers[n - 1], headers={"Retry-After": "0"}, json={})

    made, posts = essai("swap", swap_buy(), regle)
    assert posts == len(answers) and not made.of("filled"), made.events
    assert not made.of("rejected"), "le premier envoi a pu aboutir : jamais de rejet net"
    assert made.kill_engaged and made.trace_path.exists()


def test_echange_rempli_n_est_pas_rejete_si_l_arret_coupe_la_relecture_des_soldes(essai):
    made, posts = essai("swap", swap_buy(), lambda *_: None, until=("filled",), plan={"rpc_slow": 20})
    assert posts == 1 and made.of("filled") and not made.of("rejected"), made.events


@pytest.mark.parametrize("order", [predict_buy, predict_sell])
def test_prediction_arretee_pendant_la_preparation(essai, arret, order):
    def regle(kind, n, client):
        if kind == "ordre":
            arret.set()

    tenu = {"positions": {f"{MARKET_ID}:yes": 20_000_000}}
    _pas_parti(*essai("predict", order(), regle, plan=tenu))
