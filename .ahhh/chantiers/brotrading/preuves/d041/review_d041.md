# Relecture indépendante de D-041 (arrêt papier : 1 s d'après-arrêt ; verify.py)

Périmètre : oracle `a69d7d7` (`tests/acceptance/test_d041_renfort.py`, `tests/fixtures/fake/fake_d041.py`,
preuve `rouge_d041.txt`, REGISTRE D-041) et correctif de `node.py` et `verify.py`. Pendant la relecture, le
correctif a été committé en `0bd9f6e`, suivi de `c082494` (preuve verte). Le diff de `0bd9f6e` pour ces deux
fichiers est identique à celui relu (index `66251d2..2f54343` et `f7fe7be..c89dc89`), donc la relecture
s'applique à ce commit.

## Verdict : PRÊT, avec 6 constats mineurs (aucun bloquant, aucun majeur)

La cause est la bonne : je l'ai vérifiée dans la source de Nautilus **rc10** elle-même, pas seulement dans le
clone plus récent. Le correctif la traite au bon endroit et le mode live n'est pas touché. L'oracle discrimine :
il est vert sur le correctif et rouge sur les deux mutants essayés. `verify.py` est correct.

---

## 1. Cause, correctif, 1 s, mode live

**Cause confirmée, dans la source de rc10.** Le clone porte le tag `v2.0.0rc10` (commit `09d9233`, du 30 novembre).
Entre rc10 et `c448352`, `crates/live/src/node/mod.rs` ne change que pour des métriques :
`git diff v2.0.0rc10 HEAD -- crates/live/src/node/mod.rs` donne +58/−9 lignes, toutes sur
`metrics` et `final_drain`. Dans rc10 :
- `mod.rs:2521-2528` (`initiate_shutdown`) : `stop_trader()` d'abord (les annulations de `on_stop` partent),
  puis `shutdown_deadline = post_stop_deadline()`.
- `mod.rs:1556` : `tokio::select! { biased; … }`. La branche d'échéance (`mod.rs:1575`, `break Ok(())`) précède
  `exec_evt` (`mod.rs:1800`). Ensuite vient `check_residuals()` (`mod.rs:1914`), qui écrit les « Residual ».
- `config.rs:916` : « Tokio rounds timer deadlines up to a millisecond ». Avec un délai de 0, l'échéance vaut
  « maintenant », arrondie à la milliseconde suivante. Selon que le minuteur de tokio a déjà passé ce
  tick au premier tour ou non, les événements déjà en file sont traités ou perdus. D'où l'instabilité
  mesurée (2 sur 12) sur le Sandbox, et le rouge certain (3 sur 3) quand l'accusé arrive 0,3 s plus tard.

**Le correctif traite la cause et ne masque rien.** Le Sandbox (Rust) applique l'annulation tout de suite quand
aucun `latency_model` n'est posé (`crates/adapters/sandbox/src/execution.rs:1021-1028` à rc10), et pousse
l'événement dans le canal `exec_evt` (`execution.rs:855-860`). BroTrading ne pose jamais de `latency_model`
(`grep -rn latency_model src` ne trouve rien). En papier, les accusés sont donc **déjà en file** quand
l'échéance est fixée. La fenêtre n'a qu'à laisser un tour de boucle, et 1 s y suffit largement.

**1 s suffit-il sur une machine Windows chargée ?** Oui pour le papier, puisque toutes les plateformes papier
passent par le Sandbox (`add_simulated_exec_client` dans fake, polymarket, kalshi, jupiter et
jupiter_predict). La granularité du minuteur (1 ms chez tokio, environ 15,6 ms sous Windows) est très loin
de 1 s. Le seul risque qui reste : un processus gelé plus d'une seconde à ce moment précis. Sous charge
(8 boucles CPU sur 4 cœurs), D-041 est vert 3 fois sur 3 et D-036 B 3 fois sur 3 (voir §5). **Je n'ai pas pu
tester sous Windows.** 2 s seraient une assurance de plus à 1 s par arrêt, sans être nécessaires.

**Le mode live est inchangé.** Le seul changement est dans `if mode == "paper":` (`node.py:189-192`). En live,
le délai reste celui par défaut de Nautilus, 10 s (`#[builder(default = Duration::from_secs(10))]` sur
`delay_post_stop`, `config.rs` de rc10), ou 30 s pour Polymarket (`venues/polymarket/__init__.py:226`, branche
`_install_live` seulement ; `_install_sandbox` ne pose aucun délai).

## 2. L'oracle

**Discrimination, par des mutants injectés sans toucher au dépôt** (`sitecustomize.py` dans
`scratchpad/review_d041/mut`, activé par `D041_MUTANT`) :

