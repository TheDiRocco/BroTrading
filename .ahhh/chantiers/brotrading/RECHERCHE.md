# Recherche des domaines (P2) — BroTrading — 2026-12-02

> Protocole : `methods/RECHERCHE_DOMAINES.md`. Les sites de doc (developers.jup.ag, docs.kalshi.com, docs.polymarket.com, tradingview.com, docs.phantom.com, docs.firecrawl.dev) sont injoignables depuis le conteneur (DNS refusé, D-003). Les sources primaires sont donc lues **dans leurs dépôts GitHub publics**, clonés sous `.ahhh/run/tmp/oss/` :
> - `jup-ag/docs@dc68f36` (2026-12-02) : source de developers.jup.ag, avec les spécifications OpenAPI ;
> - `nautechsystems/nautilus_trader@v2.0.0rc10` : docs d'intégration Kalshi et Polymarket de la version épinglée ;
> - `firecrawl/firecrawl@6e27121` (2026-12-01) : code de l'API ;
> - `Jupiter-DevRel/jup-python-sdk@568652a`, `Polymarket/py-clob-client@b076b04`, `Polymarket/py-sdk@b93b8ab`.
>
> Cotation : information 1-6, source A-F ; volatilité V0-V2.

## Fiche 1 — Jupiter Swap

Questions de décision : quelle API pour un bot ? Quel contrat ? Faut-il un RPC ?
Critère d'arrêt : effort borné, spec OpenAPI officielle lue ; atteint.

- **[F-001] A2 · V2** — L'API recommandée est le « Meta-Aggregator » Swap V2 : `GET https://api.jup.ag/swap/v2/order` (paramètres `inputMint`, `outputMint`, `amount`, `taker`, `slippageBps` optionnel) puis `POST https://api.jup.ag/swap/v2/execute`. Source : `openapi-spec/swap/v2/swap.yaml:9-10,159-161,689-691` ; `swap/order-and-execute.mdx:7`.
- **[F-002] A2 · V2** — Réponse de `/order` : `transaction` (base64 ; `null` sans `taker`, `""` si non constructible, voir `errorCode`), `requestId`, `inAmount`, `outAmount`, `router`, `priceImpact`, `slippageBps`, `feeBps`, `errorCode`, `errorMessage`. Source : `swap.yaml`, schéma de réponse de `GetOrder`.
- **[F-003] A2 · V2** — `/execute` reçoit `{signedTransaction, requestId}` et renvoie `status` (`Success` | `Failed`), `signature`, `code`, `error`, `inputAmountResult`, `outputAmountResult`. Il gère l'atterrissage et la confirmation : aucun RPC n'est nécessaire. Codes : `0` succès, `-1` ordre en cache absent ou expiré, `-1005` transaction expirée, etc. Source : `swap.yaml:689-784` ; `swap/order-and-execute.mdx:425-445`.
- **[F-004] A2 · V1** — Resoumettre le même `signedTransaction` avec le même `requestId` pendant 2 minutes sert à relire le statut, « regardless of state ». Source : `ultra/execute-order.mdx:106` (doc Ultra, dont `/execute` est le prédécesseur direct). Corrobore H-007.
- **[F-005] A2 · V2** — Clé API par en-tête `x-api-key`. Sans clé : `api.jup.ag` à 0,5 req/s. `lite-api.jup.ag` est en retrait progressif. `/execute` a son propre quota. Source : `portal/migration.mdx:14,26,90-94` ; `swap/order-and-execute.mdx:344`.
- **[F-006] B2 · V1** — Le SDK Python officiel `jup-python-sdk 1.2.0` (2025-11) ne vise que l'ancienne API Ultra (`/ultra/v1/order`) : `jup_python_sdk/clients/ultra_api_client.py:42,62`. Il est donc périmé pour Swap V2.

Ce que ça change : adaptateur maison en `httpx`, signature locale de la transaction versionnée avec `solders`, soumission par `/execute`. Pas de dépendance à `jup-python-sdk`.

## Fiche 2 — Jupiter Prediction

Questions de décision : contrat, unités, soumission, restrictions.
Critère d'arrêt : spec OpenAPI officielle lue ; atteint.

