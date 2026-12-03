> Copie de `scratchpad/lot5/API_KALSHI.md` (2026-12-03). Seule retouche : les en-têtes PEM des lignes 132 à 134 sont écrits en toutes lettres pour ne pas déclencher le scan de secrets.

# API REST Kalshi « trade-api v2 » : fiche de référence

Fiche tirée de l'adaptateur Kalshi de NautilusTrader (branche `develop`, commit `c448352`, 2 décembre 2026). Elle sert à écrire un client Python et une doublure `httpx.MockTransport` sans relire le Rust. Le contrat est décrit en prose et en tableaux. Aucun bloc de code n'est recopié (licence LGPL), et les exemples JSON sont composés pour cette fiche.

**Conventions de citation**

| Préfixe | Emplacement |
|---|---|
| `fichier.rs:ligne` | `oss/nautilus/crates/adapters/kalshi/src/` |
| `doc:ligne` | `docs10/docs/integrations/kalshi.md` |
| `fixtures/…` | `oss/nautilus/crates/adapters/kalshi/test_data/` : données synthétiques, sauf `instruments.json`, qui contient des captures publiques de production du 17 octobre 2026 (`fixtures/instruments_provenance.md`). |

**Conventions de types**

| Notation | Sens sur le fil |
|---|---|
| `str$` | Montant ou prix en dollars, encodé en **chaîne décimale** (ex. `"0.4800"`). Le décodage refuse un nombre JSON (`models.rs:31-33`, `models.rs:62-79`). |
| `strN` | Quantité de contrats en **chaîne décimale** (suffixe `_fp`, ex. `"12.50"`). Même décodeur. |
| `ts` | Horodatage RFC 3339 en chaîne (`jiff::Timestamp`, `models.rs:20`). |
| `int` | Entier JSON. |
| `?` | Champ facultatif : il peut être absent ou `null` (`Field<T>`, `models.rs:81-111`). |

Les modèles REST n'ont pas `deny_unknown_fields` : les champs inconnus sont ignorés. Seule la configuration les refuse (`config.rs:42`, `config.rs:194`).

---

## 1. Hôtes, préfixe et endpoints

### 1.1 Hôtes

| Environnement | Base REST | WebSocket | Réf. |
|---|---|---|---|
| Production | `https://external-api.kalshi.com/trade-api/v2` | `wss://external-api-ws.kalshi.com/trade-api/ws/v2` | `urls.rs:20-21` |
| Démo | `https://external-api.demo.kalshi.co/trade-api/v2` | `wss://external-api-ws.demo.kalshi.co/trade-api/ws/v2` | `urls.rs:23-24` |

- **Alias acceptés en surcharge** : `api.elections.kalshi.com` en production et `demo-api.kalshi.co` en démo (`config.rs:410-413`, `doc:252-253`).
- **Préfixe de chemin** : `/trade-api/v2` (`consts.rs:38`). Il fait partie de l'URL de base, et les segments de l'endpoint s'y ajoutent (`client.rs:1240-1249`).
- **Query** : elle est encodée en `application/x-www-form-urlencoded`. Les paramètres non définis sont omis (`client.rs:1246-1249`, `query.rs:26-59`).
- **En-têtes communs** : `Accept: application/json` toujours, `Content-Type: application/json` quand la requête a un corps (`client.rs:1362-1365`).
- **Transport** : les redirections sont refusées (`client.rs:1471`). Le délai d'attente par défaut est de 60 s (`doc:1230`).

### 1.2 Endpoints utilisés par l'adaptateur

Les chemins sont relatifs à `/trade-api/v2`. La colonne « Auth » indique si l'adaptateur signe la requête : `get(…, false)` ou `get(…, true)` dans `client.rs`.

| Méthode | Chemin | Auth | Corps ou query | Enveloppe de réponse | Réf. |
|---|---|---|---|---|---|
| GET | `/exchange/status` | non | – | `ExchangeStatus` | `client.rs:201-273` |
| GET | `/markets` | non | `MarketsQuery` | `{markets, cursor}` | `client.rs:280-285` |
| GET | `/markets/{ticker}` | non | – | `{market}` | `client.rs:292-294` |
| GET | `/markets/{ticker}/orderbook` | non | `depth` | `{orderbook_fp}` | `client.rs:369-384` |
| GET | `/markets/trades` | non | `TradesQuery` | `{trades, cursor}` | `client.rs:391-393` |
| GET | `/events`, `/events/{event_ticker}` | non | `EventsQuery`, `EventQuery` | `{events, cursor}`, `{event, markets}` | `client.rs:326-341` |
| GET | `/series`, `/series/{series_ticker}` | non | `SeriesQuery` | `{series}` | `client.rs:348-362` |
| GET | `/series/{series}/markets/{ticker}/candlesticks` | non | `start_ts`, `end_ts`, `period_interval` | `{ticker, candlesticks}` | `client.rs:412-425` |
| GET | `/historical/markets[/{ticker}]`, `/historical/trades`, `/historical/markets/{ticker}/candlesticks`, `/historical/cutoff` | non | – | archives | `client.rs:301-319`, `client.rs:400-453` |
| GET | `/account/endpoint_costs` | **non** | – | `{default_cost, endpoint_costs}` | `client.rs:581-587` |
| GET | `/account/limits` | oui | – | `{usage_tier, read, write, grants}` | `client.rs:568-574` |
| GET | `/portfolio/balance` | oui | `subaccount`, `exchange_index` | `Balance` | `client.rs:460-466` (variante `exchange_index` seul : `client.rs:222-239`) |
| GET | `/portfolio/positions` | oui | `PositionsQuery` | `{market_positions, event_positions, cursor?}` | `client.rs:473-479` |
| GET | `/portfolio/fills` | oui | `FillsQuery` | `{fills, cursor}` | `client.rs:499-502` |
| GET | `/portfolio/orders` | oui | `OrdersQuery` | `{orders, cursor}` | `client.rs:522-525` |
| GET | `/portfolio/orders/{order_id}` | oui | aucune query | `{order}` | `client.rs:532-535` |
| GET | `/portfolio/settlements` | oui | `SettlementsQuery` | `{settlements, cursor?}` | `client.rs:555-561` |
| GET | `/historical/positions`, `/historical/fills`, `/historical/orders` | oui | `subaccount` et filtres, **sans** `exchange_index` | idem live | `client.rs:486-548`, `query.rs:213-241` |
| POST | `/portfolio/events/orders` | oui | corps `CreateOrderRequest` | `CreateOrderResponse` | `client.rs:594-607` |
| POST | `/portfolio/events/orders/batched` | oui | corps `{orders:[…]}` | `{orders:[…]}` | `client.rs:623-684` |
| POST | `/portfolio/events/orders/{order_id}/amend?subaccount=S` | oui | corps `AmendOrderRequest` | `AmendOrderResponse` | `client.rs:693-709` |
| POST | `/portfolio/events/orders/{order_id}/decrease?subaccount=S` | oui | corps `DecreaseOrderRequest` | `DecreaseOrderResponse` | `client.rs:718-746` |
| DELETE | `/portfolio/events/orders/{order_id}?subaccount=S&exchange_index=E[&market_ticker=T]` | oui | – | `CancelOrderResponse` | `client.rs:763-781`, `client.rs:1680-1687` |
| DELETE | `/portfolio/events/orders/batched` | oui | **corps JSON** `{orders:[…]}` | `{orders:[…]}` | `client.rs:797-848` |

