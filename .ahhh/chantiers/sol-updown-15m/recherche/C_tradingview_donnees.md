# Recherche C : donner au bot (et à son LLM) les données TradingView pour « SOL up/down 15 min »

> Relevé du 2026-12-22. Question : quelle est la meilleure voie, MCP ou API, pour que le modèle ait toutes les informations utiles ?

## 0. Réponse courte

1. **Ne pas brancher TradingView sur la décision automatique.** Ses conditions interdisent le trading automatisé et la décision algorithmique à partir de ses données, webhooks et MCP compris (T1, T3, T5). TradingView les fait appliquer : un éditeur a publié sa mise en demeure du 30/11/2026, un autre dit avoir retiré son intégration à la demande de TradingView, et six autres projets sont retirés ou vidés au 22/12/2026 (T2, T4).
2. **Prendre la donnée à la source.** Les chandeliers crypto de TradingView viennent des bourses. Le bot lit donc Coinbase, Kraken et Binance en direct, sans clé, et calcule lui-même les mêmes indicateurs (T6). J'ai vérifié que RSI, ATR, MACD et bandes de Bollinger de NautilusTrader 2.0.0rc10 donnent les valeurs des formules Pine si on choisit la bonne moyenne (T6.4).
3. **Appel direct, pas de MCP dans la boucle.** Le bot fabrique un instantané JSON horodaté, le met dans le prompt et l'archive. Le LLM n'appelle aucun outil (T7).
4. **Facultatif, sur décision écrite de l'humain** : le webhook Pine comme signal d'appoint. C'est le seul canal officiel qui pousse des données vers un programme, mais son usage pour trader reste contraire aux conditions (T5).
5. **Usage légitime du MCP officiel** : l'humain interroge TradingView depuis son assistant, pour étudier un graphique, hors du bot.

### Fiabilité de ce relevé

- `tradingview.com`, `scanner.tradingview.com`, `data-api.binance.vision`, `api.exchange.coinbase.com`, `api.kraken.com`, `*.pyth.network` sont **refusés par le réseau de la session**. **Aucun endpoint de marché n'a été appelé.**
- Mention **[D]** : page ou paquet lu directement (PyPI, npm, GitHub, Microsoft Learn, code installé). Mention **[E]** : extrait rendu par le moteur de recherche, page non ouverte ; les citations marquées [E] sont à relire sur la page avant de s'en servir.
- Cotes : N1 officielle, N3 mainteneur du projet, N5 article ou éditeur commercial, N6 anonyme ou compte individuel.
- Ceci n'est pas un avis juridique.

---

## T1. MCP officiel ou API officielle de données ?

**Oui pour le MCP, non pour l'API.** Le fait F-043 du chantier précédent (« pas d'API publique ») tient, mais la ligne du README qui ne cite que des « serveurs MCP TradingView non officiels » est périmée.

| Point | Constat | Source |
|---|---|---|
| Existence | MCP officiel en **bêta publique depuis le 16/09/2026**, `https://mcp.tradingview.com/mcp` | N1 [E] blog, docs |
| Authentification | OAuth 2.1 avec le compte TradingView, dans le navigateur ; pas de clé d'API | N1 [E] docs |
| Plan | Essential et au-dessus ; les essais gratuits sont exclus | N1 [E] docs |
| Outils | `get_ohlcv` (1m, 5m, 15m, 30m, 1h, 4h, 1D, 1W, 1M ; 300 bougies par défaut, 5 000 au plus en lignes), `get_symbol_data`, `get_symbol_data_batch` (50 symboles), `run_screener`, `get_technicals_rating`, alertes, listes, outils Pine. Entre 35 et 38 outils selon les sources ; **aucun outil d'ordre** | N1 [E] docs ; N5 pour le nombre |
| Fraîcheur | Le blog dit que les données de marché sont **différées** pendant la bêta. La doc dit que le délai suit le plan et les abonnements, et qu'un champ `notice` l'indique. **Non tranché pour la crypto** | N1 [E], contradictoires |
| Quota | Depuis le **17/11/2026**, appels par jour : **Essential 10, Plus 20, Premium 50, Ultimate 500**. L'abonnement IA porte à 500 par jour et 50 par minute | N1 [E] blog 62532 |
| API de données | TradingView répond qu'il n'a **pas d'API donnant accès aux données** ; son API REST sert aux courtiers, et ses bibliothèques de graphiques attendent vos propres données | N1 [E] support 43000474413 |

**Ce que les conditions disent du MCP** (extraits, N1 [E]) :

