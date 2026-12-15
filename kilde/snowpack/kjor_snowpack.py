"""Kjører SNOWPACK flat field for to forcing-varianter og skriver data/snowpack/ID.json.
Bruk: kjor_snowpack.py FORCINGMAPPE ARBEIDSMAPPE UT.json START   (snowpack i PATH)"""
import os, sys, json, subprocess, re, shutil, datetime as dt

FOR, ARB, UTJSON, START = sys.argv[1:5]
forcing = json.load(open(os.path.join(FOR, 'forcing.json'))); ID = forcing['id']
SL = dt.datetime.fromisoformat(forcing['slutt'])
LAT, LON, MOH = forcing['stasjon']['lat'], forcing['stasjon']['lon'], forcing['stasjon']['moh']
VAR = {'ukorr': 'Uten nedbørskorreksjon', 'wolff': 'Wolff et al. (2015), uskjermet måler'}

def sno(fil, hs0):
    """Snøfri start (ingen jordlag, SNP_SOIL=false). Målt HS ved start skrives bare til logg."""
    open(fil, 'w').write(
        f'SMET 1.1 ASCII\n[HEADER]\nstation_id = {ID}\nstation_name = {ID}\n'
        f'latitude = {LAT}\nlongitude = {LON}\naltitude = {MOH}\nnodata = -999\ntz = 0\n'
        f'ProfileDate = {START}T00:00\nHS_Last = 0.000\nSlopeAngle = 0.0\nSlopeAzi = 0.0\nnSoilLayerData = 0\nnSnowLayerData = 0\n'
        'SoilAlbedo = 0.20\nBareSoil_z0 = 0.020\nCanopyHeight = 0.00\nCanopyLeafAreaIndex = 0.00\nCanopyDirectThroughfall = 1.00\n'
        'WindScalingFactor = 1.00\nErosionLevel = 0\nTimeCountDeltaHS = 0.000000\n'
        'fields = timestamp Layer_Thick  T  Vol_Frac_I  Vol_Frac_W  Vol_Frac_V  Vol_Frac_S Rho_S Conduc_S HeatCapac_S  rg  rb  dd  sp  mk mass_hoar ne CDot metamo\n'
        '[DATA]\n')

# målt HS ved start
hs_start = None
for t, v in zip(range(10 ** 6), forcing['HSobs'][:24]):
    if v is not None: hs_start = v / 100; break

