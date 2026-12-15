"""Lengdeprofil langs veg med punkt- og arealdata (prototype, én strekning).

Bruk:
  python3 lag_profil.py --fra-html ../../site/vaerpakke.html --profil profil_rv13.json \
      --mal mal.html --ut ../../site/tverrprofil.html [--strekning rv13] [--hent-regobs]
  eller --data data.json (fra bygg.py --json) i stedet for --fra-html.

Leser config og innebygde data (BAKED) fra Værpakke, og DTM-profilen fra hent_profil.py.
Alle punkt og flater projiseres på veglinja: s = kjørelengde fra sør (m), d = sideavstand (m, + = venstre i retning sør -> nord).
--hent-regobs henter regObs (snø) for arkivvinduet når data mangler regObs. Python stdlib."""
import sys, json, math, datetime as dt, urllib.request

def arg(n, d=None):
    return sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d

def utm33(lat, lon):
    a, f = 6378137.0, 1 / 298.257222101
    k0, lon0, E0 = 0.9996, math.radians(15), 500000
    n = f / (2 - f); A = a / (1 + n) * (1 + n**2 / 4 + n**4 / 64)
    al = [n/2 - 2*n**2/3 + 5*n**3/16, 13*n**2/48 - 3*n**3/5, 61*n**3/240]
    phi, lam = math.radians(lat), math.radians(lon) - lon0
    e = 2 * math.sqrt(n) / (1 + n)
    t = math.sinh(math.atanh(math.sin(phi)) - e * math.atanh(e * math.sin(phi)))
    xi, eta = math.atan2(t, math.cos(lam)), math.atanh(math.sin(lam) / math.sqrt(1 + t*t))
    E = E0 + k0 * A * (eta + sum(al[j] * math.cos(2*(j+1)*xi) * math.sinh(2*(j+1)*eta) for j in range(3)))
    N = k0 * A * (xi + sum(al[j] * math.sin(2*(j+1)*xi) * math.cosh(2*(j+1)*eta) for j in range(3)))
    return E, N

# ---------- inndata ----------
if arg('--fra-html'):
    linjer = open(arg('--fra-html'), encoding='utf-8').read().split('\n')
    hent = lambda p: json.loads(next(l for l in linjer if l.startswith(p))[len(p):].rstrip().rstrip(';'))
    CFG, B = hent('const CONFIG='), hent('const BAKED=')
else:
    j = json.load(open(arg('--data'), encoding='utf-8')); CFG, B = j['config'], j['baked']
SID = arg('--strekning', 'rv13')
P = json.load(open(arg('--profil'), encoding='utf-8'))
R = next(s for s in CFG['strekninger'] if s['id'] == SID)
ARK = B.get('arkiv') or {}
VEG = P['veg']  # [s, E, N, z]

def proj(lat, lon, utm=False):
    """-> (s, d): kjørelengde og fortegnsriktig sideavstand (venstre +). utm=True: lat, lon er E, N."""
    E, N = (lat, lon) if utm else utm33(lat, lon); best = None
    for i in range(len(VEG) - 1):
        a, b = VEG[i], VEG[i + 1]; dx, dy = b[1] - a[1], b[2] - a[2]; L2 = dx * dx + dy * dy or 1e-9
        t = max(0, min(1, ((E - a[1]) * dx + (N - a[2]) * dy) / L2))
        px, py = a[1] + t * dx, a[2] + t * dy; dd = math.hypot(E - px, N - py)
        if best is None or dd < best[0]:
            side = 1 if (dx * (N - a[2]) - dy * (E - a[1])) > 0 else -1
            best = (dd, a[0] + t * (b[0] - a[0]), side * dd)
    return round(best[1]), round(best[2])