- Docs MCP : « Don't use the MCP Server for automated trading or trading decisions ».
- Conditions d'utilisation, section 27 : « You may use the MCP Server only as an individual, for your own personal, non-commercial use, through AI Clients that you personally use ».
- Même section : interdit de relier une alerte créée par le MCP à un webhook ou à un robot qui produit ou exécute des ordres.
- La FAQ officielle, citée par un tiers (N5, ssdnodes.com), exclut les agents planifiés ou sans surveillance et les clients MCP maison hébergés dans le cloud.
- Un extrait de la page de support 43000795699 semble dire l'inverse. C'est probablement une liste d'interdits mal découpée par le moteur : **à relire**.

**Le quota suffit à l'écarter.** Il y a 96 fenêtres de 15 minutes par jour. Trois lectures par fenêtre (SOL 1m, SOL 15m, BTC 1m) font 288 appels par jour. Premium (50) ne couvre pas même un appel par fenêtre. Seul le palier à 500 passe, à 5 appels par fenêtre.

**Conclusion T1** : outil d'étude pour l'humain. Exclu du bot pour trois raisons indépendantes : conditions, quota, délai possible.

---

## T2. Serveurs MCP communautaires

**Le terrain a changé en trois semaines.** État constaté le 22/12/2026 :

| Projet | S'appuyait sur | État | Preuve |
|---|---|---|---|
| `deepentropy/tvscreener` | scanner | **Mise en demeure de TradingView reçue le 30/11/2026** ; code retiré, PyPI 1.0.0 ne contient plus que l'avis | N3 [D] PyPI |
| `atilaahmettaner/tradingview-mcp`, devenu `tradingmcp` (MIT, 5,4 k étoiles) | `tradingview-ta` et `tradingview-screener` | Le 01/12/2026, **26 outils lisant TradingView supprimés** ; 13 restent, sur Yahoo Finance, CoinGecko et Marketaux. Motif non donné | N3 [D] PR 150 |
| `tradesdontlie/tradingview-mcp` (MIT) | TradingView Desktop piloté par Chrome DevTools | **404** sur GitHub ; cause inconnue. Des copies circulent | [D] GitHub ; N5 [E] |
| paquet npm `tradingview-mcp-server` (MIT) | non vérifié | version 0.8.0 du 12/12/2026 : « withdrawn and is no longer available ». Le dépôt GitHub `fiale-plus/tradingview-mcp-server` est en 404 ; le lien entre les deux n'est pas vérifié | N3 [D] npm |
| `Mathieu2301/TradingView-API` (ISC, 6,2 k étoiles) | websocket | « The TradingView integration has been removed **at TradingView's request** » ; toutes les versions npm sont dépréciées | N3 [D] GitHub, npm |
| `shner-elmo/TradingView-Screener` | scanner | dépôt 404, projet absent de PyPI | [D] |
| `tv-scraper` | scraping | PyPI 2.0.0 du 03/12/2026 : « permanently discontinued » | N3 [D] PyPI |
| `DEBARPAN2000/tradingview-mcp` (MIT) | non vérifié | encore sur PyPI, 0.9.1 du 01/05/2026, une seule version | N6 [D] PyPI |

La demande de TradingView n'est **écrite** que pour `tvscreener` et `TradingView-API`. Pour les autres, seule la date rapproche les faits.

**Risques de cette voie** : violation des conditions, compte suspendu, dépendance qui disparaît, copies piégées (le projet `tradingmcp` signale lui-même des paquets npm malveillants). Le pilotage du Desktop donne en plus à un programme tiers la main sur une session connectée ; une copie dit avoir retiré un outil qui y exécutait du JavaScript arbitraire (N5 [E]).

**Conclusion T2** : aucun ne convient.

---

## T3. L'endpoint `scanner.tradingview.com`

### Ce qu'il donne (lu dans le code installé `tradingview_ta` 3.3.0 [D])

- `POST https://scanner.tradingview.com/{screener}/scan`, avec des symboles `BINANCE:SOLUSDT` et des colonnes suffixées par l'unité de temps : `|1`, `|5`, `|15`, `|30`, `|60`, `|120`, `|240`, rien pour le jour.
- **91 colonnes** dans la liste de la bibliothèque : `open`, `high`, `low`, `close`, `volume`, `change`, `RSI` et `RSI[1]`, `Stoch.K/D`, `CCI20`, `ADX`, `ADX+DI`, `ADX-DI`, `AO`, `Mom`, `MACD.macd/signal`, `W.R`, `BBPower`, `UO`, `EMA` et `SMA` 5 à 200, `VWMA`, `HullMA9`, `Ichimoku.BLine`, `P.SAR`, `BB.lower/upper`, pivots, `Recommend.All/MA/Other`.
- **Ni `ATR` ni `VWAP`** dans cette liste. Le scanner les connaît (N5/N6 [E]), donc il faudrait les ajouter à la main. Leur disponibilité en `|1` et `|5` n'est pas vérifiée.
- Une seule valeur par colonne : la **bougie en cours**, parfois la précédente. **Pas d'historique**, donc pas de série, pas de rendement sur N minutes, pas de rejeu.
- La bibliothèque s'annonce par l'en-tête `User-Agent: tradingview_ta/3.3.0` : la bloquer est trivial.

