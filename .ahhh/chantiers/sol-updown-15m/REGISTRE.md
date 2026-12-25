# Registre du chantier sol-updown-15m

> Décisions (D), hypothèses (H), risques (R), contradictions (C), objections (O). Identifiants jamais réutilisés. Préfixe `U-` pour les distinguer de ceux du chantier `brotrading`.

## Décisions

| Id | Décision | Pourquoi (preuve) | Retour arrière | Statut |
|---|---|---|---|---|
| U-D01 | Tier L ; branche de session ; aucun ordre réel ni dépense | brief, règles de la session | nul | par délégation |
| U-D02 | Marché visé : SOL 15 min chez Jupiter, fournisseur `polymarket`. Jamais de bascule seule sur BTC ou un autre tour | vu en direct (journal 19:29Z) | config | par délégation |
| U-D03 | On reste dans le bot BroTrading (NautilusTrader) : même garde de risque, même arrêt d'urgence, même exécution réelle déjà testée | spike s01 réussi | moyen | par délégation |
| U-D04 | Prix lus aux bourses (Coinbase SOL-USD et BTC-USD, Kraken en secours), indicateurs de TradingView recalculés par nous | les conditions de TradingView excluent le trading automatisé (`recherche/C`) ; Coinbase colle à Chainlink à 0,1 point de base (`recherche/A` 5.2) | faible | par délégation, à signaler à l'humain |
| U-D05 | Pas de MCP dans la boucle : le bot assemble les données et les donne au LLM en un seul message | délai court, rejouable, archivable (`recherche/C`) | faible | par délégation |
| U-D06 | LLM : Claude dans Microsoft Foundry, SDK officiel `anthropic`, sortie structurée stricte ; un appel par tour | `recherche/D` | faible (port) | par délégation |
| U-D07 | Le LLM ajuste le prix du marché de 6 points au plus, il ne le remplace pas | le marché bat tous nos modèles (e05, e06) ; pilote non concluant | config | par délégation |
| U-D08 | Mode réel refusé tant que l'avantage n'est pas prouvé en papier ; dérogation explicite en config | ~40 règles perdantes, preneurs −3,6 % (`recherche/A` Q4) | config | par délégation, à relire par l'humain |
| U-D09 | Frais du papier : grille de la doc Jupiter (0,07), la plus chère des trois versions | doc en ligne du 22/12 ; frais réels non lus (il faut construire un ordre) | config | par délégation |
| U-D10 | `POST /orders` n'est pas appelé d'ici, même sans signer : l'accord réseau porte sur la lecture | carte d'accès du 22/12 | nul | ferme |

## Décisions du 2026-12-23 (suite des constats 3 et 4, accord de l'humain : « Oui go »)

