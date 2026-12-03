# Relecture isolée D-034 : `tests/conftest.py`, retrait de `PYTHONUNBUFFERED` des sous-processus

**Verdict : ACCEPTÉ**

Diff relu : `scratchpad/d034/conftest.diff`, identique octet pour octet à `git diff tests/conftest.py` de l'arbre de travail. Nouvelle fonction `_child_env()` (`tests/conftest.py:66-76`) : copie de `os.environ`, `pop("PYTHONUNBUFFERED")` (`:74`), puis `PYTHONUTF8=1`. Elle est utilisée par `run_py` (`:84`) et `uv_cli` (`:101`). Les `env` passés par les tests sont appliqués ensuite (`:85-86`, `:102-103`), et aucun test ne remet `PYTHONUNBUFFERED`. Rien dans `src/` ni dans les dépendances installées ne lit `PYTHONUNBUFFERED` ou `sys.flags.unbuffered` (recherche dans `src` et `.venv/.../site-packages`, sans résultat). Le seul effet du diff est donc le mode de tampon de `sys.stdout` et `sys.stderr` dans les enfants.

Remarques non bloquantes à la fin (§6).

---

## 1. Le diagnostic est-il juste ? Oui, et il est reproduit.

**Mécanisme.** Python 3.13.18 de `.venv`, sortie vers un tube :

| Environnement | `sys.stdout` | `sys.stderr` |
|---|---|---|
| `PYTHONUNBUFFERED=1` | `write_through=True`, couche `FileIO` (aucun tampon) | idem |
| sans | `BufferedWriter`, `line_buffering=False` (tampon par blocs) | `BufferedWriter`, `line_buffering=True` |

`print(a, b, flush=True)` appelle `write(a)`, `write(" ")`, `write(b)` puis `write("\n")`. Avec `write_through` sur un `FileIO`, chaque morceau devient un appel système `write(1, …)`. Sans la variable, les morceaux s'accumulent dans le tampon et `flush=True` les envoie en **un seul** `write`.

**Mesures (essais dans le scratchpad).**
- `strace -f -e trace=write` sur le scénario `LIVE_BUILD` réel (`tests/acceptance/test_it11_polymarket.py:263-279`, rejoué par `scratchpad/d034/essai_it11.py`, traces `strace_avec_PYTHONUNBUFFERED.txt` et `strace_sans_PYTHONUNBUFFERED.txt`) :
  - le journal de Nautilus est écrit par un **autre thread** (TID distinct du thread principal Python), **directement sur le fd 1**, à raison d'**un `write` par ligne de journal** ;
  - avec `PYTHONUNBUFFERED=1`, le thread Python écrit `"CONSTRUIT"`, `" "`, `"LiveNode"`, `"\n"` en quatre `write`, et le thread Rust en glisse entre eux. Dans la trace : `write(1,"CONSTRUIT")`, Rust `write(1,"…Set client POLYMARKET routing…",126)`, `write(1," ")`, Rust `write(…,131)`, `write(1,"LiveNode")`, Rust `write(…,139)`, `write(1,"\n")`. La sortie capturée (`sortie_coupee_avec_PYTHONUNBUFFERED_0.txt:66-68`) a la même forme que l'échec d'origine (`it11_echec.txt`) ;
  - sans la variable, on a un seul `write(1, "CONSTRUIT LiveNode\n", 19)`, même s'il est **simultané** avec un `write` du thread Rust : la trace montre `<unfinished …>` sur les deux, et la ligne reste entière. Les écritures de moins de `PIPE_BUF` (4096 octets) sur un tube sont atomiques (POSIX).
- Fréquence : 40 exécutions de `LIVE_BUILD` dans chaque mode. Avec `PYTHONUNBUFFERED=1`, **2/40 échecs** (ligne `CONSTRUIT` coupée : `sortie_coupee_avec_PYTHONUNBUFFERED_5.txt`, `_38.txt`). Sans, **0/40**. Plus 1/1 sous strace avec la variable, contre 0/1 sans.
- L'environnement de développement pose bien `PYTHONUNBUFFERED=1` (`env`). La CI (`.github/workflows/ci.yml:21-22`) ne pose que `PYTHONUTF8`. **Le diff ramène donc les tests lancés en développement au mode où la CI exécute déjà les oracles.** Il ne crée pas de mode nouveau.