### Limites, délai, stabilité

- **Débit** : aucune limite publiée. Un projet tiers se borne à 100 appels par minute et a vu un `rate_limited` avec un 403 (N6 [E]).
- **Délai** : TradingView dit que toutes les bourses crypto présentées sont en temps réel (N1 [E], support 43000471705), ce qui vise le site. Pour le scanner sans cookie, seul le champ `update_mode` le dirait. **Non vérifié.**
- **Stabilité** : `tradingview-ta` est archivé depuis le 13/06/2024 [D]. Un utilisateur rapporte des **403 du scanner** le 09/12/2026 dans un hébergement cloud (N6 [D]) : blocage général ou de cette adresse, on ne sait pas.

### Conditions d'utilisation (N1 [E])

- Section 3 des conditions (« Ownership of information; license to use TradingView; redistribution of data; non-display usage ») : contenu et données de marché sont concédés pour affichage seulement. Les usages interdits comprennent « any form of automated trading, automated order generation » et la décision algorithmique.
- Section 12 : pas de robot, scraper ni autre moyen automatisé sans accord écrit préalable.
- Support, page sur les comptes bannis (43000674726) : « All our features are for manual use only ».
- La mise en demeure de `tvscreener` vise précisément l'« automated access to its screener and data-feed endpoints » (N3 [D]).

**Conclusion T3 : à sortir du chemin de décision, et du dépôt avant publication.** `src/brotrading/signals/ta.py` et la dépendance `tradingview-ta==3.3.0` font exactement ce que vise la mise en demeure. Le dépôt doit être cloné depuis GitHub, donc l'exposition n'est pas théorique. L'interface `TaProvider` et son point d'injection `FETCH` permettent de garder l'API de la stratégie et de remplacer la source.

---

## T4. Bibliothèques de bougies par websocket TradingView

| Bibliothèque | État au 22/12/2026 | Licence | Mécanisme |
|---|---|---|---|
| `tvDatafeed` (StreamAlpha, rongardF) | les deux dépôts sont en 404 ; page PyPI `tvdatafeed` sans fichier | MIT | `wss://data.tradingview.com/socket.io/websocket`, 5 000 bougies au plus, compte facultatif |
| `tradingview-datafeed` 2.1.1 (16/03/2024), `tvdatafeed-enhanced` 2.2.1 (18/10/2025) | encore sur PyPI, sans dépôt vivant | MIT | même mécanisme |
| `tradingview-websocket` 0.6 (09/03/2024) | une seule version | MIT | websocket non officiel |
| `tradingview-scraper` 0.4.21 (18/09/2026) | encore en ligne ; son README décrit l'usage d'un cookie contre les captchas | MIT | scraping et websocket |
| `@mathieuc/tradingview` 4.1.3 | tout déprécié | ISC | retiré à la demande de TradingView |

Sources : PyPI, npm, GitHub, contenu des paquets [D].

La licence MIT couvre le code, **pas le droit d'accéder aux données**. Toutes utilisent le flux interne du site : même interdiction que T3.

**Conclusion T4** : aucune.

---

## T5. Webhooks d'alerte avec Pine Script

### Faisabilité : oui, techniquement

| Contrainte | Valeur | Source |
|---|---|---|
| Plan | payant ; Basic exclu | N1 [E] tarifs ; N5 |
| Double authentification | obligatoire pour les webhooks | N1 [E] support 43000529348 |
| Réseau | ports 80 et 443, IPv4 seulement, 4 IP d'envoi, réponse en moins de 3 s | N1 [E] idem |
| Fréquence | l'alerte **s'arrête** au-delà de 15 déclenchements en 3 minutes | N1 [E] support 43000690939 |
| Taille | 40 960 caractères par `alert()` ; 4 000 dans le champ Message de la fenêtre | N1 [E] support 43000773947 |
| Durée de vie | 2 mois pour Essential et Plus, illimitée possible pour Premium et Ultimate | N1 [E] tarifs, support |
| Alertes techniques actives | 20, 100, 400, 1 000 (Essential à Ultimate) | N1 [E] tarifs |
| `request.*()` | 40 appels uniques par script (64 en Ultimate) ; 127 éléments de tuple au total | N1 [E] docs Pine |
| Script figé | l'alerte tourne sur une copie ; après une modification, il faut la recréer | N1 [E] docs Pine |
| Clôture de bougie | la bougie n'est « close » qu'au premier échange de la suivante, sinon 1 min après | N1 [E] support 43000773948 |
| Livraison | pas garantie ; état visible dans le journal d'alertes | N1 [E] support |