| Id | Décision | Pourquoi (preuve) | Retour arrière | Statut |
|---|---|---|---|---|
| U-D11 | `tradingview-ta` retirée ; `self.ta` calculé par `signals/bourses.py` sur les bougies de Coinbase puis de Kraken, mêmes noms d'indicateurs courants. Cryptos en dollars seulement | bibliothèque archivée, lisant un accès non officiel (F-042, `recherche/C`) ; vraie lecture des dix intervalles aux deux bourses le 23/12 | revenir au commit précédent | accord de l'humain |
| U-D12 | Le drapeau `STOPPING` est relu juste avant chaque envoi par l'échange Jupiter, Kalshi et Jupiter Prediction, à l'achat comme à la vente | U-O23 reproduit sur l'échange Jupiter et sur Kalshi (`test_ud11`, rouge avant le code) | faible | accord de l'humain ; Kalshi et les ventes ajoutés par délégation, même défaut |
| U-D15 | À chaque tour, les flux de SOL publiés par Jupiter (`/tokens/v2/search`) sont notés dans `updown/flux.jsonl`, 20 s avant la décision ; une réponse tardive est jetée. Ni la règle, ni Claude, ni l'empreinte des réglages ne changent. U-D13 et U-D14 : branche `claude/macos` | aucun historique dans la doc de Jupiter ; lecture par le limiteur du connecteur, un seul essai : une panne ne retient pas le carnet ; fichier à part : la preuve ne risque rien (`test_ud15`) | supprimer `flux.jsonl`, revenir au commit précédent | accord de l'humain (« Enregistrer les flux », 24/12) |
| U-D16 | Le drapeau `STOPPING` est levé dès la demande d'arrêt (durée, signal, Ctrl+C), dans `node.py`, et plus seulement quand la stratégie l'apprend. Tests `test_ud11` : réponse du serveur au milieu de l'arrêt (9 s au lieu de 4 s) | CI Windows de `1222b2a` rouge le 24/12, « swap envoyé après la demande d'arrêt ». Mesuré ici : le nœud prévient la stratégie 4 à 100 ms après la demande, un ordre prêt dans cet intervalle partait . L'échec de la CI vient surtout du test, qui n'avait que 40 ms de marge : une pause du programme de 0,2 s à l'arrêt le reproduit 3 fois sur 3 (l'ordre part juste avant que l'arrêt soit traité), le nouveau test tient | faible | par délégation, même défaut que U-D12 |
| U-D17 | **TradingView sert à valider BroTrading, jamais à le faire tourner.** Alertes (webhook) et `tv_signal` refusées en réel, permises en papier ; réglages des indicateurs sous `ta` (l'ancien `tradingview.ta` marche encore) ; script Pine et `brotrading validate`, que le bot n'importe jamais ; `CLAUDE.md` pour les prochaines sessions. Prolonge U-D04 et U-D11, remplace D-015 et D-033 pour l'usage des alertes | demande de l'humain ; conditions de TradingView, sections 3 et 27 (`recherche/C`, relues par recherche web le 24/12) ; `test_ud17` | retirer le refus dans `node.py` et `tv_signal.py` | règle : humain. Refus en réel, outil et `CLAUDE.md` : par délégation, à relire |
| U-D18 | Autres données de Jupiter (carnet complet, derniers paris, classement des parieurs) : ni lues pour décider, ni enregistrées. L'enregistrement des flux (U-D15), demandé le même jour, reste | « les autres données Jupiter on skip » | nul | décision de l'humain, le maintien des flux est notre lecture |
| U-D19 | L'horloge des essais (`updown_double.py`) ne passe jamais minuit UTC : un départ après 22 h est repoussé de deux heures. `*.gz` marqué binaire dans `.gitattributes` | CI de `ec2e978` rouge sur les deux systèmes : lancé vers 23 h UTC, « un pari par jour » voyait deux jours, et le bot rejouait à juste titre. Reproduit à 23 h 30 : seul ce test sur 120 en dépend | faible | par délégation |

Tests gelés changés par U-D11, car ils imitaient la bibliothèque retirée : `test_it14` (source par défaut : mêmes arguments vérifiés, puis le délai lu sur chaque demande HTTP) et `test_d037` n° 20 (vraies réponses HTTP 429 et 503 au lieu d'une exception imitée ; même plafond de 20 appels, qui compte maintenant les demandes aux deux bourses, et au moins une exigée).

Test gelé changé par U-D16 : `test_ud11`. Mêmes assertions, délais du serveur portés de 4 à 9 s (arrêt demandé à 4 s, déconnexion vers 14 s), une assertion de plus (« non envoyé » est bien annoncé) et trois tests nouveaux, rouges avant le code. Les deux tests élargis attrapent toujours la garde retirée et la trace effacée.

Doublure gelée changée par U-D19 : `updown_double.py`, départ de l'horloge seulement ; aucun test modifié. Vérifié à 21 h 45, 22 h, 23 h 30 et 23 h 45. Les empreintes se calculent avec `oracle_digest` de `scripts/verify.py` (fins de ligne ramenées à LF), jamais avec `sha256sum` : c'est l'autre cause du rouge, sur `sol_1m.csv.gz`.

Relecture indépendante du 2026-12-23 (relecteur neuf, essais sur copies). Huit défauts, tous reproduits par un test rouge puis corrigés ; 21 bugs réintroduits un par un, tous attrapés par `test_ud11` et `test_ud12`.

| Id | Défaut | Correction |
|---|---|---|
| U-O30 | échange sans réponse, puis arrêt : les mêmes octets repartaient | pas de nouvel envoi ; statut inconnu, trace et kill switch, car le premier envoi a pu aboutir. Vaut aussi pour un achat si le kill switch est posé entre les deux |
| U-O31 | échange rempli, puis annoncé « non envoyé » si l'arrêt coupait la relecture des soldes (défaut antérieur) | un échange rempli n'est plus jamais rejeté |
| U-O32 | gardes ajoutées non couvertes ; délai HTTP et composition des bougies non vérifiés | tests ajoutés |
| U-O33 | Kraken dit sa saturation en HTTP 200 : pas de pause commune | reconnue |
| U-O34 | délai total non borné face à une réponse au goutte-à-goutte | échéance relue à chaque morceau |
| U-O35 | jetons d'une lettre refusés à tort | acceptés |
| U-O36 | un prix figé votait SELL, par erreur d'arrondi | écart d'arrondi compté nul |
| U-O37 | horloge du PC fausse, ou trop peu de bougies : lecture vieille ou vide donnée comme « ok » | « indisponible », avec la raison |

Doute gardé : un échange confirmé juste avant l'arrêt efface sa trace dès l'annonce du remplissage. Si la stratégie s'arrête dans cet instant, elle peut ne pas le noter. Fenêtre très courte, non reproduite.

Reste ouvert : Polymarket passe par l'adaptateur de NautilusTrader, où le drapeau n'est pas lu. Un ordre déjà remis à cet adaptateur peut encore partir pendant l'arrêt.

## Décisions du 2026-12-24 (premier essai sur macOS, demande de l'humain)

| Id | Décision | Pourquoi (preuve) | Retour arrière | Statut |
|---|---|---|---|---|
| U-D13 | macOS pris en charge (puce Apple). Hors Windows, le verrou « un bot réel par wallet » passe du dossier temporaire à `~/.brotrading/wallets/` ; messages, config d'exemple et doc valent pour les deux systèmes | macOS efface chaque nuit les fichiers temporaires de plus de 3 jours (`com.apple.bsd.dirhelper`) ; verrou effacé pendant qu'il est tenu : un second bot l'obtient (reproduit, `test_ud13` rouge avant le code) | faible | par délégation |
| U-D14 | `test_ud07`, tests « prix parti » et « prix d'après le délai » : le carnet change après la réponse du LLM (`book_after_llm`), plus à une heure fixe | CI Windows de `main` rouge le 23/12. Mesuré : l'ancien test échouait dès 30 ms de retard par requête doublée ; le nouveau tient à 150 ms, échoue à 300 ms | faible | demande de l'humain |

Tests gelés changés par U-D14 : `test_ud07` et sa doublure `updown_double.py`. Mêmes assertions, plus une : la décision est bien prise à l'ancien prix (0,50), ce que « prix d'après le délai » ne vérifiait pas.

## Hypothèses

| Id | Hypothèse | Comment la vérifier |
|---|---|---|
| U-H01 | L'humain a un abonnement Azure à l'usage (l'essai gratuit a un quota nul pour Claude) | `brotrading doctor --deep` chez lui |
| U-H02 | Le keeper de Jupiter remplit un ordre de 5 USD en quelques secondes | premier ordre réel |
| U-H03 | Son pays autorise ces marchés | lui seul |

## Risques

| Id | Risque | Réponse |
|---|---|---|
| U-R01 | Perdre de l'argent : aucun avantage prouvé | papier d'abord, porte de preuve, mise minimale, limites du jour |
| U-R02 | Ordre envoyé trop tard : le prix bouge de ± 5 c en 10 s | relecture du prix avant l'envoi, prix maximal, fin de fenêtre |
| U-R03 | Papier trop optimiste | achat simulé au prix demandé **relu après** la réponse du LLM, frais compris |
| U-R04 | Coût du LLM supérieur aux gains | budget par jour, coût dans le rapport |
| U-R05 | L'API de Jupiter est en bêta et change | erreurs claires, aucun ordre si un champ manque |

## Objections du pré-mortem (relecteur neuf, 2026-12-22 19:40Z) et réponses

| Id | Objection (preuve du relecteur) | Réponse | Où |
|---|---|---|---|
| U-O01 | En réel, `InstrumentClose` ferme la position sans `on_order_filled` : la limite de perte du jour ne voit pas les paris perdus (exécuté) | Acceptée. La stratégie solde le registre du PnL à 1 ou 0, une seule fois ; au démarrage, elle relit l'issue des paris non réglés | UD-08 |
| U-O02 | Des paris perdus sans issue manquent à la preuve : 5 % manquants → 11 % de faux feux verts | Acceptée. Règlement par le grand livre ; achat sans issue = perte totale jusqu'à lecture de l'issue ; tour annulé = 0 | UD-06 |
| U-O03 | Le keeper remplit plus tard : en 20 s le prix monte d'au moins 1 c dans 47 % des cas | Acceptée, puis corrigée par U-O15. Papier : prix demandé 20 s après la décision ; au-delà du prix maximal, « non rempli » | UD-07 |
| U-O04 | `max_slippage_bps` (0,5 c) refuse tout, ou ne borne rien ; ordre en attente = kill switch | Acceptée. L'ordre porte un prix maximal absolu et une échéance, contrôlés avant signature et avant envoi ; un ordre en attente est suivi jusqu'à la fin du tour | UD-08 |
| U-O05 | Un LLM absurde parie à chaque tour (borne à 6 points) | Acceptée. Écart au marché > 15 points = abstention ; 12 paris par jour au plus | UD-05, UD-07 |
| U-O06 | Au rejeu, une bougie longue en cours contient l'issue | Acceptée. Le rejeu recompose les bougies longues depuis les seules minutes closes ; « bilan récent » retiré de l'instantané | UD-03, UD-09 |
| U-O07 | 760 paris = 132 jours : l'humain contournera la porte | Acceptée en partie. Durées écrites en jours, rejeu mis en avant, arrêt à −15 mises gardé même en dérogation et après redémarrage. Pas d'expiration : l'arrêt à −15 mises suffit | docs, UD-08 |
| U-O08 | Chaque changement de réglage redonne 5 % de chances | Acceptée. Au k-ième réglage essayé, seuil 20 × k(k+1) : total des faux feux verts ≤ 5 % ; capital **actuel** au-dessus du seuil | UD-06 |
| U-O09 | Trois erreurs en trois mois arrêtent le bot | Acceptée. Pannes de LLM, de données et de disque attrapées dans la stratégie ; alerte après 4 tours muets | UD-07 |
| U-O10 | Horloge Windows fausse ou PC en veille | Acceptée. Écart avec l'en-tête `Date` de la bourse > 5 s = abstention ; heure relue avant l'ordre | UD-02, UD-07 |
| U-O11 | Le SDK `anthropic` ajoute une pile HTTP à côté de la clé du wallet | Refusée pour le SDK (client officiel, versions figées par empreinte, carence de 14 jours) ; acceptée pour le reste : aucun réessai, budget réservé avant l'appel | UD-04 |
| U-O12 | Les lectures des tours finis ne s'arrêtent jamais | Acceptée. Une seule boucle de lecture, pour le tour en cours seulement | UD-01 |

## Relecture finale, mesure et usage (relecteur neuf, 2026-12-22 20:26Z)

Verdict du relecteur : le rejeu ne fuit pas, les calculs sont justes ; quatre biais à corriger. Faux LLM essayés sur 4 882 tours : celui qui copie le marché ne parie jamais, le tricheur ouvre la porte, le hasard et l'anti-tricheur la laissent fermée.

| Id | Objection (preuve du relecteur) | Réponse | Où |
|---|---|---|---|
| U-O13 | Avis donné sur un prix vieux de 15 s, comparé au prix d'après : fausse aubaine dans les deux sens (trouvé par moi pour la baisse, par le relecteur pour la hausse : 13 à 20 % des achats) | Corrigée. La correction part du plus défavorable des deux prix et ne joue que dans son sens ; 20 cas testés | `decision.py`, `lean` |
| U-O14 | La consigne soufflait un résultat tiré de la période rejouée (+0,22 millième gratuit) | Corrigée. Phrase retirée | `snapshot.py` |
| U-O15 | « Le pire des deux prix » coûte 2,8 à 3,9 c par contrat : la porte ne s'ouvrirait jamais, même pour un bon LLM | Corrigée. Prix demandé 20 s après, sans double peine : la baisse défavorable est déjà dans les issues | `decision.py`, `filled_price` |
| U-O16 | En direct, une cote plus vieille que le prix de SOL flatte le LLM (0,72 millième à 10 s) | Corrigée. Le bot attend un carnet lu après les prix | `updown.py`, `_fresh_quotes` |
| U-O17 | `report` mélange les réglages | Corrigée. Seul le réglage courant est compté, les autres sont signalés | `proof.py` |
| U-O18 | Vrais frais lus trop tard, `fee_rate` absent du guide | Corrigée | `docs/UPDOWN.md`, §5 et §7 |
| U-O19 | Profondeur et volume différents entre direct et rejeu | Corrigée. Meilleur niveau partout ; volume de la dernière bougie terminée | `rounds.py`, `snapshot.py` |
| U-O20 | Chiffres trop optimistes (intervalles à 1 erreur type, coût du rejeu, puissance) | Corrigée. Intervalles à 95 %, 180 $ pour tout rejouer, 2 600 à 5 000 tours pour conclure | docs |
| U-O21 | `--max-usd` était un cumul par jour | Corrigée. Plafond par commande | `llm.py`, `commands.py` |

## Relecture finale, argent et sécurité (relecteur neuf, 2026-12-22 20:34Z)

Verdict : « pas prêt pour l'argent réel » ; huit défauts prouvés par exécution. Tous corrigés, chacun avec un test d'abord rouge (`test_ud08_reel.py`, `test_ud06`, `test_ud07`). Rien trouvé contre : double envoi, kill switch pendant un ordre, clés dans les journaux.

| Id | Défaut | Correction |
|---|---|---|
| U-O22 | grave : un marché illisible (404) bloquait le règlement de tous les tours suivants, donc la limite de perte | chaque tour est lu à part ; abandon après une heure |
| U-O23 | grave : à l'arrêt, un ordre en préparation partait encore, et l'achat était oublié | drapeau d'arrêt lu avant chaque envoi ; rempli pendant l'arrêt : trace gardée, kill switch au lancement suivant |
| U-O24 | remplissage lu après l'issue : position jamais soldée | soldée dès le remplissage |
| U-O25 | frais réels et plafond nul non contrôlés avant signature | frais absents ou au-dessus de la grille, ou plafond à 0 : rien n'est signé |
| U-O26 | échéance dépassée pendant l'attente d'un 429 | échéance, arrêt et kill switch relus avant chaque essai |
| U-O27 | au redémarrage, une issue n'était lue qu'une fois ; perte d'hier comptée 0 aujourd'hui | relue toutes les 5 min ; perte mesurée depuis le prix payé |
| U-O28 | changer la mise levait l'arrêt définitif ; un pari en attente le bloquait à tort | pertes comptées en mises engagées ; un pari en attente ne bloque pas le lancement |
| U-O29 | une ligne à moitié écrite abîmait la suivante | la suivante commence toujours à la ligne |

Doutes gardés : le robot de Jupiter peut laisser un ordre ouvert et le remplir quand le prix revient, souvent au mauvais moment. Le papier ne le simule pas. À comparer dès les premiers ordres réels.

## Constats relevés en route (hors périmètre)

1. Lancer les suites en arrière-plan avec `&` fait ignorer SIGINT aux processus : les tests « Ctrl+C » (d036, d040) y échouent à tort. Les lancer sous `timeout`, qui rétablit le signal. Vérifié : 17 passages sur 17.
2. `venues/jupiter_predict/data.py` : la lecture d'un marché déclaré ne s'arrête pas quand la stratégie s'en désabonne (U-O12, sans effet sur les tours).
3. ~~`tradingview-ta`~~ : retirée le 2026-12-23 (U-D11).
4. ~~Échange de jetons Jupiter pendant l'arrêt~~ : corrigé le 2026-12-23 (U-D12).
