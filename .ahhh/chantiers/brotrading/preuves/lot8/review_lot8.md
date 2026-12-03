# Relecture indépendante du lot 8 (README.md et scripts/install.ps1, commit eee4b4d)

Relecteur indépendant, 2026-12-03. Dépôt `/home/user/BroTrading`, branche `claude/loving-einstein-ag5cc1`. Aucun fichier du dépôt modifié.

## Verdict : À REPRENDRE

Le README est solide sur l'essentiel : il est en bon français, et ses commandes, secrets et clés de config existent bien. Il couvre aussi les risques et la matrice. Mais il est **faux sur un point** : il dit qu'aucune clé n'est nécessaire en papier, alors que Jupiter Prediction en exige une. Et il a **dix trous majeurs dans les parcours mêmes de la question** :
- la console d'après l'installation ;
- le changement de stratégie ;
- le premier ordre live ;
- l'arrêt d'urgence depuis une autre console ;
- la reprise après le kill switch ;
- le collage des extraits YAML ;
- l'honnêteté sur ce qui n'a jamais été vérifié en vrai.

Les corrections sont presque toutes textuelles, plus quelques lignes dans `install.ps1`. Une relecture courte des passages changés suffira ensuite.

Convention de gravité : je classe **bloquant** une affirmation fausse qui change ce que l'utilisateur doit faire, ou qui touche son argent. Une inexactitude de détail interne, sans effet sur ses gestes, est classée mineure, avec la mention « inexact ».

| Gravité | Nombre |
|---|---|
| Bloquant | 1 |
| Majeur | 10 |
| Mineur | 20 |

Oracle IT-17, lancé seul : voir la section « Oracle » en fin de rapport.

---

## Bloquant

### B1. Jupiter Prediction exige la clé d'API Jupiter, même en papier et pour `markets`
- **Dit** :
  - `README.md:80` : en papier, « aucune clé n'est nécessaire » ;
  - `README.md:241` : `brotrading markets jupiter-predict bitcoin`, sans condition ;
  - `README.md:288-289` : la seule clé citée pour Jupiter Prediction est la clé Solana, en live.
- **Vrai** :
  - `src/brotrading/venues/jupiter_predict/__init__.py:3` : « Clé d'API Jupiter exigée partout (papier et live) ». Aux lignes 39-43, sans `jupiter_api_key`, la plateforme est exclue, en papier aussi.
  - `src/brotrading/markets.py:307-313` : `markets jupiter-predict` s'arrête (code 2) sans la clé.
- **Correction** :
  - ligne 80 : « aucune clé n'est nécessaire, sauf pour Jupiter Prediction (clé d'API Jupiter gratuite, voir plus bas) » ;
  - section Jupiter Prediction : ajouter « Clé d'API Jupiter exigée, en papier comme en live, et pour `markets jupiter-predict` : `brotrading secret set jupiter_api_key` (gratuite sur portal.jup.ag) » ;
  - dans le bloc `markets` (l. 239-244), signaler que la ligne `jupiter-predict` demande cette clé.

---

## Majeurs

### M1. Après l'installation de uv, la console de l'utilisateur ne trouve pas `uv`
- **Dit** : `README.md:52-58` : « Ensuite, depuis le dossier du projet, chaque commande s'écrit `uv run brotrading …` » et `uv run brotrading --version`, dans la même console. `scripts/install.ps1:46` : « Suite : uv run brotrading init… ».
- **Vrai** :
  - `install.ps1:26-27` installe uv, puis ajoute `%USERPROFILE%\.local\bin` au `Path` du seul processus du script, un `powershell -File` enfant.
  - L'installeur d'Astral écrit le `Path` de l'utilisateur dans le registre. Une console déjà ouverte ne le voit pas.
  - Au premier passage (uv absent, le cas normal), la commande suivante du README échoue donc : « uv n'est pas reconnu ».
- **Correction** :
  - README et message final du script : « Si uv vient d'être installé, fermez PowerShell, rouvrez-le dans le dossier du projet, puis continuez. »
  - Le script peut l'écrire seulement quand il a installé uv (variable posée à la ligne 26).

### M2. `install.ps1` ne s'arrête pas sur l'échec de `uv`
- **Dit** : l'en-tête et `$ErrorActionPreference = "Stop"` (`install.ps1:14`) laissent croire à un arrêt sur erreur. `README.md:49` promet « les dépendances exactes du fichier `uv.lock` ».
- **Vrai** :
  - `Stop` ne réagit pas au code de sortie d'un exécutable natif.
  - `uv --version` (l. 32), `uv python install 3.13` (l. 35) et `uv sync --locked --python 3.13` (l. 38) ne sont pas contrôlés. Seule la ligne 42 teste `$LASTEXITCODE`.
  - Pire, la ligne 41 lance `uv run brotrading --version` sans `--locked`. `uv run` refait une synchronisation, et réécrit `uv.lock` s'il le juge périmé.
  - Si `uv sync --locked` a échoué sur un lock périmé, le script peut donc finir sur « BroTrading est installé » avec des versions non verrouillées et un `uv.lock` modifié.
  - Sur une panne réseau, l'utilisateur voit « brotrading ne répond pas », qui cache la vraie cause.
