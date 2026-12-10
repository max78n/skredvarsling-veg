# Lengdeprofil langs veg (prototype)

Frittstående side (`site/tverrprofil.html`) som viser én strekning som lengdeprofil: kjørelengde langs vegen mot høyde, med punkt- og arealdata plassert der de hører hjemme. Ingen eksterne avhengigheter; sida kan åpnes direkte fra disk.

Prototype for Rv13 Vikafjellet. Data er et uttak fra Værpakke 24.11.2026 (siste versjon av `site/vaerpakke.html` i repoet) og regObs for samme vindu.

## Innhold
- **Lengdeprofil:** veghøyde (DTM 1 m), terrengsilhuett, fjellet farget per delområde (valgbar parameter, temperatur som gradient topp–bunn), 0-isoterm, stasjoner, regObs, valgfritt skredpunkt, seNorge-gridceller og Varsom skredproblem (bare høyde, ikke faregrad). Høydeaksen starter ved 0 moh. bare når 0-isotermen ligger lavere enn vegen. Delområdedata (T, nedbør, vind, snødybde, 0-isoterm, regn på snø) står som kort under profilet.
- **Tidsglidebryter:** observerte døgn (seNorge og stasjoner, 06–06 UTC) og prognosetimer (MET Locationforecast), 6-t-oppløsning til slutt.

- **Kart:** skjematisk planvisning koblet til profilet.
- Tabell nederst på sida skiller målt, modellert og tolket.

## Bygging
```
# én gang per strekning (ny veglinje): DTM-profil og tverrsnitt fra Kartverket, ca. 2 min
python3 kilde/tverrprofil/hent_profil.py kilde/vaerpakke/config.json rv13 kilde/tverrprofil/profil_rv13.json

# etter Værpakke-bygget (data fra vaerpakke.html eller data.json)
python3 kilde/tverrprofil/lag_profil.py --fra-html site/vaerpakke.html --profil kilde/tverrprofil/profil_rv13.json \
    --mal kilde/tverrprofil/mal.html --ut site/tverrprofil.html [--hent-regobs]
```
`--hent-regobs` henter regObs selv når dataene ikke har regObs (som i uttaket fra 24.11.). Python stdlib.

## Ikke gjort (prototype)
- Ikke koblet inn i `oppdater.yml` eller menyen (`index.html`), for å unngå konflikt med åpne PR-er. Ett steg etter «Værpakke» i arbeidsflyten holder: kommandoen over med `--data data.json`.
- Bare Rv13. Andre strekninger trenger `hent_profil.py` per strekning. E134 har oppdelt veglinje og lange tunneler; DTM gir da terreng over tunnelen, ikke veghøyde. Det trengs tunnel-/brusegmenter fra NVDB for å tegne vegen riktig.

## Fargeflate og konturer (01.12.2026)
- Fargeflaten under terrengsilhuetten gjelder hele strekningen. Verdiene er hentet i delområdene (ramme og nummer) og interpolert langs vegen mellom dem; temperatur interpoleres med høydegradient (−0,012 til +0,004 °C/m, ellers −0,0065). Interpolert verdi er modellert, ikke målt.
- Høydekonturer i grunnen under vegen er idealisert fra DTM-profilen (høyde som funksjon av kjørelengde), ikke ekte kart-konturer.
- Himmelen er nøytral for at farge ikke skal leses som temperatur.

## Skredtårn og regObs
- Skredtårn (14 på Rv13) hentes av `hent_taarn.py` fra `site/varsler/kart_data.js` (posisjon) med terrenghøyde fra DTM 1 m. Høyden er terreng i posisjonen, ikke tårnhøyde; plassering er projisert på vegen og omtrentlig. Skredene 1 har 862 moh. i Værpakke-konfigurasjonen, men 898 moh. fra DTM i tårnposisjonen (S1).
- regObs vises som oransje punkt med hvit midtprikk; rød ring betyr registrert skredaktivitet.
- Vindfelt: når Vind er valgt vises piler over hele profilet (rutenett i lufta over terrengsilhuetten), interpolert langs vegen mellom delområdene (retning som vektor, styrke lineært). Samme verdi i hele luftsøyla: datagrunnlaget har ingen høydeprofil for vind. Observert døgn har ikke retning, så feltet vises ikke da.

## Flere strekninger (10.12.2026)
- Profil (`hent_profil.py`) og tårn (`hent_taarn.py`) finnes for rv13, rv15, tyin, rv85, beisfjord, rv94 og e69. Sidene bygges av oppdater.yml til `site/lengdeprofil/<id>.html`; `site/lengdeprofil.html` velger strekning (følger arbeidsprosjektet i menyen).
- E134 er ikke med: veglinja har lange tunneler, og DTM gir terrenghøyde over tunnelen. Trenger tunnel-/brusegmenter fra NVDB.
- Rv15 og E69 har også tunneler og bruer; veghøyden der er terrenghøyde (varsel står på siden).
- Testet: Chromium, ingen JS-feil på noen av de sju. regObs i prototypen hentes bare for Rv13 (0 treff for de andre i bygget, ikke undersøkt nærmere).
