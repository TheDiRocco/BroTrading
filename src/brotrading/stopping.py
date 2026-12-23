"""Arrêt demandé, connu de tout le processus (un seul nœud par processus).

La stratégie s'arrête une dizaine de secondes avant la déconnexion des plateformes. Un ordre encore en
préparation à ce moment partirait sans que personne n'apprenne son remplissage (U-O23) : l'exécution de
Jupiter, de Jupiter Prediction et de Kalshi lit donc ce drapeau juste avant chaque envoi.
"""

from __future__ import annotations

import threading

STOPPING = threading.Event()
