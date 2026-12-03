"""IT-16 (lot 7b, CA-9) : `brotrading doctor`, `doctor --deep`, `probe kalshi` et `probe polymarket` (D-033).

- `doctor [--config] [--deep]`, en lecture seule (aucune requête autre que GET, sur aucun hôte) : une ligne
  par contrôle, `[OK]`, `[INDISPONIBLE]`, `[NON CONFIGURÉ]` ou `[À FAIRE]`, puis `<nom> : <détail>`, dans
  l'ordre config, wallet, firecrawl, webhook, fake, jupiter, jupiter_predict, kalshi, polymarket.
  Plateforme désactivée : non configurée ; prérequis manquant : « à faire » avec le message de `missing()` ;
  sinon une lecture publique GET :
  - fake : hors ligne ;
  - jupiter : `GET /swap/v2/order` sans `taker` (la cotation du client de données) ;
  - jupiter_predict : `GET /prediction/v1/markets/<premier marché déclaré>`, avec la clé d'API ;
  - kalshi : `GET /trade-api/v2/exchange/status`, sans signature, en production en papier, sur l'hôte de
    `environment` en live ;
  - polymarket : Gamma `GET /public-search` (celle de `markets polymarket`).
  Code 0 sans « à faire » ni « indisponible » sur la config et les plateformes activées, 1 sinon, 2 si la
  config est absente ou invalide (sans aucune requête). Wallet, Firecrawl et webhook sont informatifs.
- `doctor --deep` : signature à blanc Jupiter (`GET /swap/v2/order` avec `taker` = wallet, petit montant,
  inspection par `venues/solana_tx.py`, signature locale), jamais `/execute`, jamais le RPC.
- `probe kalshi` : démo seulement ; statut et solde, plan, « oui » exact sur l'entrée, un achat limite d'un
  contrat à 0,01 $ sur le premier marché déclaré (ou `--ticker`), relu, annulé, relu « annulé ».
- `probe polymarket` : lecture seule, garde sur le transport du SDK qui refuse tout ce qui n'est pas GET
  avant l'envoi ; funder, solde pUSD, approbations, ordres ouverts.
- Aucun secret dans la sortie.

Doublures : `tests/fixtures/doctor/doctor_it16.py` (aiguillage de `brotrading.net.TRANSPORT` vers les
doublures gelées de Jupiter, Jupiter Prediction, Kalshi et Gamma, plus un faux Firecrawl) et
`tests/fixtures/polymarket/polymarket_it16.py` (transport du SDK Polymarket). Tout se lance dans le
processus par `brotrading.cli.main` (fixture `cli`). Aucun appel réseau réel : les proxys de
l'environnement pointent vers un port fermé pendant chaque test. Aucune vraie clé.
"""

from __future__ import annotations

import base64
import itertools
import os
import re
import sys
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from solders.keypair import Keypair

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
for _sub in ("doctor", "jupiter", "jupiter_predict", "kalshi", "polymarket"):
    sys.path.insert(0, str(FIXTURES / _sub))

import jupiter_double as jd  # noqa: E402
import jupiter_predict_double as jpd  # noqa: E402
import kalshi_double as kd  # noqa: E402
import polymarket_double as pd  # noqa: E402
from doctor_it16 import FIRECRAWL_URL, GAMMA_HOST, Router  # noqa: E402
from jupiter_hostile import HostileDouble  # noqa: E402
from polymarket_it16 import probe_transport_class  # noqa: E402

LINE = re.compile(r"^\[(OK|INDISPONIBLE|NON CONFIGURÉ|À FAIRE)\] (.+?) : (.*)$")
CHECKS = [
    "config",
    "wallet",
    "firecrawl",
    "webhook",
    "fake",
    "jupiter",
    "jupiter_predict",
    "kalshi",
    "polymarket",
]
DEEP_NAMES = ("deep", "jupiter (signature à blanc)")
WEBHOOK_PORT = 8899
WEBHOOK_URL = f"http://127.0.0.1:{WEBHOOK_PORT}/webhook/tradingview"
DEAD_PROXY = "http://127.0.0.1:9"
L2_NAMES = ("polymarket_api_key", "polymarket_api_secret", "polymarket_passphrase")


# --- outillage -------------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _no_real_network(monkeypatch):
    """Toute requête qui échapperait aux doublures part vers un proxy fermé : elle échoue, sans réseau."""
    for name in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "http_proxy", "all_proxy"):
        monkeypatch.setenv(name, DEAD_PROXY)
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    import brotrading.venues.polymarket as polymarket

    saved = dict(polymarket.ENDPOINTS)
    polymarket.ENDPOINTS.clear()  # hôtes de production : ceux que les doublures servent
    yield
    polymarket.ENDPOINTS.clear()
    polymarket.ENDPOINTS.update(saved)


def _known(result, command: str) -> None:
    assert "choix invalide" not in result.text, (
        f"commande inconnue : `{command}` n'existe pas ({result.text[-400:]})"
    )
    assert "Traceback" not in result.text, result.text[-4000:]


def _checks(text: str) -> list[tuple[str, str, str]]:
    """(nom, statut, détail) de chaque ligne de contrôle, dans l'ordre."""
    found = []
    for raw in text.splitlines():
        match = LINE.match(raw.strip())
        if match:
            found.append((match.group(2).strip(), match.group(1), match.group(3).strip()))
    return found