Une alerte par minute fait 3 déclenchements en 3 minutes : très en dessous de la limite.

**Délai** : aucun chiffre officiel. La seule mesure trouvée vient d'un éditeur commercial (tv-hub.org, N5 [E]) : BTCUSDT 1 min, 34 174 alertes en juillet et août 2026, **médiane 4,0 s, maximum 40,5 s**. TradersPost parle d'environ 1 s. À titre de comparaison, Binance pousse sa bougie 1 min toutes les 2 s, et sa bougie 1 s chaque seconde (N1 [D]). Quatre secondes sont supportables en début de fenêtre, pas près de l'échéance.

### Conformité : non, pour trader

- La section 3 des conditions nomme les **alertes et webhooks** parmi les contenus réservés à l'affichage, et vise aussi les outils tiers qui aident à les contourner. Elle dit les webhooks destinés aux seuls usages permis, « within the scope of display and personal or internal business purposes » (N1 [E]).
- L'aide dit : « Our alerts are not designed for automated trading » (N1 [E], support 43000722015).
- Signal contraire : un billet du blog de TradingView s'adresse aux traders automatisés (N1 [E]), et des services commerciaux de robots reposent sur ces webhooks. L'usage semble toléré, mais le texte ne l'autorise pas.

« Voie officielle » est donc vrai pour le **mécanisme**, pas pour l'**usage**. Accepter ce risque revient au titulaire du compte.

### Exemple A : alerte simple avec placeholders

Fenêtre d'alerte, condition sur l'indicateur, « Once Per Bar Close » :

```json
{"secret":"<secret dédié>","action":"features","symbol":"{{exchange}}:{{ticker}}",
 "v":1,"tf":"{{interval}}","bar_time":"{{time}}","fired_at":"{{timenow}}",
 "o":{{open}},"h":{{high}},"l":{{low}},"c":{{close}},"vol":{{volume}},
 "rsi14":{{plot("RSI")}},"ema21":{{plot("EMA21")}},"atr14":{{plot("ATR")}}}
```

Limites : un seul symbole et une seule unité de temps ; 20 tracés au plus (`plot_0` à `plot_19`) ; `{{interval}}` peut valoir `1` à tort dans certains cas ; `{{timenow}}` est à la seconde (N1 [E], support 43000531021).

### Exemple B : `alert()` avec SOL et BTC sur plusieurs unités de temps

À poser sur `COINBASE:SOLUSD` en 1 min, condition « Any alert() function call ». **Non compilé ni essayé.**

