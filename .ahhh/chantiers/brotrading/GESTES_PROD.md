# Gestes de prod : brotrading — 2026-12-03

> **Claude n'exécute rien ici** : il prépare, documente et propose. Tu lis, tu comprends, tu exécutes sur ton poste Windows. Aucun de ces gestes n'a été fait par Claude : l'environnement de développement ne joint aucune plateforme de trading, et n'écrit sur GitHub, à ta demande, que la branche de travail, la PR 1, sa fusion dans `main` et le tag `v0.1.0` (D-006, D-042).

> **Pour** : toi, l'humain du chantier. **Relevé** le 2026-12-03 en P7 : le code vérifié est le commit `2ce3e69` (vérification complète rejouée sur une copie propre, `preuves/p7/verify_full.txt`) ; les commits suivants de la branche ne touchent que le dossier du chantier.
> **Ordre** : A (récupérer le code) → B (installer et essayer en papier) → C (wallet et clés) → D (Kalshi en démo) → E (Polymarket) → F (TradingView) → G (premier ordre réel), parce que chaque partie s'appuie sur la précédente, et que l'argent réel vient en dernier.
> **Durée** : A ≈ 5 min ; B ≈ 15 min (plus ≈ 60 à 75 min pour B4, les tests) ; C ≈ 10 min ; D ≈ 15 min ; E ≈ 30 min ; F ≈ 20 min ; G ≈ 15 min.
> **Première action** : A0, étape 1.

