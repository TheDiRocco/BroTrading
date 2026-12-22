"""UD-04 : un appel à Claude dans Microsoft Foundry, et ses échecs.

- Un POST sur `https://<ressource>.services.ai.azure.com/anthropic/v1/messages`, clé en en-tête, sortie
  structurée, un seul essai.
- Réponse lue seulement si le modèle a fini normalement ; tout le reste est une erreur claire en français.
- Le budget du jour est réservé avant l'appel, corrigé après, et gardé sur disque.
- La clé n'apparaît ni dans les erreurs, ni dans le journal, ni sur disque.
Doublure `httpx2.MockTransport` ; aucun appel réseau.
"""

from __future__ import annotations

import json
import os
import re

import httpx2
import pytest

KEY = "cle-doublure-" + os.urandom(12).hex()
SCHEMA = {
    "type": "object",
    "properties": {"p_up": {"type": "number"}},
    "required": ["p_up"],
    "additionalProperties": False,
}


def _message(text: str = '{"p_up": 0.55}', stop: str = "end_turn", **changes) -> dict:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "modele-servi",
        "stop_reason": stop,
        "stop_sequence": None,
        "content": [{"type": "text", "text": text}],
        "usage": {"input_tokens": 2000, "output_tokens": 500},
        **changes,
    }


@pytest.fixture
def foundry(monkeypatch, tmp_path):
    """Rend (client, requêtes reçues, budget) ; `answer` : corps, réponse, ou exception."""
    import brotrading.llm as llm
    from brotrading.config import LlmConfig

    def _make(answer=None, status: int = 200, key: str | None = KEY, **settings):
        seen: list[httpx2.Request] = []

        def handle(request: httpx2.Request) -> httpx2.Response:
            seen.append(request)
            if isinstance(answer, Exception):
                raise answer
            return httpx2.Response(status, json=answer if answer is not None else _message())

        monkeypatch.setattr(llm, "TRANSPORT", httpx2.MockTransport(handle))
        config = LlmConfig(**{"resource": "ma-ressource", "deployment": "mon-claude", **settings})
        budget = llm.Budget(tmp_path / "llm", config.max_usd_per_day)
        return llm.FoundryClaude(config, key, budget), seen, budget

    return _make