def _line(checks: list[tuple[str, str, str]], name: str | tuple[str, ...]) -> tuple[str, str]:
    names = (name,) if isinstance(name, str) else name
    rows = [(status, detail) for row_name, status, detail in checks if row_name in names]
    assert len(rows) == 1, f"une ligne « {names[0]} » attendue, trouvé : {checks}"
    return rows[0]


def _platform_names(checks: list[tuple[str, str, str]]) -> list[str]:
    return [name for name, _status, _detail in checks if name not in DEEP_NAMES]


def _usd(params: dict) -> float:
    amount = int(params["amount"])
    if params["inputMint"] == jd.USDC_MINT:
        return amount / 1e6
    if params["inputMint"] == jd.SOL_MINT:
        return amount / 1e9 * 150
    raise AssertionError(f"jeton vendu inattendu : {params['inputMint']}")


class Run:
    def __init__(self, result, router: Router, **journals):
        self.result = result
        self.text = result.text
        self.code = result.code
        self.router = router
        self.checks = _checks(result.text)
        self.journals = journals

    def j(self, name: str) -> list[dict]:
        return self.journals.get(name) or []


class Bench:
    """Données factices construites à l'exécution, coffre en mémoire, doublures dans le processus."""

    def __init__(self, home: Path, cli, tmp_path: Path, monkeypatch) -> None:
        self.home = home
        self.cli = cli
        self.tmp = tmp_path
        self.mp = monkeypatch
        self._seq = itertools.count(1)
        self.solana = Keypair()
        self.evm_key = "0x" + os.urandom(32).hex()
        self.jupiter_key = "jup-doublure-" + os.urandom(12).hex()
        self.firecrawl_key = "fc-" + os.urandom(16).hex()
        self.webhook_secret = "wh-" + os.urandom(16).hex()
        self.kalshi_key_id = str(uuid.uuid4())
        self.l2 = {
            "polymarket_api_key": str(uuid.uuid4()),
            "polymarket_api_secret": base64.urlsafe_b64encode(os.urandom(30)).decode(),
            "polymarket_passphrase": os.urandom(16).hex(),
        }
        self._rsa = None

    # --- clés -------------------------------------------------------------------------------------

    @property
    def wallet_address(self) -> str:
        return str(self.solana.pubkey())

    @property
    def evm_address(self) -> str:
        from eth_account import Account

        return Account.from_key(self.evm_key).address

    @property
    def beacon(self) -> str:
        return pd.deposit_wallets(self.evm_address)[0]

    def _key(self):
        if self._rsa is None:
            self._rsa = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        return self._rsa

    @property
    def pem(self) -> str:
        return (
            self._key()
            .private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
            .decode()
        )

    @property
    def public_pem(self) -> str:
        return (
            self._key()
            .public_key()
            .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
            .decode()
        )

    def pem_path(self) -> str:
        path = self.tmp / "kalshi.pem"
        if not path.exists():
            path.write_text(self.pem, encoding="utf-8")
        return str(path)

    def store(self, name: str, value: str) -> None:
        from brotrading.secrets import SecretStore

        SecretStore().set(name, value)

    def env(self, name: str, value: str) -> None:
        from brotrading.secrets import env_name

        self.mp.setenv(env_name(name), value)

    def wallet(self, solana: bool = True, evm: bool = True) -> None:
        if solana:
            self.store("solana_private_key", str(self.solana))
        if evm:
            self.store("evm_private_key", self.evm_key)

    def l2_stored(self) -> None:
        for name, value in self.l2.items():
            self.store(name, value)

    def secrets(self) -> list[str]:
        values = [
            str(self.solana),
            self.evm_key,
            self.evm_key[2:],
            self.jupiter_key,
            self.firecrawl_key,
            self.webhook_secret,
            self.kalshi_key_id,
            *self.l2.values(),
        ]
        if self._rsa is not None:
            values += [line for line in self.pem.splitlines() if line and not line.startswith("-----")]
        return values

    def no_secret(self, text: str) -> None:
        log_file = self.home / "logs" / "brotrading.log"
        texts = [text, log_file.read_text(encoding="utf-8") if log_file.exists() else ""]
        for where, content in zip(("sortie", "brotrading.log"), texts, strict=True):
            for value in self.secrets():
                assert value not in content, f"secret affiché ({where})"

    # --- configuration ----------------------------------------------------------------------------

    def config(
        self,
        venues: dict | None = None,
        *,
        mode: str = "paper",
        webhook: dict | None = None,
        name: str = "brotrading.yaml",
    ) -> str:
        data: dict = {"mode": mode, "strategy": "demo", "venues": venues if venues is not None else {}}
        data["research"] = {"firecrawl_url": FIRECRAWL_URL}
        if webhook is not None:
            data["tradingview"] = {"webhook": webhook}
        path = self.tmp / name
        path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return str(path)

    def _journal(self, label: str) -> Path:
        path = self.tmp / f"{label}-{next(self._seq)}.jsonl"
        path.write_text("", encoding="utf-8")
        return path

    # --- commandes --------------------------------------------------------------------------------

    def doctor(
        self,
        cfg: str | None,
        *args: str,
        jupiter_plan: dict | None = None,
        hostile: bool = False,
        predict_plan: dict | None = None,
        kalshi_plan: dict | None = None,
        search_plan: dict | None = None,
        faults: dict | None = None,
    ) -> Run:
        import polymarket.clients.secure as secure

        import brotrading.net as net

        jup_j, pred_j, kal_j, gam_j, sdk_j = (
            self._journal(n) for n in ("jupiter", "predict", "kalshi", "gamma", "sdk")
        )
        jupiter = (HostileDouble if hostile else jd.JupiterDouble)(jup_j, jupiter_plan or {})
        predict = jpd.JupiterPredictDouble(pred_j, predict_plan or {})
        kalshi = kd.KalshiDouble(kal_j, {"public_pem": self.public_pem, **(kalshi_plan or {})})
        router = Router(
            jupiter=jupiter.transport().handler,
            jupiter_predict=predict.transport().handler,
            kalshi=kalshi.transport().handler,
            polymarket=pd.search_transport(gam_j, search_plan or {}).handler,
            faults=faults,
        )
        self.mp.setattr(net, "TRANSPORT", router.transport())
        self.mp.setattr(secure, "SyncTransport", probe_transport_class(sdk_j, self.l2["polymarket_api_key"]))
        argv = ["doctor", *(["--config", cfg] if cfg else []), *args]
        result = self.cli(*argv)
        return Run(
            result,
            router,
            jupiter=jd.read_journal(jup_j),
            predict=jpd.read_journal(pred_j),
            kalshi=kd.read_journal(kal_j),
            gamma=pd.read_journal(gam_j),
            sdk=pd.read_journal(sdk_j),
        )

    def probe_kalshi(self, cfg: str, *args: str, stdin: str = "oui\n", plan: dict | None = None) -> Run:
        import brotrading.net as net

        journal = self._journal("kalshi")
        double = kd.KalshiDouble(journal, {"public_pem": self.public_pem, **(plan or {})})
        router = Router(kalshi=double.transport().handler, firecrawl=None)
        self.mp.setattr(net, "TRANSPORT", router.transport())
        result = self.cli("probe", "kalshi", "--config", cfg, *args, stdin=stdin)
        run = Run(result, router, kalshi=kd.read_journal(journal))
        run.double = double
        return run

    def probe_polymarket(self, cfg: str, plan: dict | None = None) -> Run:
        import polymarket.clients.secure as secure

        import brotrading.net as net

        journal = self._journal("sdk")
        router = Router(firecrawl=None)
        self.mp.setattr(net, "TRANSPORT", router.transport())
        cls = probe_transport_class(journal, self.l2["polymarket_api_key"], plan or {})
        self.mp.setattr(secure, "SyncTransport", cls)
        result = self.cli("probe", "polymarket", "--config", cfg, stdin="oui\n")
        return Run(result, router, sdk=pd.read_journal(journal))