- **Correction** :
  - après chaque appel natif : `if ($LASTEXITCODE -ne 0) { throw "<étape> a échoué : voir ci-dessus." }` (petite fonction `Invoke-Step`) ;
  - ligne 41 : `uv run --locked brotrading --version` (ou `--frozen`).

### M3. `.venv\Scripts\activate` ne marche pas sur un Windows par défaut
- **Dit** : `README.md:52-54` : « activez d'abord l'environnement : `.venv\Scripts\activate`. Dans la suite de ce document, les commandes sont écrites sans `uv run`. »
- **Vrai** :
  - En PowerShell, cette commande lance `activate.ps1` (uv crée `activate.ps1` et `activate.bat`, vu dans `.venv/bin`).
  - Ce script est refusé par la stratégie d'exécution par défaut (Restricted), celle-là même que le README contourne pour l'installation (l. 39-40).
  - Si c'est `activate.bat` qui part, il tourne dans un `cmd` enfant et n'active rien dans PowerShell.
  - Toutes les commandes `brotrading …` du README, kill d'urgence compris, échouent alors avec « n'est pas reconnu ».
- **Correction** : écrire partout `uv run brotrading …` (c'est ce que fait `GESTES_PROD.md`), ou documenter une fois `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. Ou encore indiquer `.\.venv\Scripts\brotrading.exe`.

### M4. Kill switch « depuis une autre console » : la commande donnée échoue telle quelle
- **Dit** : `README.md:512-518` : « Depuis une autre console : `brotrading kill` ».
- **Vrai** :
  - Une console neuve n'a ni `brotrading` dans son `Path` (voir M3), ni le dossier du projet pour `uv run`.
  - `kill` écrit `KILL` dans `data_dir()` (`cli.py:289`, `paths.py:19-21`), lu de `BROTRADING_HOME`.
  - Si l'utilisateur a posé `$env:BROTRADING_HOME` dans la console du bot seulement (README l. 60-61), le kill part dans `%LOCALAPPDATA%\BroTrading`, sans effet ni message.
- **Correction** :
  - écrire la marche exacte : « Ouvrez une autre fenêtre PowerShell, allez dans le dossier du projet (`cd C:\…\BroTrading`), puis `uv run brotrading kill` » ;
  - ajouter : « Si vous utilisez `BROTRADING_HOME`, définissez-la aussi dans cette console » ;
  - rappeler Ctrl+C dans la console du bot comme premier geste.

### M5. Reprise après kill switch : le README ne dit ni toutes les causes, ni la marche à suivre
- **Dit** :
  - `README.md:524` : « `unkill` retire le kill switch » ;
  - `README.md:526` : il se pose « tout seul après `risk.max_strategy_errors` erreurs » ;
  - `README.md:268-270` : une trace `inflight/` est relue « avant tout nouvel ordre ».
- **Vrai** :
  1. **Autres poses automatiques** :
     - statut inconnu d'un ordre live sur Jupiter (`venues/jupiter/execution.py:540-560`), Jupiter Prediction (`jupiter_predict/execution.py:1-33`, l. 770) ou Kalshi (`kalshi/execution.py:12-14`, l. 727) ;
     - trace `inflight\<plateforme>.json` trouvée au démarrage (`jupiter/execution.py:243-260`, `inflight.py:4-6`) ;
     - `positions.json` illisible en live (`risk.py:298-306`).
  2. **Après des erreurs de stratégie**, `unkill` ne relance pas la stratégie. Le bot écrit « la stratégie reste suspendue jusqu'au redémarrage » (`strategies/base.py:800-807`).
  3. **Après un statut inconnu**, la plateforme reste arrêtée jusqu'au redémarrage, même après `unkill` : `_halted` n'est jamais remis à zéro (`jupiter/execution.py:369-370`, l. 545 ; même chose dans `kalshi/execution.py:416-417` et `jupiter_predict/execution.py:360-361`). La marche est la suivante :
     1. vérifier le wallet sur un explorateur ;
     2. supprimer `%LOCALAPPDATA%\BroTrading\inflight\<plateforme>.json` ;
     3. `unkill` ;
     4. relancer.
     Dans un autre ordre, la trace reposerait le kill au démarrage.
  4. Le fichier `KILL` survit aux redémarrages : au lancement suivant, le bot écrit un CRITICAL (`base.py:705-713`). Ce fichier est commun au papier et au live (même dossier de données).
- **Correction** : un paragraphe « Reprendre après un kill switch » dans la section Kill switch, avec :
  - la liste des causes ;
  - la reprise après des erreurs de stratégie : corriger, `unkill`, relancer ;
  - la reprise après un statut inconnu : les quatre étapes ci-dessus ;
  - la persistance du fichier `KILL`.
  À la ligne 269, remplacer « la relit avant tout nouvel ordre » par « pose le kill switch et l'explique ; suivez la reprise ci-dessous ».

### M6. Changer de stratégie, « c'est changer un nom » : l'exemple donné ne fait rien
- **Dit** : `README.md:121-126` : « Changer de stratégie, c'est changer un nom… `brotrading run --strategy ema_cross` ».
- **Vrai** :
  - `ema_cross` vise `SOL/USDC.JUPITER` par défaut (`strategies/builtin/ema_cross.py:11`). Après `init`, seule FAKE est activée.
  - Vérifié dans le scratchpad (`init`, puis `run --strategy ema_cross --duration 4`) : `WARNING instrument inconnu : SOL/USDC.JUPITER (plateforme exclue ou nom erroné), pas d'abonnement`, puis aucun ordre.
  - `config check --strategy ema_cross` répond « configuration valide » : `app.prepare` ne relie pas l'instrument aux plateformes activées (`app.py:21-30`, `base.py:440-447`).
- **Correction** : écrire « Changer de stratégie, c'est changer un nom, **et** activer la plateforme de son instrument ». Dans l'exemple, ajouter `venues: jupiter: enabled: true, pairs: ["SOL/USDC"]` à côté du bloc `ema_cross`. Ou bien montrer `--strategy threshold`, qui tourne sur FAKE.

### M7. L'exemple de passage en live ne passe aucun ordre
- **Dit** : `README.md:490-508` : config live avec `strategy: tv_signal` et Jupiter, puis « Commencez petit : un premier ordre de 5 USD ».
- **Vrai** :
  - `tv_signal` n'agit que sur une alerte TradingView. Le webhook est désactivé par défaut (`config.py:293-296`, `enabled: false`) et l'exemple ne l'active pas : le nœud ne le démarre pas (`node.py:97-99`). Aucun ordre ne partira jamais.
  - Aucune commande ne passe un ordre à la main.
  - Piège en plus : avec `max_order_usd: 5` et le montant par défaut de `tv_signal` à 5 USD, la revente de toute la position après une hausse vaut plus de 5 USD. Elle est alors refusée (`MAX_ORDER_USD`) : la valeur d'une vente est quantité × prix acheteur (`base.py:673-683`, `risk.py:141-145`).
- **Correction** : reprendre le geste G de `GESTES_PROD.md:165-183`, qui marche :
  - stratégie `demo` sur `instrument: SOL/USDC.JUPITER`, `interval_secs: 60` ;
  - `amount_usd` **inférieur** au plafond (par exemple 4 pour `max_order_usd: 5`) ;
  - `--duration 90`.
  Ou bien garder `tv_signal`, mais avec `tradingview.webhook.enabled: true` et une alerte de test locale :
  `Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8787/webhook/tradingview -ContentType application/json -Body '{"secret":"…","action":"buy","instrument":"SOL/USDC.JUPITER","amount_usd":4}'`.
  Dans les deux cas, dire de vérifier l'ordre sur un explorateur Solana.

### M8. Coller un extrait YAML du README peut écraser une section sans prévenir
- **Dit** : les extraits commencent tous par une clé de premier niveau : `venues:` (l. 251, 282, 310, 339), `tradingview:` (l. 379), `research:` (l. 435), `mode:`/`risk:`/`venues:` (l. 490). Le fichier écrit par `init` contient déjà ces clés.
- **Vrai** : `config.py:455` lit le YAML par `yaml.safe_load`, qui garde la **dernière** clé en double, sans erreur. Vérifié : `venues: {fake…}` puis `risk:` puis `venues: {jupiter…}` donne `{'venues': {'jupiter': …}, 'risk': …}`, et FAKE disparaît. Deux extraits de plateformes collés l'un après l'autre : seule la dernière plateforme reste.
- **Correction** :
  - README : « Ne collez pas un extrait en bas du fichier : modifiez la section qui existe déjà (une clé comme `venues:` ne doit apparaître qu'une fois, sinon la dernière l'emporte sans prévenir). Vérifiez avec `config check`, qui liste les plateformes activées. »
  - Hors lot, recommandé : refuser les clés en double au chargement (chargeur PyYAML qui lève sur une clé déjà vue).

### M9. Le README tait que rien n'a été vérifié en vrai, sauf ce qu'il cite
- **Dit** :
  - `README.md:561-562` : seul Ctrl+Pause « n'a pas encore été vérifié sur un vrai Windows » ;
  - `README.md:578-579` : pour Kalshi seulement, « aucun appel réel n'a pu être fait pendant le développement ».
  Le lecteur en déduit que le reste a été vérifié.
- **Vrai** :
  - `GESTES_PROD.md:3` : « l'environnement de développement ne joint aucune plateforme de trading, et ne peut pas pousser sur GitHub ». La CI Windows n'a donc jamais tourné.
  - `GESTES_PROD.md:23` : « Plateformes : aucune connexion réelle faite pendant le développement ».
  - `HANDOFF.md:183` : la résolution Windows n'a été prouvée que par `uv pip compile` depuis Linux.
  - Jupiter, Jupiter Prediction, Polymarket, TradingView et Firecrawl n'ont été testés que contre des doublures. L'installation n'a jamais été faite sur Windows.
- **Correction** : en tête de « Limites connues », écrire : « BroTrading n'a encore jamais été installé ni lancé sur un vrai Windows. Aucune plateforme réelle (Jupiter, Jupiter Prediction, Polymarket, Kalshi, TradingView, Firecrawl) n'a été contactée pendant le développement : tout a été testé contre des doublures. Avant le live, faites les vérifications pas à pas (papier, démo Kalshi, sondes, puis un premier ordre de quelques dollars). » C'est ce qu'il faut savoir pour « passer en live en connaissant les risques ».

### M10. `kill --flatten` ne liquide que les positions connues du bot
- **Dit** : `README.md:521` : « en plus, liquidation des positions ».
- **Vrai** :
  - La liquidation parcourt `self._bro_pnl.positions()` (`strategies/base.py:841`), le registre du PnL tenu à partir des exécutions vues par le bot (`risk.py:182-198`).
  - Une position ouverte à la main (jup.ag, polymarket.com, kalshi.com), ou avant le registre, n'est ni liquidée ni comptée dans la perte du jour.
  - C'est la remarque m10 du lot 4, « À noter au README » (`preuves/review_lot4.md:137-140`), non reprise.
- **Correction** : « liquidation des positions prises par BroTrading (celles de son registre). Ce que vous avez acheté vous-même sur la plateforme n'est ni compté ni vendu. »

---

## Mineurs

### m1. `install.ps1` sans BOM : les accents s'affichent mal sous PowerShell 5.1
- **Dit** : `install.ps1:37,40,42,45` : « Dépendances », « Vérification », « répond », « installé ».
- **Vrai** : le fichier est en UTF-8 sans BOM. PowerShell 5.1 le lit en ANSI (cp1252) et affiche « DÃ©pendances ».
  - Vérifié : seuls é (C3 A9) et è (C3 A8) sont présents, et seulement dans des chaînes ou des commentaires.
  - Aucun octet ne devient un guillemet typographique (0x91-0x94, 0x84) : pas de casse de syntaxe.
- **Correction** : enregistrer en UTF-8 **avec** BOM, ou écrire ces messages sans accent.

### m2. `install.ps1` : architecture ARM acceptée, uv ancien pris tel quel, commentaire inexact
- **Architecture** :
  - `install.ps1:19` : `[Environment]::Is64BitOperatingSystem` vaut vrai aussi sur Windows ARM64.
  - Or Windows ARM est exclu (`REGISTRE.md:440`, `HANDOFF.md:61`), et `uv.lock` n'a aucune roue `win_arm64` pour `nautilus-trader`. L'échec arrive donc tard, à `uv sync`.
  - Correction : tester `$env:PROCESSOR_ARCHITECTURE` et `$env:PROCESSOR_ARCHITEW6432` (`AMD64` attendu). Dans le README (l. 34), écrire « pas Windows ARM ».
- **uv ancien** : un uv déjà présent est utilisé sans contrôle de version (l. 24). `pyproject.toml` emploie `exclude-newer-package`, réglage récent de uv. Un vieux uv risque d'échouer, et l'échec est masqué par M2.
  - Correction : `uv self update`, sans bloquer s'il échoue (installation par un autre gestionnaire), ou un message de version minimale.
- **Commentaire** :
  - `install.ps1:11` : « n'écrit rien en dehors du dossier du projet, du cache de uv et de %USERPROFILE%\.local\bin ».
  - Inexact : l'installeur modifie le `Path` de l'utilisateur (registre), et Python va sous `%APPDATA%\uv\python`. Selon la version de uv, il est aussi inscrit au registre Windows (PEP 514), et un raccourci `python3.13.exe` est posé dans `.local\bin`.
  - Correction : reformuler.

### m3. Verrou d'instance plus large que dit
- **Dit** : `README.md:233` : « Un seul bot live peut tourner par wallet ».
- **Vrai** : il y a aussi un seul `brotrading run` par dossier de données, **papier compris** (`cli.py:349-354`, `lock.py:1`). Un second bot papier, ou un live pendant un papier, est refusé.
- **Correction** : « Un seul `brotrading run` à la fois par dossier de données (papier compris) ; en live, un seul par wallet, quel que soit le dossier. »

### m4. La variable de consentement live saute aussi la saisie dans une console interactive
- **Dit** : `README.md:487-488` : « la saisie de `LIVE` au lancement, ou, sans console interactive, la variable ».
- **Vrai** : si `BROTRADING_I_UNDERSTAND_LIVE=yes` est définie, aucune saisie n'est demandée, console interactive ou non (`modes.py:48-49`, testé avant `confirm`).
- **Correction** : « ou la variable `BROTRADING_I_UNDERSTAND_LIVE=yes`, qui remplace la saisie. Ne la définissez jamais de façon permanente (`setx`), sinon le live part sans confirmation. »

### m5. Secrets : variables d'environnement et presse-papiers
- **Dit** : `README.md:531-533` propose `BROTRADING_<NOM>` pour les clés privées, sans réserve. `README.md:220-226` : copier puis coller la clé exportée.
- **Vrai** :
  - Une variable posée par `setx` est stockée en clair dans `HKCU\Environment`. Elle l'emporte sur le coffre tant qu'elle existe (`secrets.py:117-121`).
  - L'historique du presse-papiers de Windows (Win+V), et sa synchronisation dans le nuage s'ils sont activés, gardent la clé collée.
- **Correction** :
  - « Préférez le coffre ; une variable seulement pour la session (`$env:…`), jamais par `setx`. »
  - Après `wallet import` : « videz l'historique du presse-papiers (Win+V, Effacer tout) ».

### m6. Masquage du journal : le journal de NautilusTrader n'est pas masqué
- **Dit** : `README.md:535-536` : « Toute valeur secrète connue est masquée dans le journal ».
- **Vrai** : `logs.py:11` : « Le journal Rust de Nautilus (`self.log`) n'est pas du `logging` Python : il n'est pas masqué ». `REGISTRE.md:761` prévoyait de le dire au README (lot 8).
- **Correction** : ajouter « Le journal interne de NautilusTrader (`self.log` dans une stratégie) n'est pas masqué : n'y écrivez rien de secret. »

### m7. Jupiter : trois formulations inexactes
- **Clé d'API** :
  - Dit : `README.md:259-260` : la clé gratuite « lève la limite de 0,5 requête par seconde ».
  - Vrai : elle la porte à 1 requête par seconde (`venues/jupiter/http.py:29-30`, avertissement `venues/jupiter/__init__.py:67-72`).
- **Programmes** :
  - Dit : `README.md:267` : « aucun transfert hors du wallet ».
  - Vrai : aucun virement direct de jeton signé par le wallet n'est accepté. La sortie de SOL est bornée au montant, plus 0,01 SOL de frais (`solana_tx.py:1-22`, l. 57-58). Le risque d'un programme connu qui débite plus que prévu reste ouvert (`solana_tx.py:21-22`).
- **Envoi et exécution** :
  - Dit : `README.md:271-272` : « Une seule resoumission en cas d'échec d'envoi ; une exécution est comptée aux montants cotés ».
  - Vrai : la resoumission n'a lieu que sur une issue **ambiguë** (réseau, 5xx). Un échec certain est un rejet. Le fill est compté aux **montants réels** `totalInputAmount` et `totalOutputAmount`, et aux montants cotés seulement s'ils manquent (`jupiter/execution.py:16-21`, l. 426-434, 499-505 ; O-053, `REGISTRE.md:666`).
- **Correction** : reformuler ces trois points.

### m8. Paires Jupiter : la cotation doit être en dollars
- **Dit** : `README.md:257-258` : tout jeton se déclare sous `tokens:`.
- **Vrai** : une paire cotée hors USD, USDC ou USDT (par exemple `BONK/SOL`) n'a pas de valeur en USD. Tout ordre y est refusé, `NO_USD_PRICE` (`strategies/base.py:669-670`, `risk.py:139-140`).
- **Correction** : « cotez vos paires en USDC ou USDT (par exemple `BONK/USDC`) ».

### m9. Jupiter Prediction : minimum de 5 USD et nom des instruments
- **Vrai** :
  - un achat engage au moins 5 USD (`rules.py:22`, l. 119-128) ;
  - les instruments s'écrivent `<marketId>-YES.JUPPRED` et `<marketId>-NO.JUPPRED` (`jupiter_predict/instruments.py:16-24`) ;
  - `threshold` (`README.md:134`, « marchés de prédiction ») achète 1 contrat par défaut (`threshold.py:14`). C'est refusé sur Jupiter Prediction (moins de 5 USD), et souvent sur Polymarket (minimum de l'instrument).