def test_un_appel_conforme_a_la_doc(foundry):
    client, seen, budget = foundry()
    reply = client.ask("consigne", "instantané", SCHEMA)
    assert reply.data == {"p_up": 0.55} and reply.model == "modele-servi"
    assert reply.cost_usd == pytest.approx(2000 * 4e-6 + 500 * 20e-6)
    assert budget.spent() == pytest.approx(reply.cost_usd)
    request, body = seen[0], json.loads(seen[0].content)
    assert str(request.url) == "https://ma-ressource.services.ai.azure.com/anthropic/v1/messages"
    assert request.headers["x-api-key"] == KEY and request.headers["anthropic-version"]
    assert body["model"] == "mon-claude" and body["system"] == "consigne"
    assert body["messages"] == [{"role": "user", "content": "instantané"}]
    assert body["output_config"] == {"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}}
    assert "temperature" not in body and "tools" not in body


def test_effort_facultatif_pour_les_modeles_qui_le_refusent(foundry):
    client, seen, _ = foundry(effort=None)
    client.ask("c", "i", SCHEMA)
    assert "effort" not in json.loads(seen[0].content)["output_config"]


@pytest.mark.parametrize(
    "answer, word",
    [
        (_message(stop="max_tokens"), "coupée"),
        (_message(stop="refusal", content=[]), "refus"),
        (_message(stop="schema_enforcement_failed"), "format"),
        (_message(text="pas du json"), "format"),
        (_message(content=[]), "format"),
        (_message(text="[1]"), "format"),
    ],
)
def test_reponse_inutilisable_est_une_erreur_facturee(foundry, answer, word):
    from brotrading.llm import LlmError

    client, _, budget = foundry(answer)
    with pytest.raises(LlmError, match=word):
        client.ask("c", "i", SCHEMA)
    assert budget.spent() == pytest.approx(0.018), "les jetons consommés comptent"


@pytest.mark.parametrize(
    "status, word",
    [
        (401, "clé"),
        (403, "Cognitive Services User"),
        (404, "déploiement"),
        (429, "quota"),
        (529, "529"),
        (400, "400"),
    ],
)
def test_erreurs_http_expliquees_sans_reessai_ni_cle(foundry, status, word):
    from brotrading.llm import LlmError

    body = {"type": "error", "error": {"type": "x", "message": f"détail {KEY}"}}
    client, seen, budget = foundry(body, status=status)
    with pytest.raises(LlmError) as info:
        client.ask("c", "i", SCHEMA)
    assert word in str(info.value) and KEY not in str(info.value)
    assert len(seen) == 1, "aucun réessai : la fenêtre d'entrée passe"
    assert budget.spent() == 0


def test_delai_depasse_un_seul_appel_budget_debite(foundry):
    from brotrading.llm import LlmError

    client, seen, budget = foundry(httpx2.ReadTimeout("trop long"))
    with pytest.raises(LlmError, match="délai"):
        client.ask("c", "i", SCHEMA)
    assert len(seen) == 1 and budget.spent() > 0, "Azure a pu facturer la réponse perdue"


def test_budget_du_jour_reserve_avant_l_appel_et_garde_sur_disque(foundry, tmp_path):
    from brotrading.llm import Budget, LlmError

    client, seen, _ = foundry(max_usd_per_day=0.10)
    for _ in range(3):
        client.ask("c", "i", SCHEMA)
    with pytest.raises(LlmError, match="budget"):
        for _ in range(5):
            client.ask("c", "i", SCHEMA)
    calls = len(seen)
    assert calls <= 5 and Budget(tmp_path / "llm", 0.10).spent() == pytest.approx(calls * 0.018)
    kept = "".join(p.read_text("utf-8") for p in (tmp_path / "llm").rglob("*") if p.is_file())
    assert KEY not in kept


def test_budget_illisible_bloque_au_lieu_d_oublier(tmp_path):
    from brotrading.llm import Budget, LlmError

    budget = Budget(tmp_path, 5)
    budget.settle(0.0, 1.0)
    next(tmp_path.glob("*.json")).write_text("{cassé", "utf-8")
    with pytest.raises(LlmError, match="budget"):
        Budget(tmp_path, 5).reserve(0.01)


def test_sans_cle_message_utile(foundry):
    from brotrading.llm import LlmError

    client, seen, _ = foundry(key=None)
    with pytest.raises(LlmError) as info:
        client.ask("c", "i", SCHEMA)
    assert "brotrading secret set azure_foundry_api_key" in str(info.value) and not seen


@pytest.mark.parametrize(
    "value, expected",
    [
        ("ma-ressource", "ma-ressource"),
        ("https://ma-ressource.services.ai.azure.com/anthropic/v1/messages", "ma-ressource"),
    ],
)
def test_nom_ou_adresse_de_la_ressource(value, expected):
    from brotrading.config import LlmConfig

    assert LlmConfig(resource=value).resource == expected


@pytest.mark.parametrize(
    "value", ["http://evil.example.com", "a b", "ma_ressource/../x", "https://x.openai.com"]
)
def test_adresse_etrangere_refusee(value):
    from pydantic import ValidationError

    from brotrading.config import LlmConfig

    with pytest.raises(ValidationError):
        LlmConfig(resource=value)


def test_la_cle_est_un_secret_connu_et_masque():
    from brotrading.secrets import AZURE_FOUNDRY_API_KEY, KNOWN_SECRETS, env_name

    assert AZURE_FOUNDRY_API_KEY in KNOWN_SECRETS
    assert re.fullmatch(r"BROTRADING_AZURE_FOUNDRY_API_KEY", env_name(AZURE_FOUNDRY_API_KEY))


@pytest.mark.parametrize(
    "data, ok",
    [
        ({"p_up": 0.55, "confiance": "faible", "raisons": ["a"]}, True),
        ({"p_up": 1, "confiance": "faible", "raisons": []}, False),
        ({"p_up": True, "confiance": "faible", "raisons": []}, False),
        ({"p_up": "0.5", "confiance": "faible", "raisons": []}, False),
        ({"p_up": float("nan"), "confiance": "faible", "raisons": []}, False),
        ({}, False),
    ],
)
def test_prevision_relue_strictement(data, ok):
    from brotrading.updown.snapshot import read_forecast

    found = read_forecast(data)
    assert (found is not None) is ok
    if ok:
        assert found.p_up == 0.55 and found.reasons == ("a",)