def median5(v):      # fjerner enkeltstående målefeil i snødybdesensoren (visning, ikke forcing)
    ut = []
    for i in range(len(v)):
        w = sorted(x for x in v[max(0, i - 2):i + 3] if x is not None)
        ut.append(None if not w else w[len(w) // 2])
    return ut
forcing['HSobs'] = median5(forcing['HSobs'])
ut = {'stasjon': forcing['stasjon'], 'start': START, 'slutt': forcing['slutt'], 'laget': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
      'id': ID, 'beskrivelse': forcing['beskrivelse'],
      'forcing': {k: forcing[k] for k in ('HSref', 'har_HS', 't0', 'TA', 'RH', 'FF', 'DD', 'RR', 'RRw', 'CE', 'HSobs', 'SW', 'LW', 'kilde_TA', 'kilde_RR', 'sammenligning', 'stral_kilde', 'modell') if k in forcing}, 'kjoringer': {}}
for navn, tittel in (forcing.get('varianter') or VAR).items():      # modellstasjoner har egne varianttitler
    d = os.path.join(ARB, navn); shutil.rmtree(d, ignore_errors=True); os.makedirs(os.path.join(d, 'in')); os.makedirs(os.path.join(d, 'out'))
    # legg til TSG (bakketemperatur 0 °C), som SNOWPACK krever selv uten jordlag
    with open(os.path.join(FOR, f'{ID}_{navn}.smet')) as fi, open(os.path.join(d, 'in', f'{ID}.smet'), 'w') as fo:
        data = False
        for ln in fi:
            ln = ln.rstrip('\n')
            if ln.startswith('fields'): ln += ' TSG'
            elif data and ln.strip(): ln += ' 273.15'
            if ln.strip() == '[DATA]': data = True
            fo.write(ln + '\n')
    sno(os.path.join(d, 'in', f'{ID}.sno'), hs_start)
    ini = f"""[General]
BUFFER_SIZE = 4000
BUFF_BEFORE = 1.5

[Input]
COORDSYS = CH1903
TIME_ZONE = 0
METEO = SMET
METEOPATH = {d}/in
METEOFILE1 = {ID}.smet
SNOWPATH = {d}/in
SNOW = SMET
ISWR_IS_INCOMING = true

[Output]
COORDSYS = CH1903
TIME_ZONE = 0
EXPERIMENT = {navn}
METEOPATH = {d}/out
TS_WRITE = true
TS_START = 0.0
TS_DAYS_BETWEEN = 0.04166667
PROF_WRITE = true
PROF_FORMAT = PRO
PROF_START = 0.0
PROF_DAYS_BETWEEN = 0.125
AGGREGATE_PRO = false
HARDNESS_IN_NEWTON = false

[Snowpack]
CALCULATION_STEP_LENGTH = 60
ROUGHNESS_LENGTH = 0.002
HEIGHT_OF_METEO_VALUES = 10.0
HEIGHT_OF_WIND_VALUE = 10.0
ENFORCE_MEASURED_SNOW_HEIGHTS = false
SW_MODE = INCOMING
ATMOSPHERIC_STABILITY = MO_MICHLMAYR
CANOPY = false
MEAS_TSS = false
CHANGE_BC = false
THRESH_CHANGE_BC = -1.0
SNP_SOIL = false
SOIL_FLUX = false
GEO_HEAT = 0.06

[SnowpackAdvanced]
FIXED_HEIGHTS = 5
FIXED_RATES = false
MAX_NUMBER_MEAS_TEMPERATURES = 5
MIN_DEPTH_SUBSURF = 0.0
SNOW_ALBEDO = PARAMETERIZED
ALBEDO_PARAMETERIZATION = LEHNING_2
ALBEDO_AGING = true
VARIABLE_CDOT = false
THRESH_RAIN = 1.2
FORCE_RAIN_PHASE = false
PRECIP_RATES = false
HOAR_THRESH_RH = 0.97
HOAR_THRESH_VW = 3.5
HOAR_DENSITY_BURIED = 125.0
HOAR_DENSITY_SURF = 100.0
HOAR_MIN_SIZE_BURIED = 2.0
SNOW_EROSION = NONE
NEW_SNOW_GRAIN_SIZE = 0.3
DETECT_GRASS = false
WATERTRANSPORTMODEL_SNOW = BUCKET
WATERTRANSPORTMODEL_SOIL = BUCKET
ADVECTIVE_HEAT = false
VISCOSITY_MODEL = DEFAULT
SALTATION_MODEL = SORENSEN
RESEARCH = false

[Interpolations1D]
WINDOW_SIZE = 7200

[InputEditing]

[Filters]

[Generators]
"""
    open(os.path.join(d, 'io.ini'), 'w').write(ini)
    end = SL.strftime('%Y-%m-%dT%H:%M')
    p = subprocess.run(['snowpack', '-c', os.path.join(d, 'io.ini'), '-b', f'{START}T00:00', '-e', end, '-m', 'research'], capture_output=True, text=True, cwd=d)
    open(os.path.join(d, 'snowpack.log'), 'w').write(p.stdout + '\n' + p.stderr)
    print(navn, 'returkode', p.returncode); print((p.stdout + p.stderr)[-1500:])
    pro = [f for f in os.listdir(os.path.join(d, 'out')) if f.endswith('.pro')]
    if p.returncode or not pro: ut['kjoringer'][navn] = {'tittel': tittel, 'feil': (p.stdout + p.stderr)[-1500:]}; continue
    # --- parse .pro ---
    prof = []; cur = None
    lines = open(os.path.join(d, 'out', pro[0]), errors='replace').read().splitlines()
    i = lines.index('[DATA]') + 1 if '[DATA]' in lines else 0
    for ln in lines[i:]:
        if not ln.strip(): continue
        kode, _, rest = ln.partition(',')
        if kode == '0500':
            m = re.match(r'(\d\d)\.(\d\d)\.(\d{4}) (\d\d):(\d\d)', rest.strip())
            t = f'{m[3]}-{m[2]}-{m[1]}T{m[4]}:{m[5]}'
            cur = {'t': t}; prof.append(cur)
        elif cur is not None and kode in ('0501', '0502', '0503', '0506', '0512', '0513', '0532', '0533', '0534'):
            v = rest.split(',')
            try: n = int(v[0]); vals = [float(x) for x in v[1:1 + n]]
            except Exception: continue
            cur[kode] = vals
    # håndhardhet (0534): SNOWPACK skriver indeks (1 F … 5 K, 6 I) eller N, ofte med negativt fortegn.
    # Lagres som indeks med én desimal; N omregnes med N = 19,3·h^2,4 (samme skala som niViz-aksen).
    hmax = max([abs(x) for pr in prof for x in pr.get('0534', [])] or [0])
    def hardhet(v):
        if v is None or v == 0: return None
        v = abs(v)
        return round(v if hmax <= 6.5 else (v / 19.3) ** (1 / 2.4), 1)
    lag = []
    for pr in prof:
        h = pr.get('0501', [])
        if not h: lag.append({'t': pr['t'], 'hs': 0, 'l': []}); continue
        def g(k, a):
            v = pr.get(k, []); return v[a] if a < len(v) else None
        lagene = [[round(h[a], 1), None if g('0502', a) is None else round(g('0502', a)), None if g('0503', a) is None else round(g('0503', a), 1),
                   None if g('0506', a) is None else round(g('0506', a), 1), None if g('0512', a) is None else round(g('0512', a), 2),
                   None if g('0513', a) is None else int(g('0513', a)), hardhet(g('0534', a))] for a in range(len(h))]
        lag.append({'t': pr['t'], 'hs': round(h[-1], 1), 'l': lagene})
    # tidsserie (HS, SWE, temperaturer) fra .met
    met = [f for f in os.listdir(os.path.join(d, 'out')) if f.endswith('.met')]
    ts = None
    if met:
        L = open(os.path.join(d, 'out', met[0]), errors='replace').read().splitlines()
        fl = [x for x in L if x.startswith('fields')]
        di = L.index('[DATA]') + 1
        if fl:
            kol = fl[0].split('=')[1].split()
            rows = [x.split() for x in L[di:] if x.strip()]
            def col(nm):
                try: c = kol.index(nm)
                except ValueError: return None
                return [float(r[c]) if len(r) > c else None for r in rows]
            ts = {'t': [r[0] for r in rows], 'hs': col('Snow_depth') or col('HS_mod'), 'swe': col('SWE'), 'melt': col('MS_Snow') or col('Melt'), 'tss': col('TSS_mod')}
    ut['kjoringer'][navn] = {'tittel': tittel, 'profiler': lag, 'ts': ts, 'met_felt': kol if met and fl else None}
    print(navn, 'profiler', len(lag), 'siste HS', lag[-1]['hs'] if lag else None)
os.makedirs(os.path.dirname(UTJSON), exist_ok=True)
json.dump(ut, open(UTJSON, 'w'), separators=(',', ':'), ensure_ascii=False)
print('Skrev', UTJSON, os.path.getsize(UTJSON) // 1024, 'kB')
