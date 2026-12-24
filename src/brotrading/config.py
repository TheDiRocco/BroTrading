"""Configuration `brotrading.yaml` (D-010) : schéma strict, aucun secret, erreurs en français."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from brotrading.redact import MASKED, is_secret_key_name, looks_like_secret, mask_secrets
from brotrading.signals.ta import INTERVALS as _TA_INTERVAL_NAMES


class ConfigError(ValueError):
    """Configuration absente, illisible ou invalide (message en français, sans valeur secrète)."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class RiskConfig(_Strict):
    max_order_usd: float = Field(10, gt=0)
    max_daily_loss_usd: float = Field(25, gt=0)
    max_strategy_errors: int = Field(3, ge=1)
    max_slippage_bps: int = Field(100, ge=1, le=5000)
    whitelist: list[str] = Field(default_factory=lambda: ["*"])


class FakeVenue(_Strict):
    enabled: bool = False
    interval_ms: int = Field(500, ge=50, le=60_000)


_TOKEN_SYMBOL = re.compile(r"[A-Za-z0-9]{1,16}")
_BASE58 = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")
_PAIR = re.compile(r"([A-Za-z0-9]{1,16})/([A-Za-z0-9]{1,16})")
# Jetons connus sans déclaration (mints publics, décimales on-chain).
JUPITER_BUILTIN_TOKENS = {
    "SOL": ("So11111111111111111111111111111111111111112", 9),
    "USDC": ("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", 6),
    "USDT": ("Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB", 6),
}


def _nautilus_currency(code: str) -> bool:
    """Vrai si Nautilus connaît déjà ce code de devise (EUR, BTC…) : le redéclarer l'écraserait."""
    from nautilus_trader.model import Currency

    try:
        Currency.from_str(code, strict=True)
    except ValueError:
        return False
    return True


def _check_rpc_url(value: str) -> str:
    """URL d'un RPC Solana, sans clé (une clé se range dans le coffre : `solana_rpc_url`)."""
    lowered = value.lower()
    if not lowered.startswith(("https://", "http://")):
        raise ValueError("URL http(s) attendue")
    if any(marker in lowered for marker in ("api-key=", "api_key=", "apikey=", "token=", "key=")):
        raise ValueError(
            "cette URL contient une clé : ne la mettez pas dans la config, rangez-la avec "
            "la variable BROTRADING_SOLANA_RPC_URL ou `brotrading secret set solana_rpc_url`"
        )
    return value


class JupiterToken(_Strict):
    mint: str
    decimals: int = Field(ge=0, le=16)

    @field_validator("mint")
    @classmethod
    def _mint(cls, value: str) -> str:
        if not _BASE58.fullmatch(value):
            raise ValueError("mint Solana invalide (adresse base58 de 32 à 44 caractères attendue)")
        try:
            from solders.pubkey import Pubkey

            Pubkey.from_string(value)
        except Exception:  # noqa: BLE001 - toute erreur de décodage = mint invalide
            raise ValueError("mint Solana invalide (adresse base58 de 32 octets attendue)") from None
        return value


