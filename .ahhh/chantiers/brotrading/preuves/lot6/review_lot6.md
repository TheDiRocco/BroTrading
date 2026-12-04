# Relecture indépendante : lot 6 (Polymarket, `903ae98`) et code de D-027 (`62c494b`)

Relecteur neuf, 2026-12-03. Copie : `git archive 903ae98` sous
`/tmp/claude-0/-home-user-BroTrading/165c273c-b234-5fbe-a4cc-375086c3cfe3/scratchpad/review-lot6/copy`,
`.venv` lié, `PYTHONPATH=<copie>/src` (import vérifié : `brotrading` vient de la copie). Rien n'a été modifié
dans `/home/user/BroTrading`. Aucun appel réseau vers Polymarket, Polygon ou une API de trading. La copie a été
remise à l'état d'origine après chaque mutant (`diff -r` contre une seconde extraction : identique).

Les numéros de ligne renvoient à `903ae98`.

## Verdict : **conforme avec réserves**

- Aucun bloquant : je n'ai pas trouvé de chemin réaliste où une erreur de BroTrading fait perdre de l'argent
  réel sans limite. Le plafond par ordre tient partout, y compris sur le chemin `modify_order`, parce que le
  moteur de risque de Nautilus le revérifie.
- Deux majeurs, tous deux propres au choix de D-031 point 1 (Polymarket live par le client de Nautilus) :
  - **M-1** : `modify_order` contourne le kill switch, la liste blanche et la perte du jour ;
  - **M-2** : les ordres d'une session précédente, réconciliés par Nautilus comme `EXTERNAL`, échappent au
    kill switch, bloquent la liquidation sans le dire, et leurs fills n'entrent jamais dans le registre du PnL.
- Mineurs : un arrondi silencieux sous la précision, le minimum de 1 pUSD non contrôlé sur un GTC marchand,
  l'extrait de `setup` faux pour une clé de session, et des trous d'oracles (frais, borne D-027).
