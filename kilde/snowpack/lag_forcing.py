"""Forcing til SNOWPACK flat field for én stasjon (kilde/snowpack/stasjoner.json).
Observasjoner (Frost og/eller Skred AS) fylt med MEPS 2,5 km (arkiv, deretter mepslatest) der de mangler; stråling fra MEPS.
Bruk: lag_forcing.py ID UTMAPPE   (FROST_CLIENT_ID og ved behov SKREDAS_TOKEN fra miljøet)
Skriver ID_ukorr.smet, ID_wolff.smet, forcing.json og forcing_logg.txt."""
import os, sys, re, json, math, base64, time, datetime as dt, urllib.request, urllib.parse, urllib.error
import numpy as np, netCDF4
from pyproj import Transformer

ID = sys.argv[1]
SPEC = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stasjoner.json')))[ID]
NAVN, LAT, LON, MOH = SPEC['navn'], SPEC['lat'], SPEC['lon'], SPEC['moh']
START = dt.datetime.fromisoformat(SPEC['start']).replace(tzinfo=dt.timezone.utc)
UT = sys.argv[2]; os.makedirs(UT, exist_ok=True)
SLUTT = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
LOGG = []
def logg(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOGG.append(s)
    open(os.path.join(UT, 'forcing_logg.txt'), 'w').write('\n'.join(LOGG))

def get(url, auth=None, raw=False, timeout=120, forsok=4):
    h = {'User-Agent': 'skredvarsling-veg/snowpack'}
    if auth: h['Authorization'] = 'Basic ' + base64.b64encode((auth + ':').encode()).decode()
    for i in range(forsok):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
                b = r.read(); return b.decode() if raw else json.loads(b)
        except urllib.error.HTTPError as e:
            if e.code < 500 or i == forsok - 1: raise
        except Exception:
            if i == forsok - 1: raise
        time.sleep(3 * (i + 1))

iso = lambda t: t.strftime('%Y-%m-%dT%H:%M')
timer = []; t = START
while t <= SLUTT: timer.append(t); t += dt.timedelta(hours=1)
N = len(timer); idx = {t: i for i, t in enumerate(timer)}
nan = float('nan')
def tom(): return np.full(N, nan)

# ---------------- observasjoner ----------------
FID = os.environ.get('FROST_CLIENT_ID', '')
FEL = {'air_temperature': 'TA', 'relative_humidity': 'RH', 'wind_speed': 'FF', 'wind_from_direction': 'DD',
       'sum(precipitation_amount PT1H)': 'RR', 'surface_snow_thickness': 'HS'}
END = SLUTT + dt.timedelta(hours=1)

def frost_obs(sn, vars_):
    out = {k: tom() for k in vars_}
    els = [e for e, k in FEL.items() if k in vars_]
    a = START
    while a < END:
        b = min(END, a + dt.timedelta(days=20))
        q = urllib.parse.urlencode({'sources': sn, 'elements': ','.join(els), 'referencetime': f'{iso(a)}/{iso(b)}'})
        try: data = get('https://frost.met.no/observations/v0.jsonld?' + q, FID, timeout=180).get('data', [])
        except urllib.error.HTTPError as e:
            logg('Frost HTTP', sn, e.code); data = []
        for d in data:
            tt = dt.datetime.fromisoformat(d['referenceTime'].replace('Z', '+00:00'))
            if tt.minute or tt not in idx: continue          # bare hele timer (10-min-serier: verdien på hel time)
            for o in d['observations']:
                k = FEL.get(o['elementId'])
                if k in out and o.get('timeResolution') in ('PT1H', 'PT10M', None) and np.isnan(out[k][idx[tt]]): out[k][idx[tt]] = o['value']
        a = b
    return out

def skredas_obs(stn, vars_):
    import csv, io
    cfgv = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'vaerpakke', 'config.json')))
    st = [s_ for r in cfgv['strekninger'] for s_ in r['stasjoner'] if s_.get('id') == stn][0]
    tok = os.environ['SKREDAS_TOKEN'].strip(); url = cfgv['skredas']['url']
    felt = {'TA': 'air_temperature', 'RH': 'relative_humidity', 'FF': 'wind_speed', 'DD': 'wind_from_direction'}
    flt = ' or '.join(f'r._field == "{felt[k]}"' for k in vars_)
    q = (f'from(bucket: "{st["bucket"]}") |> range(start: {iso(START - dt.timedelta(hours=1))}:00Z, stop: {iso(END + dt.timedelta(hours=1))}:00Z) '
         f'|> filter(fn: (r) => r._measurement == "{st["measurement"]}") |> filter(fn: (r) => {flt}) '
         '|> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")')
    req = urllib.request.Request(url, data=q.encode(), headers={'Authorization': 'Token ' + tok, 'Accept': 'application/csv', 'Content-type': 'application/vnd.flux', 'User-Agent': 'skredvarsling-veg/snowpack'})
    txt = urllib.request.urlopen(req, timeout=180).read().decode()
    recs = []
    for blokk in [b_ for b_ in txt.replace('\r\n', '\n').split('\n\n') if b_.strip()]: recs += list(csv.DictReader(io.StringIO(blokk)))
    grp = {}
    for rc in recs:
        if not rc.get('_time'): continue
        t = dt.datetime.fromisoformat(rc['_time'].replace('Z', '+00:00'))
        k = (t - dt.timedelta(seconds=1)).replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=1)   # verdi ved t gjelder timen før t
        if k in idx: grp.setdefault(k, []).append(rc)
    out = {k: tom() for k in vars_}
    f = lambda x: float(x) if x not in (None, '') else None
    for k, xs in grp.items():
        if len(xs) < 4: continue                                        # minst 4 av 6 10-minutters verdier
        for v in vars_:
            vals = [f(x.get(felt[v])) for x in xs if f(x.get(felt[v])) is not None]
            if len(vals) < 4: continue
            if v == 'DD':
                out[v][idx[k]] = (math.degrees(math.atan2(sum(math.sin(math.radians(x)) for x in vals), sum(math.cos(math.radians(x)) for x in vals))) + 360) % 360
            else: out[v][idx[k]] = sum(vals) / len(vals)
    return out