class JupiterVenue(_Strict):
    enabled: bool = False
    pairs: list[str] = Field(default_factory=lambda: ["SOL/USDC"])
    tokens: dict[str, JupiterToken] = Field(default_factory=dict)
    poll_secs: float = Field(5, ge=0.2, le=3600)
    probe_amount: float = Field(10, gt=0)
    max_requests_per_sec: float | None = Field(None, gt=0, le=50)
    rpc_url: str = "https://api.mainnet-beta.solana.com"
    extra_programs: list[str] = Field(default_factory=list)

    @field_validator("tokens")
    @classmethod
    def _tokens(cls, value: dict[str, JupiterToken]) -> dict[str, JupiterToken]:
        upper: dict[str, JupiterToken] = {}
        mints = {mint: symbol for symbol, (mint, _decimals) in JUPITER_BUILTIN_TOKENS.items()}
        for symbol, token in value.items():
            if not _TOKEN_SYMBOL.fullmatch(symbol):
                raise ValueError(f"symbole de jeton « {symbol} » : lettres et chiffres seulement, 16 au plus")
            key = symbol.upper()
            if key in JUPITER_BUILTIN_TOKENS:
                raise ValueError(
                    f"« {key} » est un jeton intégré à BroTrading : ne le redéclarez pas "
                    "(pour un autre jeton, choisissez un autre symbole)"
                )
            if _nautilus_currency(key):
                raise ValueError(
                    f"symbole « {key} » déjà pris par une devise connue de Nautilus : choisissez-en un autre "
                    f"(par exemple W{key[:15]})"
                )
            if token.mint in mints:
                raise ValueError(f"mint {token.mint} déclaré deux fois ({mints[token.mint]} et {key})")
            mints[token.mint] = key
            upper[key] = token
        return upper

    @field_validator("extra_programs")
    @classmethod
    def _programs(cls, value: list[str]) -> list[str]:
        for program in value:
            JupiterToken(mint=program, decimals=0)  # même contrôle qu'un mint : adresse Solana
        return value

    @field_validator("rpc_url")
    @classmethod
    def _rpc_url(cls, value: str) -> str:
        return _check_rpc_url(value)

    @model_validator(mode="after")
    def _pairs(self) -> JupiterVenue:
        known = set(JUPITER_BUILTIN_TOKENS) | set(self.tokens)
        seen: set[str] = set()
        normalized: list[str] = []
        for pair in self.pairs:
            match = _PAIR.fullmatch(pair.strip())
            if match is None:
                raise ValueError(f"paire « {pair} » : format BASE/QUOTE attendu, par exemple SOL/USDC")
            base, quote = match.group(1).upper(), match.group(2).upper()
            for symbol in (base, quote):
                if symbol not in known:
                    raise ValueError(
                        f"jeton inconnu « {symbol} » dans la paire « {pair} » : déclarez-le sous "
                        f"venues.jupiter.tokens (`brotrading markets jupiter {symbol}` donne son mint)"
                    )
            if base == quote:
                raise ValueError(f"paire « {pair} » : base et cotation identiques")
            name = f"{base}/{quote}"
            if name in seen:
                raise ValueError(f"paire « {pair} » en double")
            seen.add(name)
            normalized.append(name)
        self.pairs = normalized
        return self

    def token(self, symbol: str) -> tuple[str, int]:
        """(mint, décimales) d'un jeton déclaré ou intégré."""
        declared = self.tokens.get(symbol)
        if declared is not None:
            return declared.mint, declared.decimals
        return JUPITER_BUILTIN_TOKENS[symbol]


_MARKET_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


class JupiterPredictVenue(_Strict):
    """Marché de prédiction de Jupiter (D-023). Chaque `marketId` donne `<id>-YES` et `<id>-NO`.
    `series` suit une série de tours, dont les identifiants changent à chaque tour."""

    enabled: bool = False
    markets: list[str] = Field(default_factory=list)
    series: list[Literal["sol-15m"]] = Field(default_factory=list, max_length=1)
    poll_secs: float = Field(5, ge=0.2, le=3600)
    max_requests_per_sec: float | None = Field(None, gt=0, le=50)
    rpc_url: str = "https://api.mainnet-beta.solana.com"
    fill_timeout_secs: float = Field(60, ge=1, le=3600)

    @field_validator("markets")
    @classmethod
    def _markets(cls, value: list[str]) -> list[str]:
        seen: set[str] = set()
        for market in value:
            if not _MARKET_ID.fullmatch(market):
                raise ValueError(
                    f"marché « {market} » : identifiant `marketId` attendu (lettres, chiffres, _ et -, "
                    "64 au plus ; `brotrading markets jupiter-predict <recherche>` les donne)"
                )
            if market in seen:
                raise ValueError(f"marché « {market} » en doublon")
            seen.add(market)
        return value

    @field_validator("rpc_url")
    @classmethod
    def _rpc_url(cls, value: str) -> str:
        return _check_rpc_url(value)