- Oracles : 37 mutants du lot 6, dont 32 tués. Sur les 5 survivants, 2 sont équivalents ou sans effet
  réel ; les 3 autres montrent des trous d'oracle (frais en papier, ventes en vol). Pour D-027 : 6 mutants
  de la relecture de chaîne, dont 3 survivants (trous d'oracle ; le code est juste).
- Le code de D-027 relu (`_chain_outcome`, `rpc.py`, inspection) suit le contrat. Il reste un risque
  résiduel rare (m-8).

Chiffres de base sur la copie intacte : IT-11 + IT-19, 34 passés en 35 s ; D-027, sous-ensemble de la
relecture de chaîne, 8 passés en 98 s. Tests de relecture : 2 passés en 7 s ; leur sortie donne les
constats R1 à R3 ci-dessous.

---

## 1. Conformité au contrat (question 1)

| Point | Tenu ? | Où |
|---|---|---|
| D-029 instruments (forme, doublons, même `load_ids` données et exécution) | oui | `config.py:234-263`, `venues/polymarket/__init__.py:151-157,217` |
| D-029 données Rust en papier et en live, `ENDPOINTS` | oui | `__init__.py:154-157` |
| D-029 papier : Sandbox CASH pUSD, `PolymarketFeeModel` | oui (frais non testés, voir mutants) | `__init__.py:163-181` |
| D-029 live : factory, `POLYMARKET-001`, champs explicites, `deposit` par défaut, funder | oui | `__init__.py:183-226`, `config.py:247-248` |
| D-029 / O-123 : retrait de `POLYMARKET_*` avec WARN, sans la valeur | oui | `__init__.py:91-101,149` |
| D-029 forme d'ordre : LIMIT, grille, bornes, minimum, IOC/FOK ≥ 1 pUSD, position longue, pas de `reduce_only` | oui, sauf m-1 (arrondi sous la précision) et m-2 (le minimum de 1 pUSD vaut pour tout ordre marchand) | `rules.py:182-220`, `strategies/base.py:390-405,578-587` |
| D-029 `markets polymarket` (ouverts, `positionIds` v2, `clobTokenIds` v1, autres versions écartées) | oui | `markets.py:194-220` |
| D-029 / O-126 `setup` : un seul « oui » avant tout appel, rien d'affiché, ni déploiement ni approbation | oui | `setup.py:99-123` |
| D-031 point 1 (client Nautilus hors file D-024) | **acceptable avec réserves** (§ 2.1, M-1, M-2) | |
| D-031 point 2 (prix exacts) | presque : `Price(valeur, 4)` arrondit sous la précision (m-1) | `base.py:398` |
| D-031 points 3 à 9 | oui | `base.py:636,718`, `base.py:682-692`, `redact.py:20-34`, `setup.py:44-47` |
| O-124 (`setup` affiche l'extrait juste) | non, pour un funder que le SDK classe en clé de session (m-3) | `setup.py:176-187` |
| O-127 (papier = live) | presque : m-1 et m-2 | |
| O-130 (instrument introuvable) | oui en papier ; en live, non vérifiable ici (voir § 6) | `base.py:682-692` |
| D-027 M2 (relecture de la chaîne après `Failed` ou 4xx) | oui : hauteur lue avant le statut, `confirmed`/`finalized` seulement, expiration stricte (`>`), 3 erreurs ou 150 s donnent le statut inconnu | `jupiter_predict/execution.py:615-649`, `jupiter/rpc.py:54-70` |
| D-027 M3 (inspection) | oui (lecture rapide) : Compute Budget compté, source ATA du mint vendu, destination attendue | `solana_tx.py` |

### 1.1 Jugement de D-031 point 1 (Polymarket hors de la file D-024)

Lu dans le Rust de la rc10 :
- **O-109 est tenu par Nautilus.** `submit_limit_order` part dans `spawn_task` (`execution/orders.rs:96`) :
  aucune attente dans le chemin de soumission.
- **Pas de double ordre dans la session.** Le soumetteur renvoie le même ordre signé : même hash, donc même
  `expected_venue_order_id` (`submitter.rs:220-266`). Une issue ambiguë donne `UnknownSubmitError`, suivie
  par réconciliation, jamais d'`OrderRejected` (`orders.rs:329-372`). La règle D-024 « après l'envoi, jamais
  de rejet net » est donc tenue par un autre moyen.
- **L'ordre reste visible.** Il est dans le cache dès l'envoi, et `pending()` le compte.

Le choix est donc défendable pour ce qui se passe dans la session. Deux protections de D-024 manquent
pourtant, et c'est là que porte la réserve :
- **le kill switch dans l'adaptateur** (défense en profondeur), d'où M-1 ;
- **la trace avant l'envoi** qui protège le redémarrage, d'où M-2.

L'affirmation de D-031 point 1, « un double envoi au redémarrage reste couvert par la réconciliation de
Nautilus seule », est inexacte pour BroTrading. La réconciliation alimente le cache de Nautilus, pas le
registre du PnL ni les crochets de la stratégie.

---

## 2. Majeurs

### M-1 · `modify_order` contourne les contrôles de BroTrading ; sur Polymarket, il signe un nouvel ordre
- **Où** : `strategies/base.py:517-576`. `BroStrategy` redéfinit `submit_order` et `cancel_order`, mais ni
  `modify_order`, ni `modify_orders`, ni `submit_order_list`. Polymarket les exécute :
  - la modification est une annulation suivie d'un remplacement signé (doc rc10, « Order modification ») ;
  - `submit_order_list` passe par `submit_order_list_command` (`execution/mod.rs:442-444`, `orders.rs:528`).

  Kalshi refuse `modify` (`kalshi/execution.py:321-329`), et Jupiter et JUPPRED ne font que du MARKET.
  Polymarket est donc la première plateforme où ce chemin envoie un ordre réel.
- **Prouvé en papier** (test de relecture R3, `tests/review/test_review_lot6.py` dans la copie) :
  1. un achat GTC de 10 à 0,20 est posé ;
  2. le kill switch est posé, et un nouvel achat est refusé avec `KILL_SWITCH` ;
  3. `self.modify_order(id, quantity=40)` est pourtant accepté (`MODIFIE … 40`), avant que la surveillance
     ne l'annule.
- **Scénario live** : une stratégie qui reprend son achat au repos à chaque cotation (un usage courant de
  Nautilus) :
  - la perte du jour est atteinte (`DAILY_LOSS`) ;
  - ses achats au repos ne sont pas annulés (seul le kill annule) ;
  - chaque `modify_order` signe un nouvel achat chez Polymarket, sans passer ni par la perte du jour, ni par
    la liste blanche, ni par les règles de BroTrading.

  Le moteur de risque de Nautilus revérifie le plafond par ordre sur la modification
  (`risk/src/engine/mod.rs:1089-1146`, `max_notional_per_order` posé dans `node.py:93`). Sous kill, la
  fenêtre est d'au plus `KILL_POLL_SECS` (1 s), le temps que `_bro_apply_kill` annule les ordres.
- **Correction** : dans `BroStrategy`, redéfinir `modify_order` et `modify_orders` :
  - soit les refuser (verdict `ORDER_SHAPE`, « modifiez par annulation puis nouvel ordre ») ;
  - soit les passer par les mêmes contrôles que `submit_order` (règles, puis `RiskGuard` sur l'ordre
    projeté).

  Redéfinir aussi `submit_order_list` pour qu'il refuse (même famille que O-074). Ajouter un cas IT-11 :
  `modify_order` sous kill et sous `DAILY_LOSS`.

### M-2 · Ordres et fills hors de la session courante : invisibles au kill, à la liquidation et au registre
- **Où** :
  - `node.py:101` : `StrategyConfig` sans `external_order_instrument_ids`, et `manage_stop` par défaut à
    `False` ;
  - `base.py:694-703` : rien n'est annulé à l'arrêt ;
  - `base.py:876-887` : `cancel_all_orders(instrument)` avec `strategy_only=True` par défaut (pyi
    `trading/__init__.pyi:619`) ;
  - `base.py:849-855` : `_bro_flatten_busy_venues` compte les ordres de toutes les stratégies.
- **Mécanisme** (source Nautilus rc10, non exécutable ici) :
  1. Un ordre GTC posé par `limit()` reste chez Polymarket après l'arrêt du bot.
  2. Le commentaire `TIMEOUT_SECS = 30  # … (annulations …)` (`venues/polymarket/__init__.py:40`) laisse
     croire le contraire.
  3. Au redémarrage live (réconciliation active), Nautilus recrée cet ordre avec
     `StrategyId::external()`, faute de revendication (`execution/src/engine/mod.rs:1458-1463`).
- **Scénarios** :
  - **Kill qui n'annule rien.** `brotrading kill --flatten` : `_bro_cancel_all` n'annule pas l'ordre
    `EXTERNAL`, qui peut encore être rempli après le kill. Pour la même raison, `_bro_flatten_busy_venues`
    voit POLYMARKET « occupée » à chaque tour : aucune tranche ne part, sans CRITICAL ni compteur d'échecs
    (`continue`, `base.py:815-816`). L'utilisateur croit avoir soldé, mais rien n'a bougé.
  - **Une intention, deux ordres.** Un achat GTC est rempli pendant que le bot est arrêté. Ce fill, comme
    celui d'un ordre `EXTERNAL`, ne passe jamais par `_bro_before_filled`. Le registre (`positions.json`)
    reste à 0 alors que le wallet détient les parts. Une stratégie du type « acheter si je ne détiens rien »
    rachète. Ensuite, la règle « position longue » refuse de vendre ces parts : il faut les solder à la main.
  - **Crash pendant un envoi.** Même effet que le scénario précédent : il n'y a pas de trace `inflight/`
    (écart assumé de D-031, mais la réconciliation ne couvre pas le registre).
- **Correction** (par ordre de coût) :
  1. Live : `StrategyConfig(external_order_instrument_ids=<instruments Polymarket déclarés>)`. Les ordres
     réconciliés reviennent à la stratégie BroTrading : le kill les annule et leurs fills passent par les
     crochets. À défaut, `cancel_all_orders(..., strategy_only=False)` dans `_bro_cancel_all`.
  2. Au démarrage live, comparer les positions du cache Nautilus (POLYMARKET) au registre. En cas d'écart :
     CRITICAL et kill switch, comme pour une trace D-024 trouvée au démarrage. Signaler par un WARN chaque
     ordre au repos trouvé (parité avec D-028 pour Kalshi).
  3. Annuler les ordres ouverts dans `_bro_before_stop` en live, ou le dire au README.
     `manage_stop=True` ne convient pas : il fermerait aussi les positions.
  4. Corriger D-031 point 1 et le commentaire de `TIMEOUT_SECS`.

---

## 3. Mineurs

- **m-1 · Un prix hors grille arrondi en silence sous la précision** (`base.py:398`).
  - `Price(0.30004, 4)` donne 0,3000. Prouvé en papier (R1) : `limit(YES, BUY, 10, 0.30004)` devient
    « ordre simulé … à 0.3000 », alors que D-031 point 2 dit « construit tel quel puis refusé s'il sort de
    la grille ».
  - L'écart est d'au plus 0,00005 pUSD par part : l'enjeu d'argent est négligeable, mais la règle n'est pas
    tenue à la lettre. `0.99999` devient 1,0000, refusé par `]0 ; 1[` (sans danger).
  - **Correction** : refuser si `Decimal(str(price))` a plus de `price_precision` décimales (comparer
    `float(made)` à `price`).
- **m-2 · Le minimum de 1 pUSD ne vaut pas que pour IOC et FOK** (`rules.py:212-219`, D-029).
  - La doc rc10 (DOC:965-969) dit « *Marketable* orders can also be rejected below 1 pUSD ». Un achat GTC qui
    croise le carnet est marchand.
  - Prouvé en papier (R2) : `limit(FINE_YES, BUY, 5, 0.127, "GTC")` (0,635 pUSD, au prix vendeur) est
    accepté puis rempli dans la Sandbox. En live, Polymarket le refuse (« min size: $1 »).
  - Il n'y a pas de perte d'argent, mais papier ≠ live (O-127).
  - **Correction** : appliquer le seuil à tout achat dont le prix atteint le prix vendeur coté, ou l'écrire
    dans le README.
- **m-3 · L'extrait de `setup` est faux quand le SDK classe le signataire en clé de session**
  (`setup.py:97,176-187`).
  - Prouvé (test de relecture) : `polymarket setup --signature-type proxy --funder 0xabab…` (adresse non
    dérivée du signataire). Le SDK classe l'ensemble en `SESSION_KEY` + `DEPOSIT_WALLET`. Les identifiants
    sont rangés, et l'extrait affiche `signature_type: deposit` avec ce funder.
  - BroTrading ne passe jamais `signer_type` (Owner par défaut), alors que la doc Nautilus exige `Session`
    dans ce cas. Les ordres live seront refusés par la plateforme. Il n'y a pas de perte d'argent.
  - **Correction** : lire `client.signer_type`. S'il vaut `SESSION_KEY`, arrêter avec un message clair,
    sans afficher d'extrait (ou ajouter `signer_type` à la config).
- **m-4 · `setup` ne signale pas les variables `BROTRADING_POLYMARKET_*` qui masquent le coffre**
  (`secrets.py:119-123`). Si elles sont posées, les identifiants fraîchement rangés sont ignorés en live.
  **Correction** : un WARN dans `setup` quand `store.source(name) == "environnement"`.
- **m-5 · Rangement à moitié possible, sans effet d'argent** (`setup.py:164-174`). Si un `set` échoue puis un
  `delete` échoue aussi, le coffre garde une clé neuve à côté d'un secret ancien. Le live échoue alors à
  l'authentification : aucun ordre ne part. Le retour arrière efface aussi des identifiants valides d'avant.
  C'est acceptable, à dire dans le message d'erreur.
- **m-6 · Lisibilité et robustesse de `setup.py`** :
  - le paramètre `signer` de `_store_and_report` n'est pas utilisé (`setup.py:153`) ;
  - `WALLET_TYPES.get(…, requested)` retombe en silence sur le type demandé (`:176`) ;
  - le classement d'erreur repose sur des textes du SDK (`"Gasless"`, `"does not exist"`, `:131`), fragile à
    la prochaine version (le SDK est épinglé à 0.20.0).
- **m-7 · Oracles** : les frais papier ne sont pas testés, faute de `feeSchedule` dans la doublure (M10b et
  M26b survivent). Les ventes en vol (M14) ne sont pas testées pour Polymarket. La borne `1 − pas` est
  redondante (M02 équivalent : toute grille Polymarket divise 1). Ajouter :
  - un marché avec `feeSchedule` (frais au fill IOC, PnL net) ;
  - deux ventes IOC enchaînées au-delà de la position ;
  - un cas `modify_order` (M-1) ;
  - un cas de prix 0,30004 (m-1).
- **m-8 · D-027, relecture de chaîne : risque résiduel rare** (`jupiter_predict/execution.py:615-649`).
  - « Expirée » se conclut sur une seule lecture et sur le `lastValidBlockHeight` donné par l'API Jupiter
    (`txMeta`), pas par la chaîne.
  - Derrière un RPC réparti sur plusieurs nœuds, un nœud en avance donne la hauteur et un nœud en retard
    rend un statut `null`. Une transaction atterrie dans les derniers blocs valides peut alors être déclarée
    expirée, donc rejetée net.
  - **Correction** : confirmer l'expiration par `isBlockhashValid(recent_blockhash)` (commitment
    `processed`), ou par deux lectures successives avec une marge de quelques blocs.
  - Trous d'oracle (le code est juste) :
    - B4 (`>=` au lieu de `>`) survit : la hauteur de la doublure part de `LAST_VALID − 3` par pas de 2, donc
      elle ne vaut jamais `LAST_VALID` ;
    - B1 (statut lu avant la hauteur) et B2 (`processed` pris pour atterrie) survivent : la doublure ne
      produit ni la course ni l'état `processed`.
- **m-9 · Messages** : tous en français et clairs. Le docstring de `PolymarketRules` (`rules.py:8-11`)
  reprend l'erreur de m-2. Le WARN « instrument déclaré introuvable » est juste.

---

## 4. Réponses directes (question 2 : argent réel)

| Chemin demandé | Trouvé ? |
|---|---|
| Une intention, deux ordres | Pas dans la session : même ordre signé renvoyé, `pending()` compte l'ordre. **Oui au redémarrage** (M-2 : fill pendant l'arrêt ou crash, registre à 0, rachat). |
| Ordre après arrêt ou kill | `submit_order` est bien fermé. **`modify_order` passe** (M-1). **Un ordre `EXTERNAL` survit au kill** (M-2). Un GTC reste actif après l'arrêt (M-2). |
| Prix hors grille arrondi en silence | Seulement sous la précision 4 (m-1). Au-delà, refusé ; Nautilus le refuserait aussi (`validate_limit_price`). |
| Vente au-delà de la position | Non : la règle tient sur le registre, et en live Polymarket ne vend pas sans les parts. Le registre peut être faux après un redémarrage (M-2), mais dans le sens prudent pour les ventes. |
| Achat sous le minimum de l'instrument | Non pour `min_order_size`. Le minimum de 1 pUSD d'un GTC marchand n'est pas contrôlé (m-2) : refus en live, pas de perte. |
| `funder` ou `signature_type` différents de la config | Non (M04 et M11 tués). En `eoa`, le funder vaut le signataire, comme le veut Nautilus. Mauvais extrait de `setup` en clé de session (m-3), sans perte. |
| `POLYMARKET_*` lue en silence | Non. Retrait avant la construction, en papier comme en live, WARN sans la valeur (M05 et M34 tués). Aucun autre lecteur : SDK sans variable, `markets` en httpx. |
| (B) Atterrie déclarée rejetée, ou perdue déclarée remplie | Pas dans les cas testés. Risque rare avec un RPC réparti ou un `lastValidBlockHeight` faux de l'API (m-8). Une transaction perdue ne peut pas être déclarée remplie : « landed » exige `confirmed`/`finalized` sans `err`, puis le statut `filled` du keeper. |