```pine
//@version=6
indicator("SOL 15m - instantané", overlay = true)
string secret = input.string("", "Secret dédié")

// 17 valeurs x 5 appels request.security = 85 (plafond : 127)
f_pack() =>
    [m, s, h] = ta.macd(close, 12, 26, 9)
    [bm, bu, bl] = ta.bb(close, 20, 2)
    [dp, dm, adx] = ta.dmi(14, 14)
    [time, open, high, low, close, volume, ta.rsi(close, 14), ta.ema(close, 9), ta.ema(close, 21), h, adx, dp, dm, ta.atr(14), bu, bl, ta.vwap(hlc3)]

// na donnerait « NaN », que le récepteur refuse (400) : on écrit null
n(float x) => na(x) ? "null" : str.tostring(x, "#.########")

f_json(string k, int t, float o, float h, float l, float c, float v, float rsi, float e9, float e21, float mh, float adx, float dp, float dm, float atr, float bu, float bl, float vw) =>
    '"' + k + '":{"t":' + n(t) + ',"o":' + n(o) + ',"h":' + n(h) + ',"l":' + n(l) + ',"c":' + n(c) + ',"v":' + n(v) + ',"rsi":' + n(rsi) + ',"ema9":' + n(e9) + ',"ema21":' + n(e21) + ',"macd_h":' + n(mh) + ',"adx":' + n(adx) + ',"di_p":' + n(dp) + ',"di_m":' + n(dm) + ',"atr":' + n(atr) + ',"bb_u":' + n(bu) + ',"bb_l":' + n(bl) + ',"vwap":' + n(vw) + '}'

[t1, o1, h1, l1, c1, v1, r1, e1, f1, m1, x1, p1, q1, a1, u1, b1, w1] = f_pack()
[t2, o2, h2, l2, c2, v2, r2, e2, f2, m2, x2, p2, q2, a2, u2, b2, w2] = request.security(syminfo.tickerid, "5", f_pack())
[t3, o3, h3, l3, c3, v3, r3, e3, f3, m3, x3, p3, q3, a3, u3, b3, w3] = request.security(syminfo.tickerid, "15", f_pack())
[t4, o4, h4, l4, c4, v4, r4, e4, f4, m4, x4, p4, q4, a4, u4, b4, w4] = request.security(syminfo.tickerid, "60", f_pack())
[t5, o5, h5, l5, c5, v5, r5, e5, f5, m5, x5, p5, q5, a5, u5, b5, w5] = request.security("COINBASE:BTCUSD", "1", f_pack())
[t6, o6, h6, l6, c6, v6, r6, e6, f6, m6, x6, p6, q6, a6, u6, b6, w6] = request.security("COINBASE:BTCUSD", "15", f_pack())

string msg = '{"secret":"' + secret + '","action":"features","symbol":"SOL-USD","v":1,"fired_at":' + str.tostring(timenow) + ',' + f_json("sol_1m", t1, o1, h1, l1, c1, v1, r1, e1, f1, m1, x1, p1, q1, a1, u1, b1, w1) + ',' + f_json("sol_5m", t2, o2, h2, l2, c2, v2, r2, e2, f2, m2, x2, p2, q2, a2, u2, b2, w2) + ',' + f_json("sol_15m", t3, o3, h3, l3, c3, v3, r3, e3, f3, m3, x3, p3, q3, a3, u3, b3, w3) + ',' + f_json("sol_1h", t4, o4, h4, l4, c4, v4, r4, e4, f4, m4, x4, p4, q4, a4, u4, b4, w4) + ',' + f_json("btc_1m", t5, o5, h5, l5, c5, v5, r5, e5, f5, m5, x5, p5, q5, a5, u5, b5, w5) + ',' + f_json("btc_15m", t6, o6, h6, l6, c6, v6, r6, e6, f6, m6, x6, p6, q6, a6, u6, b6, w6) + '}'

alert(msg, alert.freq_once_per_bar_close)
plot(close, display = display.none)
```

**Pièges** :

- `str.format` lit les accolades comme des emplacements et sépare les milliers par des virgules (`#,###.###` par défaut), ce qui casse le JSON. Concaténation et `str.tostring` sont plus sûrs. Si on tient à `str.format` : accolades littérales entre apostrophes et `{0,number,#.########}` (N1 [E], docs Pine Strings).
- Les blocs 5 min, 15 min et 1 h sont des bougies **en cours**. C'est voulu en direct, mais l'historique du graphique montre des bougies closes : un test sur l'historique serait trompeur.
- Le récepteur actuel exige `action` et `symbol` ou `instrument` non vides, refuse NaN, et accepte 64 Kio [D] : les deux messages sont compatibles.
- Le secret apparaît dans les réglages de l'alerte chez TradingView, qui déconseille d'y mettre des identifiants (N1 [E], 43000722015). Prendre un secret dédié, sans autre usage.

**Conclusion T5** : bonne qualité, mais plus lent que la source, sans garantie de livraison, dépendant d'un tunnel, et contraire aux conditions si le bot trade avec. À laisser désactivé par défaut.

---

## T6. Sources directes, officielles et gratuites

### 6.1 Endpoints

| Source | Bougies REST | Temps réel | Limites | Sans clé |
|---|---|---|---|---|
| **Coinbase Exchange** | `https://api.exchange.coinbase.com/products/SOL-USD/candles?granularity=60` (60, 300, 900, 3600, 21600, 86400 s ; 300 bougies) | `wss://ws-feed.exchange.coinbase.com` : `ticker`, `matches`, `level2_batch` (toutes les 50 ms) | 10 requêtes/s par IP, pointe à 15 ; 1 connexion par 4 s | oui |
| **Kraken** | `https://api.kraken.com/0/public/OHLC?pair=SOLUSD&interval=1` (720 bougies closes, plus celle en cours) | `wss://ws.kraken.com/v2`, canal `ohlc`, message à chaque échange | environ 1 requête/s conseillée | oui |
| **Binance** (données seules) | `https://data-api.binance.vision/api/v3/klines?symbol=SOLUSDT&interval=1m` (**1s**, 1m, 3m, 5m, 15m, 1h… ; 1 000 bougies, poids 2) | `wss://data-stream.binance.vision` : `solusdt@kline_1s` (chaque seconde), `@kline_1m` (toutes les 2 s) | poids 6 000/min dans l'exemple de la doc ; connexion de 24 h au plus ; 300 connexions par 5 min et par IP | oui |
| **Pyth** | le chemin `/v1/shims/tradingview/history` est **retiré depuis le 26/08/2026** | Hermes **exige une clé** depuis la même date ; 10 requêtes par 10 s | remplacé par Pyth Pro (jeton ; « à partir de 500 $ par mois » selon un billet de Pyth) | **non** |