| Variante | Résultat |
|---|---|
| Correctif (1 s) | `1 passed in 5.54s` |
| Mutant `delay0` (`PAPER_POST_STOP_SECS = 0`) | `1 failed in 4.67s`, `Residual LimitOrder(… status=PENDING_CANCEL …)` |
| Mutant `nocancel` (`_bro_cancel_own_at_stop` vide) | `failed` à l'assertion `SHUTDOWN == [1]`, avec `Residual LimitOrder(… status=ACCEPTED …)` au journal |

Les empreintes gelées correspondent :
`sha256sum` donne `b5160c4e…a08a7f` (test) et `0c9fd84f…b90cc` (doublure), égales à FEATURES.json. `ruff check` passe.

**Robustesse.** Elle dépend du temps de façon raisonnable :
- La marge de l'accusé est de 0,7 s (0,3 s d'attente pour une fenêtre de 1 s).
- Le nœud doit démarrer et l'ordre être accepté en moins de 4 s. Observé : moins de 1 s au repos, et vert
  3 sur 3 sous charge.
- En cas d'échec, le message est clair (« l'ordre n'était pas au repos avant l'arrêt »).
- La doublure garde bien le délai de BroTrading : `fake_d041.install` n'ajoute que des clients
  (`fake_d041.py:144-151`).
- La double preuve n'est pas trop lâche : l'absence de « Residual » au journal de Nautilus, et le
  `cancel_ack` écrit par la plateforme avant la déconnexion.

**Limite, qui n'est pas un défaut.** L'oracle remplace le Sandbox par un client lent. Le chemin papier réel
(le Sandbox) n'est couvert que par D-036 B, de façon statistique. Je compte 31 verts sur 31 après le
correctif : les 20 de `vert_d041.txt` plus mes 8 au repos et 3 sous charge. Si le taux d'échec était
encore de 1 sur 6, une telle série aurait une probabilité d'environ 0,4 %.

## 3. `scripts/verify.py`

Le correctif est bon et n'a pas d'effet de bord. Avec uv 0.11.32, dans le dépôt, en lecture seule :
```
UV_LOCKED=1 uv export --frozen …           → error: the argument `UV_LOCKED` (environment variable) cannot be used with `--frozen`
env -u UV_LOCKED uv export --frozen …      → OK (« This file was autogenerated by uv … »)
```
Une seule commande de vérification porte `--frozen` : IT-18, `uv export --frozen …`. Les autres gardent
`UV_LOCKED=1` comme avant. Le test `"--frozen" in cmd` porte sur des jetons exacts (`shlex.split`), ce qui
est correct. Personne n'appelle `run_split` avec un `env` qui remettrait `UV_LOCKED`.

## 4. Effets de bord sur les tests

Aucun test ne suppose un arrêt papier immédiat, ni un délai total qu'une seconde de plus ferait dépasser :
- Les doublures qui posent leur propre délai l'appliquent **après** celui du nœud, car `spec.install` est
  appelé après la branche papier (`node.py:192-194`) : `fake_d040.install_stop_delays` (`fake_d040.py:50-53`,
  test M-4 à 30 s) et `install_slow_ack` (`fake_d040.py:179`, 2 s). Leurs résultats ne changent pas.
- `test_d037_renfort.py:936` construit son propre nœud avec `with_delay_post_stop_secs(0)`. Il n'est pas touché.
- Les délais courts de `tests/` (0,5 à 10 s) portent sur des sockets de webhook, des bancs de client et des
  `thread.join`, jamais sur la fin d'un nœud. Les nœuds lancés en sous-processus ont 120 à 240 s pour des
  durées de 1 à 20 s.
- Coût : 1 s de plus par nœud papier (oracle 4,5 → 5,5 s). `test_d032_renfort` lance au plus 34 nœuds,
  dont une partie seulement en papier, soit au plus environ 34 s de plus sur environ 946 s.
- Après l'arrêt, les crochets de la stratégie sont muets (`base.py:151`, `_bro_stopping`). Pendant la
  nouvelle seconde, seuls les pré-crochets de BroTrading tournent (PnL sur un fill tardif), comme en live.

## 5. Constats

### Bloquant : aucun. Majeur : aucun.

### Mineurs

**m-1. Docstring de `node.py` périmée** : `src/brotrading/node.py:3-4`.
> « En papier, l'exécution est celle du simulateur (Sandbox), sans réconciliation ni délai d'arrêt. »

Le délai d'arrêt est maintenant de 1 s. Écrire « sans réconciliation, avec 1 s d'après-arrêt (D-041) ».