obs = {k: tom() for k in ('TA', 'RH', 'FF', 'DD', 'RR', 'HS')}
obs_kilde = {k: [''] * N for k in obs}; vind_rr = tom()
for src in SPEC['obs']:
    try:
        d = frost_obs(src['sn'], src['vars']) if src['type'] == 'frost' else skredas_obs(src['stasjon'], src['vars'])
    except Exception as e:
        logg('FEIL kilde', src.get('sn') or src.get('stasjon'), type(e).__name__, str(e)[:120]); continue
    navn_k = src.get('sn') or src.get('stasjon')
    for k, v in d.items():
        logg(f'{navn_k} {k}: {int(np.isfinite(v).sum())}/{N} timer')
        for r in range(N):
            if np.isnan(obs[k][r]) and np.isfinite(v[r]): obs[k][r] = v[r]; obs_kilde[k][r] = navn_k
    if src['type'] == 'frost' and src.get('sn') == SPEC.get('rr_vindkilde'):
        vind_rr = d['FF'] if 'FF' in d else vind_rr
for k, v in obs.items(): logg(f'Sammenslått obs {k}: {int(np.isfinite(v).sum())}/{N} timer')

# seNorge snødybde (gridded modell, 1 km) som referanse der stasjonen ikke måler snødybde
def senorge_sd():
    from pyproj import Transformer
    E0, N0 = Transformer.from_crs('EPSG:4326', 'EPSG:25833', always_xy=True).transform(LON, LAT)
    s_, e_ = START.date().isoformat(), SLUTT.date().isoformat()
    for dE, dN in [(0,0),(0,1000),(-1000,0),(1000,0),(0,-1000),(-1000,1000),(1000,1000),(-1000,-1000),(1000,-1000)]:
        E, N_ = round(E0) + dE, round(N0) + dN
        try:
            j = get(f'https://gts.nve.no/api/GridTimeSeries/{E}/{N_}/{s_}/{e_}/sd.json', timeout=120)
        except urllib.error.HTTPError as ex:
            if ex.code == 400: continue
            raise
        nod = j.get('NoDataValue'); dd, mm, yy = j['StartDate'].split(' ')[0].split('.')
        return {'t0': f'{yy}-{mm}-{dd}', 'v': [None if v == nod else round(float(v), 1) for v in j['Data']], 'moh': j.get('Altitude'), 'flyttet_m': [dE, dN]}
    return None
try: HSREF = senorge_sd()
except Exception as e: HSREF = None; logg('seNorge sd feilet', type(e).__name__, str(e)[:100])
logg('seNorge sd:', None if not HSREF else f"{len(HSREF['v'])} døgn, rute {HSREF['moh']} moh.")

