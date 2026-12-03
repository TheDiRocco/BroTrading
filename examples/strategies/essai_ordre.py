"""Essai d'un ordre au repos : un seul achat à cours limité, très en dessous du marché ; l'arrêt du bot
l'annule (D-036 B). Sert à vérifier le cycle « ordre posé, puis annulé » d'une plateforme en live."""

from pydantic import Field

from brotrading.strategies.base import BroParams, BroStrategy


class EssaiParams(BroParams):
    instrument: str = "DEMO/USD.FAKE"
    quantite: float = Field(5, gt=0)
    prix: float = Field(0.01, gt=0)


class EssaiOrdre(BroStrategy):
    name = "essai_ordre"
    description = "pose un seul achat à cours limité au prix donné ; l'arrêt du bot l'annule"
    Params = EssaiParams

    def on_start(self):
        self.pose = False
        self.watch(self.params.instrument)

    def on_quote(self, quote):
        if self.pose:
            return
        self.pose = True
        p = self.params
        verdict = self.limit(p.instrument, "BUY", p.quantite, p.prix)
        if verdict.ok:
            print(f"ESSAI : achat de {p.quantite:g} à {p.prix:g} posé sur {p.instrument}", flush=True)
        else:
            print(f"ESSAI : achat refusé ({verdict.code} : {verdict.reason})", flush=True)
