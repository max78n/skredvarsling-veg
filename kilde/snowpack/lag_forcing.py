"""Forcing til SNOWPACK flat field for én stasjon (kilde/snowpack/stasjoner.json).
Observasjoner (Frost og/eller Skred AS) fylt med MEPS 2,5 km (arkiv, deretter mepslatest) der de mangler; stråling fra MEPS.
Bruk: lag_forcing.py ID UTMAPPE   (FROST_CLIENT_ID og ved behov SKREDAS_TOKEN fra miljøet)
Skriver ID_ukorr.smet, ID_wolff.smet, forcing.json og forcing_logg.txt.
Modus «modell» (virtuell stasjon, "modus": "modell" i stasjoner.json): ingen observasjoner. MEPS fra nærmeste gridpunkt,
TA og RH flyttet til stasjonens høyde med lokal vertikalgradient (regresjon over 5x5 gridpunkt per time), ILWR skalert med T^4.
Varianten «wolff» er da MEPS-nedbør høydejustert etter Liston og Elder (2006), ikke Wolff-korreksjon."""
import os, sys, re, json, math, base64, time, datetime as dt, urllib.request, urllib.parse, urllib.error
import numpy as np, netCDF4
from pyproj import Transformer

ID = sys.argv[1]
SPEC = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stasjoner.json')))[ID]
MODELL = SPEC.get('modus') == 'modell'
if os.environ.get('SP_START'): SPEC['start'] = os.environ['SP_START']     # bare for test (kort periode)
if SPEC.get('lat') is None:      # koordinater og høyde fra Frost-metadata (sn i første frost-kilde)
    _sn = [o['sn'] for o in SPEC['obs'] if o['type'] == 'frost'][0] if SPEC.get('stasjon_sn') is None else SPEC['stasjon_sn']
    _h = {'Authorization': 'Basic ' + base64.b64encode((os.environ['FROST_CLIENT_ID'] + ':').encode()).decode()}
    with urllib.request.urlopen(urllib.request.Request('https://frost.met.no/sources/v0.jsonld?ids=' + _sn, headers=_h), timeout=60) as _r:
        _d = json.load(_r)['data'][0]
    SPEC['lon'], SPEC['lat'] = _d['geometry']['coordinates'][:2]; SPEC['moh'] = _d['masl']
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
    if src['type'] == 'skredas' and os.environ.get('VAERPAKKE_INTERN') != '1':
        logg('Hopper over Skred AS-kilde (ikke offentlig, krever VAERPAKKE_INTERN=1)'); continue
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
            if MODELL and n in ('TA', 'RH'):
                r = q[n0:n1 + 1, 0, j - 2:j + 3, i - 2:i + 3] if q.ndim == 4 else q[n0:n1 + 1, j - 2:j + 3, i - 2:i + 3]
                ser[n + '5'] = np.ma.filled(np.ma.asarray(r, dtype=float), nan).reshape(len(tid), 25)
                ser[n] = ser[n + '5'][:, 12]
                continue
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
        if MODELL and ZG is not None:              # vertikalgradient fra 5x5 gridpunkt (minste kvadrat mot terrenghøyde i MEPS)
            for nn, gk in (('TA', 'gTA'), ('RH', 'gRH')):
                a = ser[nn + '5'][n]; ok = np.isfinite(a)
                if ok.sum() >= 10:
                    zz = ZG[ok]; M[gk][r] = 1000 * float(np.sum((zz - zz.mean()) * (a[ok] - a[ok].mean())) / np.sum((zz - zz.mean()) ** 2))   # per km

alle = {}
for dag in sorted({(t - dt.timedelta(hours=1)).date() for t in timer} | {START.date() - dt.timedelta(days=1)}):
    for k, url in kjoringer(dt.datetime.combine(dag, dt.time(), dt.timezone.utc)): alle[k] = url