L'inventaire de `client.rs` ne contient ni `POST /portfolio/orders`, ni `DELETE /portfolio/orders/{id}`, ni aucun endpoint à champ `action`.

**Routage d'une doublure `httpx.MockTransport`** : router sur le couple (méthode, `url.path`). Il faut distinguer `/markets/trades` de `/markets/{ticker}`, `/portfolio/events/orders/batched` de `/portfolio/events/orders/{id}`, et le suffixe `/amend` ou `/decrease`. Le `DELETE …/batched` transporte un corps JSON.

---

## 2. Authentification

### 2.1 En-têtes

| En-tête | Valeur | Réf. |
|---|---|---|
| `KALSHI-ACCESS-KEY` | Identifiant de la clé API (ASCII visible, non vide) | `consts.rs:44`, `credential.rs:152`, `credential.rs:257-263` |
| `KALSHI-ACCESS-TIMESTAMP` | Temps Unix en **millisecondes**, entier décimal en chaîne | `consts.rs:50`, `credential.rs:127`, `credential.rs:153`, `client.rs:1375` |
| `KALSHI-ACCESS-SIGNATURE` | Signature en Base64 | `consts.rs:47`, `credential.rs:154` |

L'adaptateur n'envoie **aucun** de ces en-têtes sur les endpoints publics, même s'il détient une clé : la signature dépend de `request.authenticated` (`client.rs:1367-1382`, `doc:283-286`). Chaque tentative propre à l'adaptateur produit un horodatage et une signature neufs (`client.rs:1343-1382`, `doc:271-273`).

### 2.2 Chaîne signée

| Élément | Règle | Réf. |
|---|---|---|
| Format | `{timestamp_ms}{METHODE}{chemin}`, concaténés **sans séparateur** | `credential.rs:127-128`, `doc:274-275` |
| Horodatage | Unix ms en décimal, le même que dans l'en-tête | `credential.rs:97`, `credential.rs:127` |
| Méthode | Mise en majuscules (`get` devient `GET`) | `credential.rs:111-117` |
| Chemin | Chemin **complet** de l'URL émise, **avec** le préfixe `/trade-api/v2`, et sans hôte. Les valeurs `https://…`, `//…` et tout chemin contenant `#` sont refusés. | `client.rs:1377`, `credential.rs:98`, `credential.rs:120-125`, `credential.rs:493-498` |
| Query | **Exclue** : le chemin est coupé au premier `?` | `credential.rs:119`, `credential.rs:326`, `credential.rs:377` |
| Corps | **Non signé** | `client.rs:1562` |

Exemples de chaînes signées (composés) :

- `1767225600000GET/trade-api/v2/portfolio/balance`, y compris quand la query est `?subaccount=0&exchange_index=0`.
- `1767225600000POST/trade-api/v2/portfolio/events/orders`
- `1767225600000DELETE/trade-api/v2/portfolio/events/orders/9b2f…`

Le test RSA signe `1703123456789GET/trade-api/v2/portfolio/balance` pour la requête `/trade-api/v2/portfolio/balance?limit=4` (`credential.rs:369-378`). Pour le WebSocket, l'adaptateur signe `GET` + `/trade-api/ws/v2` (`consts.rs:41`, `doc:278`).

### 2.3 Algorithme

| Paramètre | Valeur | Réf. |
|---|---|---|
| Schéma (clé RSA) | RSA-PSS, constante `RSA_PSS_SHA256` d'aws-lc-rs | `credential.rs:26`, `credential.rs:130-139` |
| Hachage | SHA-256 | idem, et `doc:271` |
| MGF | MGF1 avec SHA-256 | `doc:271-272` (convention de la constante) |
| Longueur du sel | Taille du condensat, soit 32 octets | `doc:271-272` (convention de la constante) |
| Vérification dans les tests | Passe avec `RSA_PSS_2048_8192_SHA256` et échoue en PKCS#1 v1.5 | `credential.rs:384-391` |
| Déterminisme | **Aucun** : deux signatures RSA du même message diffèrent | `credential.rs:401` |
| Alternative | Clé Ed25519 : signature Ed25519 pure sur la même chaîne | `credential.rs:142-148`, `enums.rs:534-537` |
| Encodage | Base64 standard (`+/`, avec `=`) des octets bruts de la signature, soit 344 caractères pour RSA-2048 | `credential.rs:140`, `credential.rs:147` |

Avec `cryptography` en Python : `padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH)` et `hashes.SHA256()`. Ne pas utiliser `PSS.MAX_LENGTH`, qui n'est pas le réglage de Nautilus.

**Pour la doublure** : comme PSS est randomisé, une signature ne se compare pas à une valeur figée. Il faut la vérifier avec la clé publique de test, ou ne contrôler que la présence et le format des trois en-têtes.

### 2.4 Format de clé accepté

| Format PEM | En-tête PEM | Accepté | Réf. |
|---|---|---|---|
| RSA PKCS#8 | en-tête PEM « BEGIN PRIVATE KEY » (cinq tirets de part et d’autre) | oui | `credential.rs:185`, `credential.rs:204-206` |
| RSA PKCS#1 | en-tête PEM « BEGIN RSA PRIVATE KEY » (cinq tirets de part et d’autre) | oui | `credential.rs:185`, `credential.rs:208-210` |
| Ed25519 PKCS#8 | en-tête PEM « BEGIN PRIVATE KEY » (cinq tirets de part et d’autre) | oui | `credential.rs:212-214` |
| Clé chiffrée, EC (P-256), octets en trop, plusieurs PEM | – | non | `credential.rs:219-239`, `credential.rs:426-476` |

- **Forme attendue** : du texte PEM, pas un chemin de fichier (`doc:269-270`).
- **Choix de l'algorithme** : il dépend du contenu DER, pas de l'étiquette PEM (`credential.rs:404-420`).
- **Variables d'environnement** : `KALSHI_API_KEY_ID` et `KALSHI_PRIVATE_KEY` en production, `KALSHI_DEMO_API_KEY_ID` et `KALSHI_DEMO_PRIVATE_KEY` en démo (`credential.rs:243-248`).

---

## 3. Données publiques (sans clé)

### 3.1 `GET /markets`

**Paramètres de requête** (`query.rs:26-59`)

