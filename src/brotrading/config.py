"""Configuration `brotrading.yaml` (D-010) : schéma strict, aucun secret, erreurs en français."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from brotrading.redact import MASKED, is_secret_key_name, looks_like_secret, mask_secrets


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


class JupiterVenue(_Strict):
    enabled: bool = False


class JupiterPredictVenue(_Strict):
    enabled: bool = False


class KalshiVenue(_Strict):
    enabled: bool = False
    environment: Literal["demo", "production"] = "demo"


class PolymarketVenue(_Strict):
    enabled: bool = False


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


class TradingViewConfig(_Strict):
    webhook: WebhookConfig = WebhookConfig()


class ResearchConfig(_Strict):
    firecrawl_url: str = "http://localhost:3002"


class BroConfig(_Strict):
    mode: Literal["paper", "live"] = "paper"
    trader_id: str = "BROTRADING-001"
    strategy: str
    strategies: dict[str, dict[str, Any]] = Field(default_factory=dict)
    strategies_dir: str = "strategies"
    venues: VenuesConfig = VenuesConfig()
    risk: RiskConfig = RiskConfig()
    paper: PaperConfig = PaperConfig()
    tradingview: TradingViewConfig = TradingViewConfig()
    research: ResearchConfig = ResearchConfig()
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
        data = yaml.safe_load(text)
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
  kalshi:
    enabled: false
    environment: demo        # demo ou production (production : seulement en live)
  polymarket:
    enabled: false

# Mode papier : solde de départ simulé par plateforme.
paper:
  starting_balance_usd: 1000

# Alertes TradingView (webhook). Le secret se range avec le coffre, jamais ici.
tradingview:
  webhook:
    enabled: false
    host: 127.0.0.1
    port: 8787

# Recherche web par votre Firecrawl local.
research:
  firecrawl_url: http://localhost:3002
"""


def write_example(path: str | Path, force: bool = False) -> Path:
    path = Path(path)
    if path.exists() and not force:
        raise ConfigError(f"{path} existe déjà : ajoutez --force pour l'écraser")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(EXAMPLE_YAML, encoding="utf-8")
    return path