@pytest.fixture
def bench(bro_home, cli, tmp_path, monkeypatch) -> Bench:
    return Bench(bro_home, cli, tmp_path, monkeypatch)


def _all_venues(bench: Bench) -> dict:
    return {
        "fake": {"enabled": True},
        "jupiter": {"enabled": True, "pairs": ["SOL/USDC"]},
        "jupiter_predict": {"enabled": True, "markets": [jpd.MARKET_ID]},
        "kalshi": {"enabled": True, "markets": [kd.TICKER]},
        "polymarket": {"enabled": True, "instruments": [pd.MAIN_YES]},
    }


def _only_get(run: Run) -> None:
    assert run.router.methods() <= {"GET"}, [c for c in run.router.calls if c["method"] != "GET"]
    writes = [e for e in run.j("sdk") if e["method"] != "GET"]
    assert not writes, writes


# --- doctor : tout est prêt ------------------------------------------------------------------------


def test_doctor_all_green_reads_each_enabled_platform_once_by_get_and_shows_no_secret(bench):
    bench.wallet()
    bench.env("jupiter_api_key", bench.jupiter_key)
    bench.env("firecrawl_api_key", bench.firecrawl_key)
    bench.env("tradingview_webhook_secret", bench.webhook_secret)
    bench.env("kalshi_api_key_id", bench.kalshi_key_id)
    for name, value in bench.l2.items():
        bench.env(name, value)
    webhook = {"enabled": True, "host": "127.0.0.1", "port": WEBHOOK_PORT}
    cfg = bench.config(_all_venues(bench), webhook=webhook)
    run = bench.doctor(cfg)
    _known(run.result, "doctor")

    assert _platform_names(run.checks) == CHECKS, run.text
    assert [status for _name, status, _detail in run.checks] == ["OK"] * len(CHECKS), run.text
    assert run.code == 0, run.text
    config_detail = _line(run.checks, "config")[1]
    assert cfg in config_detail or str(Path(cfg).resolve()) in config_detail, config_detail
    wallet_detail = _line(run.checks, "wallet")[1].lower()
    assert bench.wallet_address.lower() in wallet_detail and bench.evm_address.lower() in wallet_detail
    assert WEBHOOK_URL in _line(run.checks, "webhook")[1]

    # Lecture seule : rien d'autre que GET, sur aucun hôte ; aucun hôte hors des plateformes activées.
    _only_get(run)
    assert run.router.platforms() == {"jupiter", "jupiter_predict", "kalshi", "polymarket", "firecrawl"}
    # Jupiter : la cotation sans taker, aucune transaction demandée sans --deep.
    quotes = [e for e in run.j("jupiter") if e["kind"] == "quote"]
    assert quotes and all(e["method"] == "GET" and e["path"] == "/swap/v2/order" for e in quotes)
    assert not [e for e in run.j("jupiter") if e["kind"] in ("order", "execute")]
    # Jupiter Prediction : le premier marché déclaré, avec la clé d'API.
    markets = [e for e in run.j("predict") if e["kind"] == "market"]
    assert markets and {e["market_id"] for e in markets} == {jpd.MARKET_ID}, run.j("predict")
    assert all(e["path"] == f"/prediction/v1/markets/{jpd.MARKET_ID}" for e in markets)
    assert {e["api_key"] for e in markets} == {bench.jupiter_key}
    # Kalshi : statut de la plateforme, en production en papier, sans signature.
    status = [e for e in run.j("kalshi") if e["kind"] == "exchange_status"]
    assert status and {e["host"] for e in run.j("kalshi")} == {kd.PROD_HOST}, run.j("kalshi")
    assert all(e["path"] == "/trade-api/v2/exchange/status" and not e["signed"] for e in status)
    # Polymarket : Gamma /public-search, public, sans en-tête d'authentification.
    searches = run.j("gamma")
    assert searches and all(e["host"] == GAMMA_HOST and e["path"] == "/public-search" for e in searches)
    assert all(not e["auth_headers"] for e in searches)
    assert run.j("sdk") == []
    # Firecrawl : la route de santé.
    assert {c["path"] for c in run.router.of("firecrawl")} == {"/health/liveness"}
    bench.no_secret(run.text)


