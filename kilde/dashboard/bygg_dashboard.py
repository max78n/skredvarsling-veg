#!/usr/bin/env python3
"""Bygger dashboard-prototypen for Værpakka med ekte data.
Bruk: python3 bygg_dashboard.py <data.json | vaerpakke.html> <varsler.json> <mal_dashboard.html> <ut.html>
  data.json     = {'config','baked'} fra `bygg.py --json` (samme fil som morgenbriefen bruker)
  vaerpakke.html = ferdig bygd Værpakke; CONFIG og BAKED hentes ut av fila (reserve når data.json mangler)
  varsler.json  = site/varsler/varsler.json (utsendte skredvarsel fra Gmail)
Ingen hemmeligheter leses eller bygges inn: bare offentlig config og de innebygde dataene."""
import json, re, sys, datetime as dt
from zoneinfo import ZoneInfo

inn, vfil, mal, ut = sys.argv[1:5]
OSL = ZoneInfo('Europe/Oslo')

def les_data(p):
    s = open(p, encoding='utf-8').read()
    if p.endswith('.json'):
        d = json.loads(s); return d['config'], d['baked']
    dec = json.JSONDecoder()
    c, _ = dec.raw_decode(s[s.index('const CONFIG=') + 13:])
    b, _ = dec.raw_decode(s[s.index('const BAKED=') + 12:])
    return c, b

C, B = les_data(inn)
R = lambda x: round(x, 4)

# --- strekninger (offentlig config) ---
strek = []
for s in C['strekninger']:
    dels = []
    for d in s['delomr']:
        polys = [{'n': p.get('n'), 'z': p.get('z'), 'c': [[R(a), R(b)] for a, b in p['c']]} for p in d.get('polys', [])]
        dels.append({'navn': d['navn'], 'topp': d['topp'], 'bunn': d['bunn'], 'ref': d.get('ref'),
                     'lat': d.get('lat'), 'lon': d.get('lon'), 'skredpunkt': d.get('skredpunkt', []), 'polys': polys})
    vl = s.get('veglinje') or {}
    strek.append({'id': s['id'], 'navn': s['navn'], 'delomr': dels, 'stasjoner': s['stasjoner'],
                  'veg': [[[R(a), R(b)] for a, b in l] for l in vl.get('linjer', [])], 'vegref': vl.get('ref')})

# --- stasjonsdata (kun stasjoner som brukes) ---
bruk = {st.get('sn') or st.get('id') for s in strek for st in s['stasjoner']}
frost = {k: {'rows': v['rows'], 'el': v.get('elementer'), 'siste': v.get('siste')} for k, v in B['frost'].items() if k in bruk and v.get('rows')}
meta = {k: v for k, v in B.get('frostmeta', {}).items() if k in bruk}

# --- prognose per delområde, seNorge-døgn ---
prog = {k: {'rows': v.get('rows', []), 'lang': v.get('lang', [])} for k, v in B['prog'].items()}
arkiv = B.get('arkiv') or {}
gts = arkiv.get('gts', {})
skygge = B.get('skygge', {})
frostdag = {k: v for k, v in arkiv.get('frostdag', {}).items() if k in bruk}
varsom = arkiv.get('varsom', {})

# --- utsendte varsel (Gmail) ---
def slot_tid(slot, mottatt):
    m = re.search(r'(\d+)\.(\d+)', slot[0])
    if not m: return None
    mt = dt.datetime.fromisoformat(mottatt)
    dag, mnd = int(m.group(1)), int(m.group(2))
    ar = mt.year + (1 if mnd < mt.month - 6 else -1 if mnd > mt.month + 6 else 0)
    t = dt.datetime(ar, mnd, dag, int(slot[1]), 0, tzinfo=OSL)
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

def tekst(t, *start):
    for k, v in (t or {}).items():
        if any(k.lower().startswith(s) for s in start): return v
    return ''

vj = json.load(open(vfil, encoding='utf-8'))
varsler = {}
for x in vj['varsler']:
    if not x.get('mottatt') or not x.get('slots'): continue
    tider = [slot_tid(s, x['mottatt']) for s in x['slots']]
    if None in tider: continue
    t = x.get('tekst') or {}
    varsler.setdefault(x['prosjekt'], []).append({
        'mottatt': dt.datetime.fromisoformat(x['mottatt']).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'soner': x['soner'], 'tider': tider, 'nivaa': x['nivaa'], 'maks': x.get('maks'),
        'vurdering': tekst(t, 'vurdering'), 'kommentar': tekst(t, 'kommentar'), 'snodekke': tekst(t, 'snødekke'),
        'aktivitet': tekst(t, 'skredaktivitet'), 'vaer': tekst(t, 'vêret', 'været'), 'kontrollert': x.get('kontrollert', '')})
for k in varsler: varsler[k].sort(key=lambda v: v['mottatt'])
sesongvarsler = {k: [v for v in vs if v['mottatt'] >= '2026-08-01'] for k, vs in varsler.items()}

D = {'created': B['created'], 'status': B.get('status', {}), 'strek': strek, 'frost': frost, 'meta': meta, 'prog': prog,
     'gts': gts, 'frostdag': frostdag, 'skygge': skygge, 'varsom': varsom, 'varsler': sesongvarsler, 'varslerHentet': vj.get('hentet'),
     'kilde': 'data.json' if inn.endswith('.json') else 'vaerpakke.html'}
html = open(mal, encoding='utf-8').read()
assert '/*__DATA__*/null' in html
html = html.replace('/*__DATA__*/null', json.dumps(D, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/'))
open(ut, 'w', encoding='utf-8').write(html)
print('ok', ut, round(len(html) / 1e6, 2), 'MB; data fra', D['kilde'], D['created'],
      '; varsel', {k: len(v) for k, v in sesongvarsler.items()})
