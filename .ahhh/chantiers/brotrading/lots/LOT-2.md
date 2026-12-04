# LOT-2 · Stratégies, règles, RiskGuard, nœud, papier FAKE

- **But** : `brotrading run` tourne en papier sans aucune clé ; la stratégie se change par son nom ; aucun ordre n'atteint le marché sans les règles et le RiskGuard.
- **Items** : IT-04 (CA-2), IT-05 (CA-10), IT-06 (CA-1).
- **Dépend de** : LOT-1. **Risques** : R-001, R-005 ; hypothèses H-009 (reformulée), H-010.
- **Oracles gelés** : `test_it04_strategies.py`, `test_it05_risk.py`, `test_it06_paper_e2e.py`.
- **Contrat visible** : D-017 (BroStrategy, codes de refus, marqueurs du journal, FAKE).

## Fichiers écrits
- `src/brotrading/strategies/` :
  - `base.py` (`BroStrategy`) ;
  - `registry.py` (`discover`, `StrategyError`) ;
  - `builtin/{demo,ema_cross,tv_signal,threshold}.py`.
- `src/brotrading/{risk,rules,node,logs}.py`, `src/brotrading/venues/fake.py`, `src/brotrading/signals/hub.py` (files bornées, vidées par la minuterie du nœud).

## Critères testables
1. `strategies list` montre les quatre stratégies intégrées et les stratégies maison (`strategies/*.py` à côté de la config), avec leur origine.
   - Une classe qui n'hérite pas de `BroStrategy` est refusée (message « BroStrategy »).
   - Un nom inconnu liste les noms disponibles.
   - Les `Params` sont validés, y compris les contraintes croisées (`ema_cross` : `fast < slow`).
2. `strategy:` dans la config, ou `--strategy` en ligne de commande, choisit la classe lancée ; `self.params` reçoit `strategies.<nom>`.
3. RiskGuard :
   - ordre de contrôle : kill switch, liste blanche, valeur en USD connue, plafond par ordre, perte du jour (réalisé + latent) ;
   - un refus est journalisé avec son code ;
   - un ordre qui réduit l'exposition passe le kill switch, la perte du jour et la liste blanche.
4. Règles de forme d'ordre (`rules_for(plateforme).check(OrderShape)`), sans paramètre de mode :
   - Jupiter : MARKET ; achat en quote, vente en base ;
   - Jupiter Prediction : MARKET ; achat d'au moins 5 USD ;
   - Kalshi : LIMIT, prix strictement entre 0 et 1 ;
   - Polymarket : prix entre 0 et 1 ;
   - FAKE : quantité positive.
5. Nœud papier réel :
   - `self.submit_order` surchargé est intercepté (« ordre refusé (MAX_ORDER_USD) ») ;
   - `Strategy.submit_order(self, o)` est borné par `LiveRiskEngineConfig.max_notional_per_order` (« refusé par le moteur de risque ») ;
   - aucun fill dans les deux cas.
6. Kill switch :
   - posé pendant la course, il annule les ordres ouverts (« ordre annulé ») ;
   - avec `flatten`, il liquide (« liquidation », « ordre rempli : SELL ») ;
   - il refuse ensuite tout ordre qui augmente l'exposition (`KILL_SWITCH`) ;
   - posé avant la course, il bloque dès le premier ordre.
7. Trois exceptions d'une stratégie posent le kill switch, dont la raison contient « erreur ». Le processus finit par « arrêt propre », code 0.
8. `run` en papier depuis `init`, sans clé :
   - le journal contient « mode papier », « stratégie : demo », « ordre simulé », « ordre rempli » et « arrêt propre » ;
   - aucun secret n'apparaît, ni à l'écran ni dans `logs/brotrading.log` ;
   - l'arrêt suit `--duration`.
9. Plateformes :
   - une plateforme activée sans prérequis (`jupiter_predict` sans clé) est exclue avec un WARN, et les autres tournent ;
   - si aucune plateforme n'est activée : erreur claire (« aucune plateforme »).

## Commandes de preuve
- `uv run python scripts/verify.py --item IT-04`, puis `--item IT-05`, puis `--item IT-06`
- `uv run python scripts/verify.py --full`
- `uv run python scripts/verify.py --e2e`

## Règles d'implémentation propres au lot
- Un seul `LiveNode` par processus. Aucun appel Nautilus hors du thread du nœud. `with_delay_post_stop_secs(0)` en papier.
- Papier : Sandbox (`add_simulated_exec_client`, `with_reconciliation(False)`), soldes en USD pour FAKE.
- Le plafond du moteur couvre les instruments connus au démarrage. Un instrument découvert en cours de route n'a pas de plafond moteur : la limite est écrite dans le README (lot 8).

## Hors périmètre
- Les vrais adaptateurs (lots 3 à 6), le webhook et la TA (lot 7). Ici, `tv_signal` et `threshold` s'enregistrent et valident leurs `Params`, sans source réelle.