for k, url in LATEST.items(): alle.setdefault(k, url)
cyc = {dt.datetime.strptime(k, '%Y%m%dT%HZ').replace(tzinfo=dt.timezone.utc): k for k in alle}
logg('MEPS-kjøringer tilgjengelig:', len(cyc), 'fra', min(cyc) if cyc else None, 'til', max(cyc) if cyc else None)
M = {k: tom() for k in ('TA', 'RH', 'FF', 'DD', 'RR', 'SW', 'LW') + (('gTA', 'gRH') if MODELL else ())}
# modellmodus: terrenghøyde i MEPS (nærmeste gridpunkt og 5x5 rundt) fra surface_geopotential
ZG = None; ZC = None
if MODELL:
    for k_ in sorted(cyc, reverse=True)[:6]:
        try:
            d_ = netCDF4.Dataset(alle[cyc[k_]]); x_ = d_['x'][:]; y_ = d_['y'][:]
            j_, i_ = int(np.abs(y_ - Y0).argmin()), int(np.abs(x_ - X0).argmin())
            ZG = np.asarray(d_['surface_geopotential'][0, 0, j_ - 2:j_ + 3, i_ - 2:i_ + 3], dtype=float).reshape(25) / 9.80665
            ZC = float(ZG[12]); AVST = float(math.hypot(x_[i_] - X0, y_[j_] - Y0)); d_.close(); break
        except Exception as e: logg('MEPS-geopotensial', k_, type(e).__name__, str(e)[:80])
    if ZG is None: raise SystemExit('Modellmodus: fant ikke terrenghøyde i MEPS')
    logg(f'MEPS nærmeste gridpunkt {ZC:.0f} moh. ({AVST:.0f} m unna), 5x5-område {ZG.min():.0f}–{ZG.max():.0f} moh.; mål {MOH} moh. (dz {MOH - ZC:+.0f} m)')
kilde_k = [''] * N
# MEPS-arkivet på thredds er rullerende (ca. 14 døgn), så hentede MEPS-verdier lagres i repoet og gjenbrukes
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'snowpack', 'meps_cache', ID + '.json')
n_cache = 0
if os.path.exists(CACHE):
    try:
        cj = json.load(open(CACHE)); c0 = dt.datetime.fromisoformat(cj['t0'])
        off = int(round((START - c0).total_seconds() / 3600))
        for k in M:
            arr = cj['v'].get(k, [])
            for r in range(N):
                j = r + off
                if 0 <= j < len(arr) and arr[j] is not None and np.isfinite(arr[j]): M[k][r] = arr[j]
        n_cache = int(np.isfinite(M['SW']).sum())
    except Exception as e: logg('Cache feilet', type(e).__name__, str(e)[:100])
logg(f'MEPS-cache: {n_cache}/{N} timer fra repoet')
cache_forst = np.isfinite(M['SW']).copy()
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
os.makedirs(os.path.dirname(CACHE), exist_ok=True)
rr_ = lambda a: [None if not np.isfinite(x) else round(float(x), 3) for x in a]
json.dump({'t0': START.isoformat(), 'v': {k: rr_(v) for k, v in M.items()}}, open(CACHE, 'w'), separators=(',', ':'))