- **Correction** : ajouter ces trois faits dans la section Jupiter Prediction (l. 279-290) et près du tableau des stratégies.

### m10. L'extrait Polymarket n'a pas de `funder`
- **Dit** : `README.md:309-315` : `signature_type: deposit`, sans `funder`.
- **Vrai** : en live, `deposit`, `proxy` et `safe` exigent `funder`. Sinon la plateforme est exclue (`venues/polymarket/__init__.py:84-100`, appelé l. 136).
- **Correction** : ajouter `funder: "0x…"   # donné par polymarket setup`.

### m11. Kalshi : ticker d'exemple expiré, clés de démo à part
- **Ticker** : `KXBTCD-25DEC31-T100000` (`README.md:343`) désigne le 31 décembre 2025, marché réglé à la date du jour (3 décembre 2026). Le bot répondra « instrument déclaré introuvable » (`base.py:715-725`).
  - Correction : `markets: ["<ticker donné par markets kalshi>"]`.
- **Clés de démo** : à préciser si c'est confirmé. Les clés de la démo Kalshi se créent sur le site de démo, distinct de la production : une clé de production ne marche pas en démo.

### m12. Webhook : codes de réponse incomplets
- **Dit** : `README.md:405-411` : 200, 401, 413, 503 seulement.
- **Vrai** : le récepteur rend aussi (`signals/webhook.py:103-139`, l. 240-268) :
  - 400 (JSON illisible, ou pas un objet) ;
  - 422 (`action`, ou `instrument`/`symbol`, absent ou vide) ;
  - 411 (sans `Content-Length`) ;
  - 408 (corps incomplet) ;
  - 404 et 405 (autre chemin, autre méthode).
  Les codes 400 et 422 sont les plus probables pour un message TradingView mal écrit.
