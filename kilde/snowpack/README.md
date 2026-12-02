# SNOWPACK flat field – Honningsvåg lufthavn (SN94680)

Kjører SNOWPACK 1D (snøfri start 15.11.2026, ingen jordlag) og viser snødekkeoppbygging i Værpakke, fanen «Snødekke».

- `lag_forcing.py`: timesverdier fra Frost (TA, RH, vind, retning, nedbør, HS), manglende timer fylt med MEPS 2,5 km (arkiv `meps25epsarchive`, kjøring med lead 3–9 t). Kortbølget og langbølget innstråling kommer alltid fra MEPS (akkumulert flukss differensiert til W/m²). Skriver to SMET-filer: uten og med nedbørskorreksjon (Wolff et al. 2015, uskjermet måler, vind skalert 10 m → 2 m med faktor 0,8, tak 0,25–1).
- `kjor_snowpack.py`: lager io.ini og snøfri .sno, kjører SNOWPACK for begge variantene (1 t beregningssteg) og skriver `data/snowpack/honningsvag.json` (profiler hver 3. time).
- `.github/workflows/snowpack.yml`: bygger MeteoIO og SNOWPACK fra gitlabext.wsl.ch (bufres), kjører daglig 05:40 UTC og ved manuell start, og committer resultatet. Hemmelighet: `FROST_CLIENT_ID`.
- `bygg.py` (Værpakke) leser `data/snowpack/honningsvag.json` og bygger den inn i siden.

Merk: MEPS-henting over OPeNDAP feiler ved mer enn 3 samtidige prosesser (thredds.met.no). Logg fra siste kjøring ligger i `data/snowpack/diag/`.