# ---------------- modellmodus: flytt MEPS til stasjonshøyden ----------------
MODINFO = None
if MODELL:
    dz = MOH - ZC
    gT = np.where(np.isfinite(M['gTA']), np.clip(M['gTA'], -9.8, 10.0), -6.5) / 1000   # K/m; tørradiabat til sterk inversjon, standard -6,5 K/km der gradient mangler
    gR = np.where(np.isfinite(M['gRH']), M['gRH'], 0.0) / 1000
    TAc = M['TA'].copy()
    M['TA'] = TAc + gT * dz
    M['RH'] = np.clip(M['RH'] + gR * dz, 0.05, 1.0)
    ok = np.isfinite(M['LW']) & np.isfinite(TAc)
    M['LW'][ok] = M['LW'][ok] * ((M['TA'][ok] + 273.15) / (TAc[ok] + 273.15)) ** 4
    # tidshull i MEPS (ingen obs å falle tilbake på): lineær interpolasjon for TA, RH, FF, DD; nedbør fylles fra seNorge lenger ned
    n_int = {}
    for k in ('TA', 'RH', 'FF', 'DD'):
        a = M[k]; ok = np.isfinite(a); n_int[k] = int((~ok).sum())
        if ok.sum() >= 2 and (~ok).any(): a[~ok] = np.interp(np.flatnonzero(~ok), np.flatnonzero(ok), a[ok])
    # Liston og Elder (2006, MicroMet): P(z) = P0 (1 + chi dz)/(1 - chi dz), chi per måned (1/km)
    CHI = [0.35, 0.35, 0.35, 0.30, 0.25, 0.20, 0.20, 0.20, 0.20, 0.25, 0.30, 0.35]
    chi = np.array([CHI[(t - dt.timedelta(minutes=30)).month - 1] for t in timer]) * dz / 1000
    PFAK = (1 + chi) / (1 - chi)
    gTo = M['gTA'][np.isfinite(M['gTA'])]
    MODINFO = {'meps_moh': round(ZC), 'mal_moh': MOH, 'dz': round(dz), 'avstand_m': round(AVST), 'meps_5x5_moh': [round(float(ZG.min())), round(float(ZG.max()))],
               'gradient_TA_median': None if not gTo.size else round(float(np.median(gTo)), 2),
               'gradient_TA_p10_p90': None if not gTo.size else [round(float(np.percentile(gTo, 10)), 2), round(float(np.percentile(gTo, 90)), 2)],
               'timer_inversjon': int((gTo > 0).sum()), 'timer_standardgradient': int((~np.isfinite(M['gTA'])).sum()),
               'nedbor_faktor': [round(float(PFAK.min()), 3), round(float(PFAK.max()), 3)], 'interpolert': n_int}
    logg('Modellmodus:', json.dumps(MODINFO, ensure_ascii=False))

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
def senorge_dag(tema):
    from pyproj import Transformer
    E0, N0 = Transformer.from_crs('EPSG:4326', 'EPSG:25833', always_xy=True).transform(LON, LAT)
    s_, e_ = (START - dt.timedelta(days=1)).date().isoformat(), (SLUTT + dt.timedelta(days=1)).date().isoformat()
    for dE, dN in [(0,0),(0,1000),(-1000,0),(1000,0),(0,-1000),(-1000,1000),(1000,1000),(-1000,-1000),(1000,-1000)]:
        try: j = get(f'https://gts.nve.no/api/GridTimeSeries/{round(E0)+dE}/{round(N0)+dN}/{s_}/{e_}/{tema}.json', timeout=120)
        except urllib.error.HTTPError as ex:
            if ex.code == 400: continue
            raise
        nod = j.get('NoDataValue'); dd, mm, yy = j['StartDate'].split(' ')[0].split('.'); d0 = dt.date(int(yy), int(mm), int(dd))
        return {d0 + dt.timedelta(days=i): (None if v == nod else float(v)) for i, v in enumerate(j['Data'])}
    return {}
def obsdag(t): return (t - dt.timedelta(hours=6, seconds=1)).date() + dt.timedelta(days=1)   # 06–06 UTC, datert med slutt

TA, fTA = bland('TA', skala=1.0); RH, fRH = bland('RH', skala=0.01); FF, fFF = bland('FF'); DD, fDD = bland('DD'); RR, fRR = bland('RR')
RH = np.clip(RH, 0.05, 1.0)
# nedbørshull som verken obs eller MEPS dekker: seNorge døgnnedbør (1 km) fordelt på hullets timer
nrr_sn = 0
if np.isnan(RR).any():
    try:
        rrd = senorge_dag('rr')
        for dag in sorted({obsdag(timer[r]) for r in range(N) if np.isnan(RR[r])}):
            hull = [r for r in range(N) if np.isnan(RR[r]) and obsdag(timer[r]) == dag]
            tot = rrd.get(dag)
            if tot is None: continue
            gitt = float(np.nansum([RR[r] for r in range(N) if obsdag(timer[r]) == dag]))
            for r in hull: RR[r] = max(0.0, tot - gitt) / len(hull); fRR[r] = 3; nrr_sn += 1
    except Exception as e: logg('seNorge rr feilet', type(e).__name__, str(e)[:100])
