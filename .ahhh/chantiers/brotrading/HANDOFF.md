# HANDOFF — brotrading — 2026-12-02T22:12Z — phase P1, gate G0 passée

Tu reprends le chantier brotrading après une compaction ou une coupure. Ce fichier est ton contexte complet.

## 0. Premières actions
1. Lis ce fichier en entier.
2. Lis `.ahhh/chantiers/brotrading/JOURNAL.md` §Lancement (brief verbatim, critères CA-1 à CA-12), puis `REGISTRE.md` (C-001, D-001 à D-003, H-001 à H-006, R-001 à R-004).
3. Vérifie : `git -C /home/user/BroTrading status --short` (propre attendu), branche `claude/loving-einstein-ag5cc1`.
4. Prochaine action : P1, recherche de fondation. Auditer les bases open source candidates (clones sous `.ahhh/run/tmp/oss/`), écrire `AUDIT_FONDATION.md`, choisir la base (décision D-) contre au moins deux alternatives.

## 1. Mandat et règles
- Brief verbatim : `JOURNAL.md` §Lancement.
- Branche `claude/loving-einstein-ag5cc1` imposée par la machine ; push sur elle seule (C-001). Aucune PR.
- Aucun ordre réel, aucune écriture sur une plateforme de trading, aucune clé dans le dépôt.
- Réseau : API des plateformes refusées par le proxy (D-003) ; GitHub, PyPI, npm OK.

## 2. Périmètre (provisoire, gel à G1)
Dans : CA-1 à CA-12. Hors : client Firecrawl complet (phase 2), interface web, déploiement serveur.

## 3. Système
Green field. Dépôt : `README.md`, `.gitignore` .NET. Base `909eec5`.

## 4. État au 2026-12-02T22:12Z
P0 fait ; dossier créé ; aucun code.

## 6. Décisions
Délégation : D-001 tier L ; D-002 papier par défaut ; D-003 doublures + sonde humaine. En attente humain : aucune.

## 8. Carte des sources
Méthode : `/root/.claude/skills/synced/6388f7bf-2b44-4ef0-ab8d-ceccdeb958aa_87832832-faeb-4d13-a186-b34112ccffde/ahhh-autonomous-bro/methods/`.

## 10. Pièges
- Refus du proxy (403) ≠ endpoint inexistant.
