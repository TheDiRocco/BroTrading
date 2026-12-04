# Relecture isolée D-030 : tests changés par D-027

Relecteur neuf. J'ai relu les tests et les doublures, pas `src/`. Commits : `49ace89` (avant), `7d08e2d` (oracle), `88b6956` (renfort M1).
Empreintes vérifiées à `88b6956` : IT-10 `0e8b2fc3`, oracle `36b11358`, doublures `681a54f7` et `e5cb99d1`. Elles sont conformes au registre.
Les doublures gelées et le conftest sont inchangés entre `49ace89` et `88b6956` : le diff de `tests/` ne contient que les ajouts et les deux paramètres retirés d'IT-10.

## Verdict : aucun affaiblissement

Les deux cas retirés d'IT-10 sont remplacés par des cas qui exigent strictement plus. Le renfort M1 ne fait qu'ajouter une exigence. Je l'ai vu rouge sur l'ancien code et non vide sur le correctif.
Il reste un trou **majeur** dans l'oracle neuf : la règle d'expiration de M2 n'est pas fixée. Ce n'est pas un affaiblissement, puisque l'ancien test n'en disait rien. Mais c'est le point de M2 qui touche l'argent, et je recommande de le renforcer (voir M-1).

## Q1 : les cas retirés d'IT-10 et leurs remplaçants

Retirés : `test_it10_jupiter_predict_exec.py:317-319` à `49ace89`, `{"executes": ["failed"]}` et `{"executes": ["400"]}`, sur la doublure gelée. Dans ces deux cas, la transaction n'atterrit jamais, `Failed` arrive avec `signature: None` et le RPC ne connaît pas `getSignatureStatuses`.
Ils exigeaient : `rc == 0`, 1 build, `execute <= 1`, une ligne `REJETE` quelconque, pas de « ordre rempli », pas de kill switch.

Les remplaçants sont dans `test_d027_renfort.py`, à `88b6956` :

| Ancienne exigence | `[failed_lost]` / `[400_lost]` (l. 923-942, nœud) |
|---|---|
| rc 0 | rc 0 |
| 1 build | `create_order == 1` (une vente ne peut pas être un `close_position`) |
| `execute <= 1` | `execute == 1` |
| `REJETE` quelconque | `REJETE` contenant « expir » |
| pas de fill | pas de « ordre rempli » |
| pas de kill | pas de kill, pas de `CRITICAL`, trace effacée |
| (rien) | chaîne lue avec la signature locale, hauteur lue au-delà de `LAST_VALID`, signature présente dans la trace avant l'envoi |

La configuration (`PREDICT_LIVE`) et l'achat de 6 USD au premier tick sont identiques à IT-10. Les nouveaux cas couvrent aussi :
- `[failed_landed]` et `[400_landed]` (l. 907-920) : suivi puis fill, 1 seul `/execute` ;
- atterrie en échec (l. 386, banc) : rejet net ;
- chaîne illisible (l. 398, banc) : kill switch, `CRITICAL`, trace gardée ;
- atterrissage tardif (l. 409, banc).

Pas de double envoi, pas de resoumission, issue fixée par la chaîne, kill switch quand l'issue est inconnue : tout cela est couvert.

Scénario que plus aucun test ne couvre : la forme `Failed` avec `signature: null`. La doublure gelée la modèle (`jupiter_predict_double.py:601-609`), mais la doublure D-027 renvoie toujours la signature (`jupiter_predict_d027.py:262`). Un code qui prendrait la signature dans la réponse `Failed` plutôt que la signature locale passerait. L'échec serait du côté sûr (kill switch plutôt que perte d'argent). C'est le constat m-1.

## Q2 : le renfort M1 (`_no_chunk_sent_to_a_busy_venue`, l. 783-794)