| Paramètre | Type | Valeurs ou unité | Réf. |
|---|---|---|---|
| `limit` | int | Taille de page (maximum non fixé dans le code, voir Points incertains) | `query.rs:29-30` |
| `cursor` | chaîne | Curseur opaque renvoyé par la page précédente | `query.rs:31-32` |
| `event_ticker`, `series_ticker` | chaîne | Sélecteurs | `query.rs:33-36` |
| `tickers` | chaîne | Liste séparée par des virgules | `query.rs:55-56`, `doc:307` |
| `status` | chaîne | `unopened`, `open`, `paused`, `closed`, `settled` | `query.rs:53-54`, `enums.rs:279-285` |
| `min_created_ts`, `max_created_ts`, `min_updated_ts`, `max_updated_ts`, `min_close_ts`, `max_close_ts`, `min_settled_ts`, `max_settled_ts` | int | Temps Unix en **secondes** | `query.rs:37-52`, `doc:309-310`, `doc:342-344` |
| `mve_filter` | chaîne | `only` ou `exclude`. Nautilus envoie toujours `exclude` sur les requêtes en masse. | `query.rs:57-58`, `enums.rs:304-306`, `providers.rs:441` |

Kalshi refuse `tickers` combiné à un filtre de mise à jour dans la même requête (`doc:315-316`). Les valeurs du filtre `status` (`open`…) ne sont **pas** celles du champ `status` de la réponse (`active`…).

**Réponse** : `{"markets": [Market…], "cursor": "<chaîne>"}`. La clé `cursor` est obligatoire dans le modèle et peut valoir `null` (`models.rs:687-693`).

**Pagination** : rejouer la requête avec `cursor` égal à la valeur reçue. Un curseur `""`, `null` ou absent marque la fin. Un curseur déjà vu, ou une page vide accompagnée d'un curseur, est une erreur côté client (`parse.rs:137-159`).

**Champs d'un `Market`** (`models.rs:188-240`). Le modèle n'a ni champ en cents ni `tick_size`.

| Champ JSON | Type | Unité ou valeurs | Note |
|---|---|---|---|
| `ticker` | chaîne | – | Lettres, chiffres, `-`, et `.` entre deux chiffres (`common/parse.rs:203-218`) |
| `event_ticker` | chaîne | – | |
| `market_type` | chaîne | `binary`, `scalar` | `enums.rs:895-901` |
| `title` | chaîne | – | **Non décodé** par Nautilus mais présent en production (`fixtures/instruments.json:56`) |
| `yes_sub_title`, `no_sub_title` | chaîne | – | Nautilus prend `yes_sub_title` comme description (`http/parse.rs:242`) |
| `status` | chaîne | `initialized`, `inactive`, `active`, `closed`, `determined`, `disputed`, `amended`, `finalized` | `enums.rs:919-931`. On ne trade qu'en `active` (`submit.rs:308-313`). |
| `created_time`, `open_time`, `close_time`, `latest_expiration_time` | ts | – | `updated_time?` et `expected_expiration_time?` sont facultatifs |
| `settlement_timer_seconds` | int | secondes | |
| `yes_bid_dollars`, `yes_ask_dollars`, `no_bid_dollars`, `no_ask_dollars` | str$ | Dollars, 4 décimales en production (ex. `"0.4800"`) | `fixtures/instruments.json:62` |
| `yes_bid_size_fp`, `yes_ask_size_fp` | strN | Contrats | |
| `last_price_dollars`, `previous_yes_bid_dollars`, `previous_yes_ask_dollars`, `previous_price_dollars` | str$ | Dollars | |
| `volume_fp`, `volume_24h_fp`, `open_interest_fp` | strN | Contrats, 2 décimales | |
| `notional_value_dollars` | str$ | `"1.0000"` pour un contrat binaire ordinaire | `http/parse.rs:253` |
| `result` | chaîne | `yes`, `no`, `scalar`, ou `""` (non réglé) | `enums.rs:602-612` |
| `can_close_early` | bool | | |
| `settlement_bounds_type` | chaîne | `default`, `floor` | `enums.rs:949-955` |
| `expiration_value`, `rules_primary`, `rules_secondary` | chaîne | | |
| `price_level_structure` | chaîne | Étiquette de grille (`linear_cent`, `deci_cent`, `tapered_deci_cent`…) | `enums.rs:1203-1223`. Il faut valider avec `price_ranges`, pas avec cette étiquette (`doc:228-229`). |
| `price_ranges` | `[{start, end, step}]` en str$ | Grille de prix valide, qui remplace `tick_size` | `models.rs:180-186` |
| `exchange_index?` | int | **Shard** du marché, nécessaire pour passer un ordre | `models.rs:227`, `submit.rs:295`, `doc:136-138` |
| `settlement_value_dollars?`, `settlement_floor_dollars?` | str$ | Payout YES final | |
| `settlement_ts?` | ts | | |
| `mve_collection_ticker?`, `mve_selected_legs?` | chaîne, tableau | Multivarié, exclu par Nautilus | `http/parse.rs:251-259` |

**Cents ou dollars** : le modèle ne lit que des champs `*_dollars` en chaîne et `*_fp` en chaîne. Les captures de production d'octobre 2026 ne contiennent **aucun** champ en cents (`yes_bid`, `yes_ask`, `last_price`) ni `tick_size` (liste des clés de `fixtures/instruments.json`). La « migration en virgule fixe » de Kalshi est citée en `doc:108`.

**Grille de prix** : un prix `p` est valide si `0 < p < 1` et s'il existe une bande telle que `start ≤ p < end` et `(p − start) mod step = 0` (`common/parse.rs:134-142`). Une grille « tapered » de production, par exemple, va de 0 à 0,10 au pas de 0,001, de 0,10 à 0,90 au pas de 0,01, puis de 0,90 à 1 au pas de 0,001 (`fixtures/instruments.json:30-46`).

Exemple composé, abrégé :

```json
{"markets":[{"ticker":"KXDEMO-26DEC31-T50","event_ticker":"KXDEMO-26DEC31","market_type":"binary",
 "title":"Demo above 50?","status":"active","close_time":"2026-12-31T22:00:00Z",
 "yes_bid_dollars":"0.4100","yes_ask_dollars":"0.4400","no_bid_dollars":"0.5600","no_ask_dollars":"0.5900",
 "yes_bid_size_fp":"120.00","yes_ask_size_fp":"35.50","notional_value_dollars":"1.0000",
 "price_level_structure":"linear_cent","price_ranges":[{"start":"0.0000","end":"1.0000","step":"0.0100"}],
 "exchange_index":0}],
 "cursor":"c2"}
```

### 3.2 `GET /markets/{ticker}`

- **Réponse** : `{"market": Market}` (`models.rs:681-685`, `client.rs:292-294`).
- **Marché inconnu** : HTTP 404. Nautilus tente alors `/historical/markets/{ticker}` (`doc:329-331`).

### 3.3 `GET /markets/{ticker}/orderbook`

