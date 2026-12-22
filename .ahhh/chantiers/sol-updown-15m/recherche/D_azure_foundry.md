# Recherche D : appeler un LLM dans Microsoft Foundry (ex Azure AI Foundry)

> Relevé du 2026-12-22. Critère d'arrêt : doc officielle Microsoft (N1) et skill officiel Anthropic (N1) concordants. Aucune requête payante n'a été faite.

## Faits

- **[F-201] A1 · V2** — Claude est servi dans Foundry par l'API **Messages** : `https://<ressource>.services.ai.azure.com/anthropic/v1/messages`, en-tête `anthropic-version: 2023-06-01`. Le champ `model` est le **nom du déploiement**, choisi par l'humain. Source : learn.microsoft.com, « Deploy and use Claude models in Microsoft Foundry » et « Claude models in Microsoft Foundry » (lues en entier).
- **[F-202] A1 · V2** — Client officiel Python : `from anthropic import AnthropicFoundry` ; `AnthropicFoundry(api_key=…, resource="…")`, ou `azure_ad_token_provider` avec Entra ID (portée `https://ai.azure.com/.default`). Source : mêmes pages ; skill `claude-api` (Provider Clients).
- **[F-203] A1 · V2** — **Sorties structurées** disponibles dans Foundry (`output_config.format`, `json_schema`), sur les deux hébergements. À lire seulement si `stop_reason == "end_turn"` ; autres cas à jeter : `max_tokens`, `refusal`, `schema_enforcement_failed` (Opus 5.6 et Sonnet 5.6).
- **[F-204] A1 · V2** — Sur Opus 5.6 et Sonnet 5.6, le raisonnement ne se coupe pas : on règle `effort` (défaut `medium`) ; `temperature` est refusée. La réponse n'est donc pas reproductible : il faut **archiver la réponse**, pas seulement l'entrée.
- **[F-205] A1 · V2** — Quotas par défaut, **paiement à l'usage** : Opus 5.6 et Sonnet 5.6, 5 000 requêtes par minute ; Haiku 5.5, 40 par minute, 8 000 jetons de sortie par minute. **Essai gratuit : 0 partout** (aucun appel possible). Source : « Claude model quotas and rate limits ».
- **[F-206] A1 · V2** — Prix (dollars par million de jetons, entrée / sortie), identiques à ceux d'Anthropic : Opus 5.6 4 / 20 ; Sonnet 5.6 2 / 10 ; Haiku 5.5 0,10 / 0,50. Facturés par la Place de marché Azure (unités CCU). Source : skill `claude-api`, table du 2026-12-10.
- **[F-207] A1 · V2** — Opus 5.6 : hébergé chez Anthropic seulement, avec 30 jours de rétention. Sonnet 5.6, Haiku 5.5, Opus 5.5 : aussi hébergés sur Azure.
- **[F-208] A1 · V2** — Erreurs documentées : 401 (clé, ou portée Entra fausse), 403 (rôle « Cognitive Services User » manquant), 404 (nom de ressource ou de déploiement faux), 429 (quota).
- **[F-209] A2 · V2** — Les modèles OpenAI et autres de Foundry passent par une **autre** API (`https://<ressource>.openai.azure.com/openai/v1/`). Non retenue : le brief parle de Claude. Le port `Decideur` permet de l'ajouter sans toucher à la stratégie.

## Coût d'une décision (calcul)

Un instantané fait environ 1 500 à 2 500 jetons d'entrée ; une réponse, 300 à 1 500 jetons, raisonnement compris.

| Modèle | Par décision | 96 tours par jour | Sur une mise de 5 USD |
|---|---|---|---|
| Opus 5.6 | 0,012 à 0,040 USD | 1,2 à 3,8 USD | 0,2 à 0,8 % de la mise |
| Sonnet 5.6 | 0,006 à 0,020 USD | 0,6 à 1,9 USD | 0,1 à 0,4 % |
| Haiku 5.5 | 0,0003 à 0,001 USD | 0,03 à 0,10 USD | négligeable |

Le LLM est appelé à chaque tour mais ne mise que rarement (5 % des tours dans le pilote) : **son coût se compte par tour, pas par pari**. À 5 USD de mise et 5 paris par jour, Opus coûte 5 à 15 % des sommes misées : plus que tout avantage plausible.

## Ce que ça change

1. Client : `anthropic` 2.9.0 (Apache-2.0, sorti le 2026-11-16, passe la carence de 14 jours), classe `AnthropicFoundry`.
2. Clé dans le coffre (`azure_foundry_api_key`), ou Entra ID si aucune clé n'est rangée (`azure-identity`, dépendance facultative).
3. Budget LLM par jour, appliqué par le bot ; le coût est dans le journal de chaque tour et dans le rapport.
4. Délai court (20 s), aucun réessai qui dépasse la fenêtre d'entrée, aucun ordre sans réponse valide.
