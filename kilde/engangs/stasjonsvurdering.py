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
        r['dekning'][navn] = {'timer_mulig': timer_tot, 'elementer': dek}
    print(sn, r.get('meta', {}).get('name'), len(rader), 'tidsserier')

json.dump(res, open(os.path.join(UT, 'stasjonsvurdering.json'), 'w'), ensure_ascii=False, indent=1)
