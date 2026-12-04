"""Exécute les alertes TradingView reçues par le webhook (buy, sell, close)."""

from __future__ import annotations

import logging

from pydantic import Field

from brotrading.strategies.base import BroParams, BroStrategy

log = logging.getLogger("brotrading.strategy")


class TvSignalParams(BroParams):
    amount_usd: float = Field(5, gt=0)
    symbols: list[str] = Field(default_factory=list)  # vide = tout instrument de la liste blanche


class TvSignal(BroStrategy):
    name = "tv_signal"
    description = "passe les ordres demandés par les alertes TradingView (webhook)"
    Params = TvSignalParams

    def on_signal(self, signal) -> None:
        """Signal : dictionnaire (ou objet) avec `action` (buy, sell, close), `instrument`, et en option
        `amount_usd` ; c'est la forme que dépose le webhook TradingView (D-033)."""
        get = (
            signal.get
            if isinstance(signal, dict)
            else lambda key, default=None: getattr(signal, key, default)
        )
        action = str(get("action", "")).lower()
        instrument = str(get("instrument", ""))
        if self.params.symbols and instrument not in self.params.symbols:
            log.info("signal ignoré : %s n'est pas dans symbols", instrument)
            return
        if action == "buy":
            self.take_usd(instrument, float(get("amount_usd", None) or self.params.amount_usd))
        elif action in ("sell", "close"):
            # Une vente déjà en vol compte : deux alertes « close » ne vendent pas deux fois (O-062).
            # Arrondi à 12 décimales : 0,3 − 0,1 ne laisse pas de poussière (O-107).
            available = round(self.position(instrument) - self.pending(instrument, "SELL"), 12)
            if available > 0:
                self.take(instrument, "SELL", available)
            else:
                log.info("signal %s ignoré : aucune position libre sur %s", action, instrument)
        else:
            log.warning("signal ignoré : action inconnue %r", action)
