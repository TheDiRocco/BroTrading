# LOT-7 · TradingView, Firecrawl, doctor, sondes

- **But** : la stratégie reçoit les alertes TradingView et l'analyse technique, et peut interroger le Firecrawl local ; l'humain diagnostique tout en une commande.
- **Items** : IT-13 et IT-14 (CA-7), IT-15 et IT-16 (CA-9).
- **Dépend de** : LOT-2 à LOT-6 (le doctor et les sondes couvrent toutes les plateformes).
- **Risques** : R-002 (secret du webhook).
- **Avant tout code** : écrire puis geler `test_it13_tv_webhook.py`, `test_it14_tv_ta.py`, `test_it15_research.py` et `test_it16_doctor.py` (D-016), vérifiés rouges.

## Fichiers écrits
`src/brotrading/signals/{webhook,ta}.py`, `src/brotrading/research/{__init__,firecrawl}.py`, `src/brotrading/{doctor,probe}.py`.

## Critères testables
1. Webhook `POST /webhook/tradingview` (D-015), sur un nœud papier réel :
   - bon secret, comparé à temps constant : 200, et le signal arrive à `on_signal` sur le thread du nœud ;
   - mauvais secret : 401, et aucun signal ;
   - corps de plus de 64 Kio : 413 ;
   - file pleine : 503 ;
   - le champ `secret` n'est jamais journalisé ;
   - le récepteur ne passe aucun ordre.
2. `self.ta.latest(symbol)` ne bloque jamais (`tradingview-ta` dans un pool, avec un timeout explicite). Une source bloquée 5 s donne « indisponible », journalisé, sans retarder les minuteries (Q7, I8).
3. `ResearchProvider` et l'adaptateur Firecrawl : `health`, `scrape`, et `search` sous ses deux formes. URL par défaut `http://localhost:3002`. Le résultat arrive par `on_research`, sans bloquer. Firecrawl éteint : « indisponible », et le bot tourne (Q4).
4. `doctor` vérifie en lecture seule la config, le wallet, Firecrawl et chaque plateforme. Chaque contrôle rend OK, indisponible, non configuré, ou l'étape manquante.
5. `doctor --deep` fait la signature à blanc Jupiter, sans `/execute`.
6. `probe kalshi` (démo) et `probe polymarket` (lecture) demandent une confirmation avant toute écriture.

## Commandes de preuve
- `uv run python scripts/verify.py --item IT-13` à `--item IT-16`
- `uv run python scripts/verify.py --full`
- `uv run python scripts/verify.py --e2e`

## Hors périmètre
- Le client Firecrawl complet (phase 2 du brief) : seul le port et un adaptateur minimal sont livrés.
- Le tunnel HTTPS public vers le webhook : documenté, à installer par l'humain.
