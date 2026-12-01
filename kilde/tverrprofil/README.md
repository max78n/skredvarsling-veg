# Lengdeprofil langs veg (prototype)

Frittstående side (`site/tverrprofil.html`) som viser én strekning som lengdeprofil: kjørelengde langs vegen mot høyde, med punkt- og arealdata plassert der de hører hjemme. Ingen eksterne avhengigheter; sida kan åpnes direkte fra disk.

Prototype for Rv13 Vikafjellet. Data er et uttak fra Værpakke 24.11.2026 (siste versjon av `site/vaerpakke.html` i repoet) og regObs for samme vindu.

## Innhold
- **Lengdeprofil:** veghøyde (DTM 1 m), terrengsilhuett (høyeste terreng innen 0,5/1/2 km), delområder, løsneområder i riktig høyde (farget etter valgt parameter), skredløp til veg (skjematisk), skredpunkt, prognosepunkt topp/bunn, 0-isoterm, seNorge-gridceller, stasjoner, regObs, vindpil, Varsom skredproblem (bare høyde, ikke faregrad).
- **Tidsglidebryter:** observerte døgn (seNorge og stasjoner, 06–06 UTC) og prognosetimer (MET Locationforecast), 6-t-oppløsning til slutt.
- **Tverrsnitt:** klikk i profilet eller kartet gir terrengsnitt vinkelrett på vegen (±2 km) med løsneområder, stasjoner og regObs i nærheten.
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