- **Juste.** Il traduit « pas de tranche vers une plateforme qui a un ordre ouvert ou en vol ». La tolérance « un rejet occupé après un fill » est fondée : l'adaptateur relit le wallet après le fill, alors que l'ordre est déjà clos pour le cache. M1-c montre ce cas sur le correctif.
- **Non tautologique.** Il compte des lignes produites par le code. J'ai reproduit le rouge sur `src@49ace89` avec les tests de `88b6956` : `test_d027_renfort.py:794: tranche soumise pendant un ordre en vol (1 rejets, 0 fills)`. D'après `mutants.jsonl`, il tue F-M1-saut, F-M1-ajout et F-M1-cache, qui survivaient avant lui.
- **Non vide.** Avec une sonde dans une copie de `88b6956`, les chaînes comptées (« ordre rempli : » et « rejeté par la plateforme » + « déjà en cours ») apparaissent bien dans la sortie du correctif. Séquence M1-c : `F B B B F`. Séquence M1-a : `F F`, soit 0 rejet occupé. Une seule ligne par rejet est comptée : la ligne de l'adaptateur et la ligne Rust `OrderRejected` ne contiennent pas « rejeté par la plateforme ». Après lui, les assertions positives (ventes, « liquidation terminée », position à plat) empêchent un passage à vide.
- **Stable, sous une hypothèse.** L'ordre F puis B est garanti, car les deux lignes viennent de la stratégie, sur la même boucle, dans l'ordre FIFO des événements. L'assertion suppose en revanche que la relecture du wallet après un fill dure moins d'un tour de surveillance (1 s). C'est vrai ici, avec un RPC simulé et instantané. M1-c montre qu'à 3 × 1,3 s on obtient 3 rejets pour un fill. C'est pour cela qu'elle n'est pas appliquée à M1-c, à raison. Sur une machine très chargée, un faux rouge est possible, mais pas un faux vert.
- **Peut-il passer sur un code faux ?** Seulement dans deux cas :
  - un code qui n'enverrait qu'un seul rejet de trop par ordre en vol après le premier fill : le compte est cumulé, voir m-2 ;
  - un code qui retirerait en plus la garde « un à la fois » de l'adaptateur. Ce cas est couvert ailleurs (D-024, `test_predict_one_order_at_a_time`). Voir m-3.

## Q3 : assertions lâches et doublures

Voir les constats M-1 et m-1 à m-8 ci-dessous. Aucune doublure ne rend vert un comportement dangereux que la vraie API interdirait :
- `failed_landed` et `400_landed` sont des hypothèses prudentes, conformes à D-024 ;
- `getBlockHeight` dépend du nombre de lectures et non du temps, ce qui le rend stable ;
- le banc sans nœud (`_bare_init`) est recoupé par les cas sur nœud réel : atterrie, expirée, partielle.

## Q4 : le rouge (`preuves/d027/rouge.txt`)

Les 39 + 2 échecs tombent tous sur l'assertion visée : refus absent ou raison du refus, chaîne non lue, rejet net, fill partiel, kill, trace, CRITICAL, fsync, et `(1 rejets, 0 fills)` pour M1. Aucun ne vient d'un import ou d'une fixture.

Une nuance sur `[create:9990001]` (l. 306) : il échoue sur le fragment de raison. Sur l'ancien code, la transaction a été signée puis envoyée, et la doublure gelée a répondu `Failed` parce qu'elle refuse deux signataires. C'est bien le défaut visé : pas de refus avant signature.

Les 20 cas verts sont des cas de garde ou des bornes pile, déjà justes avant le correctif.
J'ai reproduit moi-même :
- le rouge M1-a ;
- 6 rouges M2 sur le banc et le nœud (chaîne illisible ×2, atterrissage tardif, partiel ×3).

## Constats

### Bloquant
Aucun.

### Majeur
**M-1. La règle d'expiration de M2 n'est pas fixée par l'oracle.** Concerne `test_d027_renfort.py:934-935` et `jupiter_predict_d027.py:319-323`.
- Le test ne vérifie l'expiration qu'à travers l'arithmétique de la doublure : départ à 997, +2 par lecture, donc au moins 3 lectures suffisent.
- L'expiration arrive toujours au bout d'environ 1,5 s, donc avant `fill_timeout_secs` (4 s sur le nœud, 6 s sur le banc).
- `lastValidBlockHeight` vaut toujours 1000, la même valeur que dans la doublure gelée.

Trois façons de rejeter une transaction qui peut encore atterrir passent donc tous les tests (risque de double exposition) :
- rejeter net à `fill_timeout` avant l'expiration. En production, l'expiration prend 60 à 90 s, donc ce chemin serait le cas courant ;
- rejeter après un nombre fixe de lectures (au moins 3) ;
- lire le statut avant la hauteur, sans relire le statut après avoir vu l'expiration. C'est la course où la transaction atterrit dans le dernier bloc valide.

D-027 ne dit pas non plus ce qu'il faut faire quand `fill_timeout` arrive avant l'expiration.

Correction proposée :
1. Trancher au registre : attendre l'expiration, ou statut inconnu avec kill switch.
2. Ajouter au plan de la doublure `height_start`, `height_step` et un `lastValidBlockHeight` propre à l'ordre. Ajouter un cas où l'expiration tombe après `fill_timeout`, et vérifier dans le journal (champ `t`) :
   - aucun rejet avant une lecture de `getBlockHeight` supérieure à `lastValidBlockHeight` ;
   - une lecture de `getSignatureStatuses` après cette lecture de hauteur ;
   - un nombre de lectures qui suit le `lastValidBlockHeight` de `txMeta`.