# ---------------- MEPS ----------------
PROJ = '+proj=lcc +lat_0=63.3 +lon_0=15 +lat_1=63.3 +lat_2=63.3 +R=6371000 +units=m +no_defs'
VAR = {'TA': 'air_temperature_2m', 'RH': 'relative_humidity_2m', 'U': 'x_wind_10m', 'V': 'y_wind_10m',
       'P': 'precipitation_amount_acc', 'SW': 'integral_of_surface_downwelling_shortwave_flux_in_air_wrt_time',
       'LW': 'integral_of_surface_downwelling_longwave_flux_in_air_wrt_time'}
lcc = Transformer.from_crs('EPSG:4326', PROJ, always_xy=True)
X0, Y0 = lcc.transform(LON, LAT)
cache = {}; ij = {}
def kjoringer(dag):
    """(dods-basis, navn) for MEPS-kjøringer med fil for denne dagen: arkiv først, deretter mepslatest."""
    ut = []
    kat = f'https://thredds.met.no/thredds/catalog/meps25epsarchive/{dag:%Y/%m/%d}/catalog.html'
    try:
        h = get(kat, raw=True, timeout=60)
        for k in sorted(set(re.findall(r'meps_det_2_5km_(\d{8}T\d{2}Z)\.nc(?!ml)', h))):
            ut.append((k, f'https://thredds.met.no/thredds/dodsC/meps25epsarchive/{dag:%Y/%m/%d}/meps_det_2_5km_{k}.nc'))
    except Exception as e: logg('MEPS-arkiv', dag.date(), type(e).__name__, str(e)[:80])
    return ut
LATEST = {}
try:
    h = get('https://thredds.met.no/thredds/catalog/mepslatest/catalog.html', raw=True, timeout=60)
    for k in sorted(set(re.findall(r'meps_det_2_5km_(\d{8}T\d{2}Z)\.ncml', h))):
        LATEST[k] = f'https://thredds.met.no/thredds/dodsC/mepslatest/meps_det_2_5km_{k}.ncml'
except Exception as e: logg('mepslatest', type(e).__name__, str(e)[:80])
logg('mepslatest-kjøringer:', len(LATEST))

def les_kjoring(arg):
    """Leser punktserier for et utsnitt av tidsaksen fra én MEPS-kjøring (kjøres i egen prosess)."""
    k, url, n0, n1 = arg
    for forsok in range(4):
      try:
        d = netCDF4.Dataset(url)
        x = d['x'][:]; y = d['y'][:]
        j, i = int(np.abs(y - Y0).argmin()), int(np.abs(x - X0).argmin())
        tid = [float(t) for t in d['time'][n0:n1 + 1]]
        ser = {}
        for n, v in VAR.items():
            q = d[v]
            r = q[n0:n1 + 1, 0, j, i] if q.ndim == 4 else q[n0:n1 + 1, j, i]
            ser[n] = np.ma.filled(np.ma.asarray(r, dtype=float), nan)
        d.close()
        return k, tid, ser, None
      except Exception as e:
        feil = f'{type(e).__name__}: {str(e)[:100]}'
        time.sleep(4 * (forsok + 1))
    return k, None, None, feil

from concurrent.futures import ProcessPoolExecutor
def sett(k, tid, ser, tider):
    ti = {dt.datetime.fromtimestamp(t, dt.timezone.utc): n for n, t in enumerate(tid)}
    for t in tider:
        n = ti.get(t); m = ti.get(t - dt.timedelta(hours=1))
        if n is None or m is None: continue
        r = idx[t]
        M['TA'][r] = ser['TA'][n] - (273.15 if ser['TA'][n] > 100 else 0); M['RH'][r] = ser['RH'][n]
        u, v = ser['U'][n], ser['V'][n]
        M['FF'][r] = math.hypot(u, v); M['DD'][r] = (math.degrees(math.atan2(-u, -v)) + 360) % 360
        M['RR'][r] = max(0, ser['P'][n] - ser['P'][m])
        M['SW'][r] = max(0, (ser['SW'][n] - ser['SW'][m]) / 3600); M['LW'][r] = (ser['LW'][n] - ser['LW'][m]) / 3600
        kilde_k[r] = k

alle = {}
for dag in sorted({(t - dt.timedelta(hours=1)).date() for t in timer} | {START.date() - dt.timedelta(days=1)}):
    for k, url in kjoringer(dt.datetime.combine(dag, dt.time(), dt.timezone.utc)): alle[k] = url