- **Paramètre `depth`** : int. `0` renvoie tous les niveaux. Le client refuse localement une valeur supérieure à `100` (`client.rs:364-384`). Nautilus envoie toujours `depth`, y compris `0` (`client.rs:378-381`).
- **Réponse** : `{"orderbook_fp": {"yes_dollars": [[prix, qté], …], "no_dollars": [[prix, qté], …]}}` (`models.rs:304-309`, `models.rs:722-726`). Chaque niveau est un tableau de deux **chaînes** : prix en dollars, puis quantité en contrats.
- **Contenu des deux tableaux** : `yes_dollars` liste les **bids YES** et `no_dollars` les **bids NO**. Le carnet REST ne contient pas d'asks.
- **Conversion en asks YES** : un bid NO à `n` pour la quantité `h` équivaut à un **ask YES à `1 − n`** pour la même quantité `h` (`book/sync.rs:686`, `book/sync.rs:698-712`, `doc:210-211`, `doc:454-456`).
- **Ordre des niveaux** : le code ne s'y fie pas, car il range les niveaux dans une `BTreeMap` (`book/sync.rs:674-678`). Il faut donc prendre le maximum de chaque tableau.

| Quantité dérivée | Formule |
|---|---|
| Meilleur bid YES | `max(prix de yes_dollars)` |
| Meilleur ask YES | `1 − max(prix de no_dollars)`, avec la taille du niveau NO correspondant |
| Meilleur bid NO | `max(prix de no_dollars)` |
| Meilleur ask NO | `1 − max(prix de yes_dollars)` |

Exemple composé. Pour `{"orderbook_fp":{"yes_dollars":[["0.4000","50.00"],["0.4100","120.00"]],"no_dollars":[["0.5500","10.00"],["0.5600","35.50"]]}}`, le meilleur bid YES vaut 0,41 (120 contrats) et le meilleur ask YES vaut 1 − 0,56 = 0,44 (35,5 contrats).

Le modèle REST exige les deux clés `yes_dollars` et `no_dollars`, alors que le modèle WebSocket admet leur absence (`book/sync.rs:837-843`). Côté WebSocket, Nautilus s'abonne avec `use_yes_price=true` : les niveaux NO y sont déjà exprimés en prix d'ask YES (`websocket/handler.rs:1011`, `doc:212-213`).

---

## 4. Ordres

### 4.1 Création : `POST /portfolio/events/orders` (ordre V2)

Le code appelle ce point « V2 limit-order request » (`client.rs:589-607`) et renvoie à la doc officielle « create-order-v2 » (`doc:116`). Seuls les ordres **LIMIT** sont pris en charge (`submit.rs:52`).

**Corps** (`query.rs:261-285`, construit en `submit.rs:423-445`)

| Champ | Type | Obligatoire chez Nautilus | Règle | Réf. |
|---|---|---|---|---|
| `ticker` | chaîne | oui | Ticker du marché | `query.rs:266`, `submit.rs:424` |
| `side` | chaîne | oui | `bid` ou `ask`, **côté du carnet YES**. BUY donne `bid`, SELL donne `ask`. | `models.rs:113-119`, `submit.rs:425-429`, `doc:208` |
| `count` | chaîne décimale | oui | Strictement positif, **2 décimales au plus**, normalisé (`"1"`, `"2.75"`) | `query.rs:268`, `models.rs:56-60`, `submit.rs:412-418`, `client.rs:1636-1637` |
| `price` | chaîne décimale | oui | **Prix YES en dollars**, sérialisé avec **exactement 4 décimales** (`"0.4400"`). Plus de 4 décimales significatives est refusé, sans arrondi. Il faut `0 < p < 1` et un prix sur la grille. | `query.rs:269-270`, `query.rs:357-367`, `submit.rs:413-416`, `submit.rs:314-317` |
| `time_in_force` | chaîne | oui | `good_till_canceled`, `immediate_or_cancel`, `fill_or_kill` | `models.rs:148-155`, `submit.rs:432-436` |
| `self_trade_prevention_type` | chaîne | oui | `taker_at_cross` (défaut Nautilus) ou `maker` | `models.rs:140-146`, `submit.rs:468-488` |
| `subaccount` | int | oui | Dans `[0, 63]`, `0` désignant le compte principal | `query.rs:273`, `consts.rs:28`, `client.rs:1607-1613` |
| `exchange_index` | int | oui | Shard ; il doit égaler le `exchange_index` du marché | `query.rs:274`, `submit.rs:295`, `submit.rs:323-337` |
| `client_order_id` | chaîne | facultatif, toujours envoyé | Identifiant idempotent du client | `query.rs:275-276`, `submit.rs:440` |
| `expiration_time` | int | facultatif | Temps Unix en **secondes**, avec `good_till_canceled` uniquement (forme GTD) | `query.rs:277-278`, `client.rs:1663-1667`, `submit.rs:453-466` |
| `post_only` | bool | facultatif, toujours envoyé | Uniquement avec GTC ou GTD | `query.rs:279-280`, `submit.rs:398-402` |
| `cancel_order_on_pause` | bool | facultatif, toujours envoyé | Défaut `false` | `query.rs:281-282`, `submit.rs:468-488` |
| `reduce_only` | bool | facultatif, toujours envoyé | `true` **uniquement avec `immediate_or_cancel`** | `query.rs:283-284`, `client.rs:1656-1661`, `submit.rs:380-382` |

Champs **absents** du corps V2 : `type`, `action`, `yes_price` et `no_price` (cents), `yes_price_dollars` et `no_price_dollars`, `buy_max_cost`, `order_group_id`.

Nautilus trie les clés JSON par ordre alphabétique, mais le serveur ne l'exige pas puisque le corps n'est pas signé (`client.rs:1556-1569`). Avant l'envoi, Nautilus relit aussi le marché, `/exchange/status`, l'événement (`/events/{event_ticker}?exclude_markets=true`) et la série pour les frais (`submit.rs:281-347`, `account.rs:223-292`).

Exemple composé : acheter 10 YES à 0,44.

```json
{"ticker":"KXDEMO-26DEC31-T50","side":"bid","count":"10","price":"0.4400",
 "time_in_force":"good_till_canceled","self_trade_prevention_type":"taker_at_cross",
 "subaccount":0,"exchange_index":0,"client_order_id":"bt-0001",
 "post_only":false,"cancel_order_on_pause":false,"reduce_only":false}
```

**Réponse** (`models.rs:554-567`)

| Champ | Type | Note |
|---|---|---|
| `order_id` | chaîne | Identifiant de l'ordre chez Kalshi |
| `fill_count` | strN | Sans suffixe `_fp` |
| `remaining_count` | strN | |
| `ts_ms` | int | Unix **ms** |
| `client_order_id?` | chaîne | Nautilus exige qu'il reprenne celui de la requête (`submit.rs:200-203`) |
| `average_fill_price?`, `average_fee_paid?` | str$ | Leur absence ne vaut pas zéro |