- **Point non vérifié** : le récepteur exige `Content-Length`. Si un tunnel transmet le corps en `chunked`, chaque alerte reçoit 411. À contrôler au premier essai (GESTES_PROD F).
- **Correction** : lister 400 et 422, et ajouter « 411 : votre tunnel n'envoie pas la longueur du corps ».

### m13. TradingView : prérequis et tunnel
- **Dit** : `README.md:386-390` : il faut un tunnel HTTPS, rien de plus.
- **Manque** :
  - à vérifier sur la doc de TradingView du moment : les webhooks y sont réservés aux abonnements payants et exigent la double authentification ;
  - un tunnel rapide `cloudflared tunnel --url http://127.0.0.1:8787` change d'adresse à chaque lancement : l'URL de l'alerte est alors à refaire.
- **Formulation** : `README.md:405` « Le bot répond tout de suite, sans jamais passer d'ordre lui-même » est déroutant. Proposition : « Le récepteur répond tout de suite ; c'est ensuite la stratégie qui décide de passer un ordre. »

### m14. Recherche : « il suffit » de brancher un autre moteur, mais rien n'est prévu pour
- **Dit** : `README.md:452-453` : « il suffit d'écrire une classe à trois méthodes ».
- **Vrai** : le nœud câble `FirecrawlProvider` en dur (`node.py:317-321`). Aucun réglage ne permet d'en choisir un autre : il faut modifier le code.
- **Détail** : `README.md:444` parle d'un résultat « indisponible ». En fait, `result.ok` vaut `False` et `result.error` commence par « Firecrawl indisponible… » (`research/firecrawl.py:83-88`). Il n'y a pas de champ `status` comme pour l'analyse technique.
- **Correction** : « un autre moteur demande une petite modification du code (`node.py`) », et « `result.ok` vaut False ».

