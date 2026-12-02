"""Engangsuttak: metadata, tilgjengelige tidsserier og datadekning for Frost-stasjoner (stasjonsvurdering for SNOWPACK).
Client-ID leses fra miljøvariabelen FROST_CLIENT_ID. Skriver bare aggregerte tall til ut-mappa."""
import os, sys, json, base64, time, urllib.request, urllib.parse, urllib.error, datetime as dt, collections

FID = os.environ['FROST_CLIENT_ID']
SNS = sys.argv[1].split(',')
UT = sys.argv[2]; os.makedirs(UT, exist_ok=True)
SESONGER = [('2025-26', '2025-10-01', '2026-06-15'), ('2026-27', '2026-10-01', dt.date.today().isoformat())]

def get(url):
    h = {'Authorization': 'Basic ' + base64.b64encode((FID + ':').encode()).decode(), 'User-Agent': 'skredvarsling-veg/stasjonsvurdering'}
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=180) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (404, 412): return {'data': [], 'feil': e.code}
            if e.code < 500 or i == 3: raise
        except Exception:
            if i == 3: raise
        time.sleep(3 * (i + 1))

res = {}
RAW = {}
src = get('https://frost.met.no/sources/v0.jsonld?' + urllib.parse.urlencode({'ids': ','.join(SNS)}))
for s in src.get('data', []):
    res[s['id']] = {'meta': {k: s.get(k) for k in ('name', 'shortName', 'masl', 'geometry', 'validFrom', 'validTo', 'stationHolders', 'wmoId', 'county', 'municipality', 'externalIds')}}

for sn in SNS:
    r = res.setdefault(sn, {})
    ats = get('https://frost.met.no/observations/availableTimeSeries/v0.jsonld?' + urllib.parse.urlencode({'sources': sn + ':all'}))
    rader = []
    for d in ats.get('data', []):
        rader.append({k: d.get(k) for k in ('sourceId', 'elementId', 'timeResolution', 'timeOffset', 'validFrom', 'validTo', 'level', 'performanceCategory', 'exposureCategory', 'status')})
    r['tidsserier'] = rader
    # elementer med PT1H (eller PT10M) og validTo tom/i siste sesong
    els = sorted({d['elementId'] for d in rader if d.get('timeResolution') in ('PT1H', 'PT10M')})
    r['dekning'] = {}
    for navn, fra, til in SESONGER:
        f0 = dt.datetime.fromisoformat(fra); f1 = dt.datetime.fromisoformat(til)
        timer_tot = int((f1 - f0).total_seconds() // 3600)
        dek = {}
        for el in els:
            obs = {}
            qc = collections.Counter(); verdier = []
            a = f0
            while a < f1:
                b = min(f1, a + dt.timedelta(days=60))
                q = urllib.parse.urlencode({'sources': sn, 'elements': el, 'referencetime': f'{a:%Y-%m-%dT%H:%M}/{b:%Y-%m-%dT%H:%M}', 'fields': 'referenceTime,value,qualityCode,timeResolution,level,sourceId'})
                for d in get('https://frost.met.no/observations/v0.jsonld?' + q).get('data', []):
                    t = d['referenceTime'][:13]
                    if d['referenceTime'][14:16] != '00': continue
                    for o in d['observations']:
                        if o.get('timeResolution') not in ('PT1H', 'PT10M', None): continue
                        if t in obs: continue
                        obs[t] = o['value']; qc[o.get('qualityCode')] += 1
                a = b
            if not obs: continue
            ts = sorted(obs)
            # lengste hull i timer
            tt = [dt.datetime.strptime(x, '%Y-%m-%dT%H') for x in ts]
            hull = [(int((tt[i+1]-tt[i]).total_seconds()//3600)-1, ts[i]) for i in range(len(tt)-1)]
            hull_store = sorted([h for h in hull if h[0] >= 24], reverse=True)[:5]
            mnd = collections.Counter(x[:7] for x in ts)
            v = list(obs.values())
            st = {'n': len(obs), 'andel': round(len(obs)/timer_tot, 3), 'forste': ts[0], 'siste': ts[-1],
                  'hull_ge24t': len([h for h in hull if h[0] >= 24]), 'storste_hull': hull_store,
                  'per_mnd': dict(sorted(mnd.items())), 'qc': {str(k): c for k, c in qc.items()},
                  'min': min(v), 'max': max(v), 'snitt': round(sum(v)/len(v), 2)}
            if el.startswith('sum(precipitation'): st['sum'] = round(sum(v), 1)
            if el == 'surface_snow_thickness':
                st['dager_med_HS>0'] = len({x[:10] for x in ts if obs[x] > 0})
            dek[el] = st
            RAW[(sn, navn, el)] = obs
        r['dekning'][navn] = {'timer_mulig': timer_tot, 'elementer': dek}
    print(sn, r.get('meta', {}).get('name'), len(rader), 'tidsserier')

# nedbør fordelt på vind og temperatur (for undermåling)
for sn in SNS:
    for navn, *_ in SESONGER:
        rr = RAW.get((sn, navn, 'sum(precipitation_amount PT1H)')); ff = RAW.get((sn, navn, 'wind_speed')); ta = RAW.get((sn, navn, 'air_temperature'))
        if not (rr and ff and ta): continue
        kl = collections.defaultdict(float); fs = []; n_fast = 0; sum_fast = 0
        for t, v in rr.items():
            if t not in ff or t not in ta: continue
            if ta[t] <= 0.5:
                n_fast += 1; sum_fast += v
                if v > 0: fs.append((ff[t], v))
                k = '<3' if ff[t] < 3 else '3-6' if ff[t] < 6 else '6-10' if ff[t] < 10 else '>=10'
                kl[k] += v
        vv = sum(v for _, v in fs)
        res[sn]['dekning'][navn]['fast_nedbor'] = {'sum_mm_TA<=0.5': round(sum_fast, 1), 'timer_med_fast_nedbor': len(fs),
            'nedborsvektet_vind_ms': round(sum(f*v for f, v in fs)/vv, 2) if vv else None, 'mm_per_vindklasse': {k: round(v, 1) for k, v in kl.items()}}

json.dump(res, open(os.path.join(UT, 'stasjonsvurdering.json'), 'w'), ensure_ascii=False, indent=1)