# Ticker Kalshi : lettres, chiffres, `-`, et `.` entre deux chiffres (D-026).
KALSHI_TICKER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]|(?<=[0-9])\.(?=[0-9])){0,99}")


class KalshiVenue(_Strict):
    """Kalshi (D-026). Chaque ticker donne `<ticker>-YES.KALSHI` et `<ticker>-NO.KALSHI`."""

    enabled: bool = False
    environment: Literal["demo", "production"] = "demo"
    markets: list[str] = Field(default_factory=list)
    poll_secs: float = Field(2, ge=0.2, le=3600)
    max_requests_per_sec: float = Field(10, gt=0, le=100)
    private_key_path: str | None = None

    @field_validator("markets")
    @classmethod
    def _markets(cls, value: list[str]) -> list[str]:
        seen: set[str] = set()
        for ticker in value:
            if not KALSHI_TICKER.fullmatch(ticker):
                raise ValueError(
                    f"marché « {ticker} » : ticker Kalshi attendu (lettres, chiffres, - et . entre deux "
                    "chiffres ; `brotrading markets kalshi <recherche>` les donne)"
                )
            if ticker in seen:
                raise ValueError(f"marché « {ticker} » en doublon")
            seen.add(ticker)
        return value


# Identifiant Nautilus d'une issue Polymarket : `<condition_id>-<token_id>.POLYMARKET` (D-029).
POLYMARKET_INSTRUMENT = re.compile(r"0x[0-9a-fA-F]{64}-[0-9]{1,78}\.POLYMARKET")
EVM_ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")