def test_disabled_platforms_are_not_configured_and_never_called(bench):
    cfg = bench.config({"fake": {"enabled": True}})
    run = bench.doctor(cfg)
    _known(run.result, "doctor")
    assert _platform_names(run.checks) == CHECKS, run.text
    assert _line(run.checks, "fake")[0] == "OK"
    for name in ("jupiter", "jupiter_predict", "kalshi", "polymarket"):
        assert _line(run.checks, name)[0] == "NON CONFIGURÉ", run.text
    assert run.code == 0, run.text
    assert run.router.platforms() <= {"firecrawl"}, run.router.calls  # FAKE est hors ligne
    assert run.j("sdk") == []


def test_doctor_reads_brotrading_yaml_of_the_current_folder_by_default(bench, tmp_path):
    bench.config({"fake": {"enabled": True}}, name="brotrading.yaml")
    run = bench.doctor(None)
    _known(run.result, "doctor")
    status, detail = _line(run.checks, "config")
    assert status == "OK" and "brotrading.yaml" in detail, run.text
    assert run.code == 0, run.text


# --- doctor : prérequis manquants, plateformes indisponibles ----------------------------------------


TODO_CASES = {
    "predict-sans-cle": (
        "paper",
        "jupiter_predict",
        {"jupiter_predict": {"enabled": True, "markets": ["POLY-601826"]}},
    ),
    "fake-en-live": ("live", "fake", {"fake": {"enabled": True}}),
    "polymarket-live-sans-l2": ("live", "polymarket", None),
    "kalshi-live-sans-cle": ("live", "kalshi", None),
}


@pytest.mark.parametrize("case", list(TODO_CASES))
def test_missing_prerequisite_is_a_todo_with_the_venue_message_and_exits_1(bench, case):
    from brotrading.config import load_config
    from brotrading.secrets import SecretStore
    from brotrading.venues import VENUES, VenueContext

    mode, name, venues = TODO_CASES[case]
    if case == "polymarket-live-sans-l2":
        bench.wallet(solana=False, evm=True)
        venues = {
            "polymarket": {
                "enabled": True,
                "instruments": [pd.MAIN_YES],
                "signature_type": "deposit",
                "funder": bench.beacon,
            },
        }
    if case == "kalshi-live-sans-cle":
        venues = {"kalshi": {"enabled": True, "markets": [kd.TICKER], "private_key_path": bench.pem_path()}}
    cfg = bench.config(venues, mode=mode)
    run = bench.doctor(cfg)
    _known(run.result, "doctor")

    loaded = load_config(cfg)
    expected = VENUES[name].missing(VenueContext(loaded, loaded.mode, bench.home, SecretStore()))
    assert expected, "le cas doit manquer d'un prérequis"
    status, detail = _line(run.checks, name)
    assert status == "À FAIRE", run.text
    assert expected in detail, (expected, detail)
    assert run.code == 1, run.text
    assert name not in run.router.platforms(), run.router.calls  # rien n'est lu pour cette plateforme
    _only_get(run)
    bench.no_secret(run.text)


UNAVAILABLE_CASES = {
    "jupiter-http-403": ("jupiter", {"jupiter": {"enabled": True}}, {"jupiter": 403}, None),
    "predict-http-401": (
        "jupiter_predict",
        {"jupiter_predict": {"enabled": True, "markets": ["POLY-601826"]}},
        {"jupiter_predict": 401},
        None,
    ),
    "kalshi-http-403": (
        "kalshi",
        {"kalshi": {"enabled": True, "markets": [kd.TICKER]}},
        {"kalshi": 403},
        None,
    ),
    "polymarket-injoignable": (
        "polymarket",
        {"polymarket": {"enabled": True, "instruments": [pd.MAIN_YES]}},
        {"polymarket": "down"},
        None,
    ),
    "polymarket-http-500": (
        "polymarket",
        {"polymarket": {"enabled": True, "instruments": [pd.MAIN_YES]}},
        None,
        {"search": "500"},
    ),
}


