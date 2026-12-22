"""Étape 9 : score du pilote à l'aveugle (e07). Brier, log-loss, information au-delà du prix, PnL des actions."""
import json
import numpy as np
from sklearn.linear_model import LogisticRegression
B = "/home/user/BroTrading/.ahhh/"
t = {x["id"]: x for x in json.load(open(B + "run/data/pilote_verite.json"))}
r = [json.loads(l) for l in open(B + "chantiers/sol-updown-15m/preuves/pilote/reponses.jsonl")]
assert len(r) == len(t) == 400 and len({x["id"] for x in r}) == 400
y = np.array([t[x["id"]]["up"] for x in r], float); p = np.array([x["p"] for x in r])
m = np.array([(t[x["id"]]["ub0"] + t[x["id"]]["ua0"]) / 2 for x in r]); f = np.array([t[x["id"]]["fair"] for x in r])
br = lambda q: (np.clip(q, .01, .99) - y) ** 2
ll = lambda q: -(y * np.log(np.clip(q, .01, .99)) + (1 - y) * np.log(1 - np.clip(q, .01, .99)))
for n, q in (("marché", m), ("juste valeur", f), ("LLM", p)):
    print(f"{n:13s} Brier {br(q).mean():.4f} log-loss {ll(q).mean():.4f} bonnes directions {((q > .5) == (y > .5)).mean():.3f}")
d = br(m) - br(p); print(f"gain Brier du LLM sur le marché : {d.mean()*1e4:+.1f}e-4 ± {d.std()/20*1e4:.1f}")
print(f"écart moyen |LLM - marché| = {abs(p-m).mean():.3f}, max {abs(p-m).max():.3f}")
s = np.sign(p - m); ok = abs(p - m) >= .01
print("quand le LLM s'écarte d'au moins 1 point : n =", ok.sum(), "; l'issue va dans son sens, au-delà du prix :",
      f"{((y - m) * s)[ok].mean()*100:+.2f} points ± {((y - m) * s)[ok].std()/np.sqrt(ok.sum())*100:.2f}")
lg = lambda q: np.log(np.clip(q, .01, .99) / (1 - np.clip(q, .01, .99)))
c = LogisticRegression(C=1e6).fit(np.column_stack([lg(m), lg(p) - lg(m)]), y); print("régression : poids prix, écart LLM", c.coef_.round(2))
for fee in (.02, .07):
    x = []
    for a in r:
        z = t[a["id"]]
        if a["action"] in ("UP", "DOWN"):
            u = a["action"] == "UP"; q = z["ua20"] if u else z["da20"]; x.append((z["up"] == u) - q - fee * q * (1 - q))
    x = np.array(x); print(f"actions : n={len(x)} gagnées {(x>0).sum()} net {x.mean()*100:+.1f}c par contrat ± {x.std()/np.sqrt(len(x))*100:.1f} (frais {fee}, délai 20 s)")