def vegz(s):
    i = min(len(VEG) - 1, max(0, int(s // P['steg_m'])))
    return VEG[i][3]

def r1(v): return None if v is None else round(v, 1)

# ---------- delområder, løsneområder, skredpunkt ----------
delomr, skredpkt = [], {}
for d in R['delomr']:
    k = SID + '|' + d['navn']
    polys = []
    for p in d.get('polys', []):
        sd = [proj(la, lo) for la, lo in p['c']]
        ss = [x[0] for x in sd]; ds = [x[1] for x in sd]
        polys.append({'n': p['n'], 'z': p['z'], 's': [min(ss), max(ss)], 'd': round(sum(ds) / len(ds)),
                      'xy': [[round(x), round(y)] for x, y in (utm33(la, lo) for la, lo in p['c'])]})
        skredpkt.setdefault(p['n'], []).append(sum(ss) / len(ss))
    lop = []
    for l in d.get('skredlop', []):
        sd = [proj(la, lo) for la, lo in l]
        lop.append({'xy': [[round(x), round(y)] for x, y in (utm33(la, lo) for la, lo in l)],
                    'veg_s': min(sd, key=lambda x: abs(x[1]))[0]})
    alle_s = [s for p in polys for s in p['s']] + [l['veg_s'] for l in lop]
    ps = proj(d['lat'], d['lon'])
    meta = ARK.get('meta', {})
    g, gv = meta.get('gts:' + k) or {}, meta.get('gtsveg:' + k) or {}
    prog = (B.get('prog') or {}).get(k) or {}
    delomr.append({
        'navn': d['navn'], 'topp': d['topp'], 'bunn': d['bunn'], 's': [min(alle_s), max(alle_s)] if alle_s else [ps[0] - 500, ps[0] + 500],
        'prog_s': ps[0], 'prog_d': ps[1], 'skredpunkt': d.get('skredpunkt', []), 'polys': polys, 'lop': lop,
        'veg': d.get('veg'),
        'gts_d': ARK.get('gts', {}).get(k, {}), 'gtsveg_d': ARK.get('gtsveg', {}).get(k, {}),
        'gts_moh': g.get('moh'), 'gtsveg_moh': gv.get('moh'),
        'gts_s': proj(g['E'], g['N'], True)[0] if g.get('E') else ps[0],
        'gtsveg_s': proj(gv['E'], gv['N'], True)[0] if gv.get('E') else ps[0],
        'prog': {'upd': prog.get('upd'), 'rows': prog.get('rows', []), 'lang': prog.get('lang', [])},
    })
skredpunkt = [{'n': n, 's': round(sum(v) / len(v))} for n, v in skredpkt.items()]
skredpunkt.sort(key=lambda x: x['s'])
for x in skredpunkt: x['z'] = vegz(x['s'])

# ---------- stasjoner ----------
fm = B.get('frostmeta') or {}
stasjoner = []
for s in R['stasjoner']:
    sid = s.get('sn') or s.get('id'); m = fm.get(s.get('sn'), {})
    lat, lon, moh = s.get('lat', m.get('lat')), s.get('lon', m.get('lon')), s.get('moh', m.get('moh'))
    if lat is None: continue
    ss, dd = proj(lat, lon); E, N = utm33(lat, lon)
    rows = ((B.get('frost') or {}).get(sid) or {}).get('rows', [])
    stasjoner.append({'navn': s['navn'], 'eier': s.get('eier'), 'kilde': {'skredas': 'Skred AS', 'wyssen': 'Wyssen'}.get(s.get('kilde'), 'Frost'),
                      'id': sid, 'moh': moh, 's': ss, 'd': dd, 'xy': [round(E), round(N)],
                      'rows': [{k: v for k, v in r.items() if k in ('t', 'T', 'RR', 'FF', 'FG', 'DD', 'HS')} for r in rows],
                      'dag': (ARK.get('frostdag') or {}).get(sid, {})})

# ---------- regObs ----------
def hent_regobs(fra, til):
    lat = [la for l in R['veglinje']['linjer'] for la, lo in l]; lon = [lo for l in R['veglinje']['linjer'] for la, lo in l]
    dlat, dlon = 3000 / 111000 * 1.2, 3000 / (111000 * math.cos(math.radians(sum(lat) / len(lat)))) * 1.2
    body = {'FromDtObsTime': fra, 'ToDtObsTime': til, 'SelectedGeoHazards': [10], 'LangKey': 1, 'NumberOfRecords': 100,
            'Extent': {'TopLeft': {'Latitude': max(lat) + dlat, 'Longitude': min(lon) - dlon},
                       'BottomRight': {'Latitude': min(lat) - dlat, 'Longitude': max(lon) + dlon}}}
    alle, off = [], 0
    while True:
        req = urllib.request.Request('https://api.regobs.no/v5/Search', data=json.dumps(dict(body, Offset=off)).encode(),
                                     headers={'Content-Type': 'application/json', 'User-Agent': 'skredvarsling-veg'})
        side = json.load(urllib.request.urlopen(req, timeout=120)); alle += side
        if len(side) < 100 or off > 1500: break
        off += 100
    ut = []
    for o in alle:
        loc = o.get('ObsLocation') or {}
        if loc.get('Latitude') is None: continue
        typer, skred = [], None
        for sm in o.get('Summaries') or []:
            navn = sm.get('RegistrationName'); typer.append(navn)
            if navn == 'Skredaktivitet':
                v = ' – '.join(f"{z.get('Value')}" for z in (sm.get('Summaries') or []) if z.get('Header') != 'Tid' and z.get('Value'))
                skred = v or 'Skredaktivitet'
        ingen = skred is not None and 'ingen skredaktivitet' in skred.lower()
        ut.append({'id': o['RegId'], 't': o.get('DtObsTime'), 'lat': loc['Latitude'], 'lon': loc['Longitude'],
                   'sted': loc.get('LocationName') or loc.get('Title'), 'moh': loc.get('Height'), 'typer': typer, 'skred': skred,
                   'harSkred': bool(skred) and not ingen})
    return ut

ro = (B.get('regobs') or {}).get(SID)
ro_kilde = 'Værpakke-kjøringen'
if ro is None and '--hent-regobs' in sys.argv:
    fra = (ARK.get('fra') or B['d0']) + 'T06:00:00'
    ro = hent_regobs(fra, B['created'][:19]); ro_kilde = f'hentet {dt.date.today().isoformat()} for vinduet {fra[:10]}–{B["created"][:10]}'
regobs = []
for o in ro or []:
    ss, dd = proj(o['lat'], o['lon'])
    if abs(dd) > 3000 or ss <= 0 or ss >= P['lengde_m']: continue
    E, N = utm33(o['lat'], o['lon'])
    regobs.append({'id': o['id'], 't': o['t'], 's': ss, 'd': dd, 'moh': o.get('moh'), 'xy': [round(E), round(N)], 'sted': o.get('sted'),
                   'typer': o.get('typer') or [], 'skred': o.get('skred'), 'harSkred': o.get('harSkred')})

# ---------- Varsom (bare skredproblem og høyde; ikke faregrad) ----------
varsom = {}
for dato, w in ((ARK.get('varsom') or {}).get(SID) or {}).items():
    varsom[dato] = {'region': w.get('region'), 'problemer': [{'type': p.get('type'), 'h1': p.get('h1'), 'h2': p.get('h2'), 'fill': p.get('fill'),
                                                             'eksp': p.get('eksp')} for p in w.get('problemer', [])]}

# ---------- endepunkt-navn ----------
def endenavn(ix):
    E, N = VEG[ix][1], VEG[ix][2]; best = None
    for m in (CFG.get('meteogram') or {}).get(SID, []):
        x, y = utm33(m['lat'], m['lon']); dd = math.hypot(x - E, y - N)
        if dd < 4500 and abs((m.get('moh') or 0) - (VEG[ix][3] or 0)) < 250 and (best is None or dd < best[0]): best = (dd, m['n'])
    return best[1] if best else None

# ---------- skredtårn (hent_taarn.py) ----------
taarn = []
import os; _tf = arg('--taarn', os.path.join(os.path.dirname(os.path.abspath(arg('--profil'))), f'taarn_{SID}.json'))
try:
    for t in json.load(open(_tf, encoding='utf-8'))['taarn']:
        ss, dd = proj(t['lat'], t['lon']); E, N = utm33(t['lat'], t['lon'])
        taarn.append({'navn': t['navn'], 's': ss, 'd': dd, 'moh': t['moh'], 'plan': t['plan'], 'xy': [round(E), round(N)]})
except FileNotFoundError:
    pass

UT = {
    'strekning': SID, 'navn': R['navn'], 'ref': P['ref'], 'lengde': P['lengde_m'], 'steg': P['steg_m'],
    'ende': [endenavn(0), endenavn(len(VEG) - 1)],
    'veg': [[v[0], v[3]] for v in VEG], 'vegxy': [[v[1], v[2]] for v in VEG[::4]] + [[VEG[-1][1], VEG[-1][2]]],
    'korridor': P['korridor'], 'korridor_steg': P.get('korridor_steg_m', 100), 'profil_kilde': P['kilde'], 'profil_hentet': P['hentet'],
    'delomr': delomr, 'skredpunkt': skredpunkt, 'stasjoner': stasjoner, 'taarn': taarn, 'regobs': regobs, 'regobs_kilde': ro_kilde, 'varsom': varsom,
    'created': B['created'], 'd0': B['d0'], 'arkiv_fra': ARK.get('fra'),
}
mal = open(arg('--mal'), encoding='utf-8').read()
html = mal.replace('/*DATA*/null', json.dumps(UT, ensure_ascii=False, separators=(',', ':')))
open(arg('--ut'), 'w', encoding='utf-8').write(html)
print(f"Skrev {arg('--ut')} ({len(html)//1024} kB): {len(delomr)} delområder, {len(stasjoner)} stasjoner, {len(regobs)} regObs, "
      f"{len(skredpunkt)} skredpunkt, data {B['created']}")