@pytest.mark.parametrize("case", list(UNAVAILABLE_CASES))
def test_unreachable_host_or_http_error_is_unavailable_and_exits_1(bench, case):
    name, venues, faults, search_plan = UNAVAILABLE_CASES[case]
    bench.env("jupiter_api_key", bench.jupiter_key)
    cfg = bench.config({"fake": {"enabled": True}, **venues})
    run = bench.doctor(cfg, faults=faults, search_plan=search_plan)
    _known(run.result, "doctor")
    status, detail = _line(run.checks, name)
    assert status == "INDISPONIBLE", run.text
    assert detail, "la raison est donnée"
    assert _line(run.checks, "fake")[0] == "OK"
    assert run.code == 1, run.text
    assert run.router.of(name), "la lecture publique a été tentée"
    _only_get(run)
    bench.no_secret(run.text)


@pytest.mark.parametrize(
    ("mode", "environment", "host"),
    [("paper", "demo", kd.PROD_HOST), ("live", "demo", kd.DEMO_HOST), ("live", "production", kd.PROD_HOST)],
    ids=["papier-production", "live-demo", "live-production"],
)
def test_kalshi_status_is_read_on_production_in_paper_and_on_the_environment_host_in_live(
    bench, mode, environment, host
):
    bench.env("kalshi_api_key_id", bench.kalshi_key_id)
    venue = {
        "enabled": True,
        "environment": environment,
        "markets": [kd.TICKER],
        "private_key_path": bench.pem_path(),
    }
    cfg = bench.config({"kalshi": venue}, mode=mode)
    run = bench.doctor(cfg)
    _known(run.result, "doctor")
    assert _line(run.checks, "kalshi")[0] == "OK", run.text
    assert run.code == 0, run.text
    entries = run.j("kalshi")
    assert entries and {e["host"] for e in entries} == {host}, entries
    assert [e["path"] for e in entries if e["kind"] == "exchange_status"], entries
    assert all(e["method"] == "GET" and not e["signed"] for e in entries), entries
    _only_get(run)
    bench.no_secret(run.text)


# --- doctor : contrôles informatifs ------------------------------------------------------------------


@pytest.mark.parametrize("fault", ["down", 500], ids=["injoignable", "http-500"])
def test_wallet_firecrawl_and_webhook_are_informative_and_never_change_the_exit_code(bench, fault):
    cfg = bench.config({"fake": {"enabled": True}}, webhook={"enabled": True, "port": WEBHOOK_PORT})
    run = bench.doctor(cfg, faults={"firecrawl": fault})
    _known(run.result, "doctor")
    status, detail = _line(run.checks, "wallet")
    assert status == "NON CONFIGURÉ" and "brotrading wallet import" in detail, run.text
    status, detail = _line(run.checks, "firecrawl")
    assert status == "INDISPONIBLE" and detail, run.text
    status, detail = _line(run.checks, "webhook")
    assert status == "À FAIRE" and "brotrading secret set tradingview_webhook_secret" in detail, run.text
    assert _line(run.checks, "fake")[0] == "OK"
    assert run.code == 0, run.text
    assert {c["path"] for c in run.router.of("firecrawl")} == {"/health/liveness"}
    _only_get(run)


@pytest.mark.parametrize("case", ["desactive", "sans-secret", "secret-court", "bon-secret"])
def test_webhook_check_states_and_never_shows_the_secret(bench, case):
    webhook = {"enabled": case != "desactive", "host": "127.0.0.1", "port": WEBHOOK_PORT}
    if case == "secret-court":
        bench.webhook_secret = os.urandom(8).hex()[:15]  # 15 caractères : trop court
    if case in ("secret-court", "bon-secret"):
        bench.store("tradingview_webhook_secret", bench.webhook_secret)
    cfg = bench.config({"fake": {"enabled": True}}, webhook=webhook)
    run = bench.doctor(cfg)
    _known(run.result, "doctor")
    status, detail = _line(run.checks, "webhook")
    if case == "desactive":
        assert status == "NON CONFIGURÉ", run.text
    elif case == "bon-secret":
        assert status == "OK" and WEBHOOK_URL in detail, run.text
    else:
        assert status == "À FAIRE", run.text
        assert "brotrading secret set tradingview_webhook_secret" in detail, run.text
    assert run.code == 0, run.text
    assert bench.webhook_secret not in run.text
    bench.no_secret(run.text)


@pytest.mark.parametrize("keys", ["aucune", "les-deux", "solana-seule"])
def test_wallet_shows_public_addresses_from_the_vault_without_network_and_never_a_key(bench, keys):
    if keys != "aucune":
        bench.wallet(solana=True, evm=keys == "les-deux")
    cfg = bench.config({"fake": {"enabled": True}})
    run = bench.doctor(cfg)
    _known(run.result, "doctor")
    status, detail = _line(run.checks, "wallet")
    if keys == "aucune":
        assert status == "NON CONFIGURÉ" and "brotrading wallet import" in detail, run.text
    else:
        assert bench.wallet_address in detail, run.text
    if keys == "les-deux":
        assert status == "OK" and bench.evm_address.lower() in detail.lower(), run.text
    assert run.code == 0, run.text
    assert run.router.platforms() <= {"firecrawl"}, run.router.calls  # adresses lues sans réseau
    assert run.j("sdk") == []
    bench.no_secret(run.text)


