# Relecture indépendante des correctifs du lot 2 (commit 7fbd9c8)

## Verdict

**Conforme avec réserves.** B1 et B2 tiennent en papier. En revanche, les correctifs créent une régression sur le masquage des secrets, et la liquidation sous kill switch tourne en boucle sans fin sur Jupiter, seule plateforme live. Les oracles D-022 tuent 16 mutants des correctifs sur 28, mais un mutant qui laisse **augmenter un long sous kill switch** (M23) passe tous les tests. Les constats majeurs N1 à N5 sont à corriger avant toute course live.

## Méthode

- **Copie de travail.** J'ai extrait `git archive 7fbd9c8` dans `review-lot2-fix/base` (chemins complets en fin de rapport). Le code d'avant les correctifs (`c0453b0`) est dans `review-lot2-fix/avant`.
- **Lancement.** Plutôt que `uv run` dans la copie (qui aurait créé un venv neuf), j'utilise le venv du dépôt avec `PYTHONPATH=<copie>/src`, `BROTRADING_KEYRING=memory` et `set -o pipefail`. J'ai vérifié que l'import vient bien de la copie.
- **Témoin.** Sur la copie, la suite lot 2 + D-022 + D-020 (91 tests) est verte en 2 min 15 (`review-lot2-fix/base_suite.txt` : `91 passed`).
- **Marché.** FAKE en papier. Pour le live, la doublure HTTP hors ligne de Jupiter (fixture D-022, `rpc.doublure.test`), sans aucun appel réseau réel.
- **Ce que je n'ai pas fait.** Je n'ai rien écrit dans les fichiers suivis et n'ai fait aucun commit, `stash` ni `checkout`. Je n'ai pas lu JOURNAL, REGISTRE ni HANDOFF. Les fichiers du lot 4 non suivis sont hors périmètre.
- **Redémarrage.** Le conteneur a redémarré en cours de relecture. Le travail du scratchpad a survécu, et j'ai relancé les mutants après coup.
- **Dépôt en mouvement.** Pendant la relecture, l'auteur a avancé le dépôt : HEAD = 30871c8 (lot 4), avec `cli.py`, `config.py`, `rules.py`, etc. modifiés sans commit. Tous mes constats portent sur l'extraction de 7fbd9c8, que ces changements ne touchent pas.

## 1. Constats de la première relecture

