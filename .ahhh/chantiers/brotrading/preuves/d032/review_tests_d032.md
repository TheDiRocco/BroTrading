# Relecture isolée de deux changements de tests gelés (D-032, Kalshi)

Relecteur indépendant : je n'ai écrit ni ces tests ni le code. Relecture faite le 2026-12-03, sur HEAD `850dc1a` (le code est celui de la fusion `93606f7` ; `850dc1a` ne touche que le chantier). Le dépôt a avancé pendant la relecture, jusqu'à `e35fcb3`. Aucun des fichiers relus (Kalshi, `test_d032_renfort.py`, doublures Kalshi, IT-20) n'a changé depuis.

## Verdicts

| Changement | Verdict |
|---|---|
| 1. Cas IT-20 `[timeout_lost]` et `[500_lost]` retirés (`cafdc04`) | **ACCEPTÉ AVEC RÉSERVES** (aucun affaiblissement ; réserves de documentation et de couverture, aucune bloquante) |
| 2. Correction de `test_m1_signing_failure_is_rejected_at_once` | **ACCEPTÉ AVEC RÉSERVES** : le défaut est réel et la correction de l'auteur n'affaiblit rien. Mais elle laisse la moitié « sans recherche d'ordre » invérifiable : 3 mutants sur 4 y survivent. Je recommande le diff plus strict du § 2.4, qui les tue tous. |

## Méthode et intégrité

- Les empreintes sha256 des trois fichiers gelés sont celles du commit `cafdc04` :
  - `test_d032_renfort.py` `0981d662…` ;
  - `kalshi_d032.py` `4e503628…` ;
  - `test_it20_kalshi_exec.py` `e32f37be…`.
- Aucun changement de `tests/` sur ces fichiers depuis `cafdc04`. `kalshi_double.py` est inchangé depuis `eeb9213`. Le diff fourni (`it20.diff`) est identique à `git show cafdc04 -- tests/acceptance/test_it20_kalshi_exec.py` : 16 lignes retirées, rien d'autre.
- Copie de travail : worktree détaché `scratchpad/d039/copie` (HEAD), avec un lien vers `.venv`. Le code d'avant correctif est `scratchpad/d039/avant/src`, tiré de `git archive 607eb10`. Les mutants sont dans `scratchpad/d039/mut/<id>/src`.
- Chaque course a été lancée par `run_serial.sh`, avec `PYTHONPATH=<src>`. J'ai vérifié que l'import vient bien de la copie.
- Sorties complètes : `scratchpad/d039/courses.log` et `scratchpad/d039/courses2.log`.
- Rien n'a été écrit dans le dépôt : ni modification, ni commit. Le seul geste sur `.git` est le `git worktree add` autorisé par le brief.

---

## 1. Cas retirés d'IT-20

### 1.1 La nouvelle règle (D-032 M1) et ses oracles

D-032 (`REGISTRE.md`, `### D-032`, M1) distingue deux issues :
- **rien n'est parti** (échec de connexion, `ConnectTimeout`, signature impossible) : rejet net immédiat ;
- **a pu partir** (délai, 5xx…) : l'ordre est cherché par `client_order_id` pendant au moins 30 s, créneau et trace gardés. S'il est trouvé, il est suivi. S'il reste absent, c'est un statut inconnu : kill switch, CRITICAL, trace gardée.

Les deux cas retirés (`timeout_lost`, `500_lost` : rien n'est créé chez Kalshi) entrent dans « a pu partir » et ne sont jamais trouvés. D-032 dit donc l'inverse de l'ancien test, qui exigeait un rejet net puis la poursuite du trading. Garder ce test aurait rendu D-032 inapplicable. Le retrait est dû, et il est prévu en toutes lettres par D-032 (« retirés d'IT-20 et remplacés dans le renfort par des cas plus exigeants »).

