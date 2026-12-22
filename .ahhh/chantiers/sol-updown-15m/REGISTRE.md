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