class PolymarketVenue(_Strict):
    """Polymarket (D-029) : issues déclarées par leur identifiant Nautilus, copié depuis
    `brotrading markets polymarket <recherche>`. `signature_type` et `funder` viennent de
    `brotrading polymarket setup` (live seulement)."""

    enabled: bool = False
    instruments: list[str] = Field(default_factory=list)
    signature_type: Literal["eoa", "proxy", "safe", "deposit"] = "deposit"
    funder: str | None = None

    @field_validator("instruments")
    @classmethod
    def _instruments(cls, value: list[str]) -> list[str]:
        seen: set[str] = set()
        for instrument in value:
            if not POLYMARKET_INSTRUMENT.fullmatch(instrument):
                raise ValueError(
                    f"instrument « {instrument} » : identifiant Polymarket attendu "
                    "(<condition_id 0x + 64 hexadécimaux>-<jeton en chiffres>.POLYMARKET ; "
                    "`brotrading markets polymarket <recherche>` les donne)"
                )
            if instrument in seen:
                raise ValueError(f"instrument « {instrument} » en doublon")
            seen.add(instrument)
        return value

    @field_validator("funder")
    @classmethod
    def _funder(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not EVM_ADDRESS.fullmatch(value):
            raise ValueError(
                "funder : adresse EVM attendue (0x + 40 hexadécimaux), celle que donne "
                "`brotrading polymarket setup`"
            )
        return value


class VenuesConfig(_Strict):
    fake: FakeVenue = FakeVenue()
    jupiter: JupiterVenue = JupiterVenue()
    jupiter_predict: JupiterPredictVenue = JupiterPredictVenue()
    kalshi: KalshiVenue = KalshiVenue()
    polymarket: PolymarketVenue = PolymarketVenue()

    def enabled(self) -> list[str]:
        return [name for name in type(self).model_fields if getattr(self, name).enabled]


class PaperConfig(_Strict):
    starting_balance_usd: float = Field(1000, gt=0)


class WebhookConfig(_Strict):
    enabled: bool = False
    host: str = "127.0.0.1"
    port: int = Field(8787, ge=1, le=65535)

    @field_validator("host")
    @classmethod
    def _host(cls, value: str) -> str:
        value = value.strip()
        if not value or len(value) > 253 or any(ch.isspace() or not ch.isprintable() for ch in value):
            raise ValueError("adresse d'écoute attendue, par exemple 127.0.0.1")
        return value


# Intervalles permis : la liste unique de `brotrading.signals.ta` (D-037).
TA_INTERVALS = Literal[_TA_INTERVAL_NAMES]  # type: ignore[valid-type]


class TaConfig(_Strict):
    """Analyse technique (`self.ta` de la stratégie), calculée par le bot sur les bougies des bourses."""

    exchange: str = Field("BINANCE", min_length=1, max_length=32)
    screener: str = Field("crypto", min_length=1, max_length=32)
    interval: TA_INTERVALS = "1h"
    timeout_secs: float = Field(5, gt=0, le=30)
    ttl_secs: float = Field(60, ge=5)


class TradingViewConfig(_Strict):
    """TradingView sert à valider en papier, jamais en réel (U-D17). `ta` : ancien emplacement de la section
    `ta`, qui ne doit rien à TradingView ; encore accepté."""

    webhook: WebhookConfig = WebhookConfig()
    ta: TaConfig = TaConfig()


class ResearchConfig(_Strict):
    """Recherche web (`self.research` de la stratégie) : Firecrawl auto-hébergé."""

    firecrawl_url: str = "http://localhost:3002"
    timeout_secs: float = Field(30, gt=0, le=300)
    max_parallel: int = Field(2, ge=1, le=8)

    @field_validator("firecrawl_url")
    @classmethod
    def _http_url(cls, value: str) -> str:
        from urllib.parse import urlsplit

        value = value.strip()
        parts = urlsplit(value)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("URL http(s) attendue, par exemple http://localhost:3002")
        if "@" in parts.netloc:
            # Message sans l'URL : elle contient un identifiant ou un mot de passe (m-14).
            raise ValueError(
                "identifiants interdits dans l'URL (forme utilisateur:mot-de-passe@hôte) : "
                "rangez la clé avec `brotrading secret set firecrawl_api_key`"
            )
        return value.rstrip("/")


_FOUNDRY_HOST = ".services.ai.azure.com"


class LlmConfig(_Strict):
    """Modèle Claude déployé dans Microsoft Foundry (`brotrading.llm`). La clé va dans le coffre."""

    resource: str = ""  # nom de la ressource, ou son adresse https://<nom>.services.ai.azure.com
    deployment: str = Field("", max_length=64)
    effort: Literal["low", "medium", "high"] | None = "medium"
    timeout_secs: float = Field(40, ge=5, le=90)
    max_usd_per_day: float = Field(5, gt=0, le=1000)
    usd_per_mtok_in: float = Field(4, ge=0)  # prix du modèle, pour le budget et le rapport
    usd_per_mtok_out: float = Field(20, ge=0)

    @property
    def label(self) -> str:
        """Ce qui distingue un décideur d'un autre dans la preuve."""
        return f"{self.deployment}/{self.effort or 'sans effort'}"

    @field_validator("resource")
    @classmethod
    def _resource(cls, value: str) -> str:
        from urllib.parse import urlsplit

        value = value.strip()
        if value.startswith("https://"):
            host = urlsplit(value).hostname or ""
            value = host.removesuffix(_FOUNDRY_HOST) if host.endswith(_FOUNDRY_HOST) else host
        if value and not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}[A-Za-z0-9])?", value):
            raise ValueError(f"nom de ressource Foundry attendu (celui de https://<nom>{_FOUNDRY_HOST})")
        return value


