# BroTrading

BroTrading est un bot de trading pour Windows et macOS. Il agit sur **Jupiter** (échanges de jetons Solana et
marché de prédiction), sur **Polymarket** et sur **Kalshi**. Il lit les prix aux bourses, calcule lui-même ses
indicateurs, et peut chercher sur le web par votre **Firecrawl** local. Le wallet est celui de **Phantom**.

**TradingView sert à valider BroTrading, jamais à le faire tourner** : on y compare nos formules et les tours
joués, à la main. Le bot, lui, s'en passe. Voir [la règle et le mode d'emploi](docs/VALIDATION_TRADINGVIEW.md).

Il est bâti sur [NautilusTrader](https://nautilustrader.io) (moteur d'ordres, de risque et de
simulation), retenu après un audit des projets open source : voir
[l'audit de fondation](.ahhh/chantiers/brotrading/AUDIT_FONDATION.md).

**Par défaut, tout est simulé (mode papier).** Aucun ordre réel ne part sans trois consentements
explicites (voir [Passage en live](#passage-en-live-argent-réel)).

## Sommaire

1. [Installation sous Windows](#installation-sous-windows) ou [macOS](#installation-sous-macos)
2. [Premier lancement en papier](#premier-lancement-en-papier)
3. [Changer de stratégie](#changer-de-stratégie)
4. [Wallet Phantom](#wallet-phantom)
5. [Plateformes](#plateformes)
6. [Analyse technique](#analyse-technique)
7. [TradingView](#tradingview)
8. [Recherche web avec Firecrawl](#recherche-web-avec-firecrawl)
9. [Diagnostic : doctor et sondes](#diagnostic--doctor-et-sondes)
10. [Passage en live (argent réel)](#passage-en-live-argent-réel)
11. [Kill switch](#kill-switch)
12. [Sécurité des clés](#sécurité-des-clés)
13. [Matrice API > CLI > MCP](#matrice-api--cli--mcp)
14. [Limites connues](#limites-connues)
15. [Pour aller plus loin](#pour-aller-plus-loin)

## Installation sous Windows

Il faut Windows 10 ou 11 en 64 bits sur processeur x64 (Windows sur ARM n'est pas pris en charge),
PowerShell, et une connexion à internet. Python n'a pas besoin d'être installé : le script installe
**Python 3.13** par [uv](https://docs.astral.sh/uv/), sans toucher au Python du système.

1. Récupérez le projet (clone git ou archive décompressée), puis ouvrez PowerShell dans son dossier.
2. Lancez le script d'installation. Windows refuse par défaut d'exécuter les scripts PowerShell :
   `-ExecutionPolicy Bypass` lève ce refus pour cette seule commande.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

Le script `scripts/install.ps1` :
- installe uv s'il est absent (installeur officiel d'Astral) ;
- installe Python 3.13 ;
- installe les dépendances exactes du fichier `uv.lock` (`uv sync --locked`) ;
- vérifie que la commande répond (`brotrading --version`) ;
- s'arrête au premier échec, avec l'étape en cause.

**Si uv vient d'être installé**, fermez PowerShell et rouvrez-le dans le dossier du projet : une console
déjà ouverte ne trouve pas encore la commande `uv`. Le script le rappelle à la fin.

Toutes les commandes de ce document se tapent **dans le dossier du projet**, sous la forme
`uv run brotrading …`. Les messages de BroTrading citent les commandes sous leur nom court
(`brotrading secret set …`) : tapez-les aussi avec `uv run` devant.

```powershell
uv run brotrading --version
```

Mettre à jour BroTrading : `git pull` dans le dossier du projet (ou une nouvelle archive), puis relancez
`scripts\install.ps1`.

Vos données (journal, kill switch, registre des profits et pertes, ou PnL) vont dans
`%LOCALAPPDATA%\BroTrading`. La variable `BROTRADING_HOME` change ce dossier : si vous la posez, posez-la
dans chaque console où vous lancez BroTrading, y compris celle du kill switch.

## Installation sous macOS

Sur un Mac à puce Apple. Installez [uv](https://docs.astral.sh/uv/) s'il est absent (`brew install uv`), puis,
dans le dossier du projet :

```bash
uv sync --locked
uv run brotrading --version
```

uv trouve ou installe Python 3.13 et pose les dépendances exactes de `uv.lock`. Le reste de ce document est
écrit pour Windows ; les commandes `uv run brotrading …` sont les mêmes. Ce qui change sur Mac :

- **Données** : elles vont dans `~/.brotrading` (dossier caché). `BROTRADING_HOME` le change aussi.
- **Clés** : elles vont dans le Trousseau de macOS. Après une mise à jour de Python, macOS peut demander si
  Python a le droit de les lire.
- **Veille** : un Mac en veille ne joue plus. `caffeinate -i` l'empêche tant que le bot tourne, capot
  ouvert (capot fermé, le Mac dort quand même) :

```bash
caffeinate -i uv run brotrading run
```

- **Arrêt** : Ctrl+C, ou fermer la fenêtre du Terminal ; les deux arrêtent le bot proprement.
- **Variable le temps d'une console** : `export BROTRADING_<NOM>=…` à la place de `$env:…`. Jamais dans
  `~/.zshrc` : la valeur y serait en clair.

## Premier lancement en papier

```powershell
uv run brotrading init
uv run brotrading config check
uv run brotrading run
```

- `init` écrit `brotrading.yaml`, une configuration d'exemple en mode papier, avec la plateforme
  simulée **FAKE** (hors ligne) et la stratégie `demo`.
- `config check` valide le fichier et dit ce qui est invalide. Ce qui manque pour qu'une plateforme
  tourne (clé, wallet, marché déclaré), c'est `doctor` qui le dit (voir [Diagnostic](#diagnostic--doctor-et-sondes)).
- `run` lance le bot. Ctrl+C l'arrête proprement. `--duration 60` l'arrête après 60 secondes.

En mode papier :
- les données de marché sont réelles pour Jupiter, Jupiter Prediction, Polymarket et Kalshi, et
  simulées pour FAKE ;
- les ordres sont exécutés par le simulateur de NautilusTrader, avec un solde de départ fictif
  (`paper.starting_balance_usd`) ;
- rien n'est envoyé aux plateformes, et aucune clé n'est nécessaire, **sauf pour Jupiter Prediction** :
  elle exige la clé d'API Jupiter (gratuite) même en papier (voir [Jupiter Prediction](#jupiter-prediction)).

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

**Modifier la config** : changez la section qui existe déjà, ne collez pas un extrait en bas du
fichier. Une clé (`venues:`, `risk:`, `tradingview:`…) ne doit apparaître qu'une fois à son niveau : en
double, la config est refusée, avec la clé et la ligne en cause. Après chaque modification,
`uv run brotrading config check` liste les plateformes activées.

Les limites `risk` s'appliquent avant tout envoi, en papier comme en live :
- `max_order_usd` : plafond par ordre, en USD ;
- `max_daily_loss_usd` : perte du jour (réalisée et latente) à partir de laquelle les achats sont
  refusés. Le jour est le jour UTC (il change à 1 h, ou 2 h en été, heure de Paris), et seuls les
  instruments cotés en USD, USDC, USDT ou pUSD comptent ;
- `max_strategy_errors` : nombre d'erreurs de la stratégie avant que le kill switch se pose seul ;
- `max_slippage_bps` : écart de prix toléré (100 = 1 %) ;
- `whitelist` : instruments permis, en motifs (par exemple `"SOL/USDC.JUPITER"`).

## Changer de stratégie

```powershell
uv run brotrading strategies list
```

Changer de stratégie, c'est changer un nom (la clé `strategy:` du fichier, ou l'option `--strategy`
le temps d'un lancement) **et** activer la plateforme de l'instrument qu'elle trade. Par exemple,
`ema_cross` sur la plateforme simulée :

```yaml
mode: paper
strategy: ema_cross
strategies:
  ema_cross:
    instrument: DEMO/USD.FAKE
    fast: 10
    slow: 30
    amount_usd: 2
venues:
  fake:
    enabled: true
```

```powershell
uv run brotrading run --duration 120
```

Pour trader SOL sur Jupiter : `instrument: SOL/USDC.JUPITER` (le défaut d'`ema_cross`), et Jupiter
activé (`venues:`, `jupiter:`, `enabled: true`, `pairs: ["SOL/USDC"]`, dans la section `venues:` qui
existe déjà). Sans la plateforme de son instrument, une stratégie ne reçoit aucun prix et ne fait rien ;
le journal le dit (« instrument inconnu »).

Stratégies intégrées :

| Nom | Ce qu'elle fait |
|---|---|
| `demo` | achète puis revend une petite somme à intervalle régulier (essai du papier) |
| `ema_cross` | achète quand la moyenne rapide passe au-dessus de la lente, revend au croisement inverse |
| `threshold` | achète sous `buy_below`, revend au-dessus de `sell_above` (marchés de prédiction ; 1 contrat par défaut, trop peu pour Jupiter Prediction qui demande 5 USD par achat) |
| `tv_signal` | joue les alertes TradingView, en papier seulement : un essai, refusé en réel |
| `updown` | tours « SOL Up ou Down » de 15 minutes chez Jupiter, décidés par Claude (Microsoft Foundry) |

**`updown`** a son propre [mode d'emploi](docs/UPDOWN.md) et sa [stratégie mesurée](docs/STRATEGIE_UPDOWN.md).
Aucun avantage n'est prouvé à ce jour : elle joue en papier, et refuse le réel tant que ses propres résultats
ne prouvent rien.

Les paramètres de chaque stratégie se règlent sous `strategies:`, comme ci-dessus. Un paramètre
inconnu est refusé au démarrage.

### Écrire sa propre stratégie

Une stratégie maison est un fichier `.py` dans le dossier `strategies\`, à côté de `brotrading.yaml`
(créez ce dossier : il n'existe pas au départ).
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
  lève pas d'exception. `ok` veut dire « accepté par BroTrading et envoyé », pas « exécuté » : un refus
  de la plateforme arrive ensuite dans `on_order_rejected` ;
- état : `position`, `pending`, `last_price`, `balances`, `pnl_today`, `mode`, `wallet_addresses` ;
- `watch(instrument)` (cotations vers `on_quote`) ; `every(secondes, nom)` (minuterie vers `on_timer`) ;
- entrées extérieures :
  - `on_signal(signal)` : alertes TradingView, en papier seulement ;
  - `on_research(result)` : résultats de recherche web ;
  - `self.ta` : analyse technique, calculée par le bot ;
  - `self.research` : recherche web.

Une exception dans un crochet est attrapée et comptée. À `risk.max_strategy_errors`, le kill switch se
pose et la stratégie est suspendue : elle n'envoie plus aucun ordre jusqu'au redémarrage, ventes
comprises (seule la liquidation de `kill --flatten` passe). Écrivez les crochets en simple `def` dans le
corps de la classe :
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
uv run brotrading wallet import --solana
uv run brotrading wallet import --evm
uv run brotrading wallet show
```

`wallet show` affiche les adresses publiques, jamais les clés. `brotrading wallet forget` retire les
clés du coffre. Après l'import, videz l'historique du presse-papiers de Windows (Win+V, « Effacer
tout ») : il garde la clé collée.

Un seul `brotrading run` tourne à la fois par dossier de données, papier compris ; en live, un seul
par wallet, quel que soit le dossier.

## Plateformes

Chaque plateforme s'active dans `venues:`. Pour trouver les instruments :

```powershell
uv run brotrading markets jupiter SOL
uv run brotrading markets jupiter-predict bitcoin
uv run brotrading markets kalshi election
uv run brotrading markets polymarket bitcoin
```

`markets jupiter-predict` demande la clé d'API Jupiter (voir [Jupiter Prediction](#jupiter-prediction)) ;
les autres recherches n'en demandent pas. Copiez l'identifiant affiché dans la config.

### Jupiter (échanges de jetons Solana)

```yaml
venues:
  jupiter:
    enabled: true
    pairs: ["SOL/USDC"]
```

- Instruments : `SOL/USDC.JUPITER`. SOL, USDC et USDT sont connus ; tout autre jeton se déclare sous
  `tokens:` (mint et décimales). Cotez vos paires en USDC ou USDT (par exemple `BONK/USDC`) : une paire
  cotée dans un autre jeton (`BONK/SOL`) n'a pas de valeur en USD, et tout ordre y est refusé.
- Live : clé Solana (`wallet import --solana`). Sans clé d'API, Jupiter limite à 0,5 requête par
  seconde ; une clé gratuite (portal.jup.ag) donne 1 requête par seconde :

```powershell
uv run brotrading secret set jupiter_api_key
```

- Chaque transaction rendue par Jupiter est inspectée avant signature : programmes connus seulement
  (`extra_programs` pour en permettre d'autres), aucun virement direct de jeton depuis le wallet, et une
  sortie de SOL bornée au montant de l'ordre plus 0,01 SOL de frais. Un programme connu qui débiterait
  plus que prévu n'est pas détectable par cette inspection.
- Une transaction envoyée dont l'issue reste inconnue est notée dans `inflight\`, sous le dossier de
  données. Au lancement suivant, BroTrading pose le kill switch et l'explique : suivez
  [Reprendre après un kill switch](#reprendre-après-un-kill-switch).
- Une seule resoumission, et seulement quand l'issue d'un envoi est ambiguë (réseau, erreur 5xx) ; un
  refus certain est un rejet. Une exécution est comptée aux montants réels rendus par Jupiter, puis les
  soldes sont relus.
- RPC Solana : public par défaut (`rpc_url`) ; un RPC privé se range comme un secret :

```powershell
uv run brotrading secret set solana_rpc_url
```

### Jupiter Prediction

```yaml
venues:
  jupiter_predict:
    enabled: true
    markets: []
```

- **Tours SOL de 15 minutes** : `series: [sol-15m]` à la place de `markets`. Le bot trouve chaque tour et ses
  deux marchés, sans clé en papier. C'est ce qu'utilise la stratégie `updown`.
- **Clé d'API Jupiter exigée** pour tout le reste, en papier comme en live, et pour `markets jupiter-predict` (gratuite
  sur portal.jup.ag) : `uv run brotrading secret set jupiter_api_key`. Sans elle, la plateforme est
  exclue au lancement.
- Listez les identifiants de marché avec `markets jupiter-predict` et mettez-les dans `markets`. Les
  instruments s'écrivent `<marketId>-YES.JUPPRED` et `<marketId>-NO.JUPPRED`.
- Un achat engage au moins 5 USD.
- Live : clé Solana en plus. L'API de Jupiter Prediction est en bêta.
- Un marché résolu gagnant s'encaisse dans jup.ag : BroTrading ne fait pas l'encaissement.

### Polymarket

Mise en route (une fois) :

```powershell
uv run brotrading wallet import --evm
uv run brotrading polymarket setup
uv run brotrading markets polymarket bitcoin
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
    funder: "0x…"   # adresse donnée par polymarket setup (exigée en live)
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
    markets: ["<ticker donné par markets kalshi>"]
```

- Instruments : `<ticker>-YES.KALSHI` et `<ticker>-NO.KALSHI`.
- Live : identifiant de clé d'API, plus la clé privée PEM. Le PEM est trop long pour le coffre de
  Windows : il se donne par un fichier hors du dépôt (`private_key_path`), ou par la variable
  `BROTRADING_KALSHI_PRIVATE_KEY`. Sur une seule ligne, les `\n` littéraux sont acceptés.
- Dans le YAML, écrivez un chemin Windows entre **guillemets simples** :
  `private_key_path: 'C:\Users\vous\cles\kalshi-demo.pem'`. Entre guillemets doubles, chaque `\`
  serait lu comme un échappement.

```powershell
uv run brotrading secret set kalshi_api_key_id
```

- `environment: demo` (défaut) joue sur la démo de Kalshi ; `production` met de l'argent réel en jeu, et
  seulement en live. La démo a ses propres comptes et ses propres clés d'API (demo.kalshi.co) : une clé
  de production n'y marche pas.
- `take` passe un ordre limite IOC (« immediate or cancel » : exécuté tout de suite, le reste est
  annulé) au prix opposé : jamais un ordre au repos. `limit()` passe un ordre GTC par défaut (« good till
  cancelled » : il reste au carnet) ; `tif="IOC"` ou `"FOK"` (« fill or kill » : tout ou rien) sont
  possibles.
- Position longue seulement, par instrument : acheter NON en tenant OUI est refusé. Vendez OUI d'abord.
- Quand un marché est réglé, la position disparaît chez Kalshi ; le registre du PnL la garde jusqu'à
  une vente refusée.
- Un ordre au repos laissé par une session précédente est signalé, jamais touché.

## Analyse technique

Le bot calcule lui-même ses indicateurs, sur les bougies publiques des bourses. TradingView n'y est pour rien :
il sert seulement à [vérifier ces calculs](docs/VALIDATION_TRADINGVIEW.md), à la main.

```python
lecture = self.ta.latest("SOLUSDT")
if lecture.status == "ok" and lecture.recommendation in ("BUY", "STRONG_BUY"):
    ...
```

- `self.ta.latest("SOLUSDT")` rend tout de suite la dernière lecture. Le bot la calcule lui-même, dans un
  thread à part, sur les bougies publiques de Coinbase, puis de Kraken si Coinbase ne répond pas. Elle est
  mise en cache `ttl_secs` secondes.
- `status` vaut « ok », « en attente » (première lecture en cours) ou « indisponible » (erreur ou délai
  dépassé, avec `reason`).
- `recommendation`, `summary` et `indicators` (RSI, moyennes, MACD, etc.) suivent les formules usuelles, celles de
  TradingView : des votes, de `STRONG_SELL` à `STRONG_BUY`. La note peut différer de celle de leur site.
- Seules les cryptos en dollars sont servies : `SOLUSDT`, `SOLUSDC` et `SOLUSD` donnent la même lecture. Ni
  actions, ni devises, ni paires comme `ETHBTC`.
- `"COINBASE:BTCUSD"` ou `"KRAKEN:BTCUSD"` impose la bourse ; un autre intervalle s'écrit `interval="4h"`.

Réglages, sous `ta` : `exchange`, `interval`, `timeout_secs` et `ttl_secs`. `exchange` à `COINBASE` ou
`KRAKEN` impose la source ; `AUTO`, ou toute autre valeur, laisse le bot choisir. `screener` n'a plus d'effet.
L'ancien emplacement, `tradingview.ta`, marche encore.

## TradingView

TradingView sert à valider le bot, jamais à le faire tourner. Pour comparer nos formules à un graphique :

```powershell
uv run brotrading validate --interval 15m
```

Le [mode d'emploi](docs/VALIDATION_TRADINGVIEW.md) donne le script à poser sur le graphique, et la vérification
complète à partir d'un export.

> Les conditions d'utilisation de TradingView excluent le trading automatisé, y compris à partir de ses
> alertes ou de ses données. Un compte peut être fermé pour cela.

### Alertes (webhook), pour un essai en papier

BroTrading peut jouer en papier les alertes de TradingView, pour éprouver une idée. **Le mode réel refuse de
démarrer tant qu'elles sont activées.** Il les écoute sur `http://127.0.0.1:8787/webhook/tradingview`.

1. Choisissez un secret d'au moins 16 caractères, et rangez-le dans le coffre :

```powershell
uv run brotrading secret set tradingview_webhook_secret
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
   l'alerte TradingView, l'URL du webhook est alors `https://<votre-tunnel>/webhook/tradingview`. Un
   tunnel rapide (`cloudflared tunnel --url http://127.0.0.1:8787`) change d'adresse à chaque
   lancement : l'URL de l'alerte est alors à refaire.
   Exposer le port directement (`host: 0.0.0.0`) est possible, mais déconseillé : un avertissement le
   rappelle au lancement.
   Côté TradingView, les alertes par webhook demandent un abonnement payant et la double
   authentification (vérifiez les conditions du moment sur votre compte).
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

Le récepteur répond tout de suite ; c'est ensuite la stratégie qui décide de passer un ordre. Réponses :
- 200 : alerte acceptée ;
- 400 : message qui n'est pas un objet JSON lisible ;
- 401 : secret absent ou faux ;
- 411 : longueur du corps absente (votre tunnel ne transmet pas `Content-Length`) ;
- 413 : message de plus de 64 Kio ;
- 422 : `action`, ou `instrument` et `symbol`, absents ou vides ;
- 503 : file pleine.

Pour essayer sans TradingView, depuis une seconde console (le bot tourne avec le webhook activé) :

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8787/webhook/tradingview -ContentType application/json -Body '{"secret": "votre-secret-de-16-caracteres", "action": "buy", "instrument": "DEMO/USD.FAKE", "amount_usd": 2}'
```

Ni le secret ni le corps ne vont au journal. Sans secret, ou avec un secret trop court, le webhook ne
démarre pas, et le bot tourne quand même.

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
`result.ok`, `result.data` (une page, ou une liste de résultats) et `result.error`. Avec un Firecrawl
éteint, `result.ok` vaut `False`, `result.error` commence par « Firecrawl indisponible », et le bot
continue.

Si votre Firecrawl demande une clé :

```powershell
uv run brotrading secret set firecrawl_api_key
```

Un autre moteur de recherche demande une petite modification du code : une classe à trois méthodes
(`health`, `scrape`, `search`) sur le modèle de `src/brotrading/research/firecrawl.py`, branchée à la
place de Firecrawl dans `src/brotrading/node.py`.

## Diagnostic : doctor et sondes

```powershell
uv run brotrading doctor
uv run brotrading doctor --deep
```

`doctor` vérifie, sans rien écrire nulle part, la config, le wallet, Firecrawl, le webhook, puis chaque
plateforme. Chaque contrôle donne une ligne : `[OK]`, `[INDISPONIBLE]`, `[NON CONFIGURÉ]` ou
`[À FAIRE]`, avec la commande à lancer s'il manque quelque chose.

`--deep` ajoute une signature à blanc chez Jupiter : un ordre est demandé, inspecté et signé
localement, puis **jamais envoyé**.

Deux sondes vérifient un compte de bout en bout :

```powershell
uv run brotrading probe kalshi
uv run brotrading probe polymarket
```

- `probe kalshi`, en **démo seulement** : lecture du solde, puis, après votre « oui », un ordre d'un
  contrat au prix le plus bas (« post only » : il ne peut pas être exécuté), relu, puis annulé. Un
  Ctrl+C pendant l'ordre le fait chercher et annuler. Il faut, sur la démo de Kalshi (demo.kalshi.co, des
  comptes et des clés distincts de la production) : un compte, une clé d'API (`kalshi_api_key_id` et le
  fichier PEM de `private_key_path`), et un marché ouvert **pris sur le site de la démo** (`brotrading
  markets kalshi` cherche en production), à passer par `--ticker` ou en tête de `venues.kalshi.markets`.
- `probe polymarket`, en lecture seule : funder, solde pUSD, approbations et ordres ouverts. Aucune
  écriture ne peut partir.

## Passage en live (argent réel)

Le live exige **trois consentements**. S'il en manque un seul, le bot reste en papier et le dit.

1. `mode: live` dans `brotrading.yaml` ;
2. l'option `--live` sur la ligne de commande ;
3. la saisie de `LIVE` au lancement, ou la variable `BROTRADING_I_UNDERSTAND_LIVE=yes`, qui remplace la
   saisie. Ne définissez jamais cette variable de façon permanente (`setx`) : le live partirait sans
   confirmation.

Avant le premier ordre réel, faites les vérifications pas à pas : papier, `doctor --deep`, démo Kalshi
(`probe kalshi`), `probe polymarket`. Puis un premier ordre de quelques dollars, avec la stratégie `demo`
sur Jupiter : elle achète `amount_usd` dès le premier prix, puis revend la position à l'intervalle
suivant.

```yaml
mode: live
strategy: demo
strategies:
  demo:
    instrument: SOL/USDC.JUPITER
    amount_usd: 4
    interval_secs: 60
risk:
  max_order_usd: 5
  max_daily_loss_usd: 10
venues:
  jupiter:
    enabled: true
    pairs: ["SOL/USDC"]
```

Gardez `amount_usd` **sous** `max_order_usd` : une revente après une hausse vaut un peu plus que l'achat,
et une vente au-dessus du plafond est refusée.

```powershell
uv run brotrading doctor --deep
uv run brotrading run --live --duration 90
```

Une bannière rappelle que l'argent est réel. Vous devez voir un achat d'environ 4 USD de SOL, puis sa
revente une minute plus tard. Vérifiez les deux transactions sur un explorateur Solana (adresse de
`wallet show`). Seulement ensuite, passez à une stratégie automatique, avec des plafonds `risk` à votre
mesure.

## Kill switch

Premier geste : **Ctrl+C** dans la console du bot, qui l'arrête proprement (ordres au repos et ordres
en vol de la stratégie annulés).

Pour bloquer les ordres sans arrêter le bot, ouvrez une **autre** fenêtre PowerShell, allez dans le
dossier du projet (`cd C:\…\BroTrading`), puis :

```powershell
uv run brotrading kill
uv run brotrading kill --flatten
uv run brotrading unkill
```

Si vous utilisez `BROTRADING_HOME`, posez-la aussi dans cette console : sinon le kill switch part dans
un autre dossier de données, sans effet sur le bot.

- `kill` : plus aucun achat, et les ordres ouverts sont annulés ; les ventes qui réduisent une position
  restent permises. Le bot continue de tourner, et
  relit le kill switch chaque seconde.
- `kill --flatten` : en plus, liquidation des positions prises par BroTrading (celles de son registre),
  par tranches sous le plafond par ordre. Ce que vous avez acheté vous-même sur la plateforme n'est ni
  compté ni vendu. Un instrument qui refuse trois ordres de suite est abandonné, avec un message
  CRITICAL : sa position reste à solder à la main.
- `unkill` retire le kill switch.

Sous le kill switch, les ventes qui réduisent une position restent permises. Le fichier `KILL` du
dossier de données survit aux redémarrages, en papier comme en live : un bot relancé le signale
(CRITICAL) et refuse les achats tant qu'il est là.

### Reprendre après un kill switch

Le kill switch se pose aussi tout seul :
- après `risk.max_strategy_errors` erreurs de la stratégie ;
- quand l'issue d'un ordre live reste inconnue (Jupiter, Jupiter Prediction, Kalshi) ;
- au lancement, si une trace `inflight\<plateforme>.json` est restée d'un ordre dont l'issue n'a pas été
  connue ;
- en live, si le registre des positions (`positions.json`) est illisible.

Le journal (`logs\brotrading.log` du dossier de données) dit laquelle. Pour reprendre :
- **erreurs de stratégie** : la stratégie reste suspendue jusqu'au redémarrage. Corrigez-la, arrêtez le
  bot, `uv run brotrading unkill`, puis relancez ;
- **issue d'un ordre inconnue** : la plateforme reste arrêtée jusqu'au redémarrage, même après
  `unkill`. Dans cet ordre :
  1. arrêtez le bot ;
  2. vérifiez le wallet ou le compte sur la plateforme (explorateur Solana pour Jupiter) ;
  3. supprimez `inflight\<plateforme>.json` du dossier de données, s'il existe ;
  4. `uv run brotrading unkill` ;
  5. relancez.
  Dans un autre ordre, la trace reposerait le kill switch au lancement.

## Sécurité des clés

- Les clés privées et les clés d'API vont dans le coffre de Windows (`wallet import`, `secret set`).
  Jamais dans `brotrading.yaml` : `config check` refuse une valeur qui ressemble à une clé.
- Une variable `BROTRADING_<NOM>` peut remplacer le coffre, le temps d'une console (`$env:…`). Jamais
  par `setx` : la valeur serait stockée en clair dans le registre de Windows, et l'emporterait sur le
  coffre tant qu'elle existe.
- `brotrading secret list` dit quels secrets sont présents, jamais leur valeur ; `brotrading secret
  forget <nom>` en retire un :

```powershell
uv run brotrading secret list
uv run brotrading secret forget firecrawl_api_key
```

- Toute valeur secrète connue est masquée dans le journal de BroTrading (`logs\brotrading.log` du
  dossier de données). Le journal interne de NautilusTrader (`self.log` dans une stratégie) n'est pas
  masqué : n'y écrivez rien de secret.
- Les secrets rangés : `solana_private_key` et `evm_private_key` (par `wallet import`),
  `jupiter_api_key`, `kalshi_api_key_id`, les trois identifiants Polymarket (par `polymarket setup`),
  `tradingview_webhook_secret`, `solana_rpc_url` et `firecrawl_api_key`.

## Matrice API > CLI > MCP

BroTrading préfère l'API, puis la CLI, puis le MCP en dernier recours. Aucune plateforme n'a eu besoin
du repli MCP.

| Plateforme | Mode retenu | Pourquoi | CLI ou MCP existants, écartés |
|---|---|---|---|
| Jupiter (échanges) | API REST Swap V2, signature locale | API officielle documentée ; la transaction s'inspecte avant signature | CLI officielle `jup` (pré-v1 : Spot, Perps, Lend) ; MCP officiel `mcp.jup.ag` |
| Jupiter Prediction | API REST `prediction/v1` (bêta), signature locale | seule interface de programme ; même signature locale que Jupiter | MCP officiel `mcp.jup.ag` |
| Polymarket | API CLOB V2 par l'adaptateur NautilusTrader ; accueil par le SDK officiel `polymarket-client` | adaptateur maintenu du moteur retenu ; SDK officiel pour les identifiants | `py-clob-client` (archivé) |
| Kalshi | API REST V2 par l'adaptateur BroTrading | API officielle ; l'adaptateur NautilusTrader exigerait un second nœud | adaptateur NautilusTrader (nœud séparé), SDK propriétaire |
| TradingView | aucun en exploitation ; validation à la main (`brotrading validate`), alertes en papier seulement | ses conditions excluent le trading automatisé, et il n'a aucune API publique de données | MCP officiel (réservé à un usage personnel, pas à un bot), serveurs MCP non officiels |
| Firecrawl | API REST de votre instance auto-hébergée | API documentée, en local, sans dépendance de plus | MCP Firecrawl, CLI Firecrawl |
| Phantom | clé exportée, signée localement | aucune API serveur pour un wallet d'extension | Server SDK Phantom (expérimental, sur invitation) |

Le détail est dans [l'audit de fondation](.ahhh/chantiers/brotrading/AUDIT_FONDATION.md), §6 et §9.

## Limites connues

- **Jamais essayé avec de l'argent** : aucun ordre réel n'est encore parti. En papier, sur un Mac à puce Apple
  (24 décembre 2026), le bot a tourné sur les vraies données de Jupiter et de Jupiter Prediction. Jamais essayés
  en vrai : un PC Windows (la CI le teste), Claude sur Azure, un graphique TradingView, Firecrawl, et le bot sur
  Polymarket et Kalshi. Avant le live, faites les vérifications pas à pas : papier, validation TradingView,
  `doctor --deep`, démo Kalshi, sondes, puis un premier ordre de quelques dollars.
- **Frais réseau de Solana** : les frais de signature et de priorité payés par le wallet (au plus 0,01 SOL
  par transaction, contrôlés à l'inspection) ne sont comptés ni dans le PnL ni dans la perte du jour. Une
  stratégie qui échange souvent de petites sommes peut les payer cher : espacez les ordres, et surveillez le
  solde de SOL du wallet.
- **Jupiter Prediction** : son programme on-chain n'est pas documenté ; l'inspection ne le restreint donc
  pas à une liste fermée (elle le fait pour Jupiter Swap). Gardez le wallet dédié peu approvisionné.
- **Ordres passés hors de BroTrading** : un ordre passé à la main sur la plateforme, ou exécuté pendant
  que le bot était arrêté, n'entre pas dans son registre. Le kill switch annule un tel ordre s'il est au
  repos sur un instrument de la config, mais la position qu'il crée n'est ni comptée dans la perte du
  jour, ni vendue par `kill --flatten`. Sur Kalshi, BroTrading compare au démarrage les positions de la
  plateforme à son registre, et refuse les achats sur un marché en écart (CRITICAL). Après un arrêt
  brutal, vérifiez vos positions sur la plateforme.
- **Fermer la console** d'un coup (croix de la fenêtre) ne laisse pas au bot le temps d'annuler ses
  ordres au repos. Arrêtez par Ctrl+C, ou posez `brotrading kill` d'abord. Ctrl+Pause est prévu pour
  arrêter proprement aussi, mais n'a pas encore été vérifié sur un vrai Windows.
- **Validation TradingView** : le script et l'outil ont été vérifiés avec un interpréteur Pine indépendant, pas
  encore avec un vrai graphique. À faire avant le réel ([mode d'emploi](docs/VALIDATION_TRADINGVIEW.md)).
- **Alertes TradingView** : en papier seulement. Il faut un tunnel HTTPS, à installer vous-même. TradingView
  attend une réponse en 3 secondes environ.
- **Analyse technique** : le bot n'utilise aucun accès, officiel ou non officiel, à TradingView. Il calcule sa
  propre note, qui peut différer de la leur, et seulement pour les
  cryptos en dollars cotées chez Coinbase ou Kraken. Un symbole non servi rend « indisponible », avec la
  raison.
- **Plafond du moteur** : le second filet de NautilusTrader (plafond par ordre) ne couvre que les
  instruments déclarés dans la config. Un instrument découvert en cours de route ne passe que par les
  limites de BroTrading. Pour les tours SOL, le connecteur recontrôle le plafond avant de signer.
- **Papier et live diffèrent** :
  - frais nuls en papier pour Jupiter, Jupiter Prediction et Kalshi (seul Polymarket les simule), et
    impact de prix non simulé ;
  - le papier lit la production de Kalshi, alors que le live joue par défaut sur la démo ;
  - meilleur niveau du carnet seulement ;
  - statut du marché (fermé, inactif) non contrôlé en papier ;
  - Kalshi : OUI et NON sont deux instruments indépendants en papier, alors que Kalshi tient une
    position nette ;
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
