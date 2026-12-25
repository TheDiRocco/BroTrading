# Journal du chantier sol-updown-15m

> **Écrit pour** : l'humain, et pour moi après une compaction. **Ajouts seulement, en fin de fichier.**
> **Fuseaux** : UTC, puis heure de Zurich (UTC+1).
> **Sorties brutes** : `raw/` (ignoré par git). Données d'étude : `.ahhh/run/data/` (ignoré par git, re-téléchargeables, révision notée).

## Lancement

- **Mandat (verbatim, 2026-12-22)** : « c'est fait, le tag v0.1.0 est posé
  + Demande de features / comportement
  Je veux automatiser Claude sur l'utilisation du trading de prédiction up and down du Solana sur 15 min depuis l'API Jupiter. Comprends ce qu'est ce type de trading (style Polymarket) et vérifie les documentations jupiter.ag sur l'API pour voir ce qui est dispo et comment l'automatiser.
  Tu étais en train de terminer quelque chose puisque tu m'as demandé de terminer un tag via des cmd, fini ce scope puis poursui via la rigueur /ahhh-autonomous-bro sur la feature predictions market que j'ai demandé.
  l'idée est que je handover un LLM appelé via Azure Foundry la lecture de données via TradingView (MCP, API, tu décides le mieux tant qu'il a toutes les informations).
  Pour enfin l'aider à prendre des décisions sur up ou down et trade sur jupiter. Avant de build il faut définir la stratégie de trading pour décider - suis tes recommendations après audit et analyses approfondies sur le sujet »
- **Périmètre précédent clos** : tag `v0.1.0` → `755953d` = `main` (`git ls-remote`, 19:05Z).
- **Procédure** : ahhh-autonomous-bro, tier **L** (paiement réel, secrets, signature : frontière de confiance critique). Branche imposée par la machine : `claude/loving-einstein-ag5cc1` (alignée sur `main`).
- **Règles tenues** : aucun ordre réel, aucun appel payant, aucune clé lue ou écrite ; push sur la seule branche de session ; aucune PR sans demande ; aucun identifiant de modèle dans les commits hors pied imposé.

### Interprétation

- « automatiser Claude » + « un LLM appelé via Azure Foundry » : le décideur est un modèle **Claude déployé dans Microsoft Foundry** (H-001). Le nom du déploiement est un réglage.
- « suis tes recommandations » : la stratégie est définie, mesurée sur données réelles et écrite **avant** le code, sans validation intermédiaire ; si les données disent « pas d'avantage », c'est écrit franchement et le bot est construit pour ne pas miser sans preuve.
- « trade sur jupiter » : exécution par l'API Jupiter Prediction ; premier ordre réel fait par l'humain (geste de prod).

### Variables

| Variable | Valeur | Classe | Source |
|---|---|---|---|
| Actif, durée | SOL, tours de 15 min | explicite | brief |
| Plateforme d'exécution | Jupiter (API Prediction) | explicite | brief |
| Décideur | LLM via Azure Foundry | explicite | brief |
| Modèle | Claude, déploiement au choix de l'humain | déduite (H-001) | « automatiser Claude » |
| Données | TradingView, plus ce qui manque à la décision | explicite + délégation | « tant qu'il a toutes les informations » |
| Mode par défaut | papier | déduite | invariant du projet (D-002) |
| Mise, budget LLM | à fixer par défaut prudent | inconnue | plafonds actuels : 10 USD par ordre, 25 USD de perte par jour |
| Poste | Windows de l'humain | déduite | chantier précédent |

### Critères d'acceptation

| # | Quand… | Alors… | Vérifié par |
|---|---|---|---|
| CA-1 | on veut comprendre ce marché | règles, règlement, frais, API et limites sont décrits et sourcés | gate G2, `docs/UPDOWN.md` |
| CA-2 | avant toute ligne de code du bot | la stratégie est écrite, mesurée hors échantillon sur des cotes réelles, frais compris, avec son critère de réfutation | gate G4, `docs/STRATEGIE_UPDOWN.md` |
| CA-3 | un tour SOL 15 min est ouvert chez Jupiter | le bot le trouve seul, avec ses bornes, son prix de départ et ses cotes ; s'il n'y en a pas, il le dit et ne mise pas | test (doublure), puis `doctor` chez l'humain |
| CA-4 | un point de décision arrive | le LLM reçoit un instantané complet et daté (TradingView multi-horizons, prix, volatilité, cotes, juste valeur) et rend une décision validée par un schéma strict | test |
| CA-5 | le LLM est lent, refuse, répond hors schéma ou est en panne | aucun ordre, et la raison est journalisée | test |
| CA-6 | le bot tourne en papier | les achats sont simulés au prix demandé, frais compris, puis réglés à 1 ou 0 selon la vraie issue ; un rapport compare le LLM, le modèle et le marché | test, puis papier chez l'humain |
| CA-7 | le bot est en live, avec les consentements existants | l'achat passe par RiskGuard, kill switch, plafond par tour et par jour ; jamais deux ordres pour une décision | test (doublure) |
| CA-8 | chaque décision est prise | elle est rejouable : entrées, sortie, coût, latence et issue sont gardés | test |
| CA-9 | l'humain branche Azure | clé du coffre ou Entra ID, jamais dans la config ni dans le journal ; coût LLM plafonné par jour | test |
| CA-10 | on rejoue toute la vérification | aucune régression ; CI verte Linux et Windows | `verify --full`, CI |