# --- doctor : configuration absente ou invalide -----------------------------------------------------


@pytest.mark.parametrize("case", ["absente", "yaml-illisible", "cle-inconnue", "secret-dans-la-config"])
def test_missing_or_invalid_config_exits_2_without_any_request(bench, tmp_path, case):
    path = tmp_path / "brotrading.yaml"
    if case == "yaml-illisible":
        path.write_text("mode: [paper\nstrategy: demo\n", encoding="utf-8")
    elif case == "cle-inconnue":
        path.write_text("strategy: demo\nvenues:\n  binance:\n    enabled: true\n", encoding="utf-8")
    elif case == "secret-dans-la-config":
        path.write_text(f"strategy: demo\nstrategies:\n  demo:\n    note: {bench.solana}\n", encoding="utf-8")
    cfg = str(path if case != "absente" else tmp_path / "absente.yaml")
    run = bench.doctor(cfg, "--deep")
    _known(run.result, "doctor")
    assert run.code == 2, run.text
    assert "configuration" in run.text.lower(), run.text
    assert run.router.calls == [], run.router.calls
    assert run.j("sdk") == []
    assert not [c for c in run.checks if c[0] in CHECKS[4:]], run.text  # aucune plateforme lue
    bench.no_secret(run.text)


# --- doctor --deep : signature à blanc Jupiter ------------------------------------------------------


def _deep_config(bench: Bench) -> str:
    bench.env("jupiter_api_key", bench.jupiter_key)
    return bench.config({"jupiter": {"enabled": True, "pairs": ["SOL/USDC"]}})


def _no_execute_no_rpc(run: Run) -> None:
    assert not [c for c in run.router.calls if c["path"].endswith("/execute")], run.router.calls
    assert not [e for e in run.j("jupiter") if e["kind"] in ("execute", "rpc")], run.j("jupiter")
    assert run.router.platforms() <= {"jupiter", "firecrawl"}, run.router.calls  # ni RPC ni autre hôte
    _only_get(run)


@pytest.mark.parametrize("variant", ["simple", "realiste"])
def test_deep_signs_a_small_dry_run_order_for_the_wallet_and_never_executes(bench, variant):
    bench.wallet(solana=True, evm=False)
    cfg = _deep_config(bench)
    if variant == "simple":
        run = bench.doctor(cfg, "--deep")
    else:  # Compute Budget, compte associé, pourboire, Jupiter v6 : une vraie forme de swap, à signer
        run = bench.doctor(cfg, "--deep", hostile=True, jupiter_plan={"orders": ["legit_full"]})
    _known(run.result, "doctor --deep")
    assert _line(run.checks, DEEP_NAMES)[0] == "OK", run.text
    assert _line(run.checks, "jupiter")[0] == "OK", run.text
    assert run.code == 0, run.text
    orders = [e for e in run.j("jupiter") if e["kind"] == "order"]
    assert orders, run.j("jupiter")
    for entry in orders:
        assert entry["method"] == "GET" and entry["path"] == "/swap/v2/order"
        assert entry["params"]["taker"] == bench.wallet_address
        assert 0 < _usd(entry["params"]) <= 10, entry["params"]  # petit montant
    _no_execute_no_rpc(run)
    bench.no_secret(run.text)


@pytest.mark.parametrize("attack", ["drain", "approve", "unknown_program"])
def test_deep_refuses_a_transaction_that_fails_inspection(bench, attack):
    bench.wallet(solana=True, evm=False)
    cfg = _deep_config(bench)
    run = bench.doctor(cfg, "--deep", hostile=True, jupiter_plan={"orders": [attack]})
    _known(run.result, "doctor --deep")
    status, _detail = _line(run.checks, DEEP_NAMES)
    assert status != "OK", run.text
    assert run.code == 1, run.text
    assert [e for e in run.j("jupiter") if e["kind"] == "order" and e["outcome"] == attack], run.j("jupiter")
    _no_execute_no_rpc(run)
    bench.no_secret(run.text)


@pytest.mark.parametrize("case", ["http-400", "sans-transaction"])
def test_deep_order_that_does_not_come_is_not_ok_and_exits_1(bench, case):
    bench.wallet(solana=True, evm=False)
    cfg = _deep_config(bench)
    if case == "http-400":
        run = bench.doctor(cfg, "--deep", faults={"jupiter_order": 400})
    else:
        run = bench.doctor(cfg, "--deep", jupiter_plan={"orders": ["unbuildable"]})
    _known(run.result, "doctor --deep")
    status, detail = _line(run.checks, DEEP_NAMES)
    if case == "http-400":
        assert status == "INDISPONIBLE" and detail, run.text
    else:
        assert status != "OK", run.text
    assert run.code == 1, run.text
    _no_execute_no_rpc(run)


def test_deep_without_a_solana_key_is_a_todo_and_asks_for_no_transaction(bench):
    cfg = _deep_config(bench)
    run = bench.doctor(cfg, "--deep")
    _known(run.result, "doctor --deep")
    status, detail = _line(run.checks, DEEP_NAMES)
    assert status == "À FAIRE" and "brotrading wallet import --solana" in detail, run.text
    assert run.code == 1, run.text
    assert not [c for c in run.router.of("jupiter") if c["params"].get("taker")], run.router.calls
    _no_execute_no_rpc(run)