logg(f'Nedbør fra seNorge døgnverdi (hull): {nrr_sn} timer; fortsatt uten verdi: {int(np.isnan(RR).sum())} (settes til 0)')
for k, f in (('TA', fTA), ('RH', fRH), ('FF', fFF), ('RR', fRR)):
    logg(f'Fyllrate {k}: Frost {int((f == 0).sum())}, interpolert {int((f == 2).sum())}, MEPS {int((f == 1).sum())}, mangler {int(np.isnan({"TA": TA, "RH": RH, "FF": FF, "RR": RR}[k]).sum())}')
# Stråling: MEPS (cache + nye kjøringer) der den finnes, ellers parametrisert fra solgeometri og RH som skyindikator
SW = M['SW'].copy(); LW = M['LW'].copy()
mangler_sw = ~np.isfinite(SW) | ~np.isfinite(LW) | (LW < 100) | (LW > 450)
if mangler_sw.any():
    sb = 5.670374e-8
    # sol: deklinasjon og timevinkel (UTC, middel for timen før tidsstempelet)
    doy = np.array([(t - dt.timedelta(minutes=30)).timetuple().tm_yday for t in timer])
    hr = np.array([(t - dt.timedelta(minutes=30)).hour + 0.5 for t in timer])
    dec = np.radians(23.44) * np.sin(2 * np.pi * (doy - 81) / 365.0)
    ha = np.radians((hr - 12) * 15 + LON)
    cz = np.sin(np.radians(LAT)) * np.sin(dec) + np.cos(np.radians(LAT)) * np.cos(dec) * np.cos(ha)
    cz = np.clip(cz, 0, None)
    ecc = 1 + 0.033 * np.cos(2 * np.pi * doy / 365.0)
    sw_cs = 1361 * ecc * cz * (0.75 + 2e-5 * MOH)   # klarvær på bakken: transmisjon 0,75 + 2e-5*h (Kasten/Czeplak-type enkel)
    cf = np.clip((RH - 0.6) / 0.35, 0, 1)                                    # skydekke fra RH (grov indikator)
    sw_p = sw_cs * (1 - 0.75 * cf ** 3.4)
    es = 6.11 * np.exp(17.62 * TA / (243.12 + TA)); e_hpa = RH * es
    ecs = 0.23 + 0.484 * (e_hpa / (TA + 273.15)) ** (1 / 8)                  # Konzelmann et al. (1994)
    lw_p = (ecs * (1 - cf ** 4) + 0.952 * cf ** 4) * sb * (TA + 273.15) ** 4
    SW = np.where(mangler_sw, sw_p, SW); LW = np.where(mangler_sw, lw_p, LW)
    logg('Stråling parametrisert (ikke MEPS) for', int(mangler_sw.sum()), 'timer')
stral_kilde = {'cache': int((cache_forst & ~mangler_sw).sum()), 'meps_ny': int((~cache_forst & ~mangler_sw).sum()), 'parametrisert': int(mangler_sw.sum())}
SW = np.nan_to_num(SW, nan=0.0)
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
if MODELL: CE = np.ones(N); RRw = RR * PFAK      # andre variant = høydejustert MEPS-nedbør (Liston og Elder, 2006)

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
           'sammenligning': sam, 'HSref': HSREF, 'modell': MODINFO,
           'varianter': ({'ukorr': 'MEPS-nedbør uten justering', 'wolff': 'MEPS-nedbør høydejustert (Liston og Elder, 2006)'} if MODELL else None), 'har_HS': bool(np.isfinite(obs['HS']).any()), 'stral_kilde': stral_kilde}, open(os.path.join(UT, 'forcing.json'), 'w'), separators=(',', ':'))
logg(f'Skrev forcing {timer[0]} – {timer[-1]} ({N} timer); sum RR ukorr {RR.sum():.0f} mm, Wolff {RRw.sum():.0f} mm')
open(os.path.join(UT, 'forcing_logg.txt'), 'w').write('\n'.join(LOGG))