### Mineurs
- **m-1.** `jupiter_predict_d027.py:262` : `Failed` porte toujours la signature, alors que la doublure gelée renvoie `None` (`jupiter_predict_double.py:605`). La forme exercée autrefois par IT-10 `[failed]` ne l'est plus. Correction : `"signature": None` pour `failed_lost`, ou une variante `failed_nosig`.
- **m-2.** `test_d027_renfort.py:787-794` : la docstring dit « au plus un par fill », mais le code vérifie un cumul (`busy <= fills`). La séquence F F B B passerait. Correction : remettre un compteur à zéro à chaque fill et exiger `fills > 0` et au plus un rejet depuis le dernier fill.
- **m-3.** M1-a et M1-b (l. 797-833) détectent l'envoi pendant un ordre en vol seulement à travers le rejet de l'adaptateur. Correction : ajouter un contrôle sur le journal, indépendant des logs. Aucune entrée `order` (GET /order avec taker) ne doit tomber entre un `execute_start` et l'`execute` qui lui répond. La doublure hostile les note déjà avec `t`.
- **m-4.** Les tests M2 du banc (l. 386, 398, 409) n'ont pas `len(run.kind("execute")) == 1` ni `len(run.kind("create_order")) == 1`. Dans le cas « tardif », un code qui renverrait le même `/execute` pendant l'attente passerait : la doublure gelée accepte un second `/execute` du même ordre. Correction : ajouter les deux comptes.
- **m-5.** `test_d027_renfort.py:401` : la clause `or chain == "neterr"` est inutile, car la doublure note l'appel avant de lever l'erreur (`jupiter_predict_d027.py:317` puis `325`). Correction : la retirer.
- **m-6.** La matrice 4xx est incomplète. Il n'y a ni `400` atterri en échec ni `400` avec chaîne illisible (`jupiter_predict_d027.py:66`, l. 386-406). Or le mutant F-M2-4xx montre qu'un chemin propre au 4xx existe. Correction : ajouter `400_onchain_err` et paramétrer l. 398 sur `400_landed`.
- **m-7.** Plusieurs tests sur nœud sont plus lâches que leur pendant sur le banc :
  - l. 907-920 : pas de `create_order == 1`, et `REMPLI` n'est ni compté ni chiffré ;
  - l. 945-952 : seul `filled[0]` est vérifié, sans `len(filled) == 1`.

  Le banc couvre ces points (l. 428-431). Correction : `len(REMPLI) == 1` et la quantité attendue (`9.110429`, ou le partiel).
- **m-8.** `CreateAccount` n'est testé qu'un lamport au-delà de la borne (l. 326 et 359). Il n'y a pas de cas accepté pile (`create:9990000`), parce que la doublure gelée refuse plus d'un signataire (`jupiter_predict_double.py:575`). Un code qui surcompte `CreateAccount` passe, avec un échec du côté prudent. Pour mémoire : les fragments de raison courts (« mint », « source ») peuvent coïncider (l. 303-306), même si les mutants F-M3 sont tués. Par ailleurs, `getSignatureStatuses` rend `confirmations: None` avec `confirmed` et n'a pas de cas `processed`.

## Ce que je n'ai pas pu vérifier
- Le comportement réel de `POST /execute` de Jupiter Prediction en cas d'échec (signature nulle ou non). Pas d'appel réseau, conformément à la consigne.
- La nature exacte des mutants de `mutants.jsonl`, qui ne sont pas décrits, ni que le rouge de l'auteur a bien été produit sur `49ace89` (il l'a été dans un worktree). J'ai reproduit M1-a et 6 cas M2 sur `src@49ace89`.
- La stabilité de M1 sous forte charge. Je l'ai vu vert une fois (sonde) et l'auteur trois fois. Je n'ai pas lancé de répétitions.
- Je n'ai pas lancé l'oracle complet ni IT-10 complet. Je me suis appuyé sur `vert_oracle*.log` et `nonreg.log` : 59 tests verts, et IT-10 18 tests verts (20 − 2).

Copies et sonde, hors dépôt : `/tmp/claude-0/-home-user-BroTrading/165c273c-b234-5fbe-a4cc-375086c3cfe3/scratchpad/review-d030/` (`copy/` = `88b6956`, `old/` = `src@49ace89` avec les tests de `88b6956`, `probe_d030.py`).