class BroConfig(_Strict):
    mode: Literal["paper", "live"] = "paper"
    trader_id: str = "BROTRADING-001"
    strategy: str
    strategies: dict[str, dict[str, Any]] = Field(default_factory=dict)
    strategies_dir: str = "strategies"
    venues: VenuesConfig = VenuesConfig()
    risk: RiskConfig = RiskConfig()
    paper: PaperConfig = PaperConfig()
    ta: TaConfig = TaConfig()
    tradingview: TradingViewConfig = TradingViewConfig()
    research: ResearchConfig = ResearchConfig()
    llm: LlmConfig = LlmConfig()
    log_level: Literal["DEBUG", "INFO", "WARNING"] = "INFO"

    @field_validator("trader_id")
    @classmethod
    def _trader_id(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_]+-[A-Za-z0-9_]+", value):
            raise ValueError("format NOM-NUMÉRO attendu, par exemple BROTRADING-001")
        return value

    @field_validator("strategy")
    @classmethod
    def _strategy(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
            raise ValueError("nom de stratégie : lettres, chiffres et _ seulement")
        return value

    @model_validator(mode="after")
    def _one_ta(self) -> BroConfig:
        """Une seule analyse technique, écrite sous `ta` ou à son ancienne place, `tradingview.ta`."""
        old = self.tradingview
        if "ta" not in self.model_fields_set and "ta" in old.model_fields_set:
            self.ta = old.ta
        elif "ta" in old.model_fields_set and old.ta != self.ta:
            raise ValueError("`ta` et `tradingview.ta` sont le même réglage : ne gardez que `ta`")
        old.ta = self.ta
        return self


# --- Messages en français -------------------------------------------------------------------------

_MESSAGES = {
    "extra_forbidden": "clé inconnue",
    "missing": "champ obligatoire manquant",
    "literal_error": "valeur non permise",
    "greater_than": "doit être strictement supérieur à {gt}",
    "greater_than_equal": "doit être supérieur ou égal à {ge}",
    "less_than": "doit être strictement inférieur à {lt}",
    "less_than_equal": "doit être inférieur ou égal à {le}",
    "int_parsing": "nombre entier attendu",
    "int_from_float": "nombre entier attendu (sans décimales)",
    "finite_number": "nombre fini attendu",
    "dict_keys": "clé de section invalide",
    "int_type": "nombre entier attendu",
    "float_parsing": "nombre attendu",
    "float_type": "nombre attendu",
    "bool_parsing": "true ou false attendu",
    "bool_type": "true ou false attendu",
    "string_type": "texte attendu",
    "list_type": "liste attendue",
    "dict_type": "section attendue",
    "model_type": "section attendue",
}


_ENGLISH = {
    "Keys should be strings": "les clés doivent être du texte",
    "Input should be a valid": "valeur invalide, attendu :",
    "Field required": "champ obligatoire manquant",
}


def format_validation_error(exc: ValidationError, prefix: str = "") -> str:
    lines = []
    for err in exc.errors():
        parts = (prefix, *err["loc"])
        loc = ".".join(
            MASKED if looks_like_secret(part) else mask_secrets(str(part)) for part in parts if part != ""
        )
        template = _MESSAGES.get(err["type"])
        if template is None:
            message = mask_secrets(_translate(err["msg"].removeprefix("Value error, ")))
        else:
            message = template.format(**(err.get("ctx") or {}))
            if err["type"] == "literal_error" and err.get("ctx", {}).get("expected"):
                expected = str(err["ctx"]["expected"]).replace(" or ", " ou ")
                message += f" (attendu : {expected})"
        lines.append(f"  - {loc or '(racine)'} : {message}")
    return "\n".join(lines)


def _translate(message: str) -> str:
    for english, french in _ENGLISH.items():
        message = message.replace(english, french)
    return message


def _find_secrets(node: Any, path: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if looks_like_secret(key):
                where = path or "(racine)"
                found.append(f"{where} ({MASKED} utilisée comme nom de clé)")
                continue
            child = f"{path}.{key}" if path else str(key)
            if is_secret_key_name(str(key)):
                found.append(f"{child} (nom de clé réservé aux secrets)")
            found.extend(_find_secrets(value, child))
    elif looks_like_secret(node):
        found.append(path or "(racine)")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            found.extend(_find_secrets(value, f"{path}[{index}]"))
    return found


KEY_SHOWN_CHARS = 60


class _DuplicateKey(yaml.YAMLError):
    """Clé présente deux fois dans un même bloc du YAML."""

    def __init__(self, key: Any, line: int, first: int) -> None:
        super().__init__(f"clé en double ligne {line}")
        self.key, self.line, self.first = key, line, first


class _UniqueKeyLoader(yaml.SafeLoader):
    """Chargeur sûr (`yaml.safe_load`) qui refuse une clé en double dans un même bloc, à tout niveau :
    sinon la seconde écrase la première en silence (un second `risk:` collé en bas l'emporte, D-040, m-1).
    Les clés reçues par fusion (`<<: *ancre`) peuvent être redéfinies, comme le veut YAML."""

    def construct_mapping(self, node: yaml.Node, deep: bool = False) -> dict[Any, Any]:
        if isinstance(node, yaml.MappingNode):
            seen: dict[Any, int] = {}
            for key_node, _value in node.value:
                if key_node.tag == "tag:yaml.org,2002:merge":
                    continue
                key = self.construct_object(key_node, deep=True)
                try:
                    known = key in seen
                except TypeError:  # clé non hachable : refusée plus loin par PyYAML
                    continue
                line = key_node.start_mark.line + 1
                if known:
                    raise _DuplicateKey(key, line, seen[key])
                seen[key] = line
        return super().construct_mapping(node, deep=deep)


def _shown_key(key: Any) -> str:
    """Nom de clé affichable : jamais une valeur qui ressemble à un secret."""
    if looks_like_secret(key):
        return MASKED
    text = mask_secrets(str(key))
    return text if len(text) <= KEY_SHOWN_CHARS else text[: KEY_SHOWN_CHARS - 1] + "…"


def read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"configuration introuvable : {path}\nCréez-en une avec : brotrading init")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ConfigError(
            f"configuration illisible : {path} n'est pas en UTF-8 (réenregistrez-le en UTF-8)"
        ) from None
    except OSError as exc:
        why = "c'est un dossier, pas un fichier" if path.is_dir() else (exc.strerror or str(exc))
        raise ConfigError(f"configuration illisible : {path} ({why})") from None
    try:
        data = yaml.load(text, Loader=_UniqueKeyLoader)  # noqa: S506 - chargeur dérivé de SafeLoader
    except _DuplicateKey as exc:
        raise ConfigError(
            f"configuration invalide : clé « {_shown_key(exc.key)} » en double (ligne {exc.line} ; déjà "
            f"ligne {exc.first}). Gardez-la une seule fois dans ce bloc : la seconde écraserait la première."
        ) from None
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" (ligne {mark.line + 1}, colonne {mark.column + 1})" if mark else ""
        raise ConfigError(f"configuration invalide : YAML illisible{where}") from None
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ConfigError("configuration invalide : le fichier doit contenir des clés (nom: valeur)")
    return data


def load_config(path: str | Path) -> BroConfig:
    """Lit et valide la configuration (sans les paramètres de stratégie : voir `check_config`)."""
    path = Path(path)
    data = read_yaml(path)
    secrets = _find_secrets(data)
    if secrets:
        raise ConfigError(
            "configuration invalide : valeur qui ressemble à un secret dans "
            + ", ".join(secrets)
            + ".\nAucun secret dans la configuration : utilisez `brotrading wallet import` "
            "ou une variable d'environnement BROTRADING_<NOM>."
        )
    try:
        return BroConfig.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"configuration invalide ({path.name}) :\n{format_validation_error(exc)}") from None