L'accusé de réception **ne contient pas de statut**. Nautilus vérifie `fill_count + remaining_count ≤ count` (`submit.rs:205-216`), puis tire l'état réel des flux privés et des lectures REST (`doc:797-799`).

Exemple composé : `{"order_id":"9b2f6c1e","fill_count":"0.00","remaining_count":"10.00","ts_ms":1767225600123,"client_order_id":"bt-0001"}`.

**Lot** : `POST /portfolio/events/orders/batched` avec le corps `{"orders":[CreateOrderRequest…]}`.

- **Identifiants** : chaque enfant exige un `client_order_id` non vide et unique (`client.rs:628-649`).
- **Réponse** : `{"orders":[{order_id?, client_order_id?, fill_count?, remaining_count?, average_fill_price?, average_fee_paid?, ts_ms?, error?:{code, message, details}}]}` (`models.rs:606-625`, `models.rs:798-802`).
- **Lecture** : un HTTP 200 ne prouve pas que chaque enfant a réussi (`doc:826-827`).

### 4.2 Statuts d'ordre

Valeurs sur le fil : `resting`, `canceled`, `executed`. Toute autre valeur devient `Unknown`, que Nautilus refuse (`models.rs:129-138`). Le filtre de requête accepte les trois mêmes valeurs (`enums.rs:1373-1377`).

| `status` | Condition | Statut Nautilus | Réf. |
|---|---|---|---|
| `resting` | `fill_count_fp = 0` | Accepted | `reports.rs:100-108` |
| `resting` | `fill_count_fp > 0` | PartiallyFilled | `reports.rs:108-110` |
| `executed` | `remaining_count_fp = 0` et `fill_count_fp > 0` | Filled | `reports.rs:112-118` |
| `canceled` | – | Canceled. Une expiration GTD revient aussi en `canceled`. | `reports.rs:119`, `doc:619-620`, `doc:1099` |

### 4.3 Annulation

| Élément | Valeur | Réf. |
|---|---|---|
| Requête | `DELETE /portfolio/events/orders/{order_id}?subaccount=S&exchange_index=E&market_ticker=T` ; `market_ticker` est facultatif, mais Nautilus l'envoie | `client.rs:763-781`, `client.rs:1680-1687`, `mutation.rs:382-391` |
| Réponse | `{order_id, reduced_by (strN), ts_ms (int ms), client_order_id?}` | `models.rs:596-604` |
| Défaut connu | Les réponses d'annulation simple et d'amend peuvent porter `order_id`, `client_order_id` et quantités d'**un autre ordre**, même quand la mutation est correcte. Il faut contrôler les identités et relire l'état. | `doc:800-803` |
| Après `close_time` | Toute opération est refusée avec `MARKET_INACTIVE` | `doc:773-774` |
| Lot | `DELETE /portfolio/events/orders/batched`, corps `{"orders":[{order_id, subaccount, exchange_index, market_ticker?}]}`, réponse `{"orders":[{order_id, reduced_by, client_order_id?, ts_ms?, error?}]}` | `query.rs:318-338`, `client.rs:797-848`, `models.rs:627-638` |

### 4.4 Modification (résumé)

- **Amend** : `POST /portfolio/events/orders/{id}/amend?subaccount=S`.
  - Corps : `{ticker, side, price (4 déc.), count, exchange_index, client_order_id?, updated_client_order_id?, expiration_time?}`. `count` vaut **la quantité déjà exécutée plus le restant voulu** (`query.rs:287-304`).
  - Réponse : `{order_id, ts_ms, client_order_id?, remaining_count?, fill_count?, average_fill_price?, average_fee_paid?}` (`models.rs:569-584`).
- **Decrease** : `POST /portfolio/events/orders/{id}/decrease?subaccount=S`.
  - Corps : `{exchange_index, reduce_by | reduce_to, market_ticker?}`, avec **exactement un** sélecteur de 2 décimales au plus (`query.rs:306-316`, `client.rs:718-746`).
  - Réponse : `{order_id, remaining_count, ts_ms, client_order_id?}` (`models.rs:586-594`).
- **Choix de Nautilus** : `decrease` pour une baisse de quantité au même prix, `amend` pour tout le reste (`mutation.rs:686-697`, `doc:761-770`).

### 4.5 Lecture des ordres

**`GET /portfolio/orders`**, paramètres (`query.rs:153-172`)

| Paramètre | Type | Note |
|---|---|---|
| `ticker`, `event_ticker` | chaîne | |
| `min_ts`, `max_ts` | int | Unix **secondes** (`snapshot.rs:402-403`) |
| `status` | chaîne | `resting`, `canceled`, `executed` |
| `limit` | int | Nautilus envoie `1000` (`snapshot.rs:464`) |
| `cursor` | chaîne | |
| `subaccount`, `exchange_index` | int | **Toujours envoyés** (champs non facultatifs) |

**Réponse** : `{"orders":[Order…], "cursor": "…"}`, clé `cursor` obligatoire (`models.rs:784-790`).

**`GET /portfolio/orders/{order_id}`** : aucune query. La réponse est `{"order": Order}` (`client.rs:532-535`, `models.rs:792-796`).

**Champs d'un `Order`** (`models.rs:497-534`)

| Champ | Type | Note |
|---|---|---|
| `order_id`, `user_id` | chaîne | |
| `client_order_id` | chaîne | Peut être vide (ordre externe) (`doc:1079`) |
| `ticker` | chaîne | |
| `outcome_side` | chaîne | `yes` ou `no` (`models.rs:121-127`) |
| `book_side` | chaîne | `bid` ou `ask` |
| `type` | chaîne | `limit`, `market` ou autre (`enums.rs:706-712`) ; Nautilus n'accepte que `limit` (`reports.rs:79-82`) |
| `status` | chaîne | Voir 4.2 |
| `yes_price_dollars`, `no_price_dollars` | str$ | Leur somme vaut exactement 1 (`reports.rs:376-380`) |
| `fill_count_fp`, `remaining_count_fp`, `initial_count_fp` | strN | Total = `fill_count_fp + remaining_count_fp` (`reports.rs:93-97`) |
| `taker_fill_cost_dollars`, `maker_fill_cost_dollars`, `taker_fees_dollars`, `maker_fees_dollars` | str$ | |
| `expiration_time?`, `created_time?`, `last_update_time?` | ts | |
| `self_trade_prevention_type?`, `order_group_id?`, `cancel_order_on_pause?`, `subaccount_number?`, `exchange_index?` | divers | |

**Direction canonique** : `(bid, yes)` donne BUY, `(ask, no)` donne SELL. Toute autre combinaison est refusée comme incohérente (`reports.rs:368-374`). Il n'y a pas de champ `action` ni de prix en cents dans le modèle.

### 4.6 Point crucial : vérification de D-012