### m15. Premier lancement : deux formulations trop larges
- **`config check`** :
  - Dit : `README.md:73` : il « dit ce qui manque ».
  - Vrai : il valide le schéma et les paramètres de stratégie. Il ne regarde ni les clés, ni le lien entre la stratégie et les plateformes (voir M6), ni le wallet. C'est le rôle de `doctor` (lot 7b).
  - Correction : « valide le fichier et dit ce qui est invalide ».
- **Données réelles** :
  - Dit : `README.md:77` : données réelles pour Jupiter, Polymarket et Kalshi.
  - Vrai : Jupiter Prediction aussi.
  - Correction : l'ajouter.

### m16. Différences entre papier et live : liste incomplète
- **Dit** : `README.md:570-577`.
- **Vrai** : `REGISTRE.md:1111` (« Le README le reprendra ») et `preuves/lot5/review_lot5.md:177-185` citent aussi :
  - la grille de prix Kalshi : en papier, un prix hors grille est rempli, en live il est refusé ;
  - le statut du marché (fermé, inactif), non contrôlé en papier ;
  - le netting OUI/NON.
- **Correction** : ajouter ces trois lignes.

### m17. Perte du jour : jour UTC, limite atteinte à l'égalité, instruments en dollars seulement
- **Dit** : `README.md:109-110` : perte du jour « au-delà de laquelle les achats sont refusés ».
- **Vrai** :
  - le jour est le jour **UTC** (`risk.py:185-189`, l. 225-226), soit un changement à 1 h ou 2 h, heure de Paris ou de Zurich ;
  - le refus vient dès que la perte **atteint** la limite (`pnl <= -max`, `risk.py:148`) ;
  - seuls les instruments cotés en USD, USDC, USDT ou pUSD comptent (`risk.py:193`).
