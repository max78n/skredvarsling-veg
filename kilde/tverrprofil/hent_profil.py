"""Engangs: høydeprofil langs veglinja og terrengkorridor fra Kartverket (ws.geonorge.no/hoydedata, DTM 1 m).

Bruk: python3 hent_profil.py ../vaerpakke/config.json rv13 profil_rv13.json [--steg 25] [--korridor 2000]

Lager:
  veg:      [s_m, E, N, z] hvert --steg m langs veglinja (UTM 33N). z = DTM i vegsenter (tunnel/bru gir terrenghøyde, ikke veghøyde).
  korridor: hver 250 m et tverrsnitt vinkelrett på vegen: terrenghøyde hver 100 m ut til --korridor m,
            v = venstre og h = høyre side i kjøreretning sør -> nord (første verdi 100 m fra vegsenter).
Kjøres på nytt bare ved ny veglinje. Python stdlib."""
import sys, json, math, time, urllib.request, urllib.parse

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

def hoyder(pts):
    """pts: [(E,N)] -> [z] i bolker på 50."""
    ut = []
    for i in range(0, len(pts), 50):
        b = [[round(x, 1), round(y, 1)] for x, y in pts[i:i + 50]]
        q = urllib.parse.urlencode({'koordsys': 25833, 'punkter': json.dumps(b, separators=(',', ':')), 'geojson': 'false'})
        req = urllib.request.Request('https://ws.geonorge.no/hoydedata/v1/punkt?' + q, headers={'User-Agent': 'skredvarsling-veg'})
        for forsok in range(4):
            try:
                j = json.load(urllib.request.urlopen(req, timeout=60)); break
            except Exception:
                if forsok == 3: raise
                time.sleep(2 * (forsok + 1))
        ut += [p.get('z') for p in j['punkter']]
        time.sleep(0.15)
    return ut

def kjede(linjer):
    """Setter sammen linjestykker til én rute (grådig, etter nærmeste ende)."""
    L = [list(l) for l in linjer]; rute = L.pop(0)
    while L:
        best = None
        for i, l in enumerate(L):
            for rev in (False, True):
                p = l[-1] if rev else l[0]
                for ende in ('slutt', 'start'):
                    q = rute[-1] if ende == 'slutt' else rute[0]
                    d = math.dist(p, q)
                    if best is None or d < best[0]: best = (d, i, rev, ende)
        d, i, rev, ende = best; l = L.pop(i)
        if d > 200: continue  # parallelle løp/ramper hoppes over
        if ende == 'slutt': rute = rute + (l[::-1] if rev else l)[1:]
        else: rute = (l if rev else l[::-1])[:-1] + rute
    return rute

def main():
    cfg, sid, ut = sys.argv[1], sys.argv[2], sys.argv[3]
    steg = float(sys.argv[sys.argv.index('--steg') + 1]) if '--steg' in sys.argv else 25.0
    kor = float(sys.argv[sys.argv.index('--korridor') + 1]) if '--korridor' in sys.argv else 2000.0
    r = next(s for s in json.load(open(cfg))['strekninger'] if s['id'] == sid)
    linjer = [[utm33(la, lo) for la, lo in l] for l in r['veglinje']['linjer']]
    rute = kjede(linjer)
    if rute[0][1] > rute[-1][1]: rute = rute[::-1]  # sør -> nord
    # jevn sampling
    pts, s_akk = [], [0.0]
    for i in range(1, len(rute)): s_akk.append(s_akk[-1] + math.dist(rute[i - 1], rute[i]))
    tot = s_akk[-1]; s = 0.0; i = 0
    while s <= tot:
        while i < len(rute) - 2 and s_akk[i + 1] < s: i += 1
        f = (s - s_akk[i]) / max(1e-9, s_akk[i + 1] - s_akk[i])
        x = rute[i][0] + f * (rute[i + 1][0] - rute[i][0]); y = rute[i][1] + f * (rute[i + 1][1] - rute[i][1])
        pts.append((s, x, y)); s += steg
    z = hoyder([(x, y) for _, x, y in pts])
    veg = [[round(s), round(x), round(y), None if zz is None else round(zz, 1)] for (s, x, y), zz in zip(pts, z)]
    # korridor
    dk, sk = 100.0, 250.0
    kpts, meta = [], []
    for s, x, y in pts:
        if s % sk > steg / 2: continue
        j = min(range(len(pts)), key=lambda k: abs(pts[k][0] - s))
        a, b = pts[max(0, j - 2)], pts[min(len(pts) - 1, j + 2)]
        dx, dy = b[1] - a[1], b[2] - a[2]; n = math.hypot(dx, dy) or 1
        vx, vy = -dy / n, dx / n  # venstre normal (kjøreretning sør->nord)
        for side in (1, -1):
            for k in range(1, int(kor / dk) + 1):
                kpts.append((x + side * vx * k * dk, y + side * vy * k * dk)); meta.append((s, side, k * dk))
    kz = hoyder(kpts)
    kd = {}
    for (s, side, d), zz in zip(meta, kz):
        e = kd.setdefault(s, {'s': round(s), 'v': [], 'h': []})
        e['v' if side == 1 else 'h'].append(None if zz is None else round(zz))
    json.dump({'strekning': sid, 'ref': r['veglinje']['ref'], 'kilde': 'Kartverket høydedata (ws.geonorge.no/hoydedata/v1/punkt), DTM 1 m',
               'steg_m': steg, 'korridor_m': kor, 'retning': 'sør → nord', 'lengde_m': round(tot),
               'hentet': time.strftime('%Y-%m-%d'), 'veg': veg, 'korridor_steg_m': dk, 'korridor': list(kd.values())},
              open(ut, 'w'), ensure_ascii=False, separators=(',', ':'))
    print(f'{sid}: {tot/1000:.1f} km, {len(veg)} vegpunkt, {len(kd)} korridorsnitt -> {ut}')

if __name__ == '__main__':
    main()
