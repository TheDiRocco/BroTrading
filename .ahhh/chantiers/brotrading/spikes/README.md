# Spikes du chantier (NautilusTrader 2.0.0rc10, Python 3.13)

Exécutés avec un venv `nautilus_trader==2.0.0rc10` et, à côté, le gabarit d'adaptateur `examples/live/_template` du dépôt Nautilus (LGPL-3.0, non recopié ici).

| Script | Question | Commande | Résultat (2026-12-02) |
|---|---|---|---|
| `spike_node.py` | un adaptateur Python maison tourne-t-il dans `LiveNode` ? | `python spike_node.py` | quote → submitted → filled |
| `spike_sandbox.py` | mode papier = `SandboxExecutionClient` + données maison ? | `python spike_sandbox.py` | `EVENTS [('submitted',), ('filled', '1.12349', '1.12 USD'), …]` |
| `spike_h009_h010.py no allow` | H-009 : sous-classe avec paramètres + `submit_order` surchargé qui appelle `super()` | idem | `[('guard', 'ok'), ('submitted',), ('filled', '1.12349', '1.12 USD'), …]` |
| `spike_h009_h010.py qq allow` | H-010 : MARKET en quantité de quote (`quote_quantity=True`) accepté par le Sandbox | idem | `[('guard', 'ok'), ('submitted',), ('filled', '1.12349', '1.00 USD'), …]` : frais 1.00 USD = 0,1 % de 1000 USD de notionnel |
| `spike_h009_h010.py no deny` | garde qui refuse → aucun ordre n'atteint le client | idem | `[('guard', 'refused'), ('submitted',), ('timer',)…]` : aucun `filled` (l'entrée `submitted` est ajoutée par le script après l'appel, refusé ou non) |

Pièges relevés : `Strategy.__new__` (PyO3) n'accepte que la config, une sous-classe qui prend d'autres arguments doit surcharger `__new__` ; `node.stop()` est refusé sous `run_async()`, il faut `node.handle().stop()` ; le Sandbox exige `fee_model` et des `Money`.