| Affirmation de D-012 | Ce que fait le code | Verdict |
|---|---|---|
| `POST /portfolio/events/orders` | Chemin exact de `create_order` (`client.rs:599-602`). Le vecteur de signature de test porte aussi ce chemin (`fixtures/auth_vectors.json`, 2ᵉ entrée). | **Exact** |
| `side` = bid ou ask du carnet YES | `side: BookSide` (`bid`, `ask`) ; BUY donne `bid`, SELL donne `ask` (`query.rs:267`, `submit.rs:425-429`, `doc:208`) | **Exact** |
| `price` en dollars à 4 décimales | Chaîne à exactement 4 décimales, prix **YES** (`query.rs:357-367`, `doc:201-202`) | **Exact**, avec la précision « chaîne » et « prix YES » |
| `count` | Chaîne décimale fractionnaire (2 décimales au plus), pas un entier (`query.rs:268`) | Exact, à préciser |
| `client_order_id`, `reduce_only` | Présents. `reduce_only=true` exige IOC (`client.rs:1656-1661`). | Exact, à compléter |
| Variante `POST /portfolio/orders` avec `side: yes\|no` et `action: buy\|sell` | **Jamais appelée** : absente de l'inventaire de `client.rs`. `action` n'existe que comme énumération « Legacy REST and WebSocket order action » (`enums.rs:663-688`), qui n'entre dans aucune requête. La doc précise que les champs historiques `action`, `side` et `taker_side` ne remplacent pas les champs V2 canoniques (`doc:217-219`). | Le code utilise **V2 `/portfolio/events/orders`** |

---

## 5. Portefeuille

### 5.1 `GET /portfolio/balance`

- **Query** : `subaccount` et `exchange_index` (`client.rs:460-466`, `query.rs:146-151`). Une variante n'envoie que `exchange_index` (`client.rs:222-232`).
- **Quota** : seau dédié d'**1 requête par seconde**, ou 5 par seconde pour les paliers Expert et supérieurs (`quota.rs:213-216`, `quota.rs:261-277`, `doc:1191-1192`).

| Champ | Type | Unité | Réf. |
|---|---|---|---|
| `balance` | int | **Cents** | `models.rs:413-418` |
| `balance_dollars` | str$ | Dollars, 4 décimales au plus. C'est le solde disponible du shard, et la valeur qu'utilise Nautilus. | `stream.rs:215-218`, `doc:839-840` |
| `portfolio_value` | int | **Cents** | `models.rs:418` |
| `updated_ts` | int | Unix **secondes** | `stream.rs:220-223` |
| `balance_breakdown?` | `[{exchange_index:int, balance:str$}]` | Couvre tous les sous-comptes | `models.rs:424-429`, `stream.rs:685` |

### 5.2 `GET /portfolio/positions`

Paramètres (`query.rs:193-211`) :

| Paramètre | Valeurs | Réf. |
|---|---|---|
| `cursor`, `limit` | Nautilus envoie `limit=1000` | `snapshot.rs:606` |
| `count_filter` | Liste séparée par des virgules parmi `position`, `total_traded` | `query.rs:340-355`, `enums.rs:1351-1354` |
| `settlement_status` | `unsettled`, `settled`, `all` | `enums.rs:256-260` |
| `ticker`, `event_ticker` | | |
| `subaccount`, `exchange_index` | Toujours envoyés | |

**Réponse** : `{"market_positions":[…], "event_positions":[…], "cursor"?}`. Ici la clé `cursor` est facultative (`models.rs:750-757`).

**`MarketPosition`** (`models.rs:431-442`)

| Champ | Type | Note |
|---|---|---|
| `ticker` | chaîne | |
| `exchange_index` | int | Doit égaler le shard demandé (`snapshot.rs:614-621`) |
| `position_fp` | strN **signé** | `> 0` : exposition YES ; `< 0` : exposition NO ; `0` : à plat (`reports.rs:321-335`, `doc:1094`) |
| `total_traded_dollars`, `market_exposure_dollars`, `realized_pnl_dollars`, `fees_paid_dollars` | str$ | |
| `last_updated_ts` | ts | Chaîne RFC 3339, pas un entier |

Le modèle **ne lit pas** de champ entier `position`, seulement `position_fp`. `EventPosition` contient `{event_ticker, total_cost_dollars, total_cost_shares_fp, event_exposure_dollars, realized_pnl_dollars, fees_paid_dollars}` (`models.rs:444-453`).

### 5.3 `GET /portfolio/fills`

- **Paramètres** (`query.rs:174-191`) : `ticker`, `order_id`, `min_ts` et `max_ts` (secondes), `limit` (Nautilus envoie 1000, `snapshot.rs:523`), `cursor`, `subaccount`, `exchange_index`.
- **Réponse** : `{"fills":[…], "cursor":"…"}`, clé `cursor` obligatoire (`models.rs:776-782`).

**`Fill`** (`models.rs:473-495`)

| Champ | Type | Note |
|---|---|---|
| `fill_id` | chaîne | Identifiant stable. Nautilus l'utilise comme `trade_id` du fill (`reports.rs:282`) et dédoublonne sur `exchange_index:fill_id` (`client.rs:959`). |
| `trade_id`, `order_id` | chaîne | |
| `ticker`, `market_ticker` | chaîne | Les deux doivent être égaux (`reports.rs:259-265`) |
| `exchange_index` | int | |
| `outcome_side`, `book_side` | chaîne | Direction canonique, comme pour les ordres (`reports.rs:266-270`) |
| `count_fp` | strN | Fractionnaire possible |
| `yes_price_dollars`, `no_price_dollars` | str$ | Leur somme vaut 1 |
| `is_taker` | bool | `true` : taker, `false` : maker (`reports.rs:285-289`) |
| `fee_cost` | str$ | Frais nets, positif ou nul (`reports.rs:278-279`, `doc:921-924`) |
| `created_time?` | ts | Exigé par Nautilus pour produire un rapport (`snapshot.rs:823-835`) |
| `subaccount_number?` | int | |
| `ts?` | int | Unité non attestée (voir Points incertains) |

Le modèle n'a ni `action`, ni `side` (yes/no), ni `yes_price` en cents, ni `count` entier.

### 5.4 Règlements (complément)

`GET /portfolio/settlements` renvoie `{settlements:[{ticker, exchange_index, event_ticker, market_result, yes_count_fp, yes_total_cost_dollars, no_count_fp, no_total_cost_dollars, revenue (int, cents), settled_time, fee_cost, value?}], cursor?}` (`models.rs:455-471`). Le revenu en cents ne suffit pas pour des positions fractionnaires (`doc:1122-1123`).

---

## 6. Erreurs, codes HTTP, quotas et reprise

### 6.1 Forme du corps d'erreur

Le décodeur essaie les formes suivantes dans cet ordre (`parse.rs:83-107`) :