### Tolérances et délégation

- Coût externe : 0. Périmètre : aucun ajout hors CA. Qualité : aucune régression. Risque : aucun risque H sans réponse.
- Réversible : je décide. Dépense, clé, ordre réel, accès réseau : l'humain.

## Synthèse (réécrite à chaque gate)

| Phase / lot | État | Preuve |
|---|---|---|
| P0 | OK (G0) | ce fichier |
| P1-P2 | OK (G1, G2) | `recherche/`, `etude/`, `REGISTRE.md` |

## Constats et améliorations relevés en route

1. `v0.1.0` : le connecteur `jupiter_predict` ne connaît que des marchés déclarés à l'avance ; un marché de 15 min change d'identifiant à chaque tour.

## Entrées (ajouts en fin de fichier)

| Quand (UTC · Zurich) | Phase | Type | Action | Résultat et preuve |
|---|---|---|---|---|
| 2026-12-22 19:05Z · 20:05 | P0 | LANCEMENT | tag v0.1.0 vérifié, dossier créé | `git ls-remote` : `refs/tags/v0.1.0^{}` = `755953d` |
| 2026-12-22 19:07Z · 20:07 | P0 | ACTION | sonde réseau | 403 du proxy : api.jup.ag, polymarket, binance, pyth, tradingview, azure ; ouverts : GitHub (dépôt du projet), PyPI, Hugging Face |
| 2026-12-22 19:08Z · 20:08 | P2 | CONSTAT | Jupiter Forecast (`provider=bisonfi`) n'annonce que BTC 15 min ; route cachée `GET /events/crypto/timed` avec `sol` et `15m` dans la source de Jupiter | dépôt `jup-ag/docs` `dc68f36`, `prediction/forecast.mdx`, `.claude/rules/product-learning.md` (Open Questions, 2026-07-02) |
| 2026-12-22 19:10Z · 20:10 | P2 | CONSTAT | historique réel trouvé : SOL 15 min, 143 jours, barres de 10 s, avec Binance et Chainlink | HF `RabbitGo777/polymarket-updown-10s` révision `ad28cc9`, CC-BY-4.0 |
| 2026-12-22 19:14Z · 20:14 | P2 | ACTION | études e01 à e06 sur 12 743 tours SOL et autant de BTC | règle du tour confirmée à 99,76 % ; marché mieux calibré que la juste valeur et que l'apprentissage statistique ; aucune de ~40 règles positive sur les deux périodes (`raw/etude/`, scripts `etude/e01..e06`) |
| 2026-12-22 19:18Z · 20:18 | P2 | ACTION | étude e08, retour à la moyenne | −0,9 à −2,8 c en août-octobre, +1,2 à +2,4 c en novembre-décembre : candidat, non prouvé |
| 2026-12-22 19:20Z · 20:20 | P2 | ACTION | pilote LLM à l'aveugle (e07, e09), 400 tours, issues cachées | Brier LLM 0,2264, marché 0,2270 (gain +6,3e-4 ± 8,1e-4) ; 22 paris, −5,0 c ± 9,9 : non concluant (`preuves/pilote/score.txt`) |
| 2026-12-22 19:20Z · 20:20 | P2 | SPIKE | marchés ajoutés après le démarrage du nœud | réussi sur Nautilus rc10 : ajout, abonnement, remplissage sur deux tours ; aucun règlement à l'échéance (`etude/spikes/s01_marche_dynamique.py`) |
| 2026-12-22 19:21Z · 20:21 | P2 | ACTION | étude e10, liquidité et taille de la porte de preuve | 5 USD servis dans 99,9 % des tours ; avantage net de 5 points : porte franchie en ~760 paris (médiane) ; de 1 point : 10 % de chances en 3 000 paris |
| 2026-12-22 19:22Z · 20:22 | P2 | ACTION | recherches A, B, C, D rendues ; stratégie écrite avant tout code | `recherche/`, `docs/STRATEGIE_UPDOWN.md` |
| 2026-12-22 19:28Z · 20:28 | P2 | ACTION | accès réseau accordé par l'humain : api.jup.ag, developers.jup.ag, api.exchange.coinbase.com, api.kraken.com (lecture) | carte approuvée dans l'app |
| 2026-12-22 19:29Z · 20:29 | P2 | CONSTAT | **SOL 15 min existe sur Jupiter**, fournisseur `polymarket`, chemin par keeper déjà géré par notre connecteur | `GET /events/crypto/timed?subcategory=sol&tags=15m` : 28 tours, passés et à venir ; `POLY-<n>-0` = Up, `POLY-<n>-1` = Down, `buyNoPriceUsd` nul : Down s'achète en OUI de `-1` |
| 2026-12-22 19:30Z · 20:30 | P2 | CONSTAT | doc en ligne : frais = grille 0,07·p·(1−p) arrondie au cent ; achats refusés depuis US, Corée du Sud, Australie ; réclamation automatique sous 24 h | `developers.jup.ag/docs/prediction.md`, lue le 22/12 |
| 2026-12-22 19:32Z · 20:32 | P2 | SPIKE | règlement papier par `InstrumentClose` | réussi : position fermée à 1 (+4,62 USDC) ou 0 (−5 USDC), solde juste, `on_instrument_close` reçu (`etude/spikes/s02_reglement.py`) |
| 2026-12-22 19:32Z · 20:32 | P2 | CONSTAT | Jupiter publie l'issue 18 s après la fin (`resolveAt` 19:30:18Z) | `raw/api/direct.jsonl`, `etude/e12_direct.py` |
| 2026-12-22 19:35Z · 20:35 | P3 | GATE G3 | plan et 10 items écrits | `docs/PLANNING_UPDOWN.md`, `FEATURES.json` |
| 2026-12-22 19:36Z · 20:36 | P4 | ACTION | pré-mortem confié à un relecteur neuf | sous-agent, lecture seule |
| 2026-12-22 19:40Z · 20:40 | P4 | GATE G4 | pré-mortem rendu : 12 objections, 11 retenues en tout ou partie | `REGISTRE.md`, U-O01 à U-O12 |
| 2026-12-22 19:42Z · 20:42 | P6 | CONSTAT | bougies Coinbase servies par un cache vieux de 250 s sans bornes de temps ; avec `start` et `end`, retard nul | `etude/e14_retard_bougies.py` |
| 2026-12-22 19:46Z · 20:46 | P6 | PREUVE | premier pari papier sur un vrai tour Jupiter : 16,13 contrats Up à 0,31 ; réglé à 1 à 20:00:18Z par l'issue publiée, solde juste | scratchpad, `reel/run.log` |
| 2026-12-22 20:14Z · 21:14 | P6 | LOTS 1 à 4 | UD-01 à UD-10 verts un par un ; relecture finale lancée | `tests/acceptance/test_ud*.py` |
| 2026-12-22 20:26Z · 21:26 | P7 | RELECTURE | mesure et usage : quatre biais corrigés | `REGISTRE.md`, U-O13 à U-O21 |
| 2026-12-22 20:34Z · 21:34 | P7 | RELECTURE | argent et sécurité : huit défauts prouvés, corrigés, tests d'abord rouges | `REGISTRE.md`, U-O22 à U-O29 |
| 2026-12-22 20:52Z · 21:52 | P7 | PREUVE | suites vertes une par une : ud01 27, ud02 20, ud03 6, ud04 31, ud05 40, ud06 14, ud07 17, ud08 28, ud09 14, ud10 8 ; anciennes : it00 à it20, d020, d022, d024, d036, d040, d041 | sorties locales |
| 2026-12-22 20:53Z · 21:53 | P7 | ACTION | oracles gelés (12 fichiers), `verify.py --fast` lancé sur la version gelée | `FEATURES.json` |
| 2026-12-22 21:10Z · 22:10 | P7 | PREUVE | `verify.py --fast --features sol-updown-15m` sur la version gelée : 12 verts, 0 échec, verdict VERT | `.ahhh/run/verify/20261222T211044Z-fast.log` |
| 2026-12-22 21:10Z · 22:10 | P7 | PREUVE | vraie API, papier : 5 tours décidés, 4 réglés à la vraie issue, dont un après redémarrage | `updown report` |
| 2026-12-22 21:10Z · 22:10 | P7 | CONSTAT | CI verte sur `1c4af8b` (lots 1 et 2) ; échec Windows sur `91d5609`, ancien test minuté `d022::test_second_kill_with_flatten_liquidates`, sans rapport avec le code ; version finale `74df9a3` en cours | GitHub Actions |
| 2026-12-22 vers 22:55Z · 23:55 | P7 | ACTION | fusion dans `main` (`0be11de`), sur accord de l'humain, CI verte Linux et Windows (`74df9a3`) | GitHub |
| 2026-12-23 04:53Z · 05:53 | P6 | ACTION | accord de l'humain (« Oui go ») pour les constats 3 et 4 : U-D11, U-D12, tests d'abord rouges | `test_ud11`, `test_ud12` |
| 2026-12-23 05:20Z · 06:20 | P6 | PREUVE | vraies bougies de Coinbase et de Kraken : dix intervalles servis, notes proches entre les deux | lecture publique |
| 2026-12-23 05:16Z · 06:16 | P6 | CONSTAT | relecture indépendante : huit défauts, tous reproduits puis corrigés (U-O30 à U-O37) | `REGISTRE.md` |
| 2026-12-24 11:36Z · 12:36 | P6 | ACTION | demande de l'humain : premier essai sur macOS, papier seulement, corriger ce qui casse ; branche `claude/macos` | `REGISTRE.md`, U-D13, U-D14 |
| 2026-12-24 11:48Z · 12:48 | P6 | PREUVE | suite complète de `main` (`32e31d2`) sur Mac : 978 verts, 1 ignoré (Windows seulement) | 6 morceaux parallèles |
| 2026-12-24 12:01Z · 13:01 | P6 | PREUVE | vraie API, papier : tour 12:45 décidé (abstention, aucun LLM configuré) puis réglé à la vraie issue (« up ») ; 4 ordres simulés remplis sur les vraies cotations SOL/USDC de Jupiter | `updown report`, journal du bot |
| 2026-12-24 12:01Z · 13:01 | P6 | CONSTAT | U-D13 faisait écrire les tests dans le vrai `~/.brotrading` : dossier personnel isolé par `tests/acceptance/conftest.py`, fichiers retirés | suite rejouée |
| 2026-12-24 12:06Z · 13:06 | P6 | PREUVE | suite complète de `claude/macos` sur Mac : 983 verts, 1 ignoré, en 483 s ; `~/.brotrading` intact | 11 morceaux parallèles |
| 2026-12-24 19:17Z · 20:17 | P6 | ACTION | enregistrement des flux de SOL (U-D15), demande de l'humain ; tests d'abord rouges, 12 bugs réintroduits tous attrapés ; défaut trouvé à la relecture et corrigé : un quota dépassé (429) sur les flux mettait le carnet en pause ; premier relevé réel : 5,26 M$ achetés et 4,35 M$ vendus en 5 min | `test_ud15`, `updown/flux.jsonl` |
| 2026-12-24 21:06Z · 22:06 | P6 | CONSTAT | CI de `1222b2a` : Linux vert, Windows rouge sur un test de `test_ud11` (`test_ud07` vert cette fois). Deux causes : test trop serré, et drapeau d'arrêt levé trop tard dans le bot ; les deux corrigées (U-D16), tests d'abord rouges | run 51653370444, `test_ud11` |
| 2026-12-24 22:08Z · 23:08 | P6 | ACTION | règle TradingView (U-D17) appliquée au code et à toute la doc ; outil de validation ; script Pine essayé hors ligne (PineTS 0.13.2) sur 5 séries réelles de Coinbase : 31 valeurs identiques, EMA 50 vue par Claude à 5 pb au plus en 60 min | `test_ud17`, `docs/VALIDATION_TRADINGVIEW.md` |
| 2026-12-25 00:05Z · 01:05 | P6 | CONSTAT | CI de `ec2e978` rouge, Linux et Windows : empreinte mal calculée, et test du plafond par jour qui passait minuit ; corrigés (U-D19). CI de `afd7269` verte sur les deux systèmes | runs 51677802883, 51670544471 |
| 2026-12-25 10:31Z · 11:31 | P7 | ACTION | accord de l'humain (« Fusionner si CI verte ») : `claude/macos` (U-D13, U-D14) réunie à la branche de session ; `main` avance si la CI de l'ensemble est verte | `REGISTRE.md` |
| 2026-12-25 12:10Z · 13:10 | P7 | PREUVE | CI de `1164616` verte, Linux et Windows ; `main` avancé de `32e31d2` à `1164616` sans forcer ; mise à jour rejouée depuis un clone resté à l'ancien `main` : `git pull`, `uv sync --locked`, `brotrading validate` marchent | run 51772219262 |