def test_deep_with_jupiter_disabled_says_so_and_calls_nothing(bench):
    bench.wallet(solana=True, evm=False)
    cfg = bench.config({"fake": {"enabled": True}})
    run = bench.doctor(cfg, "--deep")
    _known(run.result, "doctor --deep")
    assert _line(run.checks, DEEP_NAMES)[0] == "NON CONFIGURÉ", run.text
    assert run.code == 0, run.text
    assert not run.router.of("jupiter"), run.router.calls
    _only_get(run)


# --- probe kalshi -----------------------------------------------------------------------------------


def _kalshi_config(bench: Bench, *, mode: str = "paper", environment: str = "demo") -> str:
    bench.env("kalshi_api_key_id", bench.kalshi_key_id)
    venue = {
        "enabled": True,
        "environment": environment,
        "markets": [kd.TICKER, kd.OTHER],
        "private_key_path": bench.pem_path(),
    }
    return bench.config({"kalshi": venue}, mode=mode)


def _kinds(run: Run) -> list[str]:
    return [e["kind"] for e in run.j("kalshi")]


def _plan_shown(text: str, ticker: str) -> None:
    assert ticker in text, text
    assert re.search(r"\b1 contrat", text), text
    assert re.search(r"0[.,]010*\b", text), text


def test_probe_kalshi_refuses_production_without_any_request(bench):
    cfg = _kalshi_config(bench, mode="live", environment="production")
    run = bench.probe_kalshi(cfg)
    _known(run.result, "probe kalshi")
    assert run.code == 2, run.text
    assert "démo" in run.text.lower(), run.text
    assert run.router.calls == [] and run.j("kalshi") == []
    bench.no_secret(run.text)


@pytest.mark.parametrize("mode", ["paper", "live"])
def test_probe_kalshi_buys_one_contract_at_the_lowest_price_on_demo_then_cancels_it(bench, mode):
    cfg = _kalshi_config(bench, mode=mode)
    run = bench.probe_kalshi(cfg)
    _known(run.result, "probe kalshi")
    assert run.code == 0, run.text
    entries = run.j("kalshi")
    assert entries and {e["host"] for e in entries} == {kd.DEMO_HOST}, entries  # jamais la production
    assert {c["host"] for c in run.router.calls} == {kd.DEMO_HOST}
    kinds = _kinds(run)
    creates = [e for e in entries if e["kind"] == "create_order"]
    cancels = [e for e in entries if e["kind"] == "cancel_order"]
    assert len(creates) == 1 and len(cancels) == 1, kinds
    order = creates[0]
    assert order["outcome"] == "ok", order  # accepté par la doublure (forme V2)
    body = order["body"]
    assert body["ticker"] == kd.TICKER and body["side"] == "bid", body
    assert Decimal(body["price"]) == Decimal("0.01") and Decimal(body["count"]) == 1, body
    methods = [e["method"] for e in entries]
    assert (
        methods.count("POST") == 1
        and methods.count("DELETE") == 1
        and set(methods) <= {"GET", "POST", "DELETE"}
    )

    first_write = kinds.index("create_order")
    assert "exchange_status" in kinds[:first_write] and "balance" in kinds[:first_write], kinds
    for entry in entries:
        if entry["path"].startswith("/trade-api/v2/portfolio"):
            assert entry["signed"] and entry["sig_ok"] is True and entry["key_id"] == bench.kalshi_key_id, (
                entry
            )
    cancel_at = kinds.index("cancel_order")
    reads = {"order", "orders_list"}
    assert reads & set(kinds[first_write + 1 : cancel_at]), kinds  # relu avant l'annulation
    assert reads & set(kinds[cancel_at + 1 :]), kinds  # relu après
    assert [o["status"] for o in run.double._orders.values()] == ["canceled"]

    assert "250" in run.result.out, run.text  # solde lu (250 $)
    last = run.result.out.strip().splitlines()[-1]
    assert "annulé" in last, last
    bench.no_secret(run.text)


def test_probe_kalshi_ticker_option_chooses_the_market(bench):
    cfg = _kalshi_config(bench)
    run = bench.probe_kalshi(cfg, "--ticker", kd.OTHER)
    _known(run.result, "probe kalshi")
    assert run.code == 0, run.text
    creates = [e for e in run.j("kalshi") if e["kind"] == "create_order"]
    assert len(creates) == 1 and creates[0]["outcome"] == "ok", creates
    assert creates[0]["body"]["ticker"] == kd.OTHER and creates[0]["body"]["exchange_index"] == 0
    assert [o["status"] for o in run.double._orders.values()] == ["canceled"]
    assert {e["host"] for e in run.j("kalshi")} == {kd.DEMO_HOST}


@pytest.mark.parametrize("answer", ["non\n", "\n", "", "o\n", "yes\n", "ouii\n"])
def test_probe_kalshi_without_an_exact_oui_sends_no_write(bench, answer):
    cfg = _kalshi_config(bench)
    run = bench.probe_kalshi(cfg, stdin=answer)
    _known(run.result, "probe kalshi")
    assert run.code == 1, run.text
    _plan_shown(run.text, kd.TICKER)  # le plan est affiché avant la question
    assert {e["method"] for e in run.j("kalshi")} <= {"GET"}, run.j("kalshi")
    assert not {"create_order", "cancel_order"} & set(_kinds(run))
    assert {c["method"] for c in run.router.calls} <= {"GET"}
    assert {c["host"] for c in run.router.calls} <= {kd.DEMO_HOST}
    bench.no_secret(run.text)