Sources : Coinbase et Kraken N1 [E] ; Binance N1 [D] (dépôt `binance/binance-spot-api-docs`) ; Pyth N1 [E] (docs.pyth.network, dev-forum 823).

**Pièges** :

- Coinbase rend ses bougies dans l'ordre temps, **bas, haut, ouverture, clôture**, volume, omet les minutes sans échange, et demande de ne pas interroger cet endpoint en boucle : websocket pour le direct, REST pour l'amorçage.
- Chez Kraken, la dernière bougie du REST n'est pas close.
- Seul Binance offre la bougie d'une seconde. Ailleurs, on la reconstruit depuis les échanges.
- Le flux public de Coinbase peut perdre des messages : contrôler la continuité.
- SOLUSDT n'est pas SOL-USD : comparer des rendements, pas des niveaux.

### 6.2 Accès depuis la France et la Suisse

| Source | France | Suisse |
|---|---|---|
| Coinbase | agréé MiCA (Luxembourg), inscrit sur la liste blanche de l'AMF (N1 [E]) | non documenté ici |
| Kraken | agréé MiCA (Irlande), inscrit sur la liste de l'AMF depuis le 25/06/2025 (N1 [E]) | non documenté ici |
| Binance | **pas d'agrément MiCA** ; services arrêtés pour les résidents depuis le 01/07/2026, comptes fermés au 31/12/2026 (N5 [E], plusieurs articles concordants) | non documenté ici |

L'endpoint de données de Binance ne demande pas de compte et rien trouvé ne le dit bloqué, mais un blocage d'accès en France reste possible (déduction, pas un fait constaté). **Binance ne doit donc jamais être indispensable.** À essayer depuis la machine de l'utilisateur.

### 6.3 Ordre proposé

1. **Coinbase SOL-USD et BTC-USD** en principal : cotation en dollars, agréé, websocket public.
2. **Kraken** en contrôle et en repli.
3. **Binance** en enrichissement : bougie d'une seconde et **volume acheteur agressif** (champs `V` et `Q`), un signal que le scanner TradingView ne donne pas.
4. **La source de règlement du marché, à part.** Le prix qui décide up ou down n'est pas une bougie TradingView. Des sources secondaires citent Chainlink SOL/USD, parfois en moyenne pondérée dans le temps, et CF Benchmarks pour d'autres places. Polymarket publie des prix `solusd` par websocket (RTDS, sans authentification, en cours de remplacement par PolyBolt ; N1 [E]). **À trancher par la fiche sur Jupiter**, car l'écart entre cette source et Coinbase compte quand le prix est proche du seuil.

### 6.4 « Toutes les informations » : équivalence avec TradingView

Le moteur installé a déjà des clients de données `binance`, `coinbase` et `kraken` dont la clé est facultative dans la signature, et les indicateurs nécessaires [D] (paquet `nautilus_trader` 2.0.0rc10). Leur marche réelle sans clé reste à essayer.

| Information TradingView | Équivalent local | Vérifié |
|---|---|---|
| OHLCV 1m, 5m, 15m, 1h | bougies de la bourse, agrégées depuis la minute | non (réseau) |
| RSI 14 | `RelativeStrengthIndex(14, Wilder)` | **oui**, égal à la formule Pine |
| ATR 14 | `AverageTrueRange(14, Wilder)` ; **le type `Simple` donne une autre valeur** | **oui** |
| MACD 12/26/9 | `MovingAverageConvergenceDivergence(12, 26, 9)` | **oui** pour la ligne MACD ; signal non comparé |
| Bollinger 20/2 | `BollingerBands(20, 2.0)` | **oui** |
| EMA, SMA, Hull, stochastique, CCI | classes présentes | non |
| ADX | **absent** (DI+ et DI- seulement) : à calculer, ou lisser soi-même | constaté |
| VWAP | classe présente ; remise à zéro journalière à contrôler | non |
| `Recommend.All` | moyenne de deux notes : 15 moyennes mobiles et 11 oscillateurs, chacun à -1, 0 ou +1 ; seuils ±0,1 et ±0,5 (N1 [E], support 43000614331). Recalculable | non |
| Capture de graphique | sans intérêt pour un modèle qui reçoit les nombres | sans objet |

