"""Une question au LLM sur un instantané : le même chemin en direct, à l'essai et au rejeu."""

from __future__ import annotations

from typing import Any

from brotrading.llm import Llm, LlmError
from brotrading.updown.snapshot import SCHEMA, SYSTEM, Snapshot, read_forecast


def consult(llm: Llm | None, snapshot: Snapshot) -> tuple[dict[str, Any], str | None]:
    """(réponse prête pour le grand livre, modèle qui a répondu). Ne lève jamais : un échec donne `error`."""
    try:
        if llm is None:
            raise LlmError("aucun LLM fourni")
        reply = llm.ask(SYSTEM, snapshot.text(), SCHEMA)
    except LlmError as exc:
        return {"error": str(exc)}, None
    except Exception as exc:  # noqa: BLE001 - un LLM fautif est une abstention
        return {"error": f"erreur interne ({type(exc).__name__})"}, None
    found: dict[str, Any] = {
        "cost_usd": round(reply.cost_usd, 6),
        "latency_secs": round(reply.latency_secs, 2),
        "tokens": [reply.input_tokens, reply.output_tokens],
    }
    forecast = read_forecast(reply.data)
    if forecast is None:
        return {**found, "error": "réponse inexploitable"}, reply.model
    answer = {"p_up": forecast.p_up, "confidence": forecast.confidence, "reasons": list(forecast.reasons)}
    return {**found, **answer}, reply.model
