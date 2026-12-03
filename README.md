# BroTrading

BroTrading est un bot de trading pour Windows. Il agit sur **Jupiter** (échanges de jetons Solana et
marché de prédiction), sur **Polymarket** et sur **Kalshi**. Il reçoit les alertes de **TradingView**,
lit son analyse technique, et peut chercher sur le web par votre **Firecrawl** local. Le wallet est
celui de **Phantom**.

Il est bâti sur [NautilusTrader](https://nautilustrader.io) (moteur d'ordres, de risque et de
simulation), retenu après un audit des projets open source : voir
[l'audit de fondation](.ahhh/chantiers/brotrading/AUDIT_FONDATION.md).

**Par défaut, tout est simulé (mode papier).** Aucun ordre réel ne part sans trois consentements
explicites (voir [Passage en live](#passage-en-live-argent-réel)).

## Sommaire

1. [Installation sous Windows](#installation-sous-windows)
2. [Premier lancement en papier](#premier-lancement-en-papier)
3. [Changer de stratégie](#changer-de-stratégie)
4. [Wallet Phantom](#wallet-phantom)
5. [Plateformes](#plateformes)
6. [TradingView](#tradingview)
7. [Recherche web avec Firecrawl](#recherche-web-avec-firecrawl)
8. [Diagnostic : doctor et sondes](#diagnostic--doctor-et-sondes)
9. [Passage en live (argent réel)](#passage-en-live-argent-réel)
10. [Kill switch](#kill-switch)
11. [Sécurité des clés](#sécurité-des-clés)
12. [Matrice API > CLI > MCP](#matrice-api--cli--mcp)
13. [Limites connues](#limites-connues)
14. [Pour aller plus loin](#pour-aller-plus-loin)

## Installation sous Windows

Il faut Windows 10 ou 11 en 64 bits (x64), PowerShell, et une connexion à internet. Python n'a pas
besoin d'être installé : le script installe **Python 3.13** par [uv](https://docs.astral.sh/uv/), sans
toucher au Python du système.

1. Récupérez le projet (clone git ou archive décompressée), puis ouvrez PowerShell dans son dossier.
2. Lancez le script d'installation. Windows refuse par défaut les scripts non signés :
   `-ExecutionPolicy Bypass` lève ce refus pour cette seule commande.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

Le script `scripts/install.ps1` :
- installe uv s'il est absent (installeur officiel d'Astral) ;
- installe Python 3.13 ;
- installe les dépendances exactes du fichier `uv.lock` (`uv sync --locked`) ;
- vérifie que la commande répond (`brotrading --version`).

Ensuite, depuis le dossier du projet, chaque commande s'écrit `uv run brotrading …`. Pour taper
seulement `brotrading …`, activez d'abord l'environnement : `.venv\Scripts\activate`. Dans la suite de
ce document, les commandes sont écrites sans `uv run`.

```powershell
uv run brotrading --version
```

Vos données (journal, kill switch, registre du PnL) vont dans `%LOCALAPPDATA%\BroTrading`. La variable
`BROTRADING_HOME` change ce dossier.

## Premier lancement en papier

```powershell
brotrading init
brotrading config check
brotrading run
```

- `init` écrit `brotrading.yaml`, une configuration d'exemple en mode papier, avec la plateforme
  simulée **FAKE** (hors ligne) et la stratégie `demo`.
- `config check` valide le fichier et dit ce qui manque.
- `run` lance le bot. Ctrl+C l'arrête proprement. `--duration 60` l'arrête après 60 secondes.

En mode papier :
- les données de marché sont réelles pour Jupiter, Polymarket et Kalshi, et simulées pour FAKE ;
- les ordres sont exécutés par le simulateur de NautilusTrader, avec un solde de départ fictif
  (`paper.starting_balance_usd`) ;
- rien n'est envoyé aux plateformes, et aucune clé n'est nécessaire.

Une configuration complète, en papier :

```yaml
mode: paper
strategy: demo
strategies:
  demo:
    instrument: DEMO/USD.FAKE
    amount_usd: 2
    interval_secs: 2
risk:
  max_order_usd: 10
  max_daily_loss_usd: 25
  max_strategy_errors: 3
  max_slippage_bps: 100
  whitelist: ["*"]
venues:
  fake:
    enabled: true
    interval_ms: 500
paper:
  starting_balance_usd: 1000
log_level: INFO
```

Les limites `risk` s'appliquent avant tout envoi, en papier comme en live :
- `max_order_usd` : plafond par ordre, en USD ;
- `max_daily_loss_usd` : perte du jour (réalisée et latente) au-delà de laquelle les achats sont
  refusés ;
- `max_strategy_errors` : nombre d'erreurs de la stratégie avant que le kill switch se pose seul ;
- `max_slippage_bps` : écart de prix toléré (100 = 1 %) ;
- `whitelist` : instruments permis, en motifs (par exemple `"SOL/USDC.JUPITER"`).

## Changer de stratégie

```powershell
brotrading strategies list
```

Changer de stratégie, c'est changer un nom : la clé `strategy:` du fichier, ou l'option `--strategy`
le temps d'un lancement.

```powershell
brotrading run --strategy ema_cross
```

Stratégies intégrées :

| Nom | Ce qu'elle fait |
|---|---|
| `demo` | achète puis revend une petite somme à intervalle régulier (essai du papier) |
| `ema_cross` | achète quand la moyenne rapide passe au-dessus de la lente, revend au croisement inverse |
| `threshold` | achète sous `buy_below`, revend au-dessus de `sell_above` (marchés de prédiction) |
| `tv_signal` | passe les ordres demandés par les alertes TradingView |

Les paramètres de chaque stratégie se règlent sous `strategies:`. Un paramètre inconnu est refusé au
démarrage :

```yaml
strategies:
  ema_cross:
    instrument: SOL/USDC.JUPITER
    fast: 10
    slow: 30
    amount_usd: 5
```

### Écrire sa propre stratégie

Une stratégie maison est un fichier `.py` dans le dossier `strategies/`, à côté de `brotrading.yaml`.
Elle hérite de `BroStrategy`, porte un `name`, et définit les crochets dont elle a besoin. Exemple
complet, qui tourne tel quel sur FAKE :

```python
from pydantic import Field

from brotrading.strategies.base import BroParams, BroStrategy


class MesParams(BroParams):
    instrument: str = "DEMO/USD.FAKE"
    montant_usd: float = Field(2, gt=0)
    gain_pct: float = Field(1, gt=0)
    perte_pct: float = Field(1, gt=0)


class MaStrategie(BroStrategy):
    name = "ma_strategie"
    description = "achète une petite somme, revend au premier gain ou à la première perte de 1 %"
    Params = MesParams

    def on_start(self):
        self.prix_achat = None
        self.watch(self.params.instrument)

    def on_quote(self, quote):
        instrument = self.params.instrument
        prix = self.last_price(instrument)
        if prix is None or self.pending(instrument, "BUY") or self.pending(instrument, "SELL"):
            return  # un ordre est déjà en route : on attend son issue
        tenu = self.position(instrument)
        if tenu <= 0:
            if self.take_usd(instrument, self.params.montant_usd).ok:
                self.prix_achat = prix
            return
        achat = self.prix_achat or prix
        if prix >= achat * (1 + self.params.gain_pct / 100) or prix <= achat * (1 - self.params.perte_pct / 100):
            self.take(instrument, "SELL", tenu)
```

Puis `strategy: ma_strategie` dans la config.

Les aides de `BroStrategy` :
- ordres : `buy`, `sell`, `buy_quote`, `limit`, `take`, `take_usd`. Chacune rend un verdict (`ok`,
  `code`, `reason`) : un ordre refusé par les règles de la plateforme ou par les limites de risque ne
  lève pas d'exception ;
- état : `position`, `pending`, `last_price`, `balances`, `pnl_today`, `mode`, `wallet_addresses` ;
- `watch(instrument)` (cotations vers `on_quote`) ; `every(secondes, nom)` (minuterie vers `on_timer`) ;
- entrées extérieures :
  - `on_signal(signal)` : alertes TradingView ;
  - `on_research(result)` : résultats de recherche web ;
  - `self.ta` : analyse technique ;
  - `self.research` : recherche web.

Une exception dans un crochet est attrapée et comptée. À `risk.max_strategy_errors`, le kill switch se
pose et la stratégie est suspendue. Écrivez les crochets en simple `def` dans le corps de la classe :
une minuterie posée directement par `self.clock.set_timer` échappe à ce compte (passez par `every`).

Passez vos ordres par ces aides. Le chemin direct `Strategy.submit_order` de NautilusTrader contourne
les règles de BroTrading et le kill switch. Seul le plafond par ordre du moteur NautilusTrader s'y
applique encore.

## Wallet Phantom

BroTrading signe localement avec la clé privée d'un compte Phantom. **Utilisez un compte dédié**,
approvisionné avec ce que vous acceptez de risquer.

1. Dans Phantom, créez un compte neuf, réservé au bot.
2. Exportez sa clé privée : Paramètres, Gérer les comptes, le compte, Afficher la clé privée. Prenez la
   clé **Solana** pour Jupiter, et la clé **Ethereum** (EVM, aussi valable sur Polygon) pour Polymarket.
3. Rangez-la dans le coffre de Windows (Gestionnaire d'identification). La clé se colle, sans s'afficher :

```powershell
brotrading wallet import --solana
brotrading wallet import --evm
brotrading wallet show
```

`wallet show` affiche les adresses publiques, jamais les clés. `brotrading wallet forget` retire les
clés du coffre.

Un seul bot live peut tourner par wallet : un second lancement est refusé.

## Plateformes

Chaque plateforme s'active dans `venues:`. Pour trouver les instruments :

```powershell
brotrading markets jupiter SOL
brotrading markets jupiter-predict bitcoin
brotrading markets kalshi election
brotrading markets polymarket bitcoin
```

Copiez l'identifiant affiché dans la config.

### Jupiter (échanges de jetons Solana)

```yaml
venues:
  jupiter:
    enabled: true
    pairs: ["SOL/USDC"]
```

- Instruments : `SOL/USDC.JUPITER`. SOL, USDC et USDT sont connus ; tout autre jeton se déclare sous
  `tokens:` (mint et décimales).
- Live : clé Solana (`wallet import --solana`). Une clé d'API gratuite (portal.jup.ag) lève la limite
  de 0,5 requête par seconde :

```powershell
brotrading secret set jupiter_api_key
```

- Chaque transaction rendue par Jupiter est inspectée avant signature : programmes connus seulement
  (`extra_programs` pour en permettre d'autres), et aucun transfert hors du wallet.
- Une transaction envoyée dont l'issue reste inconnue est notée dans `inflight/`, sous le dossier de
  données. Au lancement suivant, BroTrading la relit avant tout nouvel ordre. N'effacez cette trace
  qu'après avoir vérifié la transaction sur un explorateur Solana.
- Une seule resoumission en cas d'échec d'envoi ; une exécution est comptée aux montants cotés, puis les
  soldes sont relus.
- RPC Solana : public par défaut (`rpc_url`) ; un RPC privé se range comme un secret :

```powershell
brotrading secret set solana_rpc_url
```

### Jupiter Prediction

```yaml
venues:
  jupiter_predict:
    enabled: true
    markets: []
```

- Listez les identifiants de marché avec `markets jupiter-predict` et mettez-les dans `markets`.
- Live : clé Solana. L'API de Jupiter Prediction est en bêta.
- Un marché résolu gagnant s'encaisse dans jup.ag : BroTrading ne fait pas l'encaissement.

### Polymarket

Accueil, une fois :

```powershell
brotrading wallet import --evm
brotrading polymarket setup
brotrading markets polymarket bitcoin
```

`polymarket setup` :
- crée, ou retrouve, vos identifiants d'API chez Polymarket : c'est une écriture signée, faite après
  votre « oui » ;
- range ces identifiants dans le coffre ;
- affiche l'extrait de config à copier : `signature_type` et `funder`. Le Deposit Wallet est le défaut ;
  `--signature-type eoa|proxy|safe`, et `--funder` en proxy ou safe.

```yaml
venues:
  polymarket:
    enabled: true
    instruments: []
    signature_type: deposit
```

À faire **vous-même sur polymarket.com**, avant le live :
1. connecter le wallet : le Deposit Wallet s'y déploie ;
2. activer le trading : les approbations s'y donnent ;
3. déposer des pUSD.

BroTrading ne déploie rien et n'envoie aucune approbation. Un `setup` arrêté parce que le wallet n'est
pas déployé a déjà créé la clé chez Polymarket : la relance la retrouve.

Ordres :
- à cours limité seulement ;
- prix exacts sur la grille de l'instrument : un prix hors grille est refusé, jamais arrondi ;
- taille au moins égale au minimum de l'instrument ; achat immédiat de 1 pUSD au moins ;
- position longue seulement.

En live, l'exécution passe par le client de NautilusTrader. Les variables d'environnement
`POLYMARKET_*` sont retirées au lancement, avec un avertissement : seules les clés du coffre comptent.

Un refus HTTP 403 signifie en général que votre région est bloquée.

### Kalshi

```yaml
venues:
  kalshi:
    enabled: true
    environment: demo
    markets: ["KXBTCD-25DEC31-T100000"]
```

- Instruments : `<ticker>-YES.KALSHI` et `<ticker>-NO.KALSHI`.
- Live : identifiant de clé d'API, plus la clé privée PEM. Le PEM est trop long pour le coffre de
  Windows : il se donne par un fichier hors du dépôt (`private_key_path`), ou par la variable
  `BROTRADING_KALSHI_PRIVATE_KEY`. Sur une seule ligne, les `\n` littéraux sont acceptés.

```powershell
brotrading secret set kalshi_api_key_id
```

- `environment: demo` (défaut) joue sur la démo de Kalshi ; `production` met de l'argent réel en jeu, et
  seulement en live.
- `take` passe un ordre limite IOC au prix opposé : jamais un ordre au repos. `limit()` passe un ordre
  GTC par défaut (`tif="IOC"` ou `"FOK"` possibles).
- Position longue seulement, par instrument : acheter NON en tenant OUI est refusé. Vendez OUI d'abord.
- Quand un marché est réglé, la position disparaît chez Kalshi ; le registre du PnL la garde jusqu'à
  une vente refusée.
- Un ordre au repos laissé par une session précédente est signalé, jamais touché.

## TradingView

### Alertes (webhook)

BroTrading écoute les alertes de TradingView sur `http://127.0.0.1:8787/webhook/tradingview`.

1. Choisissez un secret d'au moins 16 caractères, et rangez-le dans le coffre :

```powershell
brotrading secret set tradingview_webhook_secret
```

2. Activez le webhook :

```yaml
tradingview:
  webhook:
    enabled: true
    host: 127.0.0.1
    port: 8787
```

3. TradingView n'appelle que des adresses publiques, en HTTPS (ports 80 et 443). Il faut donc un
   **tunnel HTTPS** vers `127.0.0.1:8787`, par exemple Cloudflare Tunnel (`cloudflared`) ou ngrok. Dans
   l'alerte TradingView, l'URL du webhook est alors `https://<votre-tunnel>/webhook/tradingview`.
   Exposer le port directement (`host: 0.0.0.0`) est possible, mais déconseillé : un avertissement le
   rappelle au lancement.
4. Message de l'alerte, en JSON :

```json
{"secret": "votre-secret-de-16-caracteres", "action": "buy", "instrument": "SOL/USDC.JUPITER", "amount_usd": 5}
```

- `action` : `buy`, `sell` ou `close` pour la stratégie `tv_signal` ; votre stratégie peut en lire
  d'autres.
- `instrument` : l'identifiant BroTrading. `symbol` est accepté à la place, par exemple
  `{{ticker}}` de TradingView, pour une stratégie maison qui fait sa propre correspondance.
- `"strategy": "ma_strategie"` vise une stratégie précise. Une alerte destinée à une autre stratégie est
  ignorée, avec une ligne au journal.
- Autres champs : libres. Ils arrivent tels quels dans `on_signal(signal)`, sans le secret.

Le bot répond tout de suite, sans jamais passer d'ordre lui-même :
- 200 si l'alerte est acceptée ;
- 401 si le secret est faux ;
- 413 au-delà de 64 Kio ;
- 503 si la file est pleine.
Ni le secret ni le corps ne vont au journal. Sans secret, ou avec un secret trop court, le webhook ne
démarre pas, et le bot tourne quand même.

### Analyse technique

```python
lecture = self.ta.latest("SOLUSDT")
if lecture.status == "ok" and lecture.recommendation in ("BUY", "STRONG_BUY"):
    ...
```

- `self.ta.latest("SOLUSDT")` rend tout de suite la dernière lecture. Elle est faite par la
  bibliothèque `tradingview-ta`, dans un thread à part ; elle est mise en cache `ttl_secs` secondes.
- `status` vaut « ok », « en attente » (première lecture en cours) ou « indisponible » (erreur ou délai
  dépassé, avec `reason`).
- `recommendation`, `summary` et `indicators` (RSI, moyennes, etc.) viennent de TradingView.
- Une autre bourse s'écrit `"COINBASE:BTCUSD"` ; un autre intervalle, `interval="4h"`.

Réglages, sous `tradingview.ta` : `exchange`, `screener`, `interval`, `timeout_secs` et `ttl_secs`.

## Recherche web avec Firecrawl

BroTrading parle à votre Firecrawl auto-hébergé, sur `http://localhost:3002` par défaut :

```yaml
research:
  firecrawl_url: http://localhost:3002
  timeout_secs: 30
  max_parallel: 2
```

Dans la stratégie, `self.research.search("solana etf", limit=5)` et `self.research.scrape(url)` rendent
tout de suite un identifiant de requête. Le résultat arrive plus tard dans `on_research(result)`, avec
`result.ok`, `result.data` (une page, ou une liste de résultats) et `result.error`. Un Firecrawl
éteint donne un résultat « indisponible », et le bot continue.

Si votre Firecrawl demande une clé :

```powershell
brotrading secret set firecrawl_api_key
```

Pour brancher un autre moteur de recherche, il suffit d'écrire une classe à trois méthodes
(`health`, `scrape`, `search`) sur le modèle de `src/brotrading/research/firecrawl.py`.

## Diagnostic : doctor et sondes

```powershell
brotrading doctor
brotrading doctor --deep
```

`doctor` vérifie, sans rien écrire nulle part, la config, le wallet, Firecrawl, le webhook, puis chaque
plateforme. Chaque contrôle donne une ligne : `[OK]`, `[INDISPONIBLE]`, `[NON CONFIGURÉ]` ou
`[À FAIRE]`, avec la commande à lancer s'il manque quelque chose.

`--deep` ajoute une signature à blanc chez Jupiter : un ordre est demandé, inspecté et signé
localement, puis **jamais envoyé**.

Deux sondes vérifient un compte de bout en bout :

```powershell
brotrading probe kalshi
brotrading probe polymarket
```

- `probe kalshi`, en **démo seulement** : lecture du solde, puis, après votre « oui », un ordre d'un
  contrat au prix le plus bas, relu, puis annulé.
- `probe polymarket`, en lecture seule : funder, solde pUSD, approbations et ordres ouverts. Aucune
  écriture ne peut partir.

## Passage en live (argent réel)

Le live exige **trois consentements**. Il en manque un : le bot reste en papier, et le dit.

1. `mode: live` dans `brotrading.yaml` ;
2. l'option `--live` sur la ligne de commande ;
3. la saisie de `LIVE` au lancement, ou, sans console interactive, la variable
   `BROTRADING_I_UNDERSTAND_LIVE=yes`.

```yaml
mode: live
strategy: tv_signal
risk:
  max_order_usd: 5
  max_daily_loss_usd: 10
venues:
  jupiter:
    enabled: true
    pairs: ["SOL/USDC"]
```

```powershell
brotrading doctor
brotrading run --live
```

Une bannière rappelle alors que l'argent est réel. Commencez petit : un premier ordre de 5 USD,
vérifié sur la plateforme, avant toute stratégie automatique.

## Kill switch

Depuis une autre console :

```powershell
brotrading kill
brotrading kill --flatten
brotrading unkill
```

- `kill` : plus aucun nouvel ordre, et les ordres ouverts sont annulés. Le bot continue de tourner.
- `kill --flatten` : en plus, liquidation des positions, par tranches sous le plafond par ordre. Un
  instrument qui refuse trois ordres de suite est abandonné, avec un message CRITICAL : sa position reste
  à solder à la main.
- `unkill` retire le kill switch.

Le kill switch se pose aussi tout seul après `risk.max_strategy_errors` erreurs de la stratégie. Sous
le kill switch, les ventes qui réduisent une position restent permises.

## Sécurité des clés

- Les clés privées et les clés d'API vont dans le coffre de Windows (`wallet import`, `secret set`), ou
  dans des variables `BROTRADING_<NOM>`. Jamais dans `brotrading.yaml` : `config check` refuse une
  valeur qui ressemble à une clé.
- `brotrading secret list` dit quels secrets sont présents, jamais leur valeur.
- Toute valeur secrète connue est masquée dans le journal (`logs\brotrading.log` du dossier de
  données).
- Les secrets rangés : `solana_private_key` et `evm_private_key` (par `wallet import`),
  `jupiter_api_key`, `kalshi_api_key_id`, les trois identifiants Polymarket (par `polymarket setup`),
  `tradingview_webhook_secret`, `solana_rpc_url` et `firecrawl_api_key`.

## Matrice API > CLI > MCP

La consigne était de préférer l'API, puis la CLI, puis le MCP en dernier recours. Aucune plateforme n'a
eu besoin du repli MCP.

| Plateforme | Mode retenu | CLI ou MCP existants, écartés |
|---|---|---|
| Jupiter (échanges) | API REST Swap V2, signature locale | CLI officielle `jup` (pré-v1 : Spot, Perps, Lend) ; MCP officiel `mcp.jup.ag` |
| Jupiter Prediction | API REST `prediction/v1` (bêta), signature locale | MCP officiel `mcp.jup.ag` |
| Polymarket | API CLOB V2 par l'adaptateur NautilusTrader ; accueil par le SDK officiel `polymarket-client` | `py-clob-client` (archivé) |
| Kalshi | API REST V2 par l'adaptateur BroTrading | adaptateur NautilusTrader (nœud séparé), SDK propriétaire |
| TradingView | webhooks d'alertes (mécanisme officiel) ; analyse technique par `tradingview-ta` (aucune API publique de données) | serveurs MCP TradingView non officiels |
| Firecrawl | API REST de votre instance auto-hébergée | MCP Firecrawl, CLI Firecrawl |
| Phantom | clé exportée, signée localement (aucune API serveur pour un wallet d'extension) | Server SDK Phantom (expérimental, sur invitation) |

Le détail est dans [l'audit de fondation](.ahhh/chantiers/brotrading/AUDIT_FONDATION.md), §6 et §9.

## Limites connues

- **Fermer la console** d'un coup (croix de la fenêtre) ne laisse pas au bot le temps d'annuler ses
  ordres au repos. Arrêtez par Ctrl+C, ou posez `brotrading kill` d'abord. Ctrl+Pause est prévu pour
  arrêter proprement aussi, mais n'a pas encore été vérifié sur un vrai Windows.
- **Webhook TradingView** : il faut un tunnel HTTPS, à installer vous-même. TradingView attend une
  réponse en 3 secondes environ.
- **Analyse technique** : `tradingview-ta` est une bibliothèque non officielle. TradingView limite son
  débit, et peut la casser sans prévenir. Elle est donc lue à part, et jamais bloquante.
- **Plafond du moteur** : le second filet de NautilusTrader (plafond par ordre) ne couvre que les
  instruments déclarés dans la config. Un instrument découvert en cours de route ne passe que par les
  limites de BroTrading.
- **Papier et live diffèrent** :
  - frais nuls en papier pour Jupiter, Jupiter Prediction et Kalshi (seul Polymarket les simule), et
    impact de prix non simulé ;
  - le papier lit la production de Kalshi, alors que le live joue par défaut sur la démo ;
  - meilleur niveau du carnet seulement ;
  - règlement des marchés non simulé ;
  - le live n'accepte qu'un ordre en vol à la fois par plateforme, sauf Polymarket.
  Une stratégie gagnante en papier peut perdre en live.
- **Kalshi** : l'API est connue par le code de NautilusTrader et la documentation publique ; aucun appel
  réel n'a pu être fait pendant le développement. Faites `probe kalshi` en démo avant le live.
- **Jupiter Prediction** : API en bêta ; l'encaissement d'un marché gagnant se fait dans jup.ag.
- **Accès selon le pays** : Polymarket et Kalshi restreignent certains pays. Vérifiez que vous y avez
  droit.
- **NautilusTrader** est épinglé en version 2.0.0rc10 (une préversion) : ne le mettez pas à jour
  sans relancer les tests.

## Pour aller plus loin

- [Audit de fondation](.ahhh/chantiers/brotrading/AUDIT_FONDATION.md) : projets open source comparés, et
  pourquoi NautilusTrader.
- [Planning et invariants](docs/PLANNING.md).
- Tests d'acceptation : `uv run pytest tests/acceptance -q`.