Vérification faite sur une série simulée de 1 501 prix, contre une réécriture des formules Pine, pas contre TradingView lui-même. De petits écarts resteront avec l'écran de TradingView, à cause de la longueur d'historique et des révisions de bougies.

---

## T7. MCP ou appel direct ?

| Critère | (a) Le bot collecte et met dans le prompt | (b) Le LLM appelle des outils MCP |
|---|---|---|
| Latence | données déjà en mémoire ; un seul appel au modèle | au moins deux tours de modèle, plus les outils. Foundry coupe un appel MCP sans streaming à **100 s** (N1 [D]) |
| Jetons | environ **3 000 à 3 600** pour 144 bougies et 8 blocs de 20 indicateurs (estimation à partir de 9 000 caractères) | définitions d'outils facturées à chaque requête, même sans appel (N1 [D]). Ordre de grandeur : 26 outils ≈ 4 200 jetons (N6 [E]), soit environ 6 000 pour 38 par extrapolation, **avant** les données |
| Reproductibilité | l'instantané exact est archivé avec son empreinte ; on peut rejouer la décision, changer de modèle, comparer | le modèle choisit ce qu'il lit et quand ; deux passages voient des données différentes |
| Backtest | même code d'instantané sur l'historique | impossible en pratique |
| Injection | nombres et énumérations seulement ; aucun texte libre | Microsoft demande de traiter descriptions, annotations **et** résultats d'outils comme non fiables, car ils peuvent porter une injection indirecte (N1 [D]). L'OWASP décrit l'empoisonnement d'outil MCP (N1 [E]) |
| Panne | contrôles avant l'appel : âge, trous, écart entre bourses ; en cas de doute, **pas de trade** | une panne d'outil arrive au milieu du raisonnement ; le modèle peut conclure sans la donnée |
| Quota | aucun | voir T1 |

**Recommandation : (a), sans réserve pour la boucle automatique.** La liste des données utiles est connue d'avance et ne change pas d'un cycle à l'autre ; laisser le modèle la choisir n'apporte rien et ôte le rejeu. Même en (a), le modèle n'est pas déterministe : Microsoft précise que `seed` ne garantit pas une réponse identique (N1 [D]). On rejoue donc l'entrée, pas la sortie : il faut **archiver aussi la réponse**.

Le MCP garde un intérêt pour l'humain : étude interactive, écriture de scripts Pine.

### Contenu proposé de l'instantané

- `meta` : version du schéma, heure UTC, âge de chaque source en ms, sources utilisées, écarts entre bourses.
- `marche` : ouverture et fermeture de la fenêtre, secondes restantes, prix de référence, prix courant de la source de règlement, distance au seuil en points de base **et en nombre d'ATR**, cotes up et down.
- `sol`, `btc` : indicateurs par unité de temps (1m, 5m, 15m, 1h), et 60 bougies d'une minute, 24 de cinq minutes.
- `flux` : part acheteuse agressive sur 1, 5 et 15 minutes, déséquilibre du carnet.

Règles : bougie en cours et bougie close dans des champs distincts ; `null` si une valeur manque, jamais 0 ; calcul en code, le modèle ne fait pas d'arithmétique ; sortie en JSON à schéma strict.

---

## Ce que ça change pour BroTrading

1. **Nouveau fournisseur de données directes**, derrière l'interface existante : Coinbase, puis Kraken, puis Binance.
2. **`tradingview-ta` à retirer** des dépendances et du README, ou au moins à désactiver par défaut, **avant toute publication du dépôt**. Sort du périmètre de cette fiche ; à décider par le chantier.
3. **README à corriger** : la ligne TradingView du tableau des interfaces ignore le MCP officiel et présente le webhook sans dire que les conditions excluent le trading automatisé.
4. **Webhook conservé, désactivé par défaut**, avec cet avertissement.
5. **Question à poser à l'humain** : accepte-t-il que « les informations de TradingView » soient recalculées depuis les bourses ? Sinon, la voie propre est une autorisation écrite de TradingView.

## Reste à vérifier

| Point | Comment |
|---|---|
| Texte exact des conditions (sections 3, 12, 27) et de la page 43000795699 | ouvrir `tradingview.com/policies` et la page de support |
| Coinbase, Kraken, Binance joignables et délai réel | sonde de 10 minutes depuis le Windows de l'utilisateur |
| Clients Nautilus sans clé, et domaines `*.binance.vision` en `base_url` | essai court, mode `Json` pour Binance spot |
| Source de règlement du marché SOL 15 min sur Jupiter | fiche dédiée |
| Le scanner répond-il encore ? | **ne pas tester** : la voie est écartée |

## Sources

