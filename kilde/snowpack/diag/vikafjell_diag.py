"""Diagnose: hvilke felt og hvor mye data har Skred AS-stasjonen Vikafjell cs001, og hva har Frost SN53010 (Hestavollen)? Skriver bare aggregater."""
import os, json, csv, io, base64, urllib.request, urllib.parse, urllib.error, datetime as dt, collections
cfg = json.load(open('kilde/vaerpakke/config.json'))
st = [s for r in cfg['strekninger'] for s in r['stasjoner'] if s.get('id') == 'skredas_vikafjell'][0]
out = {'stasjon': {k: v for k, v in st.items()}}
tok = os.environ['SKREDAS_TOKEN'].strip(); url = cfg['skredas']['url']
def flux(q):
    r = urllib.request.Request(url, data=q.encode(), headers={'Authorization': 'Token ' + tok, 'Accept': 'application/csv', 'Content-type': 'application/vnd.flux'})
    txt = urllib.request.urlopen(r, timeout=180).read().decode()
    rows = []
    for b in [b for b in txt.replace('\r\n', '\n').split('\n\n') if b.strip()]: rows += list(csv.DictReader(io.StringIO(b)))
    return rows
base = f'from(bucket: "{st["bucket"]}") |> range(start: 2026-08-01T00:00:00Z) |> filter(fn: (r) => r._measurement == "{st["measurement"]}")'
try:
    rows = flux(base + ' |> group(columns: ["_field"]) |> count()')
    out['skredas_antall'] = {r['_field']: int(r['_value']) for r in rows if r.get('_field')}
    rows = flux(base + ' |> group(columns: ["_field"]) |> first()'); out['skredas_forste'] = {r['_field']: r['_time'] for r in rows if r.get('_field')}
    rows = flux(base + ' |> group(columns: ["_field"]) |> last()'); out['skredas_siste'] = {r['_field']: [r['_time'], r['_value']] for r in rows if r.get('_field')}
    rows = flux(base + ' |> filter(fn: (r) => r._field == "air_temperature") |> aggregateWindow(every: 1d, fn: mean, createEmpty: true)')
    out['skredas_TA_dag'] = {r['_time'][:10]: (round(float(r['_value']), 1) if r.get('_value') not in (None, '') else None) for r in rows if r.get('_time')}
    rows = flux(base + ' |> filter(fn: (r) => r._field == "wind_speed") |> aggregateWindow(every: 1d, fn: mean, createEmpty: true)')
    out['skredas_FF_dag'] = {r['_time'][:10]: (round(float(r['_value']), 1) if r.get('_value') not in (None, '') else None) for r in rows if r.get('_time')}
    rows = flux(base + ' |> filter(fn: (r) => r._field == "snow_drift_high_cumsum" or r._field == "snow_drift_low_cumsum") |> aggregateWindow(every: 1d, fn: max, createEmpty: false)')
    out['skredas_drift_dag_maks'] = [[r['_time'][:10], r['_field'], r['_value']] for r in rows if r.get('_time')][-40:]
except Exception as e: out['skredas_feil'] = f'{type(e).__name__}: {str(e)[:300]}'
FID = os.environ['FROST_CLIENT_ID']
def get(u):
    r = urllib.request.Request(u, headers={'Authorization': 'Basic ' + base64.b64encode((FID + ':').encode()).decode(), 'User-Agent': 'skredvarsling-veg/diag'})
    try: return json.load(urllib.request.urlopen(r, timeout=180))
    except urllib.error.HTTPError as e: return {'data': [], 'feil': e.code}
for sn in ('SN53010',):
    m = get('https://frost.met.no/sources/v0.jsonld?ids=' + sn)
    out[sn] = {'meta': [{k: d.get(k) for k in ('name', 'masl', 'geometry', 'validFrom', 'stationHolders')} for d in m.get('data', [])]}
    a = get('https://frost.met.no/observations/availableTimeSeries/v0.jsonld?sources=' + sn + ':all')
    out[sn]['serier'] = sorted({(d['elementId'], d['timeResolution'], d['validFrom'][:10], (d.get('validTo') or '')[:10]) for d in a.get('data', []) if d['timeResolution'] in ('PT1H', 'PT10M') and not (d.get('validTo') and d['validTo'] < '2026-01')})
    q = urllib.parse.urlencode({'sources': sn, 'elements': 'sum(precipitation_amount PT1H),surface_snow_thickness,air_temperature,wind_speed', 'referencetime': '2026-09-01T00:00/2026-12-09T00:00', 'fields': 'referenceTime,value,elementId,timeResolution'})
    d = get('https://frost.met.no/observations/v0.jsonld?' + q).get('data', [])
    cnt = collections.Counter(); sm = collections.defaultdict(float); first = {}
    for x in d:
        for o in x['observations']:
            cnt[o['elementId']] += 1; first.setdefault(o['elementId'], x['referenceTime'])
            if o['elementId'].startswith('sum(prec'): sm[o['elementId']] += o['value']
    out[sn]['antall_siden_sep'] = dict(cnt); out[sn]['forste'] = first; out[sn]['sum_nedbor'] = dict(sm)
os.makedirs('ut', exist_ok=True); json.dump(out, open('ut/vikafjell_diag.json', 'w'), ensure_ascii=False, indent=1, default=list)
print('ok')