| Règle D-032 | Oracle (`tests/acceptance/test_d032_renfort.py`) |
|---|---|
| A pu partir, jamais visible = statut inconnu, après la fenêtre | `test_m1_order_never_visible_is_an_unknown_status_after_the_window` (l.443-464), **mêmes issues `timeout_lost` et `500_lost`** |
| A pu partir, visible à +4 s = suivi, sans second ordre | `test_m1_order_visible_four_seconds_later_is_followed_without_a_second_order` (l.425-440), `late:4` et `late500:4` |
| Rien n'est parti = rejet net, le trading continue | `test_m1_connection_failure_is_rejected_at_once_then_trading_goes_on` (l.467-478) ; signature : l.1146-1164 (changement 2) |
| Recherche bornée (pagination ou `min_ts`), `client_order_id` comparé | l.481-496 (pagination), l.499-509 (accusé d'un autre ordre, m2), l.512-519 (M13) |

### 1.2 Chaque assertion de l'ancien test, et ce qui la tient aujourd'hui

Ancien test : `cafdc04^:tests/acceptance/test_it20_kalshi_exec.py`, l.469-482.

| Ancienne assertion | Aujourd'hui | Plus faible ? |
|---|---|---|
| `code == 0` | l.449 | non |
| `len(posts) == 2` (le trading continue) | **contredite par D-032** pour ces issues. Remplacée par `len(posts) == 1` (l.452). Le trading qui continue après un envoi parti de rien est tenu par l.472, et par IT-20 `test_definitive_refusal_is_rejected_without_kill` (l.501-513, inchangé) | non |
| `≥ 2` lectures réussies avant de conclure | l.454-457 : lectures jusqu'à au moins 29 s après le POST. Aussi l.436 : `≥ 3` lectures entre les deux POST quand l'ordre arrive à +4 s | non : plus strict |
| `REJETE` seulement à l'étape 0 | contredite. Remplacée par « aucun `REJETE` » (l.450), avec kill switch (l.458), CRITICAL « statut inconnu » conclu avant l'arrêt (l.459-461) et trace gardée (l.462). Le rejet net d'un envoi parti de rien reste tenu (l.474) | non |
| fills `== [(YES, BUY, 5)]` (rien rempli deux fois, registre juste) | l.437 : `run.final()[YES] == 15 == run.kalshi_net()` pour l'ordre créé tard, qui est le vrai cas « deux ordres pour une intention » de la relecture du lot 5. l.463 : aucun « ordre rempli » quand rien n'est créé. l.475 : `[(YES, 5.0)]` après un échec de connexion | non (voir réserve R3) |
| `not kill_engaged` | contredite (l.458). Gardée pour les envois partis de rien (l.476) | non |
| `_sane` d'IT-20 | `_sane` du renfort (l.328-345) en est un sur-ensemble : il ajoute signatures reçues et non divulguées, et `Traceback` | non : plus strict |

La doublure dérivée délègue `timeout_lost` et `500_lost` à la doublure gelée (`kalshi_d032.py:202-204`). Sa liste d'ordres garde l'ordre « plus récent d'abord » par défaut (`kalshi_d032.py:259-262` contre `kalshi_double.py:419-425`). Le scénario est donc le même.

Les mutants qui violent la nouvelle règle sur ces chemins sont tués : X01 (fenêtre de 6 s), X02 (absent de deux lectures = rejet net, la règle D-026 d'origine), X03 (échec de connexion pris pour ambigu). Source : `preuves/d032/mutants.jsonl`. M06 (POST renvoyé sur 5xx) reste tué par IT-20 `500_found` (`[post] = run.posts()`), par l.452 et par `_sane` (un POST par `client_order_id`).

**Course sur HEAD** (changement 1) : `-k "never_visible or connection_failure or visible_four_seconds"` donne **6 réussis sur 6**, en 209 s (`courses.log`). Les deux cas qui remplacent `[timeout_lost]` et `[500_lost]` sont verts sur le code corrigé. `preuves/d032/rouge.txt:7-8` les montre rouges sur `607eb10`, pour la raison visée (le rejet net de D-026).

### 1.3 Réserves (aucune n'est un affaiblissement dû au retrait)

- **R1, documentation.** Le docstring du fichier modifié dit encore « absent = rejet » et range 409 parmi les refus certains (`test_it20_kalshi_exec.py:10-12`). Depuis D-032, c'est faux sur ces deux points : une issue ambiguë absente donne un statut inconnu, et un 409 est relu. Le diff `cafdc04` aurait dû corriger ces deux lignes. À faire lors du prochain regel d'IT-20 (texte seulement, aucun oracle).
- **R2, « plus aucun ordre » après le statut inconnu, dans la même session.** L.452 (`len(posts) == 1`) ne prouve pas que l'adaptateur refuse un ordre suivant. Sous statut inconnu, l'ordre reste accepté (`execution.py:1090`). Or la stratégie de banc n'avance que sur un fill, une annulation ou un rejet (`test_d032_renfort.py:207-229`). L'étape 1 n'est donc jamais tentée. Le kill switch, lui, est vérifié, et il bloque les achats. Ce qui reste sans oracle : le refus d'une **vente** par `_halted`, posé par `_unknown` en cours de session. M21 ne couvre que le chemin de la trace au démarrage, par `_check_trace`.
  - Le mutant ME (`_unknown` ne pose plus `_halted`, `execution.py:1086`) **survit** aux 8 cas qui produisent un statut inconnu, ainsi qu'à M21 : `never_visible` ×2, `test_m21`, `mineur_m12`, `mineur_m1_stop…`, IT-20 `unresolvable` ×2 et `stop_during`. Après relecture, aucun autre cas des deux fichiers ne tente un ordre après un statut inconnu survenu dans la session.
  - L'ancien test exigeait l'inverse (le trading continue), donc ce n'est pas une perte due au retrait.
  - Renfort possible :
    - étape 0 = `("limit", "YES", "BUY", 10, 0.44)` GTC avec `posts: ["timeout_lost"]` ; la stratégie avance dès `accepted` (l.202-205), et `_submit_order` accepte tout de suite (`execution.py:555`) ;
    - puis une vente ou un achat pendant la fenêtre : refus « déjà en cours », ce qui teste aussi le créneau gardé, non vérifié aujourd'hui ;
    - puis une vente après la fenêtre : refus « exécution Kalshi arrêtée ».
- **R3, état final.** Le cas jamais visible n'affirme ni `run.final()`, ni `run.kalshi_net()`, ni `not run.fills()`. Le registre juste n'y est qu'implicite : rien n'est créé chez Kalshi, et l.463 interdit « ordre rempli », que journalise `strategies/base.py:802` à chaque fill reçu par la stratégie. Ajout à un coût nul : `assert not run.fills() and run.final()[YES] == 0.0 == run.kalshi_net()`.
- **R4, détail.** L.475 compare `(instrument, quantité)` sans le sens, là où l'ancien test comparait `(instrument, sens, quantité)`. C'est sans effet, puisque l'étape 1 est un achat et que tout POST est contrôlé par `_sane`. À noter seulement.
- **R5, couverture d'avant, inchangée.** D-032 range aussi parmi les issues ambiguës « 2xx illisible », « erreur de protocole » et « accusé d'un autre ordre ». Aucune variante *jamais trouvée* de ces issues n'est testée : seules le sont `timeout_lost` et `500_lost`, avant comme après. Un mutant qui classerait un 2xx illisible en « relecture » (rejet net après deux lectures) passerait. Ce trou existait déjà et le retrait ne l'aggrave pas.

---

## 2. Correction de `test_m1_signing_failure_is_rejected_at_once`

### 2.1 Le défaut est réel

- `Bench.kind` relit **tout** le journal de la doublure (`test_d032_renfort.py:1017-1018`), y compris ce qui a été écrit pendant `client._connect()`, appelé avant les actions (l.983-988).
- `_connect` lit les ordres au repos (`execution.py:396` → `_log_resting`, l.340-368 → `http.py:188-198`, `GET /portfolio/orders`). La doublure le note `orders_list`.
- Cette lecture à la connexion est exigée ailleurs :
  - par IT-20 `test_account_balance_positions_and_resting_orders_are_read_at_start` (`test_it20_kalshi_exec.py:581-599`, l.590 : `run.kind("orders_list")`) ;
  - par m7 (`test_d032_renfort.py:699-714`, ordres au repos signalés au démarrage) ;
  - et par D-032 m3, qui demande de lire les ordres au repos avant tout ordre.
- L.1161 échoue donc pour tout code qui lit les ordres au repos pendant `_connect`. Constaté :
  - sur HEAD, 3 courses sur 3, alors que le code fait exactement ce qui est voulu. Les événements montrent `rejected … « ordre non envoyé à Kalshi (signature impossible (ValueError)) : rien n'est parti »`, sans kill switch ;
  - sur `607eb10`, il échouait déjà sur cette ligne (`preuves/d032/rouge.txt:37`), avant d'atteindre la raison visée.
- Nuance : « aucun code correct ne peut le passer » est un peu fort. Un code qui reporterait la lecture des ordres au repos hors de `_connect` passerait. Mais ce serait un artifice contraire à m3 et à l'esprit de m7. Le défaut est bien un défaut d'oracle.

### 2.2 La correction de l'auteur garde-t-elle l'intention ?

L'intention : une signature impossible donne un rejet net, sans aucune création ni recherche d'ordre.

- **Rejet net** : oui. L.1162-1164 restent inchangées (rejet, pas de kill switch, trace effacée). Sur `607eb10`, la correction échoue à la raison visée (`rejections`, statut inconnu posé). Ce n'est plus la ligne du journal qui la fait échouer.
- **Sans création** : oui. La lecture faite à la connexion est la seule entrée écartée par le repère, puisqu'elle précède l'envoi. Rien n'est perdu par rapport à l'oracle d'origine.
- **Sans recherche** : **non vérifiable**, et c'était déjà le cas de l'oracle d'origine.
  - La signature est cassée pour toutes les requêtes. Une recherche, une relecture ou un nouvel essai du POST échouent donc eux aussi à la signature, dans le client (`http.py:213-217`), et n'atteignent jamais la doublure.
  - Un POST envoyé sans signature atteint la doublure, mais il y est noté `auth_refusee` (`kalshi_double.py:296-300`), pas `create_order`.
  - La partie « journal » de la correction est donc vide de sens pour ces fautes.
- La correction n'affaiblit rien par rapport à l'oracle d'origine. Elle n'en comble pas non plus le trou.

Mutants que j'ai écrits (`scratchpad/d039/mut/make.py`), joués contre trois versions :
- V0 : oracle actuel ;
- V1 : correction de l'auteur, appliquée telle qu'écrite dans `oracle_signature.txt` ;
- V2 : version stricte du § 2.4.

| Id | Mutant | V0 actuel | V1 auteur | V2 strict |
|---|---|---|---|---|
| — | HEAD, code correct (3 courses) | rouge l.1161 (faux) | **vert** ×3 | **vert** ×3 |
| — | `607eb10`, avant correctif | rouge l.1161 | rouge l.1225, `rejections` (visé) | rouge l.1258, `rejections` (visé) |
| MA | signature impossible classée « a pu partir » (`http.py:217`, `sent` vrai) | rouge (l.1161) | tué (`rejections`) | tué (recherche visible au journal) |
| MB | une recherche `_search` avant le rejet (`execution.py:770`) | rouge (l.1161) | **survit** | tué |
| MC | POST envoyé sans en-têtes signés (`http.py:217` → `headers = {}`) | rouge (l.1161) | **survit** (noté `auth_refusee`, rejet 401) | tué |
| MD | nouvel essai du POST après l'échec de signature | rouge (l.1161) | **survit** | tué (second POST signé, `create_order`) |

Les lignes 1225 et 1258 sont celles de la copie, où V1 et V2 ont été ajoutés à la fin du fichier. V0 est rouge partout, donc il ne discrimine rien. V1 laisse passer MB, MC et MD. V2 les tue tous, et reste vert sur le code correct.

### 2.3 Correction minimale acceptable (celle de l'auteur)

Repère `len(read_journal(b.journal))` pris juste avant `_submit_order`, puis `[e for e in read_journal(run.journal)[mark:] if e.get("kind") in ("create_order", "orders_list")] == []`. Elle est juste, et sans affaiblissement par rapport à l'intention que l'oracle d'origine pouvait réellement vérifier. Je l'accepte si le registre préfère le moindre changement.

### 2.4 Diff recommandé (plus strict)

Ce diff change trois choses :
- seule la **première** signature du POST de création échoue, les autres signatures marchent. Toute création, recherche (`orders_list`), relecture d'ordre (`order`), tout nouvel essai ou envoi non signé (`auth_refusee`) après l'échec devient visible au journal ;
- `assert failed` empêche que l'oracle devienne vide si le message signé changeait de forme ;
- le repère exclut la lecture faite à la connexion.

Les trois dernières assertions d'origine (rejet, pas de kill switch, pas de trace) sont gardées telles quelles. La première ne porte plus que sur le journal écrit après le repère, et s'élargit à `order` et `auth_refusee`. Le message signé (`horodatage + POST + /trade-api/v2/portfolio/events/orders`) suit la fiche D-026, déjà tenue par IT-12.

`ruff check` et `ruff format` passent sur le fichier corrigé (`scratchpad/d039/reco/test_d032_renfort.py`). Le diff a été appliqué tel quel dans la copie (`tests/acceptance/test_d039_reco.py`) : vert sur HEAD 3 courses sur 3 ; rouge sur `607eb10` à l.1176 (`rejections`, la raison visée) ; MA, MB, MC et MD tués tous les quatre à l.1175 (`courses2.log`).

```diff
--- a/tests/acceptance/test_d032_renfort.py
+++ b/tests/acceptance/test_d032_renfort.py
@@ -1144,21 +1144,35 @@
 
 
 def test_m1_signing_failure_is_rejected_at_once(bench, monkeypatch):
+    # La signature du POST de création échoue (une fois) : rien n'est parti, rejet net immédiat. Les autres
+    # signatures marchent, donc une création, une recherche, une relecture, un nouvel essai ou un envoi non
+    # signé après l'échec atteindrait la doublure. Seul compte le journal écrit après le repère : la lecture
+    # des ordres au repos faite à la connexion (m7, IT-20) le précède.
     from brotrading.venues.kalshi.auth import KalshiSigner
 
     made = bench()
+    sign = KalshiSigner.sign
+    failed: list[bytes] = []
+    mark: list[int] = []
 
     async def actions(b: Bench) -> None:
         def broken(self, message):
-            raise ValueError("clé inutilisable (banc D-032)")
+            if not failed and message.endswith(b"POST/trade-api/v2/portfolio/events/orders"):
+                failed.append(message)
+                raise ValueError("clé inutilisable (banc D-032)")
+            return sign(self, message)
 
         monkeypatch.setattr(KalshiSigner, "sign", broken)
+        mark.append(len(read_journal(b.journal)))
         await b.client._submit_order(SimpleNamespace(order=_limit("O-ACHAT-1", "BUY", "5", "0.4400", "IOC")))
         await b.until(lambda: b.of("rejected") or b.kill_engaged, timeout=8)
         await asyncio.sleep(0.5)
 
     run = made.run(actions)
-    assert run.kind("create_order", "orders_list") == [], run.summary()
+    assert failed, "la signature de l'envoi n'a pas été tentée"
+    after = read_journal(run.journal)[mark[0] :]
+    sent = [e for e in after if e.get("kind") in ("create_order", "orders_list", "order", "auth_refusee")]
+    assert sent == [], f"requête d'ordre après une signature impossible\n{run.summary()}"
     assert run.rejections("O-ACHAT-1"), run.summary()
     assert not run.kill_engaged, f"statut inconnu alors que rien n'est parti\n{run.summary()}"
     assert not run.trace_path.exists()
```

Ce que cet oracle ne fixe pas, volontairement : le délai du rejet. « Immédiat » n'est pas chronométré. Un rejet retardé sans aucune requête passerait. Ajouter une borne (par exemple moins de 1 s, sous `RESOLVE_FIRST_SECS`) est possible, mais fragile sur une machine chargée. Je ne le recommande pas.

---

## Annexes

- Commandes : `scratchpad/d039/courses.sh`, `scratchpad/d039/courses2.sh` (via `run_serial.sh`).
- Mutants : `scratchpad/d039/mut/make.py` (MA à ME, une substitution exacte chacun).
- Variantes V1 et V2 : ajoutées à la fin de la copie `scratchpad/d039/copie/tests/acceptance/test_d032_renfort.py` (hors dépôt).
- Diff recommandé : `scratchpad/d039/reco/m1_reco.diff`.