def test_probe_kalshi_without_a_key_id_sends_no_write(bench):
    cfg = _kalshi_config(bench)
    bench.mp.delenv("BROTRADING_KALSHI_API_KEY_ID")
    run = bench.probe_kalshi(cfg)
    _known(run.result, "probe kalshi")
    assert run.code != 0, run.text
    assert {c["method"] for c in run.router.calls} <= {"GET"}
    bench.no_secret(run.text)


# --- probe polymarket -------------------------------------------------------------------------------


def _polymarket_config(bench: Bench) -> str:
    venue = {
        "enabled": True,
        "instruments": [pd.MAIN_YES],
        "signature_type": "deposit",
        "funder": bench.beacon,
    }
    return bench.config({"polymarket": venue})


def _sdk_calls(run: Run) -> list[tuple[str, str, str]]:
    return [(e["method"], e["host"], e["path"]) for e in run.j("sdk")]


def _read_only(run: Run) -> None:
    writes = [c for c in _sdk_calls(run) if c[0] != "GET"]
    assert not writes, f"requête non GET arrivée à la doublure : {writes}"
    assert {c["method"] for c in run.router.calls} <= {"GET"}, run.router.calls


def test_probe_polymarket_shows_funder_balance_approvals_and_open_orders_read_only(bench):
    bench.wallet(solana=False, evm=True)
    bench.l2_stored()
    cfg = _polymarket_config(bench)
    run = bench.probe_polymarket(cfg)
    _known(run.result, "probe polymarket")
    assert run.code == 0, run.text
    text = run.text
    assert bench.beacon.lower() in text.lower(), text  # funder
    assert re.search(r"\b250[.,]50*\b", text), text  # solde pUSD : 250 500 000 unités = 250,5
    assert any(
        re.search(r"ordre", line, re.IGNORECASE) and re.search(r"\b3\b", line) for line in text.splitlines()
    ), text
    approvals = [line for line in text.splitlines() if "approbation" in line.lower()]
    assert approvals and not re.search(r"manquant|incompl", " ".join(approvals), re.IGNORECASE), text

    _read_only(run)
    paths = {path for _method, _host, path in _sdk_calls(run)}
    assert "/balance-allowance" in paths, paths
    assert paths & {"/data/orders", "/data/wallet-open-orders"}, paths
    keys = {e["poly_api_key"] for e in run.j("sdk") if e["poly_api_key"]}
    assert keys == {bench.l2["polymarket_api_key"]}, "les identifiants L2 rangés sont ceux utilisés"
    assert not [c for c in _sdk_calls(run) if c[2] == "/submit" or "drpc" in c[1] or "polygon" in c[1]]
    bench.no_secret(text)


def test_probe_polymarket_reports_missing_approvals_and_still_exits_0(bench):
    bench.wallet(solana=False, evm=True)
    bench.l2_stored()
    cfg = _polymarket_config(bench)
    run = bench.probe_polymarket(cfg, {"approvals": "missing"})
    _known(run.result, "probe polymarket")
    assert run.code == 0, run.text
    assert re.search(r"manquant|incompl", run.text, re.IGNORECASE), run.text
    _read_only(run)
    bench.no_secret(run.text)


def test_probe_polymarket_without_l2_credentials_points_to_setup_without_any_request(bench):
    bench.wallet(solana=False, evm=True)
    cfg = _polymarket_config(bench)
    run = bench.probe_polymarket(cfg)
    _known(run.result, "probe polymarket")
    assert run.code == 1, run.text
    assert "brotrading polymarket setup" in run.text, run.text
    assert run.j("sdk") == [] and run.router.calls == []
    bench.no_secret(run.text)


def test_probe_polymarket_without_an_evm_key_sends_nothing(bench):
    bench.l2_stored()
    cfg = _polymarket_config(bench)
    run = bench.probe_polymarket(cfg)
    _known(run.result, "probe polymarket")
    assert run.code != 0, run.text
    assert run.j("sdk") == [] and run.router.calls == []
    bench.no_secret(run.text)


@pytest.mark.parametrize("keys", ["401", "absent"], ids=["refusees", "inconnues"])
def test_probe_polymarket_inactive_credentials_stop_before_any_write_reaches_polymarket(bench, keys):
    bench.wallet(solana=False, evm=True)
    bench.l2_stored()
    cfg = _polymarket_config(bench)
    run = bench.probe_polymarket(cfg, {"keys": keys})
    _known(run.result, "probe polymarket")
    assert run.code == 1, run.text
    assert "brotrading polymarket setup" in run.text, run.text
    assert run.j("sdk"), "les identifiants ont été vérifiés"
    _read_only(run)  # le SDK voulait `POST /auth/api-key` : la garde l'a refusé avant l'envoi
    assert not [c for c in _sdk_calls(run) if c[2] in ("/auth/api-key", "/auth/derive-api-key")]
    bench.no_secret(run.text)


def test_probe_polymarket_undeployed_wallet_stops_without_any_write(bench):
    bench.wallet(solana=False, evm=True)
    bench.l2_stored()
    cfg = _polymarket_config(bench)
    run = bench.probe_polymarket(cfg, {"deployed": "none"})
    _known(run.result, "probe polymarket")
    assert run.code == 1, run.text
    _read_only(run)
    bench.no_secret(run.text)