| Forme | Exemple composé | Réf. |
|---|---|---|
| A. Objet plat | `{"code":"insufficient_balance","message":"…","details":"…"}` | `parse.rs:85-87` |
| B. Enveloppe | `{"error":{"code":"invalid_order","message":"…","details":"post only cross"}}` | `parse.rs:89-97` |
| C. Chaîne simple (429) | `{"error":"too many requests"}` | `error.rs:150-157`, `fixtures/quota_responses.json:2` |
| D. Chaîne simple (403, clé restreinte) | `{"error":"this API key is restricted to a single sub-account and cannot access this endpoint"}` | `error.rs:167-196` |

Les en-têtes `Retry-After` et `X-Request-ID` sont conservés comme preuve (`client.rs:1464`, `parse.rs:104-105`).

### 6.2 Codes métier reconnus

| `code` | Lecture Nautilus | Réf. |
|---|---|---|
| `invalid_order`, `insufficient_balance`, `market_closed`, `invalid_parameters`, `invalid_order_size`, `invalid_order_price`, `post_only_cross`, `authentication_error` | Rejet définitif s'il arrive avec HTTP 400, 401 ou 403 | `submit.rs:490-502`, `submit.rs:553-565` |
| `post_only_cross`, ou `invalid_order` avec `details` = `"post only cross"` | Rejet post-only | `submit.rs:535-539` |
| `too_many_requests` (HTTP 429) | Réessayable (lecture seulement) | `error.rs:140-149` |
| Autres (`duplicate_client_order_id`, `not_found`, `internal_error`, `permission_denied` dans les fixtures synthétiques) | Issue **ambiguë** : l'ordre a pu partir, il faut réconcilier | `submit.rs:499-501`, `doc:35-36` |

### 6.3 Codes HTTP

| HTTP | Traitement | Réf. |
|---|---|---|
| 2xx | Succès, corps décodé | `parse.rs:50-54` |
| 500, 502, 503, 504 | Réessayable. Sur `/exchange/status`, 500, 503 et 504 portent le corps typé de maintenance. | `error.rs:128-139`, `client.rs:268-270` |
| 429 | Réessayable **seulement** si le corps est reconnu (forme C ou code `too_many_requests`). Un autre 429 n'est pas réessayé. | `error.rs:140-158`, `doc:1209-1212` |
| 404 | Marché absent du tier live : bascule vers l'archive | `doc:329-331` |
| 403 avec message de sous-compte | Quota Basic conservateur | `client.rs:151-158`, `error.rs:167-196` |
| Autres | Erreur `Http` ou `Venue` avec preuve | `parse.rs:56-61` |

### 6.4 Reprise

| Type de requête | Comportement | Réf. |
|---|---|---|
| Lectures | Au plus **2 reprises**, délai de 250 ms puis jusqu'à 1 000 ms, sans gigue, durée totale plafonnée à 3 × timeout + 2 s. Chaque reprise reprend du quota et **re-signe**. | `client.rs:1277-1286`, `client.rs:1297-1306`, `doc:1207-1211` |
| Écritures | **Une seule tentative** de l'adaptateur. Une couche réseau inférieure peut rejouer la même requête signée. | `client.rs:1297`, `client.rs:1306`, `doc:1213-1215` |

Le code ne lit pas `Retry-After` pour régler le délai : l'en-tête ne sert qu'à la preuve.

### 6.5 Quota (`quota.rs`)

Le code ne lit aucun en-tête de quota de type `X-RateLimit-*` : il gère des seaux à jetons côté client.

| Élément | Valeur | Réf. |
|---|---|---|
| Limites du compte | `GET /account/limits` renvoie `{usage_tier, read:{refill_rate, bucket_capacity}, write:{…}, grants:[{exchange_instance, level, source, expires_ts?}]}` | `models.rs:640-664` |
| Coûts | `GET /account/endpoint_costs` renvoie `{default_cost, endpoint_costs:[{method, path, cost}]}` | `models.rs:666-679` |
| Palier Basic | 200 jetons de lecture par seconde, 100 jetons d'écriture par seconde | `consts.rs:65-68` |
| Coût par défaut | 10 jetons par requête | `doc:1179` |
| Repli si la découverte échoue | Coût de 50 par requête, écritures bloquées | `quota.rs:407`, `quota.rs:334-339` |
| Validité de la découverte | 60 s | `quota.rs:40` |
| Seaux d'écriture | Un par shard 0 à 3 | `quota.rs:351-358`, `client.rs:1536-1547` |
| Coût d'un lot | Multiplié par le nombre d'éléments | `client.rs:1513-1525` |

---

## 7. Netting YES/NO

### 7.1 Représentation

| Côté | Représentation | Réf. |
|---|---|---|
| Kalshi | **Un net signé** par marché, sous-compte et shard : `position_fp > 0` pour YES, `< 0` pour NO | `models.rs:431-442`, `reports.rs:321-335`, `doc:836-837` |
| Nautilus | **Un seul instrument** `<ticker>.KALSHI` (`BinaryOption`, `outcome = "YES"`, OMS netting). BUY augmente le net, SELL le diminue. Il n'existe **pas** d'instruments YES et NO séparés. | `common/parse.rs:41-44`, `http/parse.rs:195`, `http/parse.rs:228-247`, `doc:167-175` |

### 7.2 Correspondance des ordres

| Intention | `side` | `price` envoyé |
|---|---|---|
| Acheter YES à `p` | `bid` | `p` |
| Vendre YES à `p` | `ask` | `p` |
| Acheter NO à `q` | `ask` | `1 − q` |
| Vendre NO à `q` | `bid` | `1 − q` |

Cette table découle de la sémantique « carnet YES » (`doc:208-215`, `doc:222-224`).

### 7.3 Acheter NO en tenant YES

Acheter NO revient à envoyer un `ask` sur le carnet YES, c'est-à-dire un SELL : le net YES **diminue**. Si la quantité dépasse le net YES, la position **passe par zéro et s'inverse** en NO, en une seule exécution (`context.rs:2508-2539`, `doc:884-886`). On ne détient jamais YES et NO en même temps sur un même marché.

**Variation de trésorerie par fill** : `Δcash = −p·d + min(q', 0) − min(q, 0) − frais`, où `q` est le net avant, `d` la quantité signée (+ pour BUY), `q' = q + d` et `p` le prix YES (`context.rs:2528-2535`, `doc:872-880`).

Exemple composé, sans frais : on tient 2 YES et on achète 3 NO à 0,60, soit `ask` 3 à 0,40. On a `q = 2`, `d = −3`, `q' = −1`, d'où `Δcash = 1,20 − 1 − 0 = +0,20`. C'est la vente de 2 YES à 0,40 (+0,80) moins l'achat d'1 NO à 0,60 (−0,60).

### 7.4 Réservation et règlement

- **Réservation à la soumission** : un BUY bloque `qté × p` et un SELL bloque `qté × (1 − p)`, plus une marge de frais. Une réduction attendue ne finance jamais un nouvel ordre (`account.rs:270-285`, `doc:849-851`).
- **Règlement** : le payout vaut `s·max(q, 0) + (1 − s)·max(−q, 0)`, où `s` est le `settlement_value_dollars` final (`doc:1111-1116`).

