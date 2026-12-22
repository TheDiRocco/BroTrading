"""Appel d'un modèle Claude déployé dans Microsoft Foundry, pour une décision courte et structurée.

- Client officiel `anthropic` (`AnthropicFoundry`), clé du coffre (`azure_foundry_api_key`) ou, sans clé,
  compte Azure (Entra ID, option d'installation `entra`).
- Un seul essai par demande : une réponse tardive ne sert plus à rien, l'appelant s'abstient.
- `Budget` réserve un coût typique avant l'appel et le corrige après. Une demande perdue (délai, réseau)
  reste débitée : Azure a pu la facturer.
- Toute erreur est une `LlmError` en français, sans clé ni corps de réponse.

Brancher un autre modèle : écrire une classe avec `ask` et `label` (port `Llm`).
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from brotrading.risk import write_durably
from brotrading.secrets import AZURE_FOUNDRY_API_KEY

if TYPE_CHECKING:
    from brotrading.config import LlmConfig

log = logging.getLogger("brotrading.llm")

TRANSPORT: Any = None  # doublure `httpx2.MockTransport` des tests ; None : le réseau
MAX_TOKENS = 8_000  # réflexion comprise ; une réponse normale en prend 500 à 1 500
TYPICAL_OUTPUT_TOKENS = 1_500
CHARS_PER_TOKEN = 3
ENTRA_SCOPE = "https://ai.azure.com/.default"


class LlmError(Exception):
    """Pas de réponse utilisable : l'appelant s'abstient."""


class BudgetReached(LlmError):
    """Le budget du jour ne permet pas un appel de plus."""


@dataclass(frozen=True)
class LlmReply:
    data: dict[str, Any]
    model: str  # modèle qui a vraiment répondu
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_secs: float


class Llm(Protocol):
    @property
    def label(self) -> str: ...

    def ask(self, system: str, user: str, schema: dict[str, Any]) -> LlmReply: ...


class Budget:
    """Dépense du jour (UTC), gardée dans `<dossier>/AAAA-MM-JJ.json`. Sans dossier : dépense de la commande
    en cours, gardée en mémoire (rejeu)."""

    def __init__(self, directory: Path | None, max_usd: float) -> None:
        self._dir, self.max_usd = directory, max_usd
        self._memory = 0.0
        self._lock = threading.Lock()

    def _file(self, directory: Path) -> Path:
        return directory / f"{dt.datetime.now(dt.UTC):%Y-%m-%d}.json"

    def spent(self) -> float:
        if self._dir is None:
            return self._memory
        path = self._file(self._dir)
        if not path.exists():
            return 0.0
        try:
            return max(float(json.loads(path.read_text(encoding="utf-8"))["usd"]), 0.0)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise LlmError(
                f"budget du jour illisible ({path.name}) : aucun appel ({type(exc).__name__})"
            ) from None

    def reserve(self, usd: float) -> None:
        with self._lock:
            spent = self.spent()
            if spent + usd > self.max_usd:
                raise BudgetReached(f"budget LLM atteint : {spent:.2f} $ sur {self.max_usd:g} $")
            self._write(spent + usd)

    def settle(self, reserved: float, actual: float) -> None:
        with self._lock:
            self._write(max(self.spent() - reserved + actual, 0.0))

    def _write(self, usd: float) -> None:
        if self._dir is None:
            self._memory = usd
            return
        try:
            write_durably(self._file(self._dir), json.dumps({"usd": round(usd, 6)}))
        except OSError as exc:
            raise LlmError(
                f"budget du jour impossible à écrire ({exc.strerror or exc}) : aucun appel"
            ) from None


class FoundryClaude:
    def __init__(self, config: LlmConfig, api_key: str | None, budget: Budget) -> None:
        self._config, self._key, self._budget = config, api_key, budget
        self._client: Any = None

    def __repr__(self) -> str:  # jamais la clé
        return f"FoundryClaude({self._config.resource}, {self._config.deployment})"

    @property
    def label(self) -> str:
        return self._config.label

    def problem(self) -> str | None:
        """Ce qui manque pour appeler le modèle, ou None."""
        if not self._config.resource or not self._config.deployment:
            return "`llm.resource` et `llm.deployment` à remplir (portail Foundry : ressource et déploiement)"
        if not self._key and not _entra_installed():
            return (
                f"clé Azure Foundry absente : `brotrading secret set {AZURE_FOUNDRY_API_KEY}` "
                "(ou installez l'option `entra` et connectez-vous avec `az login`)"
            )
        return None

    def _connect(self) -> Any:
        if self._client is None:
            import httpx2
            from anthropic import AnthropicFoundry

            options: dict[str, Any] = {"api_key": self._key} if self._key else {}
            if not self._key:
                from azure.identity import DefaultAzureCredential, get_bearer_token_provider

                options["azure_ad_token_provider"] = get_bearer_token_provider(
                    DefaultAzureCredential(), ENTRA_SCOPE
                )
            if TRANSPORT is not None:
                options["http_client"] = httpx2.Client(transport=TRANSPORT)
            # `base_url` explicite : une variable d'environnement ANTHROPIC_FOUNDRY_* ne détourne rien.
            self._client = AnthropicFoundry(
                base_url=f"https://{self._config.resource}.services.ai.azure.com/anthropic/",
                timeout=self._config.timeout_secs,
                max_retries=0,
                open_telemetry=False,
                **options,
            )
        return self._client

    def warm(self) -> None:
        """Charge le client (une à deux secondes) avant la première décision, qui est à l'heure près."""
        if self.problem() is None:
            self._connect()

    def typical_cost(self, prompt_chars: int) -> float:
        """Coût d'un appel ordinaire, pour réserver le budget et annoncer un rejeu."""
        return self._cost(prompt_chars // CHARS_PER_TOKEN, TYPICAL_OUTPUT_TOKENS)

    def _cost(self, input_tokens: int, output_tokens: int) -> float:
        c = self._config
        return (input_tokens * c.usd_per_mtok_in + output_tokens * c.usd_per_mtok_out) / 1e6

    def ask(self, system: str, user: str, schema: dict[str, Any]) -> LlmReply:
        problem = self.problem()
        if problem:
            raise LlmError(problem)
        import anthropic

        typical = self.typical_cost(len(system) + len(user))
        self._budget.reserve(typical)
        output: dict[str, Any] = {"format": {"type": "json_schema", "schema": schema}}
        if self._config.effort:
            output["effort"] = self._config.effort
        started = time.monotonic()
        billed = typical  # demande perdue : comptée au coût typique
        try:
            message = self._connect().messages.create(
                model=self._config.deployment,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config=output,
            )
            tokens = message.usage.input_tokens, message.usage.output_tokens
            billed = self._cost(*tokens)
            data = _read(message)
        except anthropic.APITimeoutError:
            raise LlmError(f"délai dépassé ({self._config.timeout_secs:g} s)") from None
        except anthropic.APIConnectionError as exc:
            raise LlmError(f"Foundry injoignable ({type(exc.__cause__ or exc).__name__})") from None
        except anthropic.APIStatusError as exc:
            billed = 0.0
            raise LlmError(_explain(exc.status_code)) from None
        except LlmError:
            raise
        except Exception as exc:  # noqa: BLE001 - Entra ID, réponse imprévue : une abstention, pas un arrêt
            raise LlmError(f"appel impossible ({type(exc).__name__})") from None
        finally:
            self._budget.settle(typical, billed)
        return LlmReply(data, str(message.model), *tokens, billed, time.monotonic() - started)


def _entra_installed() -> bool:
    from importlib.util import find_spec

    try:
        return find_spec("azure.identity") is not None
    except ModuleNotFoundError:
        return False


def _read(message: Any) -> dict[str, Any]:
    reason = message.stop_reason
    if reason == "max_tokens":
        raise LlmError("réponse coupée (trop longue)")
    if reason == "refusal":
        category = getattr(message.stop_details, "category", None)
        raise LlmError(f"refus du modèle ({category or 'sans catégorie'})")
    if reason != "end_turn":
        raise LlmError(f"réponse hors format ({reason})")
    text = next((block.text for block in message.content if block.type == "text"), "")
    try:
        data = json.loads(text)
    except ValueError:
        raise LlmError("réponse hors format (JSON illisible)") from None
    if not isinstance(data, dict):
        raise LlmError("réponse hors format (objet attendu)")
    return data


def _explain(status: int) -> str:
    return {
        401: "clé Azure Foundry refusée (HTTP 401) : vérifiez la clé et la ressource",
        403: "accès refusé (HTTP 403) : il manque le rôle « Cognitive Services User » sur la ressource",
        404: "ressource ou déploiement introuvable (HTTP 404) : vérifiez `llm.resource` et `llm.deployment`",
        429: "quota Azure dépassé (HTTP 429) : un essai gratuit a un quota nul pour Claude",
    }.get(status, f"Foundry répond HTTP {status}")
