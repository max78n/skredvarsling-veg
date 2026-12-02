import re, json, sys, urllib.request, netCDF4, datetime as dt
out = []
def p(*a): s = ' '.join(str(x) for x in a); print(s, flush=True); out.append(s)
def get(u, t=60):
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'skredvarsling-veg/diag'}), timeout=t).read().decode()
for dag in ('2026/11/16', '2026/11/30', '2026/12/02'):
    try:
        x = get(f'https://thredds.met.no/thredds/catalog/meps25epsarchive/{dag}/catalog.xml')
        p(dag, 'catalog.xml', len(x), re.findall(r'urlPath="([^"]*det_2_5km[^"]*)"', x)[:3], re.findall(r'<service name="[^"]*" serviceType="[^"]*" base="[^"]*"', x)[:6])
    except Exception as e: p(dag, 'catalog feil', e)
for url in ('https://thredds.met.no/thredds/dodsC/meps25epsarchive/2026/11/16/meps_det_2_5km_20261116T00Z.nc',
            'https://thredds.met.no/thredds/dodsC/meps25epsarchive/2026/11/30/meps_det_2_5km_20261130T06Z.nc',
            'https://thredds.met.no/thredds/dodsC/mepslatest/meps_det_2_5km_latest.nc'):
    try:
        d = netCDF4.Dataset(url); p('OK', url, [v for v in d.variables if 'shortwave' in v or 'longwave' in v or v in ('x','y','time')], d['time'].shape)
        v = d['integral_of_surface_downwelling_shortwave_flux_in_air_wrt_time']; p(v.dimensions, v.shape)
    except Exception as e: p('FEIL', url, type(e).__name__, e)
try:
    x = get('https://thredds.met.no/thredds/catalog/meps25epsarchive/catalog.html'); p('arkivkatalog', re.findall(r'href="([^"]*)"', x)[:15])
except Exception as e: p('arkivkatalog feil', e)
open('diag.txt', 'w').write('\n'.join(out))