| Constat | État | Preuve |
|---|---|---|
| **B1** vente limite « bradée » évaluée au prix limite | **Corrigé en partie** | *Aide :* `limvente` donne `ordre refusé (MAX_ORDER_USD) : … 4995.50 USD > plafond par ordre 10 USD` (`base.py:536-539`, valeur = max(limite, acheteur)). *Compte FAKE au comptant* (`fake.py:166`) : `direct` donne `CUMULATIVE_NOTIONAL_EXCEEDS_FREE_BALANCE: free=0.05 DEMO, notional=50 DEMO`. *Reste ouvert :* le filtre du moteur (`node.py:83-90`, non modifié) évalue toujours une vente limite au prix limite. Par le chemin direct (`Strategy.submit_order`, `modify_order`), on peut donc vendre en un seul ordre tout ce qu'on détient, au-delà du plafond (voir N9). Le cas binaire (1−p) n'est pas traité (lot 6). |
| **B2** ordres en vol ignorés, `tv_signal` vend deux fois | **Corrigé** | `reduit` donne `SELL n°0 : ok`, puis `n°1..3 : KILL_SWITCH`, position finale 0.0. `tvdouble` et `tvdoublekill` donnent une seule `MARKET SELL`, position finale 0.0. `pending()` convertit bien un ordre en monnaie de cotation en vol (sonde : `qty=9.00 quote=True` donne `pending BUY=0.0899`). |
| **M1** second kill `--flatten` ignoré | **Corrigé en papier, ouvert en live** | `surkill` donne `kill switch : liquidation demandée`, puis `ordre rempli : SELL 0.050`, puis `liquidation terminée`. En live Jupiter, en revanche, la liquidation ne passe jamais (N1). |
| **M2** crochet hérité d'un mixin | **Corrigé** | `mixee` donne `fill vu par le mixin : BUY` puis `SELL`, PnL réalisé −0.001, kill appliqué, 0 ordre ouvert. Restent quelques formes de crochets non encadrées (N8). |
| **M3** positions non gardées | **Corrigé en partie** | En live, la position survit (`live/l1` : `positions.json` = 0.013293334, `ESSAI position reprise : 0.013293334`). Mais il n'y a aucun rapprochement avec Nautilus ou le wallet. Un fichier corrompu est réécrit en silence (N6), et les sémantiques du « PnL du jour » et du partage papier/live posent problème (N4, N5). Le script `pnl_cases.py` de la relecture donne toujours 0 après redémarrage, mais il utilise `DailyPnl(base)` sans `keep_positions` : c'est le comportement voulu en papier. |
| **M4** `reduce_only` cru sur parole | **Corrigé** | `reduit` donne `BUY reduce_only sous kill : KILL_SWITCH` (`base.py:492-493`). |
| **M5** oracles trop faibles (6 mutants) | **Corrigé en partie** | D-022 tue 16 des 28 mutants des correctifs (section 4). Les 6 mutants de la première relecture sont visés, d'après la lecture des tests, par `test_reducing_orders…`, `test_daily_pnl_counts_unrealized_loss`, `test_fills_feed_the_daily_loss…`, `test_secrets_are_masked…` et `test_one_error…` (deux d'entre eux) ; je ne les ai pas rejoués tels quels. Mais 12 survivent, dont **M23** (achat sous kill avec une position longue : ACCEPTÉ), **M11** et **M06**. |
| **m1** exceptions hors des crochets encadrés | **Corrigé en partie** | *Ce qui tient :* `horscadre` donne `erreur de stratégie dans on_order_event (1/3)` … kill. *Reste ouvert :* les minuteries maison (`minuterie` : 6 tracebacks, `erreurs comptées=0 kill=False`) et la réentrance (N3). |
| **m2** secrets hors du journal | **Corrigé en partie, avec régression** | *Ce qui tient :* `fuite` donne écran 1 (`self.log` de Nautilus, documenté `logs.py:7`), `brotrading.log` 0, KILL 0. *Régression :* `logging.basicConfig()` dans une stratégie fait sortir la clé en clair (N2). La réentrance aussi (N3). |
| **m3** aides qui lèvent | **Corrigé** | Test D-022 vert. `buy(0.0001)`, `nan`, `inf` et un prix `nan` donnent `ORDER_SHAPE`, sans kill. |
| **m4** règles trop permissives | **Corrigé** | `rules.py:42-45`, test paramétré vert. Le mutant M24 est tué. |
| **m5** `brotrading secret set` inexistant | **Corrigé** (par le lot 3, 8446da4, pas par 7fbd9c8) | `cli.py:422`. |
| **m6** `--duration` 0/NaN, SIGTERM | **Corrigé en partie** | `_duration` (`cli.py:274`) est correct. SIGTERM après ~0,4 s : `rc=0`, `on_stop`, « arrêt propre ». Mais SIGTERM dans les ~0,3 premières secondes, ou SIGHUP, tue sans arrêt propre (N10). Pour Windows, voir la section 5. |
| **m7** FAKE sur marge | **Corrigé** | `fake.py:166`, `AccountType.CASH`. Le mutant M03 est tué. |
| **m8** chemin direct à documenter | **Ouvert** | `README.md` ne contient qu'un titre. |
| **m9** `PermissionError` de `kill`/`unkill`/PnL | **Corrigé** | `cli.py:286-317`, `risk.py:240-245`. Tests D-022 verts. |
| **m10** codes hors contrat, refus non espacés | **Corrigé** pour l'espacement (`base.py:318-329`, mutant M20 tué). Les codes `UNKNOWN_INSTRUMENT` et `STOPPING` restent hors D-017 (non vérifié dans le contrat). | |
| **D-020** (mutants de la relecture) | **5 sur 6 tués** | Rejoués contre D-022 : CI jamais lancée, variable valant `--live`, verrou wallet retiré, écho du tableau, écho de l'URL : tous tués. **D4** (« toute erreur de `flock` vue comme *tourne déjà* », `lock.py:52`) survit, car le test passe par l'échec d'`open()` sur un dossier, jamais par la branche `flock`. |

## 2. Nouveaux constats

### Bloquants

Aucun.

### Majeurs