**Question 3 (`setup`).**
- Aucune écriture sans « oui » : seules la lecture du coffre et la dérivation locale précèdent la question
  (M07, M08 et M22 tués).
- Ni déploiement ni approbation : le déploiement du SDK exige `api_key=` (SDK `_internal/actions/relayer/gasless.py:70-74`), que
  BroTrading ne passe jamais, et `setup_trading_approvals` n'est jamais appelé. `close()` ne fait que fermer
  les transports.
- Rangement à moitié : seulement si l'effacement de secours échoue lui aussi (m-5).
- La clé L2 peut être créée chez Polymarket sans être rangée quand le wallet n'est pas déployé. C'est assumé
  par D-031 point 8.

**Question 4 (secrets).**
- Aucune fuite trouvée. Les journaux, les `repr`, les exceptions (`clean` = `mask(mask_secrets(…))`), la
  sortie de `setup` et celle de `markets` restent propres. Les secrets sont enregistrés avant usage, et le
  `repr` de la config Nautilus est masqué.
- Le masque ne cache pas les identifiants `0x…-n.POLYMARKET` (M20 tué), mais cache encore une clé suivie d'un
  tiret (M21 tué).
- Reste : un identifiant de condition seul (sans `-jeton.POLYMARKET`) est masqué. C'est voulu (même forme
  qu'une clé), et il n'est jamais affiché seul.