- **Correction** : préciser ces trois points en une phrase.

### m18. Ce que veut dire `ok` dans un verdict
- **Dit** : `README.md:195-197`.
- **Vrai** : `ok` veut dire « accepté par les règles et les limites de BroTrading, puis envoyé ». Ce n'est ni exécuté ni accepté par la plateforme : un rejet arrive ensuite dans `on_order_rejected` (`base.py:564-609`).
- **Correction** : une demi-phrase. L'exemple maison s'en protège déjà par `pending`.

### m19. Matrice : le « pourquoi » de CA-11 n'a pas de colonne
- **Dit** : `README.md:546-554` : colonnes « Mode retenu » et « CLI ou MCP existants, écartés ».
- **Vrai** : CA-11 (`JOURNAL.md:70`) demande « le mode d'interaction retenu (API, CLI, MCP) et pourquoi ». Le pourquoi n'apparaît qu'en creux (« archivé », « pré-v1 », « aucune API publique »). `AUDIT_FONDATION.md` §9 a une colonne « Pourquoi ».
- **Correction** : ajouter une colonne « Pourquoi » courte (« API officielle documentée », « API d'abord ; un seul nœud avec le risque actif »…).

### m20. Langue et documentation d'usage
- **Formulations** :
  - `README.md:39` : « refuse par défaut les scripts non signés ». Par défaut (Restricted), Windows refuse **tous** les scripts. Proposition : « refuse par défaut d'exécuter les scripts PowerShell ».
  - `README.md:483` : « Il en manque un : le bot reste en papier » se lit comme un constat. Proposition : « S'il en manque un seul, le bot reste en papier et le dit ».
  - `README.md:294` : « Accueil, une fois » : préférer « Mise en route (une fois) ».
  - `README.md:543` : « La consigne était… » renvoie à la consigne interne du chantier. Proposition : « BroTrading préfère l'API, puis la CLI, puis le MCP en dernier recours ».
- **Jargon à définir une fois** : « PnL » (l. 60 : « profits et pertes »), et IOC/GTC/FOK (l. 357-358).
- **Commandes non documentées** : `brotrading secret forget <nom>` (`cli.py:448-450`), utile pour tout retirer. La mise à jour (`git pull`, puis relancer `install.ps1`) n'est pas dite non plus. Il faudrait aussi dire de créer le dossier `strategies\`, absent du dépôt (l. 151).

---

## Vérifié et juste (une ligne par point)

1. Les commandes citées existent, avec les options dites : `--version` ; `init` ; `config check` ; `run --strategy`, `--live`, `--duration` ; `strategies list` ; `wallet import --solana` et `--evm`, `wallet show`, `wallet forget` ; `secret set`, `secret list` ; `markets` (4 plateformes) ; `polymarket setup --signature-type`, `--funder` ; `kill --flatten` ; `unkill` (`cli.py:372-459`, `--help` lancés).
2. `doctor`, `doctor --deep`, `probe kalshi` et `probe polymarket` sont absents du code, comme attendu. Le texte du README (l. 455-479) est conforme à D-033 §« Doctor et sondes » et à l'en-tête gelé de `tests/acceptance/test_it16_doctor.py:1-24`.
3. Les noms de secrets cités sont tous dans `KNOWN_SECRETS` (`secrets.py:32-36`). `secret set` refuse les clés du wallet et renvoie vers `wallet import` (`cli.py:224-228`).
4. Les clés de config et leurs défauts correspondent à `config.py` et `EXAMPLE_YAML` :
   - `risk` : 10, 25, 3, 100, `["*"]` ;
   - `fake.interval_ms` 500 ; `paper.starting_balance_usd` 1000 ;
   - webhook : 127.0.0.1:8787 ;
   - `ta` : BINANCE, crypto, 1h, 5, 60 ;
   - `research` : localhost:3002, 30, 2 ;
   - Kalshi : `environment: demo`, `private_key_path` ;
   - Jupiter : `tokens`, `extra_programs`, `rpc_url` public ;
   - Polymarket : `signature_type: deposit`.
5. `init` écrit une config papier, FAKE et `demo`, et `config check` la valide (lancé dans le scratchpad).
6. L'exemple de stratégie maison utilise l'API réelle (`BroParams`, `BroStrategy`, `name`, `description`, `Params`, `watch`, `last_price`, `pending`, `position`, `take_usd(...).ok`, `take`). La liste des aides et des crochets correspond à `strategies/base.py`, avec les mises en garde sur `self.clock.set_timer` et sur `Strategy.submit_order` en direct.
7. Le tableau des stratégies intégrées correspond aux descriptions des quatre modules `strategies/builtin/`. Un paramètre inconnu est bien refusé (`extra="forbid"`).
8. Live : les trois consentements (`mode: live`, `--live`, saisie de `LIVE` ou `BROTRADING_I_UNDERSTAND_LIVE=yes`), le repli en papier avec avertissement et la bannière correspondent à `modes.py:32-58`, `cli.py:325-348` et `node.py:260-266`.
9. Kill switch : plus aucun nouvel ordre, ordres ouverts annulés, le bot continue, relu chaque seconde. La liquidation se fait par tranches de 0,95 × plafond, avec abandon en CRITICAL après 3 refus de suite. Les ventes réductrices restent permises (`base.py:69-75`, l. 789-881 ; `risk.py:130-153`).
10. Pose automatique après `max_strategy_errors` erreurs, et suspension de la stratégie (`base.py:923-945`).
11. Webhook, conforme à D-033 (`signals/webhook.py`, `node.py:92-131`) :
    - route `POST /webhook/tradingview`, port 8787 ;
    - secret d'au moins 16 caractères dans le champ `secret`, comparé par `hmac.compare_digest` ;
    - codes 413 (au-delà de 64 Kio), 401, 503 et 200 ;
    - `symbol` accepté à la place d'`instrument`, `strategy` ciblée avec une ligne au journal ;
    - ni secret ni corps au journal ;
    - webhook non démarré sans secret, ou avec un secret trop court, et le bot tourne ;
    - avertissement si l'hôte n'est pas local.
12. Analyse technique, conforme à `signals/ta.py` : `latest` n'attend jamais, statuts « ok », « en attente » et « indisponible » avec `reason`, champs `recommendation`, `summary` et `indicators`, forme `BOURSE:SYMBOLE`, paramètre `interval`, réglages de config.
13. Firecrawl, conforme à `research/` : URL par défaut, `search` et `scrape` qui rendent un identifiant, `on_research` avec `ok`, `data` et `error`, clé `firecrawl_api_key` facultative.
14. Jupiter :
    - SOL, USDC et USDT intégrés ;
    - transaction inspectée avant signature, programmes connus seulement (plus `extra_programs`) ;
    - trace `inflight/` ;
    - soldes relus après chaque exécution (`jupiter/execution.py:434`) ;
    - `solana_rpc_url` en secret.
15. Polymarket, conforme à `polymarket/setup.py` et `rules.py` :
    - accueil : « oui », identifiants L2 créés ou retrouvés puis rangés, extrait de config, ni déploiement ni approbation ;
    - une relance retrouve la clé (`REGISTRE.md:1059`) ;
    - ordres à cours limité, prix exacts sur la grille, taille minimale, 1 pUSD pour un achat immédiat, position longue seulement ;
    - variables `POLYMARKET_*` retirées ; 403 = région.
16. Kalshi, conforme à `kalshi/__init__.py`, `rules.py` et `kalshi/execution.py:219-236` :
    - instruments `<ticker>-YES.KALSHI` et `-NO.KALSHI` ;
    - PEM par fichier ou par variable, `\n` littéraux acceptés ;
    - démo par défaut, production en live seulement ;
    - `take` en IOC, `limit` en GTC par défaut ;
    - position longue, côté opposé refusé ;
    - ordre au repos laissé par une session précédente signalé, jamais touché ;
    - le papier lit la production.
17. Frais : nuls en papier pour Jupiter, Jupiter Prediction et Kalshi ; simulés pour Polymarket (`PolymarketFeeModel`).
18. Le filet de NautilusTrader (`max_notional_per_order`) ne couvre que les instruments déclarés (`node.py:150-158`).
19. Un seul bot live par wallet (`node.py:276-283`, verrou dans `%TEMP%`).
20. Chemins Windows (`paths.py`, `logs.py`, `secrets.py`) :
    - `%LOCALAPPDATA%\BroTrading` et `BROTRADING_HOME` ;
    - `logs\brotrading.log` (rotation 5 × 5 Mo) ;
    - coffre = Gestionnaire d'identification (keyring) ;
    - PEM trop long pour le coffre (limite de 1 200 caractères).
21. `uv.lock` a une roue `win_amd64` pour chaque paquet binaire (`nautilus_trader-2.0.0rc10-cp313-cp313-win_amd64.whl`, etc.). `keyring` y tire `pywin32-ctypes` sous win32. `.python-version` vaut 3.13.
22. `install.ps1` est du PowerShell 5.1 correct :
    - `$PSScriptRoot`, `Split-Path`, `Get-Command`, `[Environment]` ;
    - idempotent : uv sauté s'il est présent, `uv python install` et `uv sync` rejouables ;
    - aucune clé demandée, installeur officiel d'Astral (`irm … | iex`, la commande de leur doc) ;
    - fins de ligne LF acceptées par PowerShell.
23. Matrice : cohérente avec `AUDIT_FONDATION.md` §9. La CLI `jup` et le MCP `mcp.jup.ag` sont cités. Le lien vers l'audit et `docs/PLANNING.md` existent, et les 15 ancres du sommaire résolvent (vérifié).
24. Sécurité :
    - aucun secret en clair dans les exemples ;
    - saisie masquée (`getpass`, `cli.py:116-119`) ;
    - `wallet show` sans clé ;
    - `config check` et `run` refusent une valeur qui ressemble à un secret (`config.py:471-478`) ;
    - compte Phantom dédié et petites sommes conseillés (l. 216-217 et 507).
25. Langue : français correct dans l'ensemble, ton clair, phrases courtes, typographie française (espaces avant « : », guillemets « »).

---

## Oracle

Commande : `BROTRADING_KEYRING=memory .venv/bin/python -m pytest tests/acceptance/test_it17_docs.py -q -p no:cacheprovider`. Lancée seule, après attente de la fin des autres pytest.

Résultat (05:49:50 à 05:49:55) : **1 échec, 24 réussites en 5,00 s**. Le seul échec est celui attendu : `test_every_documented_command_exists` (`tests/acceptance/test_it17_docs.py:155`), sur `brotrading doctor`, qui n'existe pas encore (« choix invalide: 'doctor' »). C'est conforme à ce qu'annonce le brief : lot 7b en cours. L'oracle ne voit aucun des constats ci-dessus : ils portent sur le sens et la justesse du texte, pas sur la présence des sections et des commandes.

**Point de méthode à signaler.** La commande d'attente du brief, `until ! ps aux | grep -q "[p]ytest"`, se bloque elle-même quand on l'enchaîne à `python -m pytest …` dans le même `bash -c`. La ligne de commande du shell parent contient alors « pytest », et `grep` la trouve à chaque tour. On attend ainsi jusqu'au `timeout 3600`, en bloquant au passage les autres attentes du même genre.
- Mon premier lancement s'est bloqué ainsi. Je l'ai arrêté.
- Une autre attente, celle de `test_it16_doctor.py` (sortie vers `scratchpad/rouge_run.txt`), était dans le même cas au moment du constat.
- Remède employé : `pgrep -f '^[^ ]*python[^ ]* .*pytest'`. Le motif est ancré sur l'interpréteur Python, et ne reconnaît donc pas le shell qui le lance.