**N1 — En live Jupiter, la liquidation sous kill switch ne liquide jamais : un ordre rejeté par seconde, sans fin.**
- **Défaut.** `_bro_flatten_step` (`base.py:667-698`) est relancé à chaque tour de surveillance (`base.py:648-649`) tant qu'une position reste au registre. Or l'adaptateur Jupiter du lot 3 rejette tout ordre quand le fichier KILL existe, y compris ceux qui réduisent l'exposition (`venues/jupiter/execution.py:234-236`). La boucle n'a aucune sortie en cas de rejet systématique.
- **Preuve** (doublure hors ligne, `live/l1`). `achat_unique` donne `ordre rempli : BUY 0.013293334 SOL/USDC.JUPITER`. Puis `brotrading kill --flatten` affiche « il liquide aussi ses positions ». Puis la course `rien` donne :
  ```
  01:05:47 INFO     ordre envoyé : MARKET SELL 0.013293334 SOL/USDC.JUPITER (1.99 USD)
  01:05:47 WARNING  ordre O-…-1 rejeté par la plateforme : kill switch posé
  … (un envoi et un rejet par seconde, 7 en 7 s)
  01:05:54 WARNING  ESSAI position finale : 0.013293334
  ```
- **Scénario concret.** L'opérateur voit le marché s'effondrer et lance `brotrading kill --flatten`. La commande lui promet la liquidation (`cli.py:298`), mais rien n'est vendu. Le bot crée 3 600 ordres rejetés par heure, et deux WARN par seconde dans le journal. Les ventes « qui réduisent l'exposition » d'une stratégie (`tv_signal close` sous kill) sont rejetées de la même façon : la règle D-017, qui laisse passer sous kill un ordre qui réduit l'exposition, ne tient pas sur Jupiter.
- **Correction proposée.**
  - Faire porter au kill un état « liquidation autorisée » (champ `flatten` du fichier) et le lire dans l'adaptateur : laisser passer un ordre SELL qui réduit l'exposition quand `flatten` vaut vrai.
  - Ou bien passer par un chemin d'ordre marqué « liquidation » que l'adaptateur reconnaît.
  - Dans tous les cas, limiter les tentatives (par exemple 3 rejets de suite), puis écrire un CRITICAL « liquidation impossible : <raison> » et s'arrêter.
  - Ajouter un oracle live (doublure) pour `kill --flatten`.

**N2 — Régression : un `logging.basicConfig()` dans une stratégie (ou une bibliothèque) affiche tout le journal BroTrading en clair, secrets compris, et en double.**
- **Défaut.** `setup_logging` branche désormais ses sorties sur le logger racine et met `brotrading.propagate = True` (`logs.py:75-108`). Il ne retire que ses propres handlers (`logs.py:80`). Or la stratégie est importée par `prepare()` (`cli.py:334`) avant `setup_logging` (`node.py:144`). Un `basicConfig()` lancé à l'import pose donc sur la racine un handler stderr, sans `SecretFilter`, qui passe avant ceux de BroTrading. Avant les correctifs, `propagate=False` isolait le journal `brotrading` de ce handler.
- **Preuve** (`cases/basiccfg.py`, 2 s) :
  ```
  [7fbd9c8]  clé en clair à l'écran : 8 ligne(s) ; fichier : 0 ; lignes BASIC : 14
  BASIC brotrading.strategy erreur de stratégie dans on_quote (1/3) : RuntimeError: appel refusé avec la clé <CLE>
  2026-12-03 … CRITICAL kill switch posé (… la clé ***) …
  [avant c0453b0]  clé en clair à l'écran : 0 ; lignes BASIC : 0
  ```