---

## 5. Table des mutants (question 5)

Commande :

```
BROTRADING_KEYRING=memory PYTHONPATH=<copie>/src .venv/bin/python -m pytest <fichiers> -q -p no:cacheprovider -x -k <motif>
```

Lanceur :
`/tmp/claude-0/-home-user-BroTrading/165c273c-b234-5fbe-a4cc-375086c3cfe3/scratchpad/review-lot6/tools/mutants.py`
(journaux par mutant dans `tools/logs/`, résultats dans `tools/results.jsonl`). Une course à la fois.

| Id | Mutant (code) | Tests (`-k`) | Résultat |
|---|---|---|---|
| M01a | Prix par `make_price` (arrondi à la grille) au lieu du prix exact | IT-11 `order_shape` | tué |
| M01b | Prix arrondi au pas de l'instrument | IT-11 `order_shape` | tué |
| M02 | Borne `[pas ; 1 − pas]` retirée | IT-11 `order_shape` | **survit (équivalent : grille + `]0 ; 1[`)** |
| M03 | `min_order_size` ignoré | IT-11 `order_shape` | tué |
| M04 | `signature_type` non passé (Eoa par défaut) | IT-11 `live or signature_types` | tué |
| M05 | `POLYMARKET_*` plus retirées | IT-11 `live` | tué |
| M06 | `SecureClient._create` (sans vérification du wallet : rangé sans déploiement) | IT-19 `undeployed or blocked` | tué |
| M07 | `create` appelé avant le « oui » | IT-19 `declining` | tué |
| M08 | Identifiants rangés avant le « oui » | IT-19 `declining` | tué |
| M09 | `clobTokenIds` pour un marché v2 | IT-11 `markets` | tué |
| M10 | pUSD non-dollar (notionnel) | IT-11 `paper_limit or order_shape` | tué |
| M10b | Frais en pUSD non comptés dans le PnL | IT-11 `paper_limit` | **survit (pas de frais dans la doublure)** |
| M11 | funder = signataire en `deposit` | IT-11 `live or signature_types` | tué |
| M12 | funder = signataire accepté hors `eoa` | IT-11 `prerequisites` | tué |
| M13 | Vente au-delà de la position permise | IT-11 `order_shape` | tué |
| M14 | Ventes en vol non déduites de la position | IT-11 `order_shape or paper_limit` | **survit** (IT-20 non lancé) |
| M15 | Achat immédiat < 1 pUSD permis | IT-11 `order_shape` | tué |
| M16 | `reduce_only` posé sur les ventes IOC Polymarket | IT-11 `paper_limit` | tué |
| M17 | Pas fixé à 0,01 au lieu de celui de l'instrument | IT-11 `order_shape` | tué |
| M18 | `markets` : marchés suspendus listés | IT-11 `markets` | tué |
| M19 | `markets` : version inconnue lue comme v1 | IT-11 `markets` | tué |
| M20 | Masque : identifiants d'instrument masqués | IT-11 `masking or paper_limit` | tué |
| M21 | Masque : clé suivie d'un tiret laissée en clair | IT-11 `masking` | tué |
| M22 | `setup` : toute réponse non vide vaut « oui » | IT-19 `declining` | tué |
| M23 | `setup` : passphrase non rangée | IT-19 `confirmed` | tué |
| M24 | `setup` : `wallet=None` en `eoa` | IT-19 `eoa` | tué |
| M25 | WARN d'instrument introuvable retiré | IT-11 `missing_instrument` | tué |
| M26 | Sandbox sans `fee_model` | IT-11 `paper_install or paper_limit` | tué (Nautilus exige un modèle : non discriminant) |
| M26b | Sandbox à frais nuls (`FixedFeeModel` 0 pUSD) | IT-11 `paper_install or paper_limit` | **survit** |
| M27 | Sandbox en compte MARGIN | IT-11 `paper_install or paper_limit or order_shape` | **survit** (les règles refusent la vente à découvert avant la Sandbox : quasi équivalent) |
| M28 | Identifiants L2 non exigés en live | IT-11 `prerequisites` | tué |
| M29 | Exécution live sans `load_ids` | IT-11 `live` | tué |
| M30 | Achat d'exactement `min_order_size` refusé | IT-11 `order_shape` | tué |
| M31 | Seul FOK compte comme achat immédiat | IT-11 `order_shape` | tué |
| M32 | Grille : tolérance d'un demi-pas | IT-11 `order_shape` | tué |
| M33 | `eoa` : funder distinct du signataire accepté | IT-11 `prerequisites` | tué |
| M34 | WARN de retrait qui recopie la valeur | IT-11 `live_configs` | tué |
| B1 | D-027 : statut lu avant la hauteur | D-027 `never_landed or landed or unreadable_chain or landing_after` | **survit** (course non modélisée) |
| B2 | D-027 : `processed` pris pour atterrie | idem | **survit** (état absent de la doublure ; l'effet réel serait un statut inconnu, pas un faux fill) |
| B3 | D-027 : absente = perdue sans attendre l'expiration | idem | tué |
| B4 | D-027 : expiration à hauteur `==` `lastValidBlockHeight` | idem | **survit** (borne jamais atteinte par la doublure) |
| B5 | D-027 : erreurs RPC ignorées | D-027 `unreadable_chain` | tué |
| B6 | D-027 : atterrie en échec suivie comme réussie | D-027 `landed_in_error or landed` | tué |

Lot 6 : 37 mutants, 32 tués, 5 survivants (M02 équivalent, M27 quasi équivalent ; M10b, M26b et M14 sont de
vrais trous). D-027 : 6 mutants, 3 tués, 3 survivants (trous d'oracle, code juste).

---

## 6. Papier ≠ live non dit (question 6)

- **Frais** : `PolymarketFeeModel` en papier, mais jamais exercé (aucun `feeSchedule` dans la doublure).
  La doc rc10 annonce un changement des coefficients au 2026-11-20 : des métadonnées périmées estiment mal
  les frais.
- **Minimum de 1 pUSD** sur un GTC marchand : rempli en papier, refusé en live (m-2).
- **Décimales des achats IOC et FOK** : en live, le montant engagé n'a que 2 décimales. Nautilus ajuste la
  quantité signée (`emit_signed_base_quantity_update`) ou refuse ; la Sandbox remplit la quantité exacte.
  Non vérifié en exécution.
- **Ordres au repos** : ils disparaissent avec le processus en papier, mais restent chez Polymarket après
  l'arrêt en live, puis reviennent en `EXTERNAL` (M-2).
- **Position** : le registre BroTrading en papier ; en live, les parts réelles du wallet. Les achats et
  ventes faits sur polymarket.com, et les fills pendant l'arrêt, ne sont pas vus (M-2).
- **Règlement d'un marché** : la position se règle à 0 ou 1 pUSD chez Polymarket, ce que la Sandbox ne simule
  pas. Le registre la garde. C'est dit pour Kalshi (HANDOFF 4 bis), pas pour Polymarket (4 ter).
- **Reste sous le minimum** : vendre moins de `min_order_size` est permis par BroTrading, mais Polymarket
  peut le refuser. La liquidation abandonne alors après trois refus (CRITICAL).
- **Données** : même client Rust des deux côtés (O-131 tenu). En live, l'exécution charge aussi les
  instruments des ordres et positions du wallet hors `load_ids` (doc rc10, « Instrument provider options »).

---

## 7. Ce que je n'ai pas pu vérifier

- **Le live réel** : réconciliation au démarrage, ordres `EXTERNAL`, annulation et remplacement de
  `modify_order`, refus « min size $1 ». Ces points viennent de la lecture du Rust rc10 (`git show v2.0.0rc10`)
  et de la doc. Le papier ne réconcilie pas (`node.py:96`).
- **O-130 en live** : la doc dit qu'un ordre ou une position du périmètre dont l'instrument reste introuvable
  fait échouer la réconciliation du démarrage. Non vérifiable ici.
- **Classement des réponses de soumission** : que Polymarket refuse un ordre signé déjà reçu (même hash), et
  que `handle_unknown_submit_result` ne produise jamais de rejet net. Lu, pas exécuté.
- **Liquidation de `base.py`** (hors périmètre, D-032), sauf son interaction avec les ordres `EXTERNAL` (M-2).
- **Inspection `solana_tx.py`** : lue rapidement seulement (bornes System et Token, Compute Budget).
- **Mutant M14 sur IT-20** (Kalshi, code partagé) : non lancé (durée).

## 8. Conditions de travail

- La machine a été partagée par d'autres sessions (non-régression, relecture du lot 7). Leurs boucles
  d'attente `until ! ps aux | grep -q "[p]ytest"` se voient elles-mêmes : la commande `bash -c` qui les porte
  contient « pytest ». Elles restent bloquées jusqu'à leur `timeout 3600`.
- Une course d'une autre session a démarré pendant ma première course (BASE, 04:59).
- Mon lanceur n'attend que les vrais processus Python pytest. Aucun écart de timing n'a été constaté dans
  mes résultats.
