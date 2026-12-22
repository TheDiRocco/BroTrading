"""Étape 12 : lecture de l'enregistrement direct : carnet contre /markets, symétrie Up/Down, délai de résolution."""
import json, sys, datetime as dt
from collections import Counter
rows = [json.loads(l) for l in open('.ahhh/chantiers/sol-updown-15m/raw/api/direct.jsonl')]
f = lambda t: dt.datetime.fromtimestamp(t, dt.UTC).strftime('%H:%M:%S')
print(len(rows), f(rows[0]['t0']), '->', f(rows[-1]['t1']), Counter((r['k'], r['code']) for r in rows))
top = lambda b, k: float(b[k + '_dollars'][-1][0]) if b.get(k + '_dollars') else None
last, diff, mirror = {}, Counter(), Counter()
for r in rows:
    if r['code'] != 200: continue
    b = r['body']
    if r['k'] in ('up', 'dn'):
        last[r['k']] = (r['t1'], b['marketId'], b['pricing']['sellYesPriceUsd'] / 1e6, b['pricing']['buyYesPriceUsd'] / 1e6)
    if r['k'] in ('book_up', 'book_dn'):
        y, n = top(b, 'yes'), top(b, 'no')
        if y is None or n is None: diff['carnet vide'] += 1; continue
        last[r['k']] = (r['t1'], y, round(1 - n, 4))
        m = last.get(r['k'][5:])
        if m and r['t1'] - m[0] < 4: diff[(round((y - m[2]) * 100), round((1 - n - m[3]) * 100))] += 1
        if r['k'] == 'book_dn' and 'book_up' in last and r['t1'] - last['book_up'][0] < 6:
            mirror[(round((y - (1 - last['book_up'][2])) * 100), round((1 - n - (1 - last['book_up'][1])) * 100))] += 1
print('écart (offre, demande) en centimes, carnet moins /markets lu ~2 s avant :', diff.most_common(12))
print('écart Down lu contre miroir de Up lu ~4 s avant :', mirror.most_common(12))
seen = {}
for r in rows:
    if r['k'] in ('prev', 'up') and r['code'] == 200:
        b = r['body']; key = (b['marketId'], b['status'], b['result'])
        if key not in seen:
            seen[key] = 1; print(b['marketId'], b['status'], b['result'], 'clôture %+d s' % (r['t1'] - b['closeTime']), 'résolu à', b.get('resolveAt'))