Conclusion : le diagnostic du brief (« le journal de Nautilus, écrit par un thread Rust sur la même sortie, s'intercale entre les écritures séparées d'un `print` à plusieurs arguments ») est exact. La docstring de `_child_env` (`tests/conftest.py:67-72`) le décrit fidèlement.

## 2. Le diff affaiblit-il un test ? Non.

Un comportement non tamponné ne peut compter que dans cinq situations : sous-processus tué (délai, signal), `os._exit`, `abort`, `print` sans `flush` lu après une fin anormale, ou lecture en flux. Je les ai cherchées dans **tous** les usages (`grep` de `os._exit|SystemExit|exit(|signal|kill|abort|Popen|sys.stdout|write(` dans `tests/acceptance` et `tests/fixtures`) :

- **Délai** : `run_py` et `uv_cli` appellent `subprocess.run(..., timeout=…)` (`tests/conftest.py:87-90`, `:106-109`). Un dépassement lève `TimeoutExpired`, que la fixture ne rattrape pas : le test échoue **avant** toute assertion sur la sortie, dans les deux modes. Rien ne change.
- **Signal, `os._exit`, `abort`, plantage voulu** : aucun dans les scénarios ni dans les doublures (`tests/fixtures/*`, où il n'y a aucun `print` ni aucune écriture directe). Tous les scénarios `run_py` se terminent par `sys.exit(main(argv))` (ou par la fin du script pour `LIVE_BUILD`). Tous les `uv_cli` lancent la commande `brotrading`, qui termine par `sys.exit(main())`. La finalisation de Python vide donc toujours `stdout`. Les codes non nuls attendus via ces fixtures (`test_it04_strategies.py:122-124`, `test_it06_paper_e2e.py:51-53`) sont des `return` de `main`, pas des plantages.
- **`print` sans `flush=True`** : dans les scénarios lancés par les fixtures, aucun. Les 42 `print` des scénarios ont tous `flush=True`. Les seuls `print` sans `flush` sont `test_it03_modes.py:87,89`, hors fixture, sans Nautilus et avec une fin normale (voir §4).
- **Lecture en flux** : aucune via les fixtures. `subprocess.run` + `capture_output` ne lit qu'à la fin. IT-13 et IT-15 lancent `uv_cli` dans un `ThreadPoolExecutor`, mais se synchronisent par une connexion TCP (`test_it13_tv_webhook.py:310-318`), pas par la sortie, et lisent `result.text` après la fin.

**Inventaire des usages** et effet du diff. « Renforcé » signifie : la ligne lue par le test ne peut plus être coupée par le journal Rust.

| Appel | Scénario / sortie observée | Fin | Effet |
|---|---|---|---|
| `test_d022_renfort_lot2.py:416` (test 391-433) | `run --live`, journal Python (`ordre rempli : buy`, `_oracle` `:54-58`) | `sys.exit(main)` | aucun (un enregistrement = un `write`) |
| `test_d024_renfort_lot2.py:766` (test 740-778) | idem (`ordre envoyé : market sell`) | `sys.exit(main)` | aucun |
| `test_d024_renfort_lot3.py:196` (`swap_run` 159-199) | `print` multi-arguments ESSAI/REMPLI/POSITION/SOLDES/SOL_EXACT (`:75-121`), `Run.lines` `startswith` (`:142-143`), `lines[-1]` (`:601`) | `sys.exit(main)` | renforcé |
| `test_d024_renfort_lot3.py:673` (`predict_run` 648-683) | ETAPE/REJETE (`:640-643`), `CRITICAL` (journal) | `sys.exit(main)` | renforcé |
| `test_d027_renfort.py:753` (`node_run` 730-755) | POSITIONS/REMPLI/REJETE/ETAPE (`:647-695`), `lines` (`:713-714`), `assert not run.lines("REJETE")` (`:911`, `:951`) | `sys.exit(main)` | renforcé |
| `test_it07_jupiter_data.py:121` | journal Python (`ordre rempli`, prix) | `sys.exit(main)` | aucun |
| `test_it08_jupiter_exec.py:96` (`live_run` 75-99) | SOLDES (`:223`), `startswith` et `lines[-1]` (`:232-234`) | `sys.exit(main)` | renforcé |
| `test_it09_jupiter_predict_data.py:122` (`paper_run` 102-127) | COTE/INSTR (`:82-88`), `_quotes` découpe en exactement 6 champs (`:92-97`), INSTR (`:196`) | `sys.exit(main)` | renforcé |
| `test_it10_jupiter_predict_exec.py:157` (`live_run` 132-159) | SOLDES/ETAPE/FIN/REMPLI/REJETE/REFUSE (`:65-95`), `lines` (`:121-122`), `lines[-1]` (`:339`) | `sys.exit(main)` | renforcé |
| `test_it11_polymarket.py:287` (test 282-292) | `LIVE_BUILD` : `RESTE` (`:276`), `CONSTRUIT` (`:278`), assertions `:289-290` | fin du script | **corrigé** (le cas d'origine) |
| `test_it11_polymarket.py:510` (`paper_run` 499-513) | SUIVI…REFUSE (`:349-464`), `lines` (`:475-476`), absences `:603`, `:613` | `sys.exit(main)` | renforcé |
| `test_it12_kalshi_data.py:188` (`kalshi_run` 164-190) | COTE/INSTR (`:126-132`), `_quotes` (`:136-150`), INSTR (`:365`) | `sys.exit(main)` | renforcé |
| `test_it20_kalshi_exec.py:275` (`kalshi_live` 239-277) | SOLDES…REFUSE (`:89-179`), `lines` (`:203-204`), `lines[-1].split()` (`:224`), absence `:463` | `sys.exit(main)` | renforcé |
| `uv_cli` : `test_d022_renfort_lot2.py:51` (13 tests), `test_d024_renfort_lot2.py:56` (7 tests), `test_it00_socle.py:16`, `test_it04_strategies.py:110,117,122`, `test_it05_risk.py:152` (4 tests), `test_it06_paper_e2e.py:12,17,39,51`, `test_it13_tv_webhook.py:331,360`, `test_it14_tv_ta.py:264`, `test_it15_research.py:367,381`, `test_it17_docs.py:264,266` | commande `brotrading` : journal Python (lignes `ORACLE … : (.*)` par regex), `_out`/`_err` | `sys.exit(main)` | aucun (déjà un `write` par enregistrement ; les lignes `_out` deviennent elles aussi d'un seul tenant) |

La mesure de délai d'IT-14 (`test_it14_tv_ta.py:269-271`, `slowest_ms < 50`) porte sur `self.ta.latest`, pas sur la sortie. Le tampon ne fait qu'enlever des appels système et ne masque rien.

## 3. Le diff fait-il passer à tort un test qui devrait échouer ? Non. C'est l'inverse.

Une assertion d'absence ne pourrait devenir vraie à tort que si un texte écrit en mode non tamponné ne l'était plus en mode tamponné. C'est impossible ici, pour trois raisons :
- toute écriture Python sur `stdout` dans les enfants est vidée sur-le-champ : `print(..., flush=True)` dans les scénarios ; `_out`/`_err` (`src/brotrading/cli.py:19-24`) ; journal via `StreamHandler.emit`, qui fait `write(msg + terminator)` puis `flush()` (`/usr/local/lib/python3.13/logging/__init__.py:1154-1155`). Les seules écritures sans `flush` explicite (`parser.print_help()`, `cli.py:467`) sont suivies d'une fin normale, qui les vide ;
- aucun enfant ne finit anormalement (§2) ;
- `stderr` reste tamponné **par ligne** sans la variable (mesuré : `line_buffering=True`). Une trace d'exception sort ligne à ligne même en cas d'arrêt brutal, et les ~129 assertions `… not in result.text` (dont `"Traceback" not in …`, les secrets, `"à l'écoute"`, `"ordre simulé"`) voient le même texte complet.

C'est l'**ancien** mode qui pouvait faire passer une absence à tort. Une ligne `COTE …` coupée par le journal Rust devient `COTE\x1b[1m…` : elle ne commence plus par `"COTE "`, échappe à `run.lines("COTE ")`, et l'assertion `test_it11_polymarket.py:613` (« aucune cote pour l'instrument retiré ») passerait même si la cote interdite était imprimée. Même chose pour un `split()` en 6 champs (`test_it09…:96`, `test_it12…:140`). Avec le diff, ces lignes sont atomiques : le diff **renforce** ces oracles.

## 4. Les sous-processus lancés hors fixtures ont-ils le même risque ? Non.

Ces tests héritent toujours de `PYTHONUNBUFFERED=1` en développement, ce que le diff ne change pas. Aucune de leurs assertions ne peut pourtant être coupée :

- **`test_d022_renfort_lot2.py:625-644`** (`test_sigterm_stops_cleanly`, `env = dict(os.environ, PYTHONUTF8="1")` `:630`, `stderr=STDOUT`) et **`test_d024_renfort_lot2.py:630-668`** (`_start` `:634`, lecteur en flux `_Reader` `:607-628`, SIGTERM et SIGHUP) : ils lancent un nœud Nautilus, donc le thread Rust écrit sur le même tube. Le mécanisme existe, mais **les marqueurs cherchés** (`"mode papier"` = `node.py:263`, `"arrêt propre"` = `node.py:378/384`, `"ORACLE on_start/on_stop appelé"` = `log.warning` des stratégies) sont tous des **enregistrements du journal Python**, donc un seul `write` contenant le texte et son `\n`, dans les deux modes. Une ligne Rust ne peut s'insérer qu'avant ou après un enregistrement, jamais dedans, et le lecteur ligne par ligne reçoit chaque marqueur entier. Sans la variable (CI), la lecture en flux marche aussi, puisque chaque enregistrement est vidé aussitôt. L'arrêt par SIGTERM ou SIGHUP passe par `loop.add_signal_handler` (`node.py:207-222`) et suit le chemin normal, qui vide les tampons. Le `proc.kill()` de secours ne sert qu'après un échec.
- **`test_it00_socle.py:21-26`** (`python -m brotrading --version`) : pas de nœud, pas de thread Rust. L'action `version` d'argparse écrit le message en un `write`, puis la sortie est normale. `:40` (`git check-ignore`) et `:65-69` (`secret_scan.py`) : seul le code de retour est vérifié.
- **`test_it03_modes.py:79-94`** (`python -c`, verrou) : pas de Nautilus, donc un seul écrivain. `print("REFUS", exc)` sans `flush`, mais avec une fin normale. `"REFUS"` et `"déjà"` sont chacun contenus dans un seul morceau. Aucun risque, quel que soit le mode.

Le diff couvre donc tous les endroits où le problème se pose : les seuls `print` à plusieurs arguments lus pendant qu'un nœud tourne passent tous par `run_py`. Il n'y a pas lieu de toucher les tests gelés qui lancent leurs propres sous-processus.

## 5. Le code de BroTrading retarde-t-il une sortie observée ? Non.

- `src/brotrading/cli.py:19-24` : `_out`/`_err` = `print(text, file=…, flush=True)`, un seul argument. En mode tamponné : un `write("texte\n")` immédiat.
- `src/brotrading/logs.py:111-123` (`_Stdout`, qui relit `sys.stdout` à chaque `emit`) et `:144-149` : un `StreamHandler` standard, donc `write(msg + "\n")` + `flush()` par enregistrement. Le `RotatingFileHandler` (`:153-160`) écrit dans un fichier, lu par les tests après la fin du processus.
- `src/brotrading/venues/polymarket/setup.py:44-46` : `print(prompt, end="", flush=True)` avant `readline()`. L'invite part avant la lecture.
- `cli.py:325-331` (`_confirm_live`) : seulement sur un terminal. `input()` vide `stdout` avant de lire.
- `cli.py:27-35` (`_utf8_console`) : sans effet avec `PYTHONUTF8=1`, et `reconfigure` ne change pas le mode de tampon.
- Aucun `os._exit`, `abort` ni gestionnaire de signal qui court-circuite la finalisation (`node.py:170-222` note le signal et arrête proprement le nœud).

Rien de ce qu'écrit BroTrading n'attend dans le tampon au moment où un test l'observe.

## 6. Remarques (non bloquantes)

1. L'atomicité face au thread Rust n'est garantie que pour une écriture de `PIPE_BUF` octets au plus (4096 sous Linux). Les lignes d'oracle en font quelques dizaines. Un enregistrement très long (trace d'exception) reste non atomique, dans les deux modes : rien ne change.
2. Côté produit, hors du périmètre de D-034 : chez un utilisateur qui pose `PYTHONUNBUFFERED=1`, `_out(text)` part en deux `write` (`text`, puis `"\n"`). Le défaut serait seulement cosmétique, et `_out` ne sert pas pendant `run`, où la sortie passe par le journal.
3. La docstring du module (`tests/conftest.py:1-7`) pourrait mentionner que les sous-processus ne reçoivent pas `PYTHONUNBUFFERED`. Facultatif : celle de `_child_env` le dit déjà, avec la référence D-034.

## Pièces (scratchpad `d034/`)
- `essai_it11.py` : rejoue `LIVE_BUILD` N fois avec et sans la variable (option `strace`).
- `strace_avec_PYTHONUNBUFFERED.txt`, `strace_sans_PYTHONUNBUFFERED.txt` : écritures par thread.
- `sortie_coupee_avec_PYTHONUNBUFFERED_{0,5,38}.txt` : les trois sorties coupées observées, toutes avec la variable.
- `resultat_it11.txt` : passage de `tests/acceptance/test_it11_polymarket.py` avec le diff (voir ci-dessous).

## Contrôle par pytest
`BROTRADING_KEYRING=memory .venv/bin/python -m pytest tests/acceptance/test_it11_polymarket.py -q -p no:cacheprovider`, diff présent dans l'arbre, environnement du lanceur avec `PYTHONUNBUFFERED=1`, lancé seul après `scratchpad/wait_pytest.sh` : **22 passed in 33.77s** (rc=0, 06:05:32 → 06:06:06 UTC ; `resultat_it11.txt`). Ce passage unique ne prouve pas l'absence d'échec intermittent : c'est le rôle des 40 + 40 essais et des traces du §1.

## Incident de méthode (à connaître du coordinateur)
Ma première boucle d'attente (`until ! ps aux | grep -q "[p]ytest"` dans la même commande que `python -m pytest`) se bloquait sur elle-même. En l'arrêtant, j'ai tué vers 05:42 UTC le processus 30699 (`timeout 3600 bash -c 'until ! ps aux | grep -q "[p]ytest"…'`, lancé vers 05:39:34 par le shell 30693). Je le croyais à moi, mais **il n'était pas à moi** : mon propre lanceur était le 31446, démarré à 05:41:39. Si une autre session attendait par cette commande, sa chaîne `&&` s'est arrêtée là, et la course de tests qui devait suivre n'a pas eu lieu. Je l'ai remplacée ensuite par le script du coordinateur.

## Arbre modifié pendant la relecture
D'autres sessions ont avancé le dépôt pendant la relecture : commit `e664f8d` (oracle IT-16 gelé), et dans l'arbre de travail, non commités, `src/brotrading/cli.py` (+46 lignes), `doctor.py` et `probe.py`. Le diff de `tests/conftest.py` est resté identique à `conftest.diff`. `test_it16_doctor.py` n'utilise ni `run_py`, ni `uv_cli`, ni `subprocess`. Le nouveau code écrit par `_out`/`_err` et par `print(prompt, end="", flush=True)` (`probe.py:36`). Les conclusions des §2 à §5 ne changent pas.