- **[F-010] A2 · V2** — Base `https://api.jup.ag/prediction/v1`, **bêta** (« subject to breaking changes »). **Clé `x-api-key` obligatoire** pour toutes les requêtes. Source : `prediction.yaml:7-8` ; `prediction/trading-lifecycle.mdx` (Prerequisite).
- **[F-011] A2 · V2** — Découverte : `GET /events` (`provider` : `polymarket` par défaut, `kalshi`, `bisonfi` ; `includeMarkets`, `category`, `filter`, `start`, `end`), `GET /events/search`, `GET /markets/{marketId}` (`status`, `pricing.buyYesPriceUsd`, `buyNoPriceUsd`, `sellYesPriceUsd`, `sellNoPriceUsd`), `GET /orderbook/{marketId}`, `GET /trading-status` (`trading_active`). Source : `prediction.yaml:1343,1706,2346,2360`.
- **[F-012] A2 · V1** — Unités : prix en micro-USD (`1000000` = 1 $) ; contrats en micro-contrats (`contractsMicro`) ; dépôts en unités natives à 6 décimales ; minimum **5 $** par ordre (`400 Minimum order is $5`). Source : `prediction/trading-lifecycle.mdx` étape 3 ; `prediction/open-positions.mdx:42-45`.
- **[F-013] A2 · V2** — Achat : `POST /orders` avec `ownerPubkey`, `marketId`, `isYes`, `isBuy: true`, `depositAmount`, `depositMint` (USDC `EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v` par défaut, ou JupUSD `JuprjznTrTSp2UFa3ZBUFgwdAmtZCq4MQCwysN55USD`). La réponse contient `transaction` (base64, non signée), `order.orderPubkey`, `order.positionPubkey`, `execution.context`. Vente : `DELETE /positions/{positionPubkey}` (`ownerPubkey`), même forme de réponse. Gains : `POST /positions/{positionPubkey}/claim`. Source : `prediction.yaml:1806,2146,2186` ; `open-positions.mdx:58`.
- **[F-014] A2 · V2** — Soumission : `POST /execute` avec `{signedTransaction, context}` (le `context` tel que reçu), qui renvoie `status`, `signature`, `error`. Le RPC propre est une alternative. Suivi : `GET /orders/status/{orderPubkey}` (`created`, `partiallyfilled`, `filled`, `failed`) ; positions `GET /positions?ownerPubkey=`. Source : `prediction.yaml:1831,1897,1980` ; `prediction/index.mdx:5`.
- **[F-015] A2 · V1** — IP des États-Unis et de Corée du Sud bloquées. Liquidité de Polymarket et de Kalshi. Source : `prediction/index.mdx:146-148`.

