"""Engangs: skredtårn for en strekning fra site/varsler/kart_data.js (navn + posisjon) med terrenghøyde fra Kartverket DTM 1 m.

Bruk: python3 hent_taarn.py ../../site/varsler/kart_data.js "Rv13 Vikafjellet" taarn_rv13.json
Høyden er terrenghøyde i tårnets posisjon (DTM), ikke målt tårnhøyde. Posisjonen er den som ligger i varslingskartet. Python stdlib."""
import sys, json, time, urllib.request, urllib.parse
from hent_profil import utm33

def main():
    kd, navn, ut = sys.argv[1:4]
    s = open(kd, encoding='utf-8').read(); d = json.loads(s[s.index('{'):s.rindex('}') + 1])
    st = next(x for x in d['strekninger'] if x['navn'] == navn)
    tt = st['taarn']; pts = [[round(v, 1) for v in utm33(t['ll'][0], t['ll'][1])] for t in tt]
    q = urllib.parse.urlencode({'koordsys': 25833, 'punkter': json.dumps(pts, separators=(',', ':')), 'geojson': 'false'})
    j = json.load(urllib.request.urlopen(urllib.request.Request('https://ws.geonorge.no/hoydedata/v1/punkt?' + q, headers={'User-Agent': 'skredvarsling-veg'}), timeout=60))
    ut_l = [{'navn': t['navn'], 'lat': t['ll'][0], 'lon': t['ll'][1], 'plan': t['plan'], 'moh': None if p.get('z') is None else round(p['z'])}
            for t, p in zip(tt, j['punkter'])]
    json.dump({'strekning': navn, 'kilde': 'Posisjon: site/varsler/kart_data.js. Høyde: Kartverket høydedata, DTM 1 m (terrenghøyde i posisjonen)',
               'hentet': time.strftime('%Y-%m-%d'), 'taarn': ut_l}, open(ut, 'w'), ensure_ascii=False, indent=0)
    print(len(ut_l), 'tårn ->', ut); [print(x['navn'], x['moh']) for x in ut_l]

if __name__ == '__main__': main()