- **Scénario concret.** Un utilisateur copie un script de trading qui commence par `logging.basicConfig(level=logging.INFO)`. Sa clé Jupiter (ou un message d'erreur qui la contient) part en clair dans la console, puis dans le journal systemd ou un fichier de redirection. Toutes les lignes sont doublées.
- **Correction proposée.** Masquer à la création de l'enregistrement plutôt qu'au handler :
  - avec `logging.setLogRecordFactory`, qui masque `msg`, `args` et `exc_text` ;
  - ou en ajoutant `SecretFilter` à **tous** les handlers de la racine présents après `setup_logging` (et en retirant ceux qui ne sont pas à BroTrading) ;
  - ou en revenant à `propagate=False` sur `brotrading`, avec un handler racine distinct pour les tiers.
- **Oracle à ajouter :** une stratégie qui appelle `basicConfig` à l'import.

**N3 — Réentrance d'un crochet : le code de la stratégie tourne alors qu'elle est suspendue, son exception sort du cadre, et Nautilus l'affiche en clair.**
- **Défaut.** `_wrap` (`base.py:107-109`) prend tout rappel d'un crochet déjà actif pour un appel `super()`, et appelle alors `fn` sans `try`, sans pré-travail et sans contrôle de suspension. Or, quand `on_order_event` lève pour la N-ième fois, `_bro_strategy_error` (dans le `except` du cadre) appelle `_bro_cancel_all()` (`base.py:729`). Nautilus envoie alors `OrderPendingCancel` de façon synchrone à `on_order_event`, qui est toujours actif. Depuis que tous les crochets `on_*` sont encadrés (O-069), `on_order_event` et `on_event` sont concernés.
- **Preuve** (`cases/reentre.py`, `max_strategy_errors: 1`) :
  ```
  ERROR    erreur de stratégie dans on_order_event (1/1) : RuntimeError: appel refusé avec la clé ***
  CRITICAL kill switch posé (…) : stratégie suspendue, ordres ouverts annulés
  WARNING  ESSAI on_order_event OrderPendingCancel ; suspendue=True
  [ERROR] BROTRADING-001.reentre-001: Python on_order_event failed:
    File ".../base.py", line 109, in hook
  RuntimeError: appel refusé avec la clé <CLE>            (2 lignes en clair à l'écran)
  ```
  `horscadre` (le cas de la première relecture) montre la même trace (`base.py:109`) à sa 3e erreur.
- **Scénario concret.** Une stratégie a un bug dans `on_order_event`. À la 3e erreur, BroTrading la suspend, mais le crochet repart aussitôt sur l'événement d'annulation. Le bug relève, l'exception remonte hors de `_bro_strategy_error`, et Nautilus l'affiche sans masque.
- **Effet probable, que je n'ai pas pu montrer.** La boucle d'annulation de `_bro_cancel_all` (`base.py:704-705`) est interrompue au premier instrument. Les ordres ouverts sur les autres instruments restent posés, et le kill ne les reprendra pas, puisque `_bro_kill_applied` vaut déjà vrai. FAKE n'a qu'un instrument, d'où l'impossibilité de le montrer.
- **Correction proposée.**
  - Distinguer `super()` de la réentrance : marquer l'appel `super()` par la classe propriétaire de `fn` (une pile de couples (crochet, classe)), et non par le seul nom du crochet.
  - Ou bien, en réentrance, garder le contrôle de suspension et le `try`/`except`.
  - Faire les annulations de `_bro_strategy_error` hors du `except`, par exemple différées via `clock.set_time_alert`.

**N4 — « PnL du jour » avec des positions gardées : les gains latents d'hier masquent la perte du jour (échec ouvert), et une perte latente d'hier bloque tous les jours suivants.**
- **Défaut.** Le latent est calculé depuis le coût moyen d'achat (`risk.py:286-296`), pas depuis le prix d'ouverture du jour. `_roll` (`risk.py:247-250`) ne remet à zéro que le réalisé. Avec `keep_positions` (O-066), ce latent « multi-jours » survit maintenant aux redémarrages.
- **Preuve** (`scripts/pnl_live.py`) :
  ```
  A. J+1, baisse de 70 USD dans la journée : today() = 30.0 -> achat de 5 USD : ACCEPTÉ
  B. J+1, prix inchangé à 70 : today() = -30.0 -> achat : DAILY_LOSS
  B. J+5, prix inchangé à 70 : today() = -30.0 -> achat : DAILY_LOSS
  ```
- **Scénarios.**
  - (A) 1 SOL acheté 100, monté à 200 la veille. Le jour même il perd 70, mais `max_daily_loss_usd: 25` ne se déclenche pas.
  - (B) Une position en perte latente de 30 bloque tout achat chaque jour, jusqu'à ce qu'elle soit vendue à perte.
- **Correction proposée.** Garder pour chaque position un « prix de référence du jour ». Au changement de jour UTC (et au chargement d'une position d'un autre jour), ce prix devient la dernière marque connue ; pour une position ouverte dans la journée, c'est le coût moyen. Alors : latent du jour = qté × (marque − prix de référence du jour), et réalisé du jour = qté vendue × (prix de vente − prix de référence du jour). Écrire cette définition dans D-017.

**N5 — Le papier et le live partagent le même réalisé du jour (`<données>/pnl/AAAA-MM-JJ.json`) : un gain en papier masque une perte en live.**
- **Défaut** (antérieur aux correctifs, mais réel depuis que le live existe). `data_dir()` ne dépend pas du mode (`paths.py:13`). `DailyPnl(base)` en papier et `DailyPnl(base, keep_positions=True)` en live lisent et écrivent le même fichier (`risk.py:185-195`, `node.py:201`).
- **Preuve** (`pnl_live.py`, cas C) : `live : perte réelle -110, today() = -10.0 -> achat : ACCEPTÉ`, et le dossier `pnl` contient un seul `2026-12-03.json`.
- **Scénario concret.** L'utilisateur fait une démo papier le matin (+100 « gagnés »), puis lance le live. Le live peut perdre 125 USD avant que `DAILY_LOSS` ne se déclenche. À l'inverse, une démo papier perdante bloque le live du jour.
- **Correction proposée.** Un fichier par mode (`pnl/paper/…`, `pnl/live/…`), ou bien un réalisé papier jamais écrit sur disque.

### Mineurs

**N6 — `positions.json` illisible : les positions sont oubliées, puis le fichier est écrasé en silence.**
- **Où :** `risk.py:204-208`, puis `_save` (`risk.py:233-239`).
- **Preuve** (`live/l1`, fichier tronqué) : `WARNING positions gardées illisibles (…) : Expecting ',' delimiter`. La stratégie voit 0 et **rachète** (`ordre rempli : BUY 0.013293334`), puis le fichier est réécrit avec la seule nouvelle position : l'ancienne n'est plus suivie.
- **Effet :** `DAILY_LOSS` ne voit plus le latent, et la liquidation ignore la position.
- **Cas voisin :** un `NaN` dans le fichier, accepté par `json.loads`, donne `today() = nan`, et l'achat est **ACCEPTÉ** (`pnl_live.py`, cas D).
- **Correction proposée :**
  - mettre le fichier de côté (`positions.json.corrompu-<date>`) ;
  - en live, poser le kill switch (sans liquidation) avec un CRITICAL qui demande un contrôle ;
  - refuser les valeurs non finies ;
  - à terme, rapprocher avec les soldes du wallet (`balances()`).

**N7 — Les minuteries maison et les autres rappels ne sont toujours pas encadrés (reste de m1).**
- **Preuve :** `cases/minuterie.py` (`clock.set_timer(..., callback=self._tic)`) donne 6 tracebacks Nautilus avec la clé en clair, `erreurs comptées=0 kill=False`.
- **Correction proposée :** encadrer `self.clock.set_timer` et `set_time_alert` (enrober le rappel), ou au moins l'écrire noir sur blanc dans la doc des stratégies.

**N8 — Crochets non encadrés selon leur forme.**
- `scripts/crochets.py` donne `encadré : False` dans quatre cas :
  - un crochet décoré par un objet appelable ou par `lru_cache` (`inspect.isfunction` est faux, `base.py:138`) ;
  - une classe intermédiaire qui redéfinit `__init_subclass__` sans `super()` : ses filles ne sont pas encadrées ;
  - un crochet affecté après la création de la classe.
- Le coût de l'encadrement est négligeable : 184 ns par appel.
- **Correction proposée :** encadrer aussi les descripteurs appelables, et vérifier l'encadrement dans `BroStrategy.__init__` (`type(self)`) plutôt qu'au seul `__init_subclass__`.

**N9 — Le plafond par ordre ne tient pas pour une vente par le chemin direct.** Le filtre du moteur (`node.py:83-90`) évalue toujours une vente limite au prix limite. Au comptant, la vente reste bornée par ce qui est détenu (`direct` : vente de 50 refusée par le solde). Mais on peut vendre en **un** ordre une position accumulée au-delà de `max_order_usd`. *Correction proposée :* l'écrire dans la doc (m8) ou intercepter `modify_order` et `submit_order` par le chemin direct. **Preuve** (`cases/ventedirecte.py` : 4 achats de 0,09, puis vente limite de 0,36 à 0,01) : l'aide refuse (`ordre refusé (MAX_ORDER_USD) : … 36.01 USD > plafond par ordre 10 USD`), mais `Strategy.submit_order` passe le filtre du moteur et donne `ordre rempli : SELL 0.360 DEMO/USD.FAKE à 100.03`, soit environ 36 USD en un seul ordre pour un plafond de 10.

**N10 — Arrêt POSIX incomplet.**
- Le gestionnaire SIGTERM n'est posé qu'après la construction du nœud (`node.py:122`). Un SIGTERM à 0,15 s ou 0,3 s donne `rc=143`, sans aucune ligne de journal (il n'y a encore aucun ordre).
- SIGHUP (terminal fermé, SSH coupé) donne `rc=129`, sans `on_stop` ni « arrêt propre ».
- Un second SIGTERM juste après le premier donne `rc=143` après « arrêt propre » (fenêtre entre la fermeture de la boucle et la sortie).
- **Correction proposée :** traiter aussi SIGHUP, et poser les gestionnaires dès `run_node`.

**N11 — Arrondi vers zéro : un reliquat reste après un « close » de `tv_signal`.** `_bro_quantity` arrondit maintenant vers zéro (`_floor`, `base.py:164-167`), là où `make_qty` arrondissait au plus proche. `tv_signal` calcule `position − pending` (`tv_signal.py:41`) : avec 0,3 tenu et 0,1 en vol, il demande 0,19999999999999998, qui devient 0,199. Il reste alors 0,001 non vendu après un « close ». **Preuve** (`cases/poussiere.py`) : `position - en vol = 0.19999999999999998`, puis `MARKET SELL 0.199`, et `après close : position=0.101 ; en vol=0.1`. *Correction proposée :* arrondir `position − pending` à la précision de l'instrument (`round(x, 12)`, comme `on_fill`) avant d'arrondir vers zéro.

**N12 — Liquidation : limites de conception (pas de défaut visible en papier).**
- Une seule tranche par seconde et par instrument : 45 USD liquidés en environ 4 s (`tranches`), donc une position de 5 000 USD pour un plafond de 10 USD prendrait environ 9 minutes.
- Le calcul de la tranche ignore le `multiplier` de l'instrument (`base.py:691-692`). Avec un multiplicateur supérieur à 1, chaque tranche dépasse le plafond (`MAX_ORDER_USD`), et la boucle ne progresse plus.
- Sur une plateforme sans ordre au marché (Kalshi, lot 6), l'ordre limite au prix acheteur n'est jamais reprix : `pending` le couvre, et la liquidation reste bloquée si le marché s'éloigne.
- Un short à couvrir sur une plateforme où l'achat se fait en monnaie de cotation n'est jamais vu comme « réduisant » (`base.py:549-550`). La boucle tourne alors sans fin, mais c'est inatteignable aujourd'hui (les comptes sont au comptant).

## 3. Points demandés, vérifiés et qui tiennent

- **Liquidation par tranches (papier).**
  - `tranches` : 0,45 DEMO vendus en cinq ordres de 0,095 (puis 0,07), chacun sous 10 USD, sans doublon. Les ordres en vol sont comptés : deux ordres partent dans le même tour (deux appels de `_bro_flatten_step`), sans dépasser la position. Puis `liquidation terminée`, position 0, solde DEMO 0.
  - Poussière : ignorée par le seuil `_floor(...) <= 0`.
  - `positions` arrondies à 12 décimales par `on_fill` : la poussière de flottants est absorbée.
- **Instrument sans cotation.**
  - En papier, ce cas est inatteignable : le moteur refuse l'achat (`MARKET_PRICE_UNAVAILABLE`, `sanscote`).
  - En live, la liquidation au démarrage appelle `watch`, puis vend au tour suivant (`live/l1`, ordre envoyé 1 s après) ; elle est ensuite bloquée par N1.
- **Encadrement automatique.** Pas de double encadrement : le drapeau `_bro_wrapped`, la résolution par la chaîne d'héritage et l'appel `super()` fonctionnent (M2, mutant M13 tué). Surcoût de 184 ns par appel.
- **Ordres en monnaie de cotation et ordres partiels dans `pending`.**
  - La conversion est correcte en vol. Après remplissage, Nautilus convertit l'ordre en base (`qty=0.090 quote=False`).
  - Le calcul par `leaves_qty` est juste pour un ordre partiellement rempli : la position au registre compte la partie remplie, et `pending` le reste. Je ne l'ai pas montré en course, car FAKE remplit toujours en entier.
- **Écritures concurrentes de `positions.json`.** Aucune dans les faits : il y a un seul nœud par dossier (verrou d'instance), un seul bot live par wallet, et les écritures se font sur la boucle d'événements. L'écriture est atomique (`tmp` + `os.replace`), mais sans `fsync`.

## 4. Mutants des correctifs

Script : `review-lot2-fix/scripts/mutants.py` (remplacement exact, une seule occurrence vérifiée). Chaque mutant est passé contre la suite lot 2 complète, soit D-022, IT-04, IT-05, IT-06 et D-020 (91 tests) ; la sortie est dans `review-lot2-fix/mut/<nom>/pytest.txt`.

**Bilan : 16 tués, 12 survivants.** Chaque test qui tue un mutant correspond bien à sa mutation ; je n'ai vu aucun échec accidentel (le témoin passe 91 sur 91).

**Tués (16) :**
- M01 (vente évaluée au prix limite), M02 (`min` au lieu de `max`), M03 (FAKE sur marge) : tués par `test_limit_sell_is_valued_at_bid…` ;
- M04 (sans ordres en vol), M05 (`reduce_only` cru) : tués par `test_reducing_orders…` ;
- M08 (`tv_signal` sans `pending`) : tué par `test_tv_signal_does_not_sell_twice…` ;
- M09 (re-kill ignoré) : tué par `test_second_kill_with_flatten…` ;
- M13 (`__dict__` seul) : tué par `test_hooks_inherited_from_a_mixin…` ;
- M14 (crochets BroTrading seuls) : tué par `test_errors_in_any_strategy_hook…` ;
- M15 (fichier sans masque), M16 (KILL sans masque) : tués par `test_secrets_are_masked…` ;
- M17 (live sans positions gardées) : tué par `test_live_position_is_known_after_restart` ;
- M20 (refus non espacés) : tué par `test_helpers_return_a_verdict…` ;
- M24 (une taille suffit) : tué par 4 cas de `test_rules_refuse_sizes…` ;
- M25 (durée 0 permise) : tué par `test_run_refuses_a_duration…[0]` ;
- M26 (sans SIGTERM) : tué par `test_sigterm_stops_cleanly`.

**Survivants (12)**, classés par gravité de l'effet réel :

| Mutant | Mutation | Effet réel, prouvé ou déduit |
|---|---|---|
| **M23** `achat_reduit_un_long` | `covered = abs(held)` dans `_bro_reduces` (`base.py:552`), une erreur de signe plausible | **Prouvé** (`cases/achatsouskill.py`) : témoin `achat 0.04 sous kill avec 0.05 tenu : KILL_SWITCH`, position 0.05 ; mutant `… : ACCEPTÉ`, position 0.09. **Sous kill switch, on augmente un long.** C'est le critère 6 du contrat. Aucun oracle ne fait d'achat sous kill avec une position longue. |
| **M11** `liquidation_sans_tranches` | `chunk = left` (`base.py:692`) | **Prouvé** (`tranches` sur le mutant) : `ordre refusé (MAX_ORDER_USD) : … 45.01 USD > plafond`, en boucle, et `fin : position=0.45`. Une position au-delà du plafond n'est jamais liquidée. Les oracles ne liquident que 0,05 (5 USD). |
| **M06** `pending_compte_les_ordres_clos` | retrait du filtre `is_closed` (`base.py:244`) | **Prouvé en partie** (`cases/annule.py`, témoin) : un ordre annulé garde `leaves=0.050 closed=True`. Avec le mutant, cette quantité resterait comptée « en vol » pour toujours : sous kill, les ventes qui réduisent l'exposition, `tv_signal close` et la liquidation seraient bloqués après toute annulation. Aucun oracle n'annule un ordre avant de vendre. |
| **M10** `liquidation_au_demarrage_annoncee_seulement` | au démarrage, ne fait qu'écrire « liquidation… » | Le test D-022 ne vérifie que le mot « liquidation ». En papier, il n'y a jamais de position au démarrage ; en live Jupiter, N1 bloque de toute façon. La branche `_bro_before_start` n'est vérifiée nulle part. |
| **M19** `vente_sans_cotation_au_prix_limite` | une vente sans cotation est évaluée au prix limite | Rouvre B1 pendant la fenêtre où aucune cotation n'est arrivée. Inatteignable en papier, réel en live au démarrage avec une position gardée (déduit). |
| **M12** `liquidation_sans_watch` | pas de `watch` pour une position sans cotation | Liquidation bloquée sans fin en live si la stratégie ne suit pas l'instrument (déduit). Aucun oracle. |
| **M22** `sans_seuil_de_poussiere` | poussière sous le pas non ignorée | Boucle de liquidation sans fin sur une poussière (déduit). Rare, car `on_fill` arrondit à 12 décimales. |
| **M07** `pending_quantite_totale` | `quantity` au lieu de `leaves_qty` | Double compte d'un ordre partiellement rempli (déduit). FAKE ne fait pas de remplissage partiel. |
| **M28** `cotation_pending_non_convertie` | montant en USD compté comme quantité de base | Ne joue que pour couvrir un short avec un achat en monnaie de cotation, ce qui est inatteignable au comptant. Équivalent aujourd'hui. |
| **M18** `dernier_prix_non_relu` | la marque n'est pas relue au redémarrage | Latent nul jusqu'à la première cotation après un redémarrage en live. `DAILY_LOSS` est aveugle quelques secondes. |
| **M21** `engage_non_protege` | `engage` du kill sans `try` dans `_bro_strategy_error` | Un disque en lecture seule fait sortir l'`OSError` du cadre ; la suspension reste posée en mémoire. Faible. |
| **M27** `cycle_de_vie_bloque_si_suspendue` | seul `on_stop` reste permis une fois suspendue | `on_save`, `on_dispose`, etc. sont sautés une fois suspendue. Aucun effet visible en papier. |

**Oracles à ajouter en priorité :**
- achat sous kill avec une position longue (M23) ;
- liquidation d'une position supérieure au plafond (M11) ;
- vente sous kill après une vente annulée (M06) ;
- liquidation au démarrage avec une position gardée en live (M10), qui demande d'abord de corriger N1.

**Mutants D-020** de la première relecture, rejoués sur 7fbd9c8 contre les tests D-022 qui les visent (`scripts/mutants_d020_sur_fix.py`) : 5 tués, **D4** (`lock.py:52`, toute erreur de `flock` vue comme « tourne déjà ») survit.

## 5. Ce que je n'ai pas pu vérifier

- **Windows.**
  - SIGBREAK (Ctrl+Pause), et surtout la fermeture de la console. Le CRT de Windows envoie aussi SIGBREAK pour `CTRL_CLOSE_EVENT`, mais Windows termine le processus dès que le gestionnaire C rend la main. Le gestionnaire Python (`node.py:110-115`) n'aurait donc probablement pas le temps de lancer l'arrêt propre. C'est un **doute**, non vérifié.
  - `os.replace` sur un `positions.json` ouvert ailleurs.
- **Interruption de `_bro_cancel_all` par la réentrance sur plusieurs instruments (N3).** FAKE n'a qu'un instrument.
- **Ordres partiellement remplis en course.** FAKE ne fait pas de remplissage partiel.
- **Respect de la liquidation par les futurs adaptateurs** (Kalshi, Polymarket, JUPPRED du lot 4, hors périmètre).
- **Comportement d'un vrai RPC ou de Jupiter.** Seule la doublure a été utilisée.
- **La CI GitHub, et `scripts/verify.py`** : je ne l'ai pas lancé, car il écrit dans `.ahhh/run`.
- **Contrat D-017 pour les codes `UNKNOWN_INSTRUMENT` et `STOPPING`** : je n'ai pas relu le contrat.

## Fichiers

Tout est sous `/tmp/claude-0/-home-user-BroTrading/165c273c-b234-5fbe-a4cc-375086c3cfe3/scratchpad/review-lot2-fix/` :
- `base/` : copie de 7fbd9c8 ;
- `avant/` : copie de c0453b0 ;
- `run_case.sh` : harnais papier ;
- `live/run_live.sh` : harnais live, contre la doublure ;
- `cases/` : `basiccfg.py`, `reentre.py`, `minuterie.py`, `tranches.py`, `sanscote.py`, `sonde_pending.py`, `ventedirecte.py`, `poussiere.py`, `achatsouskill.py`, `annule.py` ;
- `scripts/` : `pnl_live.py`, `crochets.py`, `mutants.py`, `run_mutant.sh`, `mutants_d020_sur_fix.py` ;
- sorties : `runs/<cas>/out.txt`, `live/l1/out_*.txt`, `mut/<mutant>/pytest.txt`, `base_suite.txt`.
