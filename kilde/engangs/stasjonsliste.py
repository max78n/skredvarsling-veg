"""Engangsuttak: kandidatstasjoner for SNOWPACK per strekning (Frost). Client-ID fra FROST_CLIENT_ID.
Bruk: stasjonsliste.py config.json ut.json"""
import os, sys, json, base64, time, math, urllib.request, urllib.parse, urllib.error, datetime as dt
from concurrent.futures import ThreadPoolExecutor

FID = os.environ['FROST_CLIENT_ID']
CFG = json.load(open(sys.argv[1], encoding='utf-8')); UT = sys.argv[2]
FRA, TIL = '2025-10-01', '2026-06-15'      # sesong 2025-26
RADIUS_KM = 25

def get(url):
    h = {'Authorization': 'Basic ' + base64.b64encode((FID + ':').encode()).decode(), 'User-Agent': 'skredvarsling-veg/stasjonsliste'}
    for i in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=120) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (404, 412): return {'data': []}
            if e.code == 429: time.sleep(30 * (i + 1)); continue
            if e.code < 500 or i == 5: raise
        except Exception:
            if i == 5: raise
        time.sleep(3 * (i + 1))

def hav(a, b, c, d):
    p = math.pi / 180; x = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))

def avstand_veg(lat, lon, pts):
    return min(hav(lat, lon, p[0], p[1]) for p in pts)

ELEM = {'TA': 'air_temperature', 'FF': 'wind_speed', 'RR': 'sum(precipitation_amount PT1H)', 'HS': 'surface_snow_thickness'}

def dekning(sn, el):
    n = 0; ts = []
    a = dt.datetime.fromisoformat(FRA); b1 = dt.datetime.fromisoformat(TIL)
    while a < b1:
        b = min(b1, a + dt.timedelta(days=150))
        q = urllib.parse.urlencode({'sources': sn, 'elements': el, 'referencetime': f'{a:%Y-%m-%dT%H:%M}/{b:%Y-%m-%dT%H:%M}', 'fields': 'referenceTime,value,timeResolution'})
        seen = set()
        for d in get('https://frost.met.no/observations/v0.jsonld?' + q).get('data', []):
            if d['referenceTime'][14:16] != '00': continue
            if any(o.get('timeResolution') in ('PT1H', 'PT10M') for o in d['observations']): seen.add(d['referenceTime'][:13])
        ts += sorted(seen); a = b
    tot = int((b1 - dt.datetime.fromisoformat(FRA)).total_seconds() // 3600)
    return {'andel': round(len(set(ts)) / tot, 2), 'forste': min(ts) if ts else None, 'siste': max(ts) if ts else None}

def stasjon(sn, meta, avst, kilde):
    ats = get('https://frost.met.no/observations/availableTimeSeries/v0.jsonld?' + urllib.parse.urlencode({'sources': sn + ':all'}))
    rader = [d for d in ats.get('data', []) if d.get('timeResolution') in ('PT1H', 'PT10M')]
    els = {d['elementId']: d for d in rader}
    ut = {'sn': sn, 'navn': meta.get('name'), 'moh': meta.get('masl'), 'eier': ','.join(meta.get('stationHolders') or []), 'avstand_km': round(avst, 1),
          'gyldig_fra': (meta.get('validFrom') or '')[:10], 'gyldig_til': (meta.get('validTo') or '')[:10], 'dek': {}}
    for k, el in ELEM.items():
        if el in els:
            ut['dek'][k] = {'serie_fra': els[el].get('validFrom', '')[:10], 'serie_til': (els[el].get('validTo') or '')[:10]}
            if (kilde == 'config' or avst <= 15) and k in ('TA', 'RR', 'HS') and (els[el].get('validTo') is None or els[el]['validTo'][:4] >= '2025') and els[el].get('validFrom', '9999')[:10] <= TIL:
                ut['dek'][k].update(dekning(sn, el))
    # annet av interesse
    ut['andre'] = sorted({e for e in els if e in ('surface_temperature', 'mean(surface_downwelling_shortwave_flux_in_air PT1H)', 'surface_downwelling_shortwave_flux_in_air', 'relative_humidity', 'snow_temperature') or 'radiation' in e or 'shortwave' in e})
    ut['rh'] = 'relative_humidity' in els
    return ut

res = {}
for s in CFG['strekninger']:
    pts = [p for l in s['veglinje']['linjer'] for p in l]
    toppz = max(d['topp'] for d in s['delomr']); bunnz = min(d['bunn'] for d in s['delomr'])
    clat = sum(p[0] for p in pts) / len(pts); clon = sum(p[1] for p in pts) / len(pts)
    kand = {}
    for st in s['stasjoner']:
        if st.get('sn'): kand[st['sn']] = 'config'
    q = urllib.parse.urlencode({'geometry': f'nearest(POINT({clon} {clat}))', 'nearestmaxcount': 40, 'types': 'SensorSystem'})
    meta = {}
    for d in get('https://frost.met.no/sources/v0.jsonld?' + q).get('data', []):
        g = d.get('geometry', {}).get('coordinates')
        if not g: continue
        a = avstand_veg(g[1], g[0], pts)
        meta[d['id']] = (d, a)
        if a <= RADIUS_KM: kand.setdefault(d['id'], 'omegn')
    miss = [k for k in kand if k not in meta]
    if miss:
        for d in get('https://frost.met.no/sources/v0.jsonld?' + urllib.parse.urlencode({'ids': ','.join(miss)})).get('data', []):
            g = d['geometry']['coordinates']; meta[d['id']] = (d, avstand_veg(g[1], g[0], pts))
    with ThreadPoolExecutor(2) as ex:
        lst = list(ex.map(lambda k: stasjon(k, meta[k][0], meta[k][1], kand[k]) | {'kilde': kand[k]}, [k for k in kand if k in meta]))
    res[s['id']] = {'navn': s['navn'], 'losneomr_moh': [bunnz, toppz], 'stasjoner': sorted(lst, key=lambda x: x['avstand_km']),
                    'andre_kilder': [{k: st[k] for k in ('navn', 'eier', 'moh', 'lat', 'lon') if k in st} for st in s['stasjoner'] if not st.get('sn')]}
    print(s['id'], len(lst), 'stasjoner', flush=True)
    os.makedirs(os.path.dirname(UT) or '.', exist_ok=True); json.dump(res, open(UT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
os.makedirs(os.path.dirname(UT) or '.', exist_ok=True)
json.dump(res, open(UT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
