# SNOWPACK flat field – stasjoner i Værpakke (fanen «Snødekke»)

Stasjonene er definert i `stasjoner.json` (bare Frost-stasjoner; Skred AS-data publiseres ikke). SNOWPACK 1D kjøres med snøfri start, uten jordlag og uten snøerosjon; resultat i `data/snowpack/<id>.json`.

- `lag_forcing.py ID MAPPE`: timesverdier fra Frost og/eller Skred AS (prioritert rekkefølge i `stasjoner.json`), hull fylt med MEPS 2,5 km (`meps25epsarchive`, lead 3–9 t, så 10–40 t), deretter seNorge døgnnedbør (`rr`, flagg 3) for nedbørhull. Kortbølget/langbølget fra MEPS; timer uten MEPS får parametrisert stråling (solgeometri, RH som skyindikator, Kasten–Czeplak/Konzelmann) – usikker, telles i `forcing.stral_kilde`. Nedbørskorreksjon etter Wolff et al. (2015) for uskjermet måler, bare på målt nedbør. seNorge `sd` leveres som referanselinje (HSref).
- **Modellstasjoner (`"modus": "modell"`, f.eks. `karitinden`):** ingen observasjoner, bare MEPS 2,5 km i nærmeste gridpunkt. TA og RH flyttes til `moh` med vertikalgradient fra regresjon over 5×5 gridpunkt (terrenghøyde fra `surface_geopotential`) per time, avgrenset til −9,8…+10 K/km (−6,5 K/km der gradient mangler). ILWR skaleres med T⁴; vind og ISWR korrigeres ikke. Variant `ukorr` = MEPS-nedbør i gridpunktet, variant `wolff` = MEPS-nedbør høydejustert etter Liston og Elder (2006) (titler i `forcing.varianter`). Cachen lagrer rå gridpunktverdier og gradienter (K/km), så korreksjonen kan endres uten ny henting. `SP_START=ÅÅÅÅ-MM-DD` overstyrer startdato ved lokal test.
- **MEPS-cache:** thredds-arkivet er rullerende (ca. 14 døgn). Hentede MEPS-verdier lagres i `data/snowpack/meps_cache/<id>.json` og gjenbrukes, ellers forsvinner historikken. Cachen for Honningsvåg er startet fra kjøringen 02.12.2026 (bare SW/LW).
- `kjor_snowpack.py`: lager io.ini og .sno, kjører variantene `ukorr` og `wolff`, skriver JSON (profiler hver 3. time). Hvert lag: `[topp cm, tetthet kg/m³, T °C, vanninnhold vol-%, kornstørrelse mm, kornform (sveitsisk kode F1F2F3), håndhardhetsindeks]` (siste fra .pro-kode 0534, fra 14.12.2026).
- `.github/workflows/snowpack.yml`: bygger MeteoIO/SNOWPACK (bufres), matrise over stasjoner, daglig 05:40 UTC og manuelt. Hemmeligheter: `FROST_CLIENT_ID`.
- `bygg.py` (Værpakke) leser `data/snowpack/*.json`.

MEPS over OPeNDAP feiler ved mer enn 3 samtidige prosesser. Logger: `data/snowpack/diag/<id>/`.