**Règles** :
- Une seule console PowerShell à la fois vers le bot, sauf pour `brotrading kill`.
- Les commandes sont collables telles quelles, dans PowerShell, depuis le dossier `BroTrading`.
- Toute sortie différente de l'attendu ⇒ **STOP**, et tu m'envoies la sortie (sans clé : BroTrading masque les siennes, mais relis avant d'envoyer).
- Aucun secret dans ce fichier : on dit où il va, jamais sa valeur.

## Ce qui tourne aujourd'hui (relevé)

| Composant | Version ou révision | Empreinte (retour arrière) | Ce qui part en plus de ce chantier |
|---|---|---|---|
| BroTrading | 0.1.0, `main` (PR 1 fusionnée, tag `v0.1.0`) | code vérifié : `2ce3e69` ; CI GitHub verte sous Linux et Windows (`--fast`, `--e2e`) | rien : le dépôt est neuf |
| NautilusTrader | 2.0.0rc10 (préversion, épinglée dans `uv.lock`) | `uv.lock` | — |
| Python | 3.13 (installé par uv) | — | — |
| Plateformes | aucune connexion réelle faite pendant le développement | — | — |

## Revue de production readiness (tout prouvé en local)

| # | Critère | Statut | Preuve locale |
|---|---|---|---|
| R1 | Dépendances et frontières connues | fait : dépendances exactes dans `uv.lock` (roues `win_amd64`), une seule frontière réseau par plateforme | `uv.lock` ; matrice du README ; `AUDIT_FONDATION.md` ; IT-18 |
| R2 | Instrumentation | journal `logs\brotrading.log`, masque des secrets, bannière live | IT-05, IT-13, renforts D-020 à D-027 |
| R3 | Modes de défaillance | registre R-001 à R-007, O-001 à O-135 ; risques résiduels de l'audit final | `preuves/p7/regress.txt`, `preuves/p7/audit_final.md` |
| R4 | Capacité | un bot, un wallet, débits bornés par plateforme | config `max_requests_per_sec` |
| R5 | Déploiement progressif | papier par défaut ; démo Kalshi ; plafonds `risk` à 5 USD pour le premier live | IT-03, IT-05 |
| R6 | Retour arrière | `brotrading kill --flatten`, puis arrêt ; `wallet forget` | IT-05, renfort D-024 |
| R7 | Répétition locale | fait : `doctor`, `doctor --deep`, `probe kalshi`, `probe polymarket` en doublure | IT-16, renfort D-038 |
| R8 | Faits volatils | API Jupiter Prediction bêta, NautilusTrader rc, `tradingview-ta` non officielle | `RECHERCHE.md` |
| R9 | Menaces et risques acceptés | R-001 à R-007 | `REGISTRE.md` |

## Partie A — Récupérer le code (≈ 5 min)

### A0. Prérequis
1. Windows 10 ou 11 en 64 bits, avec git :
   ```
   git --version
   ```
   Attendu : `git version 2.x`. Sinon : `winget install --id Git.Git -e`, puis rouvrir PowerShell.

### A1. Cloner
- **Pourquoi** : récupérer le projet. Il est sur la branche `main` de GitHub depuis le 2026-12-04 (PR 1, tag `v0.1.0`), avec la CI verte sous Linux et Windows.
- **Commande** :
  ```
  git clone https://github.com/TheDiRocco/BroTrading.git
  ```
- **Attendu** : un dossier `BroTrading`. `git -C BroTrading describe --tags` affiche `v0.1.0`, et `git -C BroTrading log --oneline | Select-String 2ce3e69` trouve le commit du code vérifié.
- **Repli sans GitHub** : le fichier `brotrading.bundle` du 2026-12-03 (`git clone --branch claude/loving-einstein-ag5cc1 <chemin du bundle> BroTrading`). Il précède la PR : le correctif du test D-042 n'y est pas.
- **Retour arrière** : supprimer le dossier.

## Partie B — Installer et essayer en papier (≈ 15 min)

### B1. Installer
```
cd BroTrading
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```
- **Attendu** : `brotrading 0.1.0`, puis « BroTrading est installé. ». Si le script dit que uv vient d'être installé : ferme PowerShell, rouvre-le dans le dossier `BroTrading`, puis passe à B2.
- **Critère d'arrêt** : toute erreur rouge.

### B2. Premier lancement, hors ligne
```
uv run brotrading init
uv run brotrading config check
uv run brotrading run --duration 30
```
- **Attendu** : « mode papier », « plateformes actives : fake », des « ordre simulé » de la stratégie `demo`, puis « arrêt propre ».

### B3. Arrêt par Ctrl+Pause (vérification de SIGBREAK, jamais faite sous Windows)
```
uv run brotrading run
```
Puis Ctrl+Pause dans la console. **Attendu** : « arrêt propre » en moins de 30 s. Envoie-moi la sortie dans tous les cas.

### B4. Les tests, sur ton poste
```
uv run pytest tests/acceptance -q -p no:cacheprovider
```
- **Attendu** : tout passe (aucun test ne joint une vraie plateforme : tout passe en doublure). Quelques tests propres à Linux ou à Windows sont sautés (marqués « s » dans la sortie). Durée ≈ 60 à 75 min.
- **Critère d'arrêt** : un échec ⇒ envoie-moi la sortie.

## Partie C — Wallet et clés (≈ 10 min)

### C1. Compte Phantom dédié
Dans Phantom : crée un compte neuf, réservé au bot. Approvisionne-le avec une petite somme (par exemple 20 USD de SOL et d'USDC). Exporte sa clé privée Solana (et EVM pour Polymarket).

### C2. Ranger les clés
```
uv run brotrading wallet import --solana
uv run brotrading wallet import --evm
uv run brotrading wallet show
```
- **Attendu** : les adresses publiques, identiques à celles de Phantom.
- **Retour arrière** : `uv run brotrading wallet forget`.

### C3. Clé d'API Jupiter (gratuite, portal.jup.ag)
```
uv run brotrading secret set jupiter_api_key
```

### C4. Diagnostic
```
uv run brotrading doctor
uv run brotrading doctor --deep
```
- **Attendu** : `[OK]` sur la config, le wallet et Jupiter ; `--deep` signe à blanc un achat d'au plus 10 USDC de SOL chez Jupiter, sans l'envoyer. C'est la première fois qu'une vraie réponse de `/order` passe l'inspection de BroTrading (O-088). Le code de sortie vaut 0 si tout est prêt, 1 s'il reste une ligne `[À FAIRE]` ou `[INDISPONIBLE]` sur une plateforme activée.
- **Critère d'arrêt** : `[INDISPONIBLE]` ou un refus d'inspection sur `--deep` ⇒ envoie-moi la sortie.

## Partie D — Kalshi en démo (≈ 15 min)

1. Crée un compte sur la démo de Kalshi (demo.kalshi.co), puis une clé d'API. Range le fichier PEM hors du dossier du projet, par exemple `C:\Users\<toi>\cles\kalshi-demo.pem`.
2. Range l'identifiant de clé :
   ```
   uv run brotrading secret set kalshi_api_key_id
   ```
3. Dans `brotrading.yaml` : `venues.kalshi.enabled: true`, `environment: demo`, `private_key_path: 'C:\Users\<toi>\cles\kalshi-demo.pem'` (guillemets **simples**), et un marché ouvert **pris sur demo.kalshi.co** en tête de `venues.kalshi.markets` (`markets kalshi` cherche en production, ses tickers n'existent pas forcément en démo).
4. Sonde :
   ```
   uv run brotrading probe kalshi
   ```
   **Attendu** : solde de démo lu ; après ton « oui », un ordre d'1 contrat à 0,01 $ (« post only » : il ne peut pas être exécuté), relu, annulé, puis relu « annulé ». C'est la première preuve réelle de l'API Kalshi (R-007). Un marché absent de la démo donne un message qui le dit : prends-en un autre avec `--ticker <ticker>`.

## Partie E — Polymarket (≈ 20 min)

1. Vérifie que ton pays a le droit d'utiliser Polymarket (R-004).
2. Sur polymarket.com, avec le wallet EVM du compte dédié : connecte-toi (le Deposit Wallet se déploie), active le trading (approbations), dépose quelques pUSD.
3. Identifiants d'API :
   ```
   uv run brotrading polymarket setup
   ```
   **Attendu** : après ton « oui », identifiants rangés, et l'extrait de config affiché (`signature_type`, `funder`) à copier dans `brotrading.yaml`. Un arrêt « wallet non déployé » : refais l'étape 2, puis relance (la clé déjà créée est retrouvée, D-031 point 8).
4. Sonde en lecture seule :
   ```
   uv run brotrading probe polymarket
   ```
   **Attendu** : funder, solde pUSD, approbations complètes, ordres ouverts.

5. **Premier ordre Polymarket, posé puis annulé** (CA-4, D-014 ; ≈ 10 min). C'est la seule preuve réelle du cycle « ordre posé, puis annulé » sur Polymarket.
   - Copie `examples\strategies\essai_ordre.py` dans ton dossier `strategies\` (à côté de `brotrading.yaml`).
   - Dans `brotrading.yaml` : `mode: live`, `strategy: essai_ordre`, Polymarket activé avec ton instrument, et :
     ```yaml
     strategies:
       essai_ordre:
         instrument: "<ton instrument>.POLYMARKET"
         quantite: 5      # la taille minimale du marché (affichée par `markets polymarket`)
         prix: 0.01       # bien en dessous du marché : l'ordre reste au repos
     ```
   - Commande : `uv run brotrading run --live --duration 60`, puis tape `LIVE`.
   - **Attendu** : « ESSAI : achat de 5 à 0.01 posé » ; l'ordre visible sur polymarket.com pendant la minute ; puis « arrêt : annulation de 1 ordre(s) ouvert(s) » et « arrêt propre » ; plus aucun ordre ouvert sur polymarket.com. Coût maximal si l'ordre était exécuté : 0,05 pUSD.
   - **Critère d'arrêt** : un ordre encore ouvert sur polymarket.com après l'arrêt ⇒ annule-le sur le site et envoie-moi le journal.

## Partie F — TradingView, pour un essai en papier (facultatif, ≈ 20 min)

> **Depuis le 2026-12-24 (U-D17)** : TradingView sert à valider BroTrading, jamais à le faire tourner. Alertes en papier seulement, indicateurs calculés par le bot. Voir `docs/VALIDATION_TRADINGVIEW.md`.
> Remets `tradingview.webhook.enabled: false` avant la partie G : le mode réel refuse de démarrer sinon.

1. Secret du webhook (au moins 16 caractères, choisis-le long et aléatoire) :
   ```
   uv run brotrading secret set tradingview_webhook_secret
   ```
2. `tradingview.webhook.enabled: true` dans `brotrading.yaml`, puis `uv run brotrading run` : la ligne « webhook TradingView à l'écoute sur http://127.0.0.1:8787/webhook/tradingview » doit apparaître.
3. Tunnel HTTPS, dans une seconde console :
   ```
   winget install --id Cloudflare.cloudflared -e
   cloudflared tunnel --url http://127.0.0.1:8787
   ```
   Note l'adresse `https://….trycloudflare.com` affichée.
4. Dans TradingView, crée une alerte avec le webhook `https://….trycloudflare.com/webhook/tradingview` et le message JSON du README. Laisse la stratégie en papier.
5. **Attendu** : au déclenchement, « alerte TradingView reçue : buy … » dans le journal du bot.

## Partie G — Premier ordre réel (≈ 15 min)

- **Pourquoi** : prouver la chaîne d'un ordre réel, avec un montant que tu acceptes de perdre.
- **Préparation** : dans `brotrading.yaml`, `mode: live`, `risk.max_order_usd: 5`, `risk.max_daily_loss_usd: 10`, Jupiter activé avec `pairs: ["SOL/USDC"]`, et la stratégie `demo` réglée sur `instrument: SOL/USDC.JUPITER`, `amount_usd: 4`, `interval_secs: 60` (l'extrait complet est dans le README, « Passage en live »). `amount_usd` reste sous `max_order_usd` : la revente après une hausse vaut un peu plus que l'achat, et une vente au-dessus du plafond est refusée.
- **Commande** :
  ```
  uv run brotrading run --live --duration 90
  ```
  Tape `LIVE` à la demande.
- **Attendu** : bannière « MODE LIVE », un achat d'environ 4 USD de SOL, puis sa revente une minute plus tard. Les transactions sont visibles sur un explorateur Solana (adresse du wallet).
- **Critère d'arrêt** : toute ligne ERROR ou CRITICAL ⇒ `uv run brotrading kill --flatten` dans une autre console, attends « liquidation terminée » (ou le CRITICAL « position à solder à la main »), puis envoie-moi le journal.
- **Retour arrière** :
  ```
  uv run brotrading kill --flatten
  ```
- **Risque** : perte de quelques centimes à quelques dollars (frais, écart de prix) · **Dépend de** : C · **Fenêtre conseillée** : quand tu peux surveiller la console.

Même geste ensuite, au choix, pour Jupiter Prediction (5 USD sur un marché déclaré) et Kalshi en production (seulement après D).

**Jupiter Prediction, premier achat réel** : le programme de Jupiter Prediction n'est pas documenté, donc BroTrading ne peut pas encore le restreindre à une liste fermée (risque résiduel de l'audit final, M-5). Au premier achat, le journal écrit « programme hors liste standard … » : envoie-moi cette ligne, pour qu'on épingle ce programme. D'ici là, garde le wallet dédié peu approvisionné.

## Validation après le geste (en étages)

1. **Infrastructure** : `uv run brotrading --version` ; `git log --oneline -1` égal au commit relevé.
2. **Données**, en lecture seule : `uv run brotrading doctor`, tout `[OK]` sur les plateformes activées.
3. **Comportement** : `uv run pytest tests/acceptance -q -p no:cacheprovider` vert sur ton poste ; puis les sondes D4 et E4.

## Retour arrière global (§R)

1. `uv run brotrading kill --flatten`, puis attends dans le journal « liquidation terminée » (ou un CRITICAL « position à solder à la main ») **avant** Ctrl+C : un arrêt plus tôt coupe la liquidation.
2. `uv run brotrading wallet forget` ; retirer les secrets par `uv run brotrading secret forget <nom>`.
3. Révoquer les clés d'API chez Kalshi et Jupiter ; sur polymarket.com, retirer les approbations si tu arrêtes.
4. Supprimer le dossier `BroTrading` et `%LOCALAPPDATA%\BroTrading`.

## Journal des passages

- (vide)