for k, url in LATEST.items(): alle.setdefault(k, url)
cyc = {dt.datetime.strptime(k, '%Y%m%dT%HZ').replace(tzinfo=dt.timezone.utc): k for k in alle}
logg('MEPS-kjøringer tilgjengelig:', len(cyc), 'fra', min(cyc) if cyc else None, 'til', max(cyc) if cyc else None)
M = {k: tom() for k in ('TA', 'RH', 'FF', 'DD', 'RR', 'SW', 'LW')}
kilde_k = [''] * N
for lo, hi in ((3, 9), (10, 40)):
    mangler = [t for t in timer if np.isnan(M['SW'][idx[t]])]
    if not mangler: break
    plan = {}
    for t in mangler:                       # nyeste kjøring med lead i [lo, hi]
        kand = [c for c in cyc if lo <= (t - c).total_seconds() / 3600 <= hi]
        if kand: plan.setdefault(max(kand), []).append(t)
    jobb = []
    for c, ts in plan.items():
        leads = [int((t - c).total_seconds() // 3600) for t in ts]
        jobb.append((cyc[c], alle[cyc[c]], max(0, min(leads) - 1), max(leads)))
    feillist = []
    logg(f'MEPS-pass lead {lo}-{hi}: {len(mangler)} timer fra {len(jobb)} kjøringer')
    with ProcessPoolExecutor(max_workers=3) as ex:
        for (k, tid, ser, feil), (c, ts) in zip(ex.map(les_kjoring, jobb), plan.items()):
            if feil: feillist.append((k, feil)); continue
            sett(k, tid, ser, ts)
    logg(f'  MEPS-feil: {len(feillist)} av {len(jobb)} kjøringer', feillist[:2])
for k, v in M.items(): logg(f'MEPS {k}: {int(np.isfinite(v).sum())}/{N} timer')
if np.isnan(M['SW']).all():
    logg('FEIL: ingen MEPS-stråling funnet'); open(os.path.join(UT, 'forcing_logg.txt'), 'w').write('\n'.join(LOGG)); sys.exit(2)

# ---------------- sammenligning obs mot MEPS (der begge finnes) ----------------
sam = {}
for k in ('TA', 'RH', 'FF', 'RR'):
    o = obs[k] / (100 if k == 'RH' else 1); m = M[k]; ok = np.isfinite(o) & np.isfinite(m)
    if ok.sum() > 24:
        sam[k] = {'n': int(ok.sum()), 'bias_meps_minus_obs': round(float(np.mean(m[ok] - o[ok])), 3),
                  'rmse': round(float(np.sqrt(np.mean((m[ok] - o[ok]) ** 2))), 3), 'sum_obs': round(float(o[ok].sum()), 1), 'sum_meps': round(float(m[ok].sum()), 1)}
logg('Obs mot MEPS:', json.dumps(sam))

# ---------------- slå sammen ----------------
def bland(k, mk=None, skala=1.0, maks_interp=3):
    o = obs[k] * skala; m = M[mk or k]; ut = np.where(np.isfinite(o), o, nan); fra = np.where(np.isfinite(o), 0, 1)
    # korte hull (<= maks_interp t) interpoleres lineært
    i = 0
    while i < N:
        if np.isnan(ut[i]):
            j = i
            while j < N and np.isnan(ut[j]): j += 1
            if 0 < i and j < N and j - i <= maks_interp and k not in ('RR', 'DD'):
                ut[i:j] = np.interp(range(i, j), [i - 1, j], [ut[i - 1], ut[j]]); fra[i:j] = 2
            i = j
        else: i += 1
    for r in range(N):
        if np.isnan(ut[r]) and np.isfinite(m[r]): ut[r] = m[r]; fra[r] = 1
    return ut, fra
TA, fTA = bland('TA', skala=1.0); RH, fRH = bland('RH', skala=0.01); FF, fFF = bland('FF'); DD, fDD = bland('DD'); RR, fRR = bland('RR')
RH = np.clip(RH, 0.05, 1.0)
for k, f in (('TA', fTA), ('RH', fRH), ('FF', fFF), ('RR', fRR)):
    logg(f'Fyllrate {k}: Frost {int((f == 0).sum())}, interpolert {int((f == 2).sum())}, MEPS {int((f == 1).sum())}, mangler {int(np.isnan({"TA": TA, "RH": RH, "FF": FF, "RR": RR}[k]).sum())}')
SW = np.nan_to_num(M['SW'], nan=0.0); LW = M['LW'].copy()
bad = ~np.isfinite(LW) | (LW < 100) | (LW > 450)
if bad.any():                                   # Konzelmann-lignende reserve for ILWR
    sb = 5.670374e-8; es = 6.11 * np.exp(17.62 * TA / (243.12 + TA)); ea = np.clip(1.24 * (RH * es / (TA + 273.15)) ** (1 / 7), 0.6, 1.0)
    LW[bad] = (ea * sb * (TA + 273.15) ** 4)[bad]; logg('ILWR reserve brukt for', int(bad.sum()), 'timer')
FF = np.where(np.isfinite(FF), FF, 0.0); DD = np.where(np.isfinite(DD), DD, 0.0); RR = np.where(np.isfinite(RR), RR, 0.0)

# Wolff et al. (2015), uskjermet måler: CE = exp(-a*U*(1 - atan(b*Ta) + c)); vind til målerhøyde (~2 m) fra 10 m med logaritmisk profil
def wolff(ta, ff):
    a, b, c = 0.0348, 1.366, 0.779
    u = ff * 0.80
    ce = np.exp(-a * u * (1 - np.arctan(b * ta) + c))
    ce = np.where(ta > 2.0, 1.0, np.where(ta > 0.5, 1 - (1 - ce) * (2.0 - ta) / 1.5, ce))   # mykt overgang mot regn
    return np.clip(ce, 0.25, 1.0)
vce = np.where(np.isfinite(vind_rr), vind_rr, FF)     # vind ved nedbørsmåleren der den finnes
CE = wolff(TA, vce); RRw = RR / CE
# Frost-nedbør (obs) korrigeres, MEPS-nedbør er modellert (ikke målefeil) og skaleres ikke
RRw = np.where(fRR == 0, RR / CE, RR)

HSo = np.where(obs['HS'] < 0, 0.0, obs['HS'])   # Frost: -1 = ingen snø; NaN der stasjonen ikke måler
def smet(fil, rr):
    with open(fil, 'w') as f:
        f.write(f'SMET 1.1 ASCII\n[HEADER]\nstation_id = {ID}\nstation_name = {ID}\n'
                f'latitude = {LAT}\nlongitude = {LON}\naltitude = {MOH}\nnodata = -999\ntz = 0\n'
                'fields = timestamp TA RH VW DW ISWR ILWR PSUM HS\n[DATA]\n')
        for n, t in enumerate(timer):
            hs = HSo[n] / 100 if np.isfinite(HSo[n]) and HSo[n] >= 0 else -999
            f.write(f'{t:%Y-%m-%dT%H:%M} {TA[n] + 273.15:.2f} {RH[n]:.3f} {FF[n]:.2f} {DD[n]:.0f} {SW[n]:.1f} {LW[n]:.1f} {rr[n]:.2f} {hs if hs == -999 else round(hs, 3)}\n')
smet(os.path.join(UT, ID + '_ukorr.smet'), RR); smet(os.path.join(UT, ID + '_wolff.smet'), RRw)
r1 = lambda a, d=1: [None if not np.isfinite(x) else round(float(x), d) for x in a]
json.dump({'id': ID, 'beskrivelse': SPEC['beskrivelse'], 'stasjon': {'navn': NAVN, 'lat': LAT, 'lon': LON, 'moh': MOH}, 'start': iso(START), 'slutt': iso(SLUTT),
           't0': START.isoformat(), 'TA': r1(TA), 'RH': r1(RH * 100, 0), 'FF': r1(FF), 'DD': r1(DD, 0), 'RR': r1(RR, 2), 'RRw': r1(RRw, 2),
           'CE': r1(CE, 2), 'HSobs': r1(HSo, 1), 'SW': r1(SW, 0), 'LW': r1(LW, 0), 'kilde_TA': [int(x) for x in fTA], 'kilde_RR': [int(x) for x in fRR],
           'sammenligning': sam, 'HSref': HSREF, 'har_HS': bool(np.isfinite(obs['HS']).any())}, open(os.path.join(UT, 'forcing.json'), 'w'), separators=(',', ':'))
logg(f'Skrev forcing {timer[0]} – {timer[-1]} ({N} timer); sum RR ukorr {RR.sum():.0f} mm, Wolff {RRw.sum():.0f} mm')
open(os.path.join(UT, 'forcing_logg.txt'), 'w').write('\n'.join(LOGG))