Consultées le 2026-12-22. Date de la page entre parenthèses quand elle est connue.

**TradingView, N1 [E]**
- https://www.tradingview.com/mcp/docs/ et https://mcp.tradingview.com/docs
- https://www.tradingview.com/blog/en/tradingview-mcp-server-public-beta-60864/ (16/09/2026)
- https://www.tradingview.com/blog/en/tradingview-mcp-pine-script-and-daily-limits-62532/ (quotas au 17/11/2026)
- https://www.tradingview.com/policies/
- https://www.tradingview.com/pricing/
- https://www.tradingview.com/support/solutions/43000474413-i-need-access-to-your-api-in-order-to-get-data-or-indicator-values/
- https://www.tradingview.com/support/solutions/43000529348-how-to-configure-webhook-alerts/
- https://www.tradingview.com/support/solutions/43000690939-alert-was-triggered-too-often-and-stopped/
- https://id.tradingview.com/support/solutions/43000773947/ (taille des messages)
- https://www.tradingview.com/support/solutions/43000773948-delays-in-onceperbarclose-alerts/
- https://www.tradingview.com/support/solutions/43000722015-using-credentials-for-webhooks/
- https://www.tradingview.com/support/solutions/43000674726-why-is-my-account-banned-due-to-suspicious-activity/
- https://www.tradingview.com/support/solutions/43000531021-how-to-use-a-variable-value-in-alert/
- https://www.tradingview.com/support/solutions/43000471705-how-to-purchase-additional-market-data/
- https://www.tradingview.com/support/solutions/43000614331-technical-ratings/
- https://br.tradingview.com/support/solutions/43000795699/ (MCP, extrait contradictoire)
- https://www.tradingview.com/pine-script-docs/writing/limitations/, `/concepts/alerts/`, `/faq/alerts/`, `/concepts/strings/`

**Projets, N3 [D]**
- https://pypi.org/project/tvscreener/ (30/11/2026), https://pypi.org/project/tv-scraper/ (03/12/2026)
- https://github.com/atilaahmettaner/tradingmcp/pull/150 (01/12/2026)
- https://github.com/Mathieu2301/TradingView-API ; npm `@mathieuc/tradingview` (30/11/2026)
- npm `tradingview-mcp-server` (12/12/2026)
- https://github.com/brian-the-dev/python-tradingview-ta (archivé le 13/06/2024)
- https://pypi.org/project/tradingview-datafeed/, `/tvdatafeed-enhanced/`, `/tradingview-websocket/`, `/tradingview-scraper/`
- https://github.com/francovp/tradingview-mcp/issues/2 (09/12/2026, N6)

**Sources de marché, N1**
- https://github.com/binance/binance-spot-api-docs : `rest-api.md`, `web-socket-streams.md`, `faqs/market_data_only.md` [D]
- https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles, https://docs.cdp.coinbase.com/exchange/introduction/rate-limits-overview, https://docs.cdp.coinbase.com/exchange/websocket-feed/channels [E]
- https://docs.kraken.com/api-reference/market-data/get-ohlc-data, https://docs.kraken.com/exchange/api-reference/spot-websocket-v2/ohlc [E]
- https://docs.pyth.network/price-feeds/core/upgrade/preparing, https://docs.pyth.network/price-feeds/core/rate-limits, https://dev-forum.pyth.network/t/823 [E]
- https://docs.polymarket.com/migrate/rtds-to-polybolt, https://docs.polymarket.com/market-data/websocket/rtds.md [E]
- https://www.amf-france.org/en/warnings/white-lists/casp/coinbase-luxembourg-sa ; même liste pour Payward Europe (Kraken) [E]

**LLM et MCP**
- https://learn.microsoft.com/azure/foundry/agents/how-to/tools/model-context-protocol, N1 [D]
- https://learn.microsoft.com/dotnet/ai/conceptual/calling-tools, N1 [D]
- https://learn.microsoft.com/azure/ai-foundry/openai/how-to/reproducible-output, N1 [D]
- https://owasp.org/www-community/attacks/MCP_Tool_Poisoning, N1 [E]

**Secondaires, [E]**
- https://www.tv-hub.org/blog/tradingview-webhook-latency/ (N5, éditeur intéressé)
- https://docs.traderspost.io/docs/learn/signal-speed (N5)
- https://www.ssdnodes.com/learn/lang/fr/tradingview-mcp-call-caps-and-terms (N5)
- https://github.com/thewongdirection/can-slim-grader/pull/3 (N6)
- https://journalducoin.com, https://www.moneyvox.fr, https://www.solutions-numeriques.com (N5, Binance en France)
- https://dev.to (N6, coût en jetons des définitions MCP)