def strategies_dir(config: BroConfig, config_path: str | Path) -> Path:
    directory = Path(config.strategies_dir).expanduser()
    if not directory.is_absolute():
        directory = Path(config_path).resolve().parent / directory
    return directory


EXAMPLE_YAML = """\
# Configuration de BroTrading.
# Aucun secret ici : les clés vont dans le coffre (`brotrading wallet import`)
# ou dans des variables d'environnement BROTRADING_<NOM>.

# paper = simulation (par défaut). live = argent réel : exige aussi `--live` et une confirmation.
mode: paper

# Stratégie lancée. Changer de stratégie = changer ce nom (voir `brotrading strategies list`).
strategy: demo

# Paramètres de chaque stratégie (facultatifs : valeurs par défaut sinon).
strategies:
  demo:
    instrument: DEMO/USD.FAKE
    amount_usd: 2
    interval_secs: 2

# Stratégies maison : fichiers .py dans ce dossier, à côté de ce fichier.
strategies_dir: strategies

# Limites appliquées avant tout appel au marché.
risk:
  max_order_usd: 10          # plafond par ordre, en USD
  max_daily_loss_usd: 25     # perte du jour (réalisée + latente) qui bloque les nouvelles positions
  max_strategy_errors: 3     # erreurs de stratégie avant le kill switch
  max_slippage_bps: 100      # écart de prix toléré (1 % = 100)
  whitelist: ["*"]           # instruments permis (motifs, par exemple "SOL/USDC.JUPITER")

# Plateformes. FAKE = marché simulé hors ligne, pour essayer sans rien configurer.
venues:
  fake:
    enabled: true
    interval_ms: 500
  jupiter:
    enabled: false
  jupiter_predict:
    enabled: false
    markets: []              # identifiants de marché : `brotrading markets jupiter-predict <recherche>`
    series: []               # [sol-15m] pour la stratégie updown (`brotrading updown init`)
  kalshi:
    enabled: false
    environment: demo        # demo ou production (production : seulement en live)
  polymarket:
    enabled: false
    instruments: []          # issues : `brotrading markets polymarket <recherche>`
    signature_type: deposit  # live : `brotrading polymarket setup` donne le type et le funder
    # funder: "0x..."

# Mode papier : solde de départ simulé par plateforme.
paper:
  starting_balance_usd: 1000

# Analyse technique (`self.ta.latest("SOLUSDT")` dans la stratégie), calculée par le bot sur les bougies des
# bourses, sans TradingView : jamais bloquante, cryptos en dollars.
# `exchange` : COINBASE ou KRAKEN impose la bourse ; AUTO essaie Coinbase, puis Kraken.
ta:
  exchange: AUTO
  interval: 1h               # 1m 5m 15m 30m 1h 2h 4h 1d 1W 1M
  timeout_secs: 5
  ttl_secs: 60

# TradingView : pour valider le bot en papier, jamais pour le faire tourner (docs/VALIDATION_TRADINGVIEW.md).
# Alertes (webhook) : POST http://127.0.0.1:8787/webhook/tradingview. Refusées en mode réel. Secret d'au moins
# 16 caractères, rangé par `brotrading secret set tradingview_webhook_secret`, jamais ici.
tradingview:
  webhook:
    enabled: false
    host: 127.0.0.1
    port: 8787

# Recherche web par votre Firecrawl local (`self.research` dans la stratégie).
# Clé facultative : `brotrading secret set firecrawl_api_key`.
research:
  firecrawl_url: http://localhost:3002
  timeout_secs: 30
  max_parallel: 2

# Modèle Claude dans Microsoft Foundry, pour la stratégie updown (docs/UPDOWN.md).
# Clé : `brotrading secret set azure_foundry_api_key`.
llm:
  resource: ""               # nom de la ressource Foundry
  deployment: ""             # nom du déploiement
  max_usd_per_day: 5
"""


def write_example(path: str | Path, force: bool = False) -> Path:
    path = Path(path)
    if path.exists() and not force:
        raise ConfigError(f"{path} existe déjà : ajoutez --force pour l'écraser")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(EXAMPLE_YAML, encoding="utf-8")
    return path