---

## 8. Écarts entre ce code et D-012

| Point de D-012 | Code Nautilus | Statut |
|---|---|---|
| REST public sans clé (`/markets`, `/markets/{ticker}`, `/markets/{ticker}/orderbook`) | Non signés (`client.rs:284`, `client.rs:293`, `client.rs:378-383`, `doc:283-284`) | **Confirmé** |
| Instruments `<ticker>-YES.KALSHI` et `<ticker>-NO.KALSHI` | Un seul instrument `<ticker>.KALSHI` ; les instruments YES et NO séparés sont explicitement écartés (`doc:174-175`) | **Contredit par Nautilus.** C'est un choix de modélisation, pas une contrainte de l'API. Pour le garder, il faut la table 7.2 et dériver `qté_YES = max(position_fp, 0)` et `qté_NO = max(−position_fp, 0)`. |
| Cotation NO dérivée du carnet YES | Le carnet REST contient directement les **bids NO** (`no_dollars`), et `/markets` donne `no_bid_dollars` et `no_ask_dollars` (`models.rs:208-209`). NO bid = `max(no)` ; NO ask = `1 − max(yes)`. | **À reformuler** : rien à « dériver » pour le bid NO |
| Ordres LIMIT seulement | `KALSHI_SUPPORTED_ORDER_TYPES = [Limit]` (`submit.rs:52`) | **Confirmé** |
| `POST /portfolio/events/orders` | Oui (`client.rs:599-602`) | **Confirmé** |
| `side` bid/ask du carnet YES | Oui (`submit.rs:425-429`) | **Confirmé** |
| `price` en dollars à 4 décimales | Chaîne, exactement 4 décimales, prix YES (`query.rs:357-367`) | **Confirmé** |
| Champs `count`, `client_order_id`, `reduce_only` | Présents. `count` est une **chaîne** fractionnaire (2 décimales). `reduce_only=true` exige `immediate_or_cancel`. | Confirmé, à **compléter** |
| (non mentionné par D-012) | Champs toujours envoyés : `time_in_force`, `self_trade_prevention_type`, `subaccount`, `exchange_index`, `post_only`, `cancel_order_on_pause` (`query.rs:271-274`, `submit.rs:432-444`). `exchange_index` doit être le shard du marché. | **Manque dans D-012** |
| Signature RSA-PSS SHA-256 de `timestamp_ms + METHOD + chemin sans query` | Oui. Le chemin est **complet, préfixe `/trade-api/v2` inclus**. MGF1-SHA-256, sel de 32 octets, Base64 standard. Ed25519 est aussi accepté. | **Confirmé**, à préciser |
| Annulation `DELETE /portfolio/events/orders/{order_id}` | Oui, avec la query `subaccount`, `exchange_index` et `market_ticker` facultatif (`client.rs:770-779`) | **Confirmé**, query à ajouter |
| Lectures `/portfolio/orders`, `/portfolio/positions`, `/portfolio/fills`, `/portfolio/balance` | Oui. `subaccount` et `exchange_index` sont toujours dans la query, et le net est dans `position_fp` (chaîne signée). | **Confirmé** |
| (non mentionné) | L'accusé de création n'a pas de champ `status` ; les accusés d'annulation et d'amend peuvent mélanger les identités (`doc:800-803`) | **À intégrer** |
| (non mentionné) | Grille de prix par marché dans `price_ranges` (pas de `tick_size`) ; quantités fractionnaires au pas de 0,01 (`http/parse.rs:226-239`) | **À intégrer** |
| (non mentionné) | Quota par seaux de jetons, sans en-têtes ; 429 reconnu par son corps | **À intégrer** |

---

## Points incertains

1. **Statut de l'ancien endpoint `POST /portfolio/orders`** (`side: yes|no`, `action: buy|sell`, prix en cents). Le code ne l'appelle jamais et qualifie `action` de « Legacy » (`enums.rs:663`). On ne peut pas savoir s'il est encore accepté, déprécié ou retiré. Ne pas s'appuyer dessus.
2. **Champs obligatoires et valeurs par défaut côté Kalshi pour la création V2.** Nautilus envoie toujours `time_in_force`, `self_trade_prevention_type`, `subaccount` et `exchange_index`. Le code n'établit pas lesquels le serveur exige, ni ses valeurs par défaut, ni sa réponse à un `exchange_index` différent du shard du marché. Les fixtures de requête sont synthétiques et « n'établissent pas l'acceptation par la plateforme » (`fixtures/rest_provenance.md`).
3. **Sémantique de l'accusé de création.** Il n'a pas de `status`, et la valeur de `remaining_count` pour un IOC ou un FOK non exécuté (0 ou `count`) n'est pas attestée. Il faut relire `GET /portfolio/orders/{id}`.
4. **Côté vide du carnet REST** : `[]`, `null` ou clé absente ? Le modèle REST exige les deux clés (`models.rs:304-309`), mais seul le modèle WebSocket tolère leur absence (`book/sync.rs:837-843`). La doublure doit renvoyer `[]`, et le client doit tolérer `null` et l'absence.
5. **Disparition des champs en cents sur `/markets`.** Ils sont absents des captures d'octobre 2026, mais leur retrait définitif n'est pas prouvé par le code. Le solde (`balance`, `portfolio_value`) et `revenue` restent en cents.
6. **Valeur maximale et valeur par défaut de `limit`** sur `/markets` et `/portfolio/*`. Nautilus envoie 1000 sur `/portfolio/*` ; seule la limite des trades (1000) est une constante (`consts.rs:71`).
7. **Unité de `Fill.ts`** : un entier, en secondes d'après la fixture synthétique, mais non attesté. **Sémantique de `fee_cost`** : la doc indique que le schéma Kalshi ne précise pas s'il inclut les arrondis et rebates (`doc:921-924`).
8. **Format des chemins dans `/account/endpoint_costs`**, avec ou sans préfixe `/trade-api/v2`. Les fixtures contiennent les deux formes. La comparaison de `quota.rs:485-503`, appliquée au chemin préfixé (`client.rs:1551`), ne retrouve pas une entrée sans préfixe, qui retombe alors sur `default_cost`.
9. **Longueur du sel PSS.** Elle découle de la constante aws-lc-rs et de la doc (`doc:271-272`). La tolérance du serveur à une autre longueur n'est pas connue.
10. **Forme du 429** : les en-têtes éventuels (`Retry-After`) et le corps exact ne sont attestés que par une fixture synthétique construite d'après la doc officielle.
11. **`GET /portfolio/orders/{id}` sans query `subaccount`.** Son comportement pour un sous-compte autre que 0 n'est pas établi. Nautilus vérifie la portée après coup (`stream.rs:675`).
12. **Filtre `exchange_index` sur `/markets`.** La doc le cite (`doc:307-308`), mais `MarketsQuery` ne le sérialise pas (`query.rs:26-59`), ce qui suggère un filtrage local.
