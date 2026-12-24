"""`brotrading doctor [--deep]` (IT-16, D-033) : diagnostic en lecture seule.

Une ligne par contrôle, `[ÉTAT] nom : détail`, dans cet ordre : config, wallet, firecrawl, webhook, puis
chaque plateforme (fake, jupiter, jupiter_predict, kalshi, polymarket), puis la signature à blanc avec
`--deep`.

- Lecture seule : aucune requête autre que GET, sur aucun hôte, même avec `--deep` (jamais `/execute`,
  jamais d'envoi au RPC).
- Code de sortie : 0 sans « à faire » ni « indisponible » sur la config, les plateformes activées et la
  signature à blanc ; 1 sinon ; 2 si la config est invalide (aucune requête). `wallet`, `firecrawl` et
  `webhook` sont informatifs.
- Aucun secret affiché : adresses publiques seulement ; tout texte d'erreur passe par le masque.

Lectures publiques (D-035) : une requête GET par plateforme activée et prête, en un seul essai :
- jupiter : `GET /swap/v2/order` sans `taker` (une cotation, comme le client de données) ;
- jupiter_predict : `GET /prediction/v1/markets/<premier marché déclaré>`, avec la clé d'API ;
- kalshi : `GET /trade-api/v2/exchange/status`, non signé, sur la production en papier et sur l'hôte de
  `environment` en live ;
- polymarket : Gamma `GET /public-search` (public) ;
- fake : hors ligne.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

OK, UNAVAILABLE, NOT_CONFIGURED, TODO = "OK", "INDISPONIBLE", "NON CONFIGURÉ", "À FAIRE"
PLATFORMS = ("fake", "jupiter", "jupiter_predict", "kalshi", "polymarket")
READ_TIMEOUT = 10.0
DEEP_MAX_USD = Decimal(10)  # plafond de la signature à blanc (D-035, D-038)


@dataclass(frozen=True)
class Check:
    name: str
    status: str
    detail: str
    counts: bool = False  # compte dans le code de sortie

    @property
    def failing(self) -> bool:
        return self.counts and self.status in (TODO, UNAVAILABLE)

    def line(self) -> str:
        return f"[{self.status}] {self.name} : {self.detail}"


def _clean(text: object) -> str:
    from brotrading.logs import mask
    from brotrading.redact import mask_secrets

    return mask(mask_secrets(str(text)))


def run_doctor(config_path: str, deep: bool, out: Callable[[str], None], err: Callable[[str], None]) -> int:
    from brotrading.app import prepare
    from brotrading.config import ConfigError

    try:
        prepared = prepare(config_path)
    except ConfigError as exc:
        err(f"erreur : {_clean(exc)}")
        err("Corrigez la configuration, puis relancez `brotrading doctor`.")
        return 2
    config = prepared.config
    store, store_problem = _store()
    _register_known_secrets(store)
    mode = "papier" if config.mode == "paper" else "live"
    checks = [Check("config", OK, f"{config_path} (mode {mode}, stratégie {prepared.strategy.name})", True)]
    emit = _emitter(out, checks)
    emit(checks[0])
    emit(_wallet(store, store_problem))
    emit(_firecrawl(config, store))
    emit(_webhook(config, store))
    for name in PLATFORMS:
        emit(_platform(name, config, store))
    updown = prepared.strategy.name == "updown"
    if updown or config.llm.resource:
        emit(_llm(config, store))
    if deep:
        emit(_deep(config, store))
        if updown:
            emit(_llm_call(config, store))
    failing = [check for check in checks if check.failing]
    out("")
    out("Tout est prêt." if not failing else f"{len(failing)} point(s) à régler : voir les lignes ci-dessus.")
    return 1 if failing else 0


def _emitter(out: Callable[[str], None], checks: list[Check]) -> Callable[[Check], None]:
    def emit(check: Check) -> None:
        if check is not checks[0]:
            checks.append(check)
        out(_clean(check.line()))

    return emit


def _store():
    from brotrading.secrets import SecretStore, SecretStoreError

    try:
        return SecretStore(), None
    except SecretStoreError as exc:
        return None, str(exc)


def _secret(store, name: str) -> str | None:
    import os

    from brotrading.secrets import SecretStoreError, env_name

    if store is None:
        return os.environ.get(env_name(name)) or None
    try:
        value = store.get(name)
    except SecretStoreError:
        return None
    return value.get_secret_value() if value is not None else None


def _register_known_secrets(store) -> None:
    """Toute valeur rangée passe au masque avant le moindre affichage."""
    from brotrading.logs import register_secret
    from brotrading.secrets import KNOWN_SECRETS

    for name in KNOWN_SECRETS:
        value = _secret(store, name)
        if value:
            register_secret(value)


# --- Contrôles hors plateformes ----------------------------------------------------------------------


def _wallet(store, store_problem: str | None) -> Check:
    from brotrading.secrets import EVM_KEY, SOLANA_KEY
    from brotrading.wallet import WalletError, evm_address_from_key, parse_solana_secret

    if store is None:
        return Check("wallet", UNAVAILABLE, f"coffre illisible ({store_problem})")
    parts, problems = [], []
    rows = (
        ("Solana", SOLANA_KEY, "--solana", lambda v: str(parse_solana_secret(v).pubkey())),
        ("EVM", EVM_KEY, "--evm", evm_address_from_key),
    )
    for label, name, flag, address_of in rows:
        value = _secret(store, name)
        if value is None:
            parts.append(f"{label} non configuré (`brotrading wallet import {flag}`)")
            continue
        try:
            parts.append(f"{label} {address_of(value)}")
        except WalletError:
            problems.append(f"clé {label} illisible : réimportez-la (`brotrading wallet import {flag}`)")
    if problems:
        return Check("wallet", TODO, " ; ".join(problems + parts))
    if all("non configuré" in part for part in parts):
        return Check("wallet", NOT_CONFIGURED, "aucune clé (`brotrading wallet import --solana` ou `--evm`)")
    return Check("wallet", OK, " ; ".join(parts))


def _firecrawl(config, store) -> Check:
    from brotrading.research import ResearchError
    from brotrading.research.firecrawl import FirecrawlProvider
    from brotrading.secrets import FIRECRAWL_API_KEY

    url = config.research.firecrawl_url
    timeout = min(config.research.timeout_secs, READ_TIMEOUT)
    provider = FirecrawlProvider(url, _secret(store, FIRECRAWL_API_KEY), timeout)
    try:
        provider.health()
    except ResearchError as exc:
        return Check("firecrawl", UNAVAILABLE, f"{exc} (facultatif : seule `self.research` en dépend)")
    return Check("firecrawl", OK, f"{url} répond")


def _webhook(config, store) -> Check:
    from brotrading.secrets import WEBHOOK_SECRET
    from brotrading.signals.webhook import MIN_SECRET_LENGTH, ROUTE, is_local_host

    cfg = config.tradingview.webhook
    if not cfg.enabled:
        return Check("webhook", NOT_CONFIGURED, "désactivé (tradingview.webhook.enabled: false)")
    if config.mode == "live":
        detail = "refusé en réel, TradingView ne sert qu'à valider : tradingview.webhook.enabled: false"
        return Check("webhook", TODO, detail)
    secret = _secret(store, WEBHOOK_SECRET)
    command = f"`brotrading secret set {WEBHOOK_SECRET}`"
    if not secret:
        detail = f"aucun secret : rangez-en un d'au moins {MIN_SECRET_LENGTH} caractères avec {command}"
        return Check("webhook", TODO, detail)
    if len(secret.strip()) < MIN_SECRET_LENGTH:  # comme le nœud (D-037)
        detail = f"secret trop court, il faut au moins {MIN_SECRET_LENGTH} caractères : {command}"
        return Check("webhook", TODO, detail)
    host = f"[{cfg.host}]" if ":" in cfg.host else cfg.host
    detail = f"http://{host}:{cfg.port}{ROUTE}"
    if not is_local_host(cfg.host):
        detail += " (exposé au réseau : préférez un tunnel HTTPS)"
    return Check("webhook", OK, detail)


# --- Plateformes ---------------------------------------------------------------------------------------


def _platform(name: str, config, store) -> Check:
    from brotrading.paths import data_dir
    from brotrading.venues import VENUES, VenueContext

    if not getattr(config.venues, name).enabled:
        return Check(name, NOT_CONFIGURED, "désactivée", False)
    ctx = VenueContext(config=config, mode=config.mode, base=data_dir(), store=store)
    reason = VENUES[name].missing(ctx)
    if reason:
        return Check(name, TODO, reason, True)
    read = READS.get(name)
    if read is None:
        return Check(name, OK, "hors ligne (plateforme simulée)", True)
    try:
        detail = read(config, store)
    except ReadError as exc:
        return Check(name, UNAVAILABLE, str(exc), True)
    except Exception as exc:  # noqa: BLE001 - toute autre erreur de lecture : indisponible, avec sa nature
        return Check(name, UNAVAILABLE, f"lecture impossible ({type(exc).__name__})", True)
    return Check(name, OK, detail, True)


class ReadError(Exception):
    """Lecture publique impossible : la raison, en français, sans secret."""


def _get(base_url: str, path: str, params: dict | None = None, headers: dict | None = None) -> object:
    """Une requête GET, un seul essai ; rend le JSON, ou lève `ReadError` avec la raison."""
    import httpx

    from brotrading import net

    host = httpx.URL(base_url).host
    try:
        with net.client(base_url, headers=headers, timeout=READ_TIMEOUT) as client:
            response = client.get(path, params=params)
    except httpx.TimeoutException:
        raise ReadError(f"{host} injoignable : pas de réponse en {READ_TIMEOUT:g} s") from None
    except httpx.HTTPError as exc:
        raise ReadError(f"{host} injoignable ({type(exc).__name__})") from None
    if response.status_code >= 400:
        raise ReadError(f"{host}{path} : HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError:
        status = response.status_code
        raise ReadError(f"{host}{path} : réponse qui n'est pas du JSON (HTTP {status})") from None


def _read_jupiter(config, store) -> str:
    from decimal import Decimal

    from brotrading.secrets import JUPITER_API_KEY
    from brotrading.venues.jupiter.http import BASE_URL
    from brotrading.venues.jupiter.instruments import pairs

    cfg = config.venues.jupiter
    pair = pairs(cfg)[0]
    key = _secret(store, JUPITER_API_KEY)
    params = {
        "inputMint": pair.quote.mint,
        "outputMint": pair.base.mint,
        "amount": str(pair.quote.to_units(Decimal(str(cfg.probe_amount)))),
    }
    body = _get(BASE_URL, "/swap/v2/order", params, {"x-api-key": key} if key else None)
    if not isinstance(body, dict) or not body.get("outAmount"):
        raise ReadError("cotation illisible (/swap/v2/order)")
    detail = f"cotation {pair.quote.symbol} → {pair.base.symbol} reçue"
    if not key:
        detail += " (sans clé d'API : 0,5 requête/s au plus ; `brotrading secret set jupiter_api_key`)"
    return detail


def _foundry(config, store):
    from brotrading.llm import Budget, FoundryClaude
    from brotrading.paths import data_dir
    from brotrading.secrets import AZURE_FOUNDRY_API_KEY

    budget = Budget(data_dir() / "updown" / "llm", config.llm.max_usd_per_day)
    return FoundryClaude(config.llm, _secret(store, AZURE_FOUNDRY_API_KEY), budget)


def _llm(config, store) -> Check:
    problem = _foundry(config, store).problem()
    if problem:
        return Check("llm", TODO, problem, True)
    detail = f"{config.llm.deployment} sur {config.llm.resource} (non appelé ; `--deep` l'appelle une fois)"
    return Check("llm", OK, detail, True)


def _llm_call(config, store) -> Check:
    from brotrading.llm import LlmError

    schema = {"type": "object", "properties": {"p_up": {"type": "number"}}, "required": ["p_up"],
              "additionalProperties": False}  # fmt: skip
    try:
        reply = _foundry(config, store).ask("Réponds au format demandé.", "Rends p_up = 0.5.", schema)
    except LlmError as exc:
        return Check(LLM_CALL, UNAVAILABLE, str(exc), True)
    cost = f"{reply.cost_usd:.3f}".replace(".", ",")
    return Check(LLM_CALL, OK, f"{reply.model} répond en {reply.latency_secs:.1f} s, coût {cost} $", True)


def _read_predict(config, store) -> str:
    from brotrading.secrets import JUPITER_API_KEY
    from brotrading.venues.jupiter_predict.http import BASE_URL

    if config.venues.jupiter_predict.series:
        from brotrading.updown import clock
        from brotrading.updown.commands import Problem, current_round

        try:
            found = current_round(clock.now())
        except Problem as exc:
            raise ReadError(str(exc)) from None
        return f"tour SOL 15 min en cours : {found.up} (Up), {found.down} (Down)"
    market = config.venues.jupiter_predict.markets[0]
    key = _secret(store, JUPITER_API_KEY) or ""
    body = _get(BASE_URL, f"/markets/{market}", headers={"x-api-key": key})
    if not isinstance(body, dict):
        raise ReadError(f"marché {market} illisible")
    return f"marché {market} lu"


def _read_kalshi(config, store) -> str:
    from brotrading.venues.kalshi.http import PROD_URL, base_url

    cfg = config.venues.kalshi
    base = base_url(cfg.environment) if config.mode == "live" else PROD_URL
    body = _get(base, "/exchange/status")
    if not isinstance(body, dict):
        raise ReadError("statut de la plateforme illisible")
    where = "démo" if base != PROD_URL else "production"
    if body.get("trading_active") is False:
        return f"plateforme joignable ({where}), mais le trading y est fermé en ce moment"
    return f"plateforme joignable ({where})"


def _read_polymarket(config, store) -> str:
    from brotrading.markets import GAMMA_URL

    body = _get(GAMMA_URL, "/public-search", {"q": "bitcoin", "limit_per_type": "1"})
    if not isinstance(body, dict):
        raise ReadError("recherche Gamma illisible")
    return "données publiques joignables (Gamma)"


READS: dict[str, Callable] = {
    "jupiter": _read_jupiter,
    "jupiter_predict": _read_predict,
    "kalshi": _read_kalshi,
    "polymarket": _read_polymarket,
}


DEEP = "jupiter (signature à blanc)"
LLM_CALL = "llm (appel réel)"


def _deep(config, store) -> Check:
    """`GET /swap/v2/order` (taker = wallet) sur la première paire, en un seul essai, pour au plus 10 USD
    (`probe_amount` plafonné) ; puis contrôles, inspection et signature locale. Jamais `/execute`, jamais le
    RPC (D-033, D-035, D-038)."""
    from brotrading.risk import USD_LIKE
    from brotrading.secrets import JUPITER_API_KEY, SOLANA_KEY
    from brotrading.venues import solana_tx
    from brotrading.venues.jupiter.http import BASE_URL
    from brotrading.venues.jupiter.instruments import pairs
    from brotrading.wallet import WalletError, parse_solana_secret

    cfg = config.venues.jupiter
    if not cfg.enabled:
        return Check(DEEP, NOT_CONFIGURED, "Jupiter désactivé : rien n'est demandé", False)
    raw = _secret(store, SOLANA_KEY)
    if raw is None:
        return Check(DEEP, TODO, "clé du wallet Solana absente (`brotrading wallet import --solana`)", True)
    try:
        keypair = parse_solana_secret(raw)
    except WalletError:
        return Check(DEEP, TODO, "clé Solana illisible : réimportez-la (`brotrading wallet import --solana`)",
                     True)
    try:
        declared = pairs(cfg)
    except Exception as exc:  # noqa: BLE001 - paire illisible : une ligne, jamais une trace
        return Check(DEEP, TODO, f"paires illisibles dans venues.jupiter.pairs ({type(exc).__name__})", True)
    if not declared:
        return Check(DEEP, TODO, "aucune paire déclarée dans venues.jupiter.pairs", True)
    pair = declared[0]
    if pair.quote.symbol.upper() not in USD_LIKE:
        return Check(
            DEEP,
            TODO,
            f"la première paire ({pair.base.symbol}/{pair.quote.symbol}) n'est pas cotée en USDC ou USDT : "
            "mettez une paire en USDC en tête de venues.jupiter.pairs pour la signature à blanc",
            True,
        )
    usd = min(Decimal(str(cfg.probe_amount)), DEEP_MAX_USD)
    amount = pair.quote.to_units(usd)
    key = _secret(store, JUPITER_API_KEY)
    params = {
        "inputMint": pair.quote.mint,
        "outputMint": pair.base.mint,
        "amount": str(amount),
        "taker": str(keypair.pubkey()),
        "slippageBps": str(int(config.risk.max_slippage_bps)),
    }
    try:
        quote = _get(BASE_URL, "/swap/v2/order", params, {"x-api-key": key} if key else None)
    except ReadError as exc:
        return Check(DEEP, UNAVAILABLE, f"ordre non obtenu : {exc}", True)
    if not isinstance(quote, dict):
        return Check(DEEP, UNAVAILABLE, "réponse de /swap/v2/order illisible", True)
    from brotrading.venues.jupiter.execution import Refused, check_and_sign

    programs = solana_tx.JUPITER_SWAP_PROGRAMS | frozenset(cfg.extra_programs)
    try:
        _signed, request_id = check_and_sign(
            quote, keypair, programs, pair.quote.mint, pair.base.mint, amount
        )
    except Refused as exc:
        return Check(DEEP, UNAVAILABLE, f"refus de signer : {exc} (rien n'est signé ni envoyé)", True)
    except Exception as exc:  # noqa: BLE001 - transaction mal formée : rien n'est signé
        why = f"transaction illisible ({type(exc).__name__}) : rien n'est signé"
        return Check(DEEP, UNAVAILABLE, why, True)
    return Check(
        DEEP,
        OK,
        f"achat de {usd:g} {pair.quote.symbol} en {pair.base.symbol} : transaction {request_id} "
        "inspectée et signée localement, jamais envoyée",
        True,
    )