**m-2. Cause formulée de façon imprécise** : `REGISTRE.md:1361` et `rouge_d041.txt` (« l'accusé … n'est
traité que s'il arrive avant le premier tour de boucle »). Pour le Sandbox, l'accusé **est déjà en file**.
Il est perdu parce que la branche d'échéance passe avant `exec_evt` et que l'échéance à 0 (arrondie à
1 ms chez tokio, `config.rs:916`) peut être déjà échue au premier tour. C'est cette nuance qui justifie
que 1 s suffit. Le correctif reste valable dans les deux lectures.

**m-3. Docstring de l'oracle plus ambitieuse que ses assertions** : `tests/acceptance/test_d041_renfort.py:6-7`,
« l'ordre est clos (ANNULE) ». Aucune assertion ne porte sur `ANNULE`, et ce marqueur ne peut d'ailleurs pas
s'imprimer : après l'arrêt, `on_order_canceled` de la stratégie est muet (`base.py:123`, `_LIFECYCLE` ;
`base.py:151`). « Clos » est en fait prouvé par l'absence de « Residual ». Le fichier est gelé : soit le
laisser tel quel et le noter au registre, soit, au prochain re-gel, ajouter
`assert [e for e in entries if e["kind"] == "final"][-1]["pending_ack"] == []` et reformuler.

**m-4. `verify.py` : le cas symétrique n'est pas couvert** : `scripts/verify.py:68-71`. Si `UV_FROZEN` est hérité, toutes les
commandes **sans** `--frozen` échouent, puisque le banc y pose `UV_LOCKED=1` :
```
UV_FROZEN=1 UV_LOCKED=1 uv export …  → error: the argument `UV_LOCKED` (environment variable) cannot be used with `UV_FROZEN` (environment variable)
```
Ce n'est pas arrivé, et la CI ne pose pas `UV_FROZEN` (`.github/workflows/ci.yml`). Il suffirait d'ajouter
`full_env.pop("UV_FROZEN", None)` dans la branche `else`.

**m-5. Délai de 1800 s mesuré seulement sous Linux** : `scripts/verify.py:58-59`. La marge est de 1,9 fois
la durée de `test_d032_renfort` mesurée sous Linux (environ 946 s sur 4 cœurs, pytest en série, sans xdist).
Or la CI lance `verify.py --fast` aussi sur `windows-latest` (`ci.yml`, `timeout-minutes: 150`), et cette
durée n'y a pas été mesurée. Hors du diff, mais lié : à l'expiration, `subprocess.run` ne tue que `uv`, et
le pytest qu'il a lancé peut survivre et charger les étapes suivantes. Il faudrait au moins mesurer
`test_d032` sur la CI Windows, ou rendre le délai réglable par une variable d'environnement.

**m-6. Rapport final en avance sur sa preuve.** `0bd9f6e` écrit dans `RAPPORT_FINAL.md` que la vérification
complète a été « rouge une première fois (D-041 …), verte ensuite ». Je ne trouve aucun `verify --full`
postérieur au correctif : rien de plus récent dans `.ahhh/run/verify/` ni dans `raw/p7/`, et le seul
worktree est `final-3dc5a38`. La seule preuve verte est ciblée (`preuves/d041/vert_d041.txt`). Il faut
relancer `verify.py --full`, puis `--e2e`, sur un worktree propre de `c082494` avant de garder cette phrase.

## 6. Ce que je n'ai pas pu vérifier

- Le comportement sous **Windows** (minuteurs, démarrage du nœud en moins de 4 s, durée de `test_d032` sur la CI).
- Une `verify.py --full` complète avec le correctif (plus d'une heure, hors budget).
- Le chemin d'une commande d'annulation dans le canal `exec_cmd` du nœud. Je n'ai pas tranché si l'annulation
  part tout de suite ou par le canal, mais les deux sont couverts par la fenêtre d'1 s, et la doublure montre
  que l'annulation arrive bien au client, même à 0.

## Commandes lancées (toutes par `run_serial.sh`, environ 4 min de tests au total)

- `env -u PYTHONUNBUFFERED BROTRADING_KEYRING=memory .venv/bin/python -m pytest tests/acceptance/test_d041_renfort.py -q -p no:cacheprovider`
  → `1 passed in 5.54s`
- Même commande avec `PYTHONPATH=…/review_d041/mut D041_MUTANT=delay0`, puis `=nocancel`, deux fois `failed`
  (sortie dans `scratchpad/review_d041/mutants.out`).
- `…pytest "tests/acceptance/test_d036_renfort.py::test_b_open_orders_are_canceled_at_the_end_of_duration_on_every_platform"`
  : 8 fois au repos, 8 `passed`. Sous charge (8 boucles `python3 -c "while True: pass"` sur 4 cœurs) : D-041
  3 sur 3, D-036 B 3 sur 3 (sortie dans `scratchpad/review_d041/batch.out`). Les boucles ont été tuées
  (aucune ne reste).
- `uv export` en lecture seule, avec les trois combinaisons de `UV_LOCKED`, `UV_FROZEN` et `--frozen` (§3, m-4).
- `.venv/bin/ruff check` sur les 4 fichiers : `All checks passed!`

Aucun fichier du dépôt n'a été modifié ; aucun appel réseau vers une API de trading ; aucun `.env` lu.