Ce que ça change : adaptateur maison. Instruments `BinaryOption` `<marketId>-YES.JUPPRED` et `-NO` ; achat = dépôt en USD ; vente = fermeture de la position entière (l'API ne vend pas une fraction : à confirmer, H-008).

## Fiche 3 — Polymarket (via Nautilus)

- **[F-020] A1 · V1** — `py-clob-client` est archivé, « no longer functional » ; le SDK officiel est `polymarket-client` (Python ≥ 3.11, MIT). Source : `py-clob-client/README.md:1-7` ; PyPI `polymarket-client 0.21.0`.
- **[F-021] A2 · V1** — L'adaptateur Nautilus rc10 gère le protocole V2, le collatéral pUSD, et les types de signature `Eoa` (0), `PolyProxy` (1), `PolyGnosisSafe` (2), `Poly1271` (3, Deposit Wallet, comptes créés après le 2026-05-04). L'EOA direct exige une adresse en liste blanche. Source : `docs/integrations/polymarket.md:141-170` (rc10) ; énumération observée dans la roue (`PolymarketSignatureType`).
- **[F-022] A2 · V1** — Variables : `POLYMARKET_PK`, `POLYMARKET_FUNDER`, `POLYMARKET_API_KEY`, `POLYMARKET_API_SECRET`, `POLYMARKET_PASSPHRASE`. Les données publiques ne demandent aucune clé. Source : `polymarket.md:57-60,775-790`.
- **[F-023] A2 · V1** — Ordres `MARKET` (BUY en quantité de quote) et `LIMIT` ; délai de déconnexion et post-arrêt recommandés à 30 s. Source : `polymarket.md:836-860`.

Ce que ça change : un compte Polymarket ouvert avec Phantom a un Deposit Wallet (type 3) ou une Safe (type 2) : la config BroTrading expose `signature_type` et `funder`. La clé EVM exportée de Phantom sert de `POLYMARKET_PK`.

## Fiche 4 — Kalshi (via Nautilus)

- **[F-030] A2 · V1** — Contrats binaires en exécution (ordres limite, modification, annulation) ; instrument `<ticker>.KALSHI`, un seul `BinaryOption` côté YES, net signé. Source : `docs/integrations/kalshi.md:118-176` (rc10).
- **[F-031] A2 · V1** — Hôtes prod `https://external-api.kalshi.com/trade-api/v2`, démo `https://external-api.demo.kalshi.co/trade-api/v2`. Variables `KALSHI_API_KEY_ID`, `KALSHI_PRIVATE_KEY` (texte PEM, pas un chemin) et leurs variantes `KALSHI_DEMO_*`. Signature RSA-PSS SHA-256 de `timestamp_ms + METHOD + path`. Source : `kalshi.md:241-280`.
- **[F-032] A2 · V1** — Le REST public est sans authentification, mais **toute connexion WebSocket demande une clé**, y compris pour les données publiques. Le client de données exige une liste `instrument_ids` non vide. Source : `kalshi.md:281-300`.

Ce que ça change : le mode papier Kalshi exige des clés (démo suffit) ; `doctor` le dit clairement. La config lit un **chemin** de fichier PEM et en passe le contenu à Nautilus.

## Fiche 5 — TradingView

- **[F-040] D2 · V2** — Les webhooks partent de quatre IP (52.89.214.238, 34.212.75.30, 54.218.53.128, 52.32.178.7), seulement vers les ports 80 et 443. Source : résumé de recherche citant tradingview.com/support/solutions/43000529348 (page injoignable, à reconfirmer en P7).
- **[F-041] D3 · V2** — Délai de réponse attendu ≈ 3 s (sources secondaires seulement) ; pas d'en-tête personnalisé : le secret va dans le corps JSON.
- **[F-042] B1 · V1** — `tradingview-ta` (MIT) est archivé depuis le 2024-06-13 ; dernière version 3.3.0 (2022-10). Il lit l'endpoint non officiel du scanner TradingView. Source : rapport de lecture GitHub ; PyPI.
- **[F-043] D3 · V1** — TradingView n'a pas d'API publique de données de marché (non confirmé à la source, page injoignable).

Ce que ça change : récepteur de webhooks local, protégé par secret dans le corps (comparaison à temps constant) + liste d'IP optionnelle, réponse immédiate (traitement asynchrone). L'humain l'expose par un tunnel HTTPS (port 443) : geste de `GESTES_PROD.md`. Lecture TA : `tradingview-ta` épinglé, anneau **Caution**, derrière une interface, en échec gracieux.

## Fiche 6 — Phantom

- **[F-050] C2 · V1** — Phantom exporte la clé privée par réseau : Solana a une clé propre à chaque compte ; Ethereum, Base, Polygon et Monad partagent une même clé EVM par compte. Source : résumé de recherche citant help.phantom.com/hc/en-us/articles/25334064171795.
- **[F-051] D2 · V1** — Clé Solana affichée en base58 (secret de 64 octets) ; clé EVM en hex. Sources secondaires ; cohérent avec la doc Jupiter qui charge `BS58_PRIVATE_KEY` (`swap/order-and-execute.mdx`, prérequis).
- **[F-052] C2 · V2** — Le Server SDK de Phantom est expérimental, sur demande (partnerships@phantom.com) ; il gère des wallets d'organisation, pas un wallet d'extension existant. Source : résumé de recherche de docs.phantom.com/sdks/server-sdk.

Ce que ça change (D-007) : BroTrading signe avec la clé exportée d'un compte Phantom **dédié**, stockée dans le coffre de Windows (`keyring`) ou l'environnement. Le mode « approbation dans l'extension » est remis à plus tard.

## Fiche 7 — Firecrawl auto-hébergé

- **[F-060] A1 · V1** — Port publié 3002 ; API non authentifiée par défaut (`USE_DB_AUTHENTICATION=false`). Source : `SELF_HOST.md` (lu sur GitHub).
- **[F-061] A1 · V1** — Routes : `GET /health/liveness`, `GET /health/readiness`, `POST /v2/scrape`, `POST /v2/search`. Source : `apps/api/src/index.ts:179-184` ; `apps/api/src/routes/v2.ts:123,192`.
- **[F-062] A1 · V1** — `ScrapeResponse` = `{success, data: Document{markdown, metadata…}}` ; `SearchResponse.data` est soit une liste de `Document`, soit `{web, news, images}`. Source : `apps/api/src/controllers/v2/types.ts:1077-1081,1129-1138,1760-1781`.

Ce que ça change : port `ResearchProvider` + adaptateur httpx minimal (`scrape`, `search`, `health`) qui accepte les deux formes de recherche.

## Fiche 8 — Restrictions géographiques (R-004)

- **[F-070] D3 · V2** — Polymarket est bloqué en France (ANJ) ; Kalshi et Polymarket ont des restrictions en Suisse ; les sources se contredisent. Source : agrégateurs (datawallet, coinstats, sgieurope) ; à confirmer par l'humain.

Ce que ça change : rien dans le code ; le bot ne contourne aucun blocage. Avertissement dans le README et le rapport.

## Dépendances candidates

| Nom | Version | Anneau | Licence | Justification |
|---|---|---|---|---|
| nautilus_trader | 2.0.0rc10 | Trial | LGPL-3.0 | D-004 |
| solders | 0.29.0 | Adopt | MIT/Apache (à vérifier au lock) | signature Solana, roue win_amd64 |
| httpx | dernière 0.x épinglée | Adopt | BSD-3 | clients REST |
| keyring | épinglée | Adopt | MIT | coffre Windows (Credential Manager) |
| tradingview-ta | 3.3.0 | Caution | MIT | F-042 ; alternative : client maison de l'endpoint scanner |
| pydantic | 2.x | Adopt | MIT | validation de la config |
| PyYAML | 6.x | Adopt | MIT | config YAML |
| aiohttp ou starlette+uvicorn | épinglée | Adopt | Apache/BSD | récepteur de webhooks (à trancher en P3) |
| eth-account | épinglée | Adopt | MIT | dérivation de l'adresse EVM (affichage) |

## Revalidation des faits volatils (P7, 2026-12-03)

- **F-001, F-003 (Jupiter Swap V2)** : tiennent. `GET /swap/v2/order` puis `POST /swap/v2/execute` restent le chemin recommandé. Le corps de `/execute` exige `signedTransaction` et `requestId` (`required: [signedTransaction, requestId]`) ; `lastValidBlockHeight` y est **nouveau et facultatif** (« Optional block height for nonce validation ») : BroTrading ne l'envoie pas, sans conséquence. Nouveau aussi : `/order` accepte `maxSupportedTransactionVersion` (`"0"` par défaut) ; une transaction v1 n'arrive que si on la demande ; BroTrading ne la demande pas et refuse tout message qui n'est pas v0. Source : `jup-ag/docs`, `openapi-spec/swap/v2/swap.yaml:284-292,375-385,700-718` (commit `dc68f36`, 2026-12-02) ; recherche web (developers.jup.ag, injoignable d'ici en direct).
- **F-010 (Jupiter Prediction)** : tient. `https://api.jup.ag/prediction/v1`, bêta (« subject to breaking changes »), clé `x-api-key` obligatoire. Source : recherche web (developers.jup.ag/docs/prediction, changelog de février 2026).
- **NautilusTrader** : aucune 2.0.0 finale confirmée sur PyPI ; les 2.0.0rcN restent la voie 2.x. BroTrading reste épinglé sur 2.0.0rc10. Source : recherche web (pypi.org/project/nautilus_trader, docs d'installation).
- **F-040, F-041 (TradingView)** : reconfirmés par la page officielle (support 43000529348) : ports 80 et 443 seulement, quatre IP d'envoi (52.89.214.238, 34.212.75.30, 54.218.53.128, 52.32.178.7), requête annulée au-delà de 3 s, webhooks permis seulement avec la double authentification ; plan payant requis (le palier minimal varie selon les sources). Le README le dit.
- Non revérifiés ici (aucun accès réseau aux plateformes) : Kalshi (F-031), Polymarket CLOB V2 et `polymarket-client` 0.20.0 (épinglé), Firecrawl (F-061, code local de l'utilisateur).
