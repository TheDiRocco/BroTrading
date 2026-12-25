# SOL Up ou Down, 15 minutes : mode d'emploi

**Pour** : toi, sous Windows ou macOS. **But** : faire jouer le bot en papier, mesurer le LLM, puis décider.

> **À savoir avant tout.** À ce jour, **aucun avantage n'est prouvé** : ni par une règle simple, ni par un LLM ([mesures](STRATEGIE_UPDOWN.md)). Le bot tourne donc en papier et refuse le réel tant que ses propres résultats ne prouvent rien.

## 1. Installer

Dans PowerShell (ou le Terminal du Mac), à la racine du dépôt :

```powershell
git pull
uv sync --locked
uv run brotrading updown init
```

(Première installation : suis d'abord [Installation sous Windows](../README.md#installation-sous-windows) ou [sous macOS](../README.md#installation-sous-macos).)

`updown.yaml` est créé, en mode papier. Rien d'autre n'est requis pour regarder le bot suivre les vrais tours : ni clé, ni wallet.

## 2. Brancher Claude dans Azure

1. Sur [ai.azure.com](https://ai.azure.com), ouvre ta ressource Foundry et déploie un modèle Claude. Il faut un abonnement payant : un **essai gratuit** a un quota nul pour Claude.
2. Dans `updown.yaml`, remplis `resource` (nom ou adresse de la ressource) et `deployment` (nom du déploiement).
3. Range la clé dans le coffre du système (Windows, ou Trousseau du Mac). Elle est lue sans être affichée :

```powershell
uv run brotrading secret set azure_foundry_api_key
```

Sans clé, tu peux te connecter avec ton compte Azure : `uv sync --locked --extra entra`, puis `az login`.

**Coût** : 1 à 4 centimes par tour selon le modèle, au plus 96 tours par jour, et jamais plus que `max_usd_per_day`. Mets les prix de ton modèle dans `usd_per_mtok_in` et `usd_per_mtok_out` : le budget et le rapport en dépendent.

## 3. Vérifier

```powershell
uv run brotrading doctor --config updown.yaml
uv run brotrading updown check
```

`check` joue un tour à blanc : il trouve le tour, lit les prix, interroge Claude et affiche sa décision avec ses raisons. **Aucun ordre ne part.** Lance-le entre la 1re et la 13e minute d'un tour.

## 4. Mesurer le LLM sur le passé

```powershell
uv run brotrading updown replay --rounds 50 --max-usd 3
uv run brotrading updown replay --rounds 1000 --max-usd 40
```

Claude décide sur de vrais tours de novembre et décembre 2026, livrés avec le bot, sans date ni prix absolu. Le coût est annoncé avant de commencer, et `--max-usd` borne la commande. Une mesure interrompue reprend où elle en était, sans repayer.

Le premier appel est un essai technique : 50 tours ne prouvent rien. Fixe d'avance le nombre de tours que tu paieras : en ajouter jusqu'à ce que le résultat plaise fausse la mesure.

| Résultat | Lecture |
|---|---|
| Brier « mieux que le marché », écart plus grand que son ± | Encourageant : laisse tourner le papier |
| Écart plus petit que son ± | On ne sait pas. C'est le cas le plus probable sous 2 600 tours |
| « moins bien », écart plus grand que son ± | L'idée ne marche pas avec ce modèle ou cette consigne |

## 5. Laisser tourner en papier

```powershell
uv run brotrading run --config updown.yaml
```

À chaque tour, une ligne dit le prix du marché, l'avis de Claude, la juste valeur et la décision. La machine doit rester allumée, sans veille, avec une heure synchronisée. Sur macOS, ajoute `caffeinate -i` devant la commande pour empêcher la veille, capot ouvert. Pour le bilan, dans une autre fenêtre :

```powershell
uv run brotrading updown report
```

Le bilan finit par le nombre de tours dont les flux de SOL sont enregistrés : des achats et ventes relevés chez Jupiter pour une étude, [sans effet sur les paris](STRATEGIE_UPDOWN.md#les-flux-de-sol-notés-mais-pas-utilisés). Compte un mois en continu avant qu'ils disent quelque chose. Une clé Jupiter gratuite (portal.jup.ag) n'est pas obligatoire, mais elle double le débit permis : `uv run brotrading secret set jupiter_api_key`.

Le papier est prudent : il achète au prix demandé 20 secondes après la décision, avec les frais les plus élevés que Jupiter annonce, et compte perdu tout pari dont l'issue manque.

**Avant de le laisser tourner des semaines, lis les vrais frais.** Il faut un wallet et une clé Jupiter gratuite (portal.jup.ag) ; Jupiter construit un ordre, le bot affiche ses frais et ne le signe jamais :

```powershell
uv run brotrading wallet import --solana
uv run brotrading secret set jupiter_api_key
uv run brotrading updown check --order
```

Si les frais annoncés sont plus bas que « notre grille », ajuste `fee_rate` tout de suite : le changer plus tard remet la preuve à zéro. Par exemple, 0,05 $ sur un pari de 5 $ à 0,50 correspond à `fee_rate: 0.02`.

## 6. Passer en argent réel

À ne faire que si `report` affiche **porte du réel : OUVERTE**.

1. Vérifie que **ton pays** autorise ces marchés. Jupiter refuse les achats depuis les États-Unis, la Corée du Sud et l'Australie ; la France et la Suisse bloquent Polymarket, dont viennent ces tours. Ce point relève de toi, pas du bot.
2. Utilise un compte Phantom **dédié**, avec quelques dizaines d'USDC et un peu de SOL pour les frais de réseau. Ses clés se rangent comme au §5.
3. Mets `mode: live` dans `updown.yaml`, puis :

```powershell
uv run brotrading run --config updown.yaml --live
```

Le bot demande une confirmation écrite. Chaque ordre porte un prix maximal et une échéance ; au-delà, rien n'est signé. Les gains arrivent seuls sur le wallet sous 24 heures.

**Limites en réel** : 5 $ par pari, 12 paris par jour, arrêt du jour à 25 $ de perte, **arrêt définitif** à 15 mises perdues au total. Pour tout couper tout de suite :

```powershell
uv run brotrading kill
```

**Passer outre la preuve** : `require_proof: false`. Le bot obéit et te le rappelle à chaque lancement ; les limites ci-dessus restent.

## 7. Réglages utiles

| Réglage (`strategies.updown`) | Défaut | Effet |
|---|---|---|
| `decide_at_secs` | 120 | moment de la décision dans le tour |
| `max_shift` | 0.06 | correction maximale du prix du marché par Claude |
| `margin` | 0.01 | avantage net exigé en plus des frais |
| `fee_rate` | 0.07 | frais de Jupiter : taux × p × (1 − p) par contrat |
| `stake_usd` | 5 | mise ; relève aussi `risk.max_order_usd` |

Changer un réglage, le modèle ou l'`effort` **remet la preuve à zéro** et relève le seuil : sinon, il suffirait d'essayer jusqu'à tomber sur un coup de chance.

## 8. Et TradingView ?

**TradingView sert à valider le bot, jamais à le faire tourner.** Quand il joue, le bot lit les prix à la source (Coinbase, Kraken en secours) et calcule lui-même les indicateurs : RSI, MACD, EMA, Bollinger, ATR, ADX, VWAP, sur 1, 5, 15 et 60 minutes, pour SOL et BTC. Leurs conditions d'utilisation excluent d'ailleurs le trading automatisé, y compris par les alertes et le serveur MCP.

Avant le réel, et après chaque changement de formule, compare ses calculs et ses tours à ton graphique :

```powershell
uv run brotrading validate --interval 15m
```

La marche à suivre complète : [Validation avec TradingView](VALIDATION_TRADINGVIEW.md).

## 9. En cas de souci

| Message | Que faire |
|---|---|
| « aucun tour SOL de 15 min en cours » | Jupiter n'en propose pas en ce moment : le bot attend, il ne joue rien d'autre |
| « la règle du marché a changé » | N'insiste pas : la stratégie n'a été étudiée que sur l'ancienne règle |
| « horloge du PC décalée » | Windows : Paramètres, Heure et langue, « Synchroniser maintenant ». Mac : Réglages Système, Général, Date et heure, réglage automatique |
| « quota Azure dépassé » | Essai gratuit, ou quota du déploiement à relever dans Azure |
| « statut inconnu d'un ordre » | Kill switch posé : suis les consignes affichées, puis `brotrading unkill` |
