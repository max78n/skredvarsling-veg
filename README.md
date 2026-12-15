# Skredvarsling veg – verktøy

Statisk nettside for stedsspesifikk skredvarsling (Statens vegvesen). GitHub Actions henter data og publiserer sida på GitHub Pages. Det trengs ingen server og ingen Claude-kvote.

## Oppbygning
| Mappe | Innhold |
|---|---|
| `site/` | Sida slik den publiseres: `index.html` (meny) og én HTML-fil per fane, kartfliser, bakgrunnsbilder, ikoner |
| `kilde/vaerpakke/` | `bygg.py` (henter data og lager `vaerpakke.html`), `mal.html`, `config.json` (strekninger, stasjoner, punkter) |
| `kilde/morgenbrief/` | `lag_brief.py` og `mal_brief.html` |
| `kilde/skredbaner/` | `hent_bilder.py` (hendelsesbilder fra PowerPoint) |
| `kilde/varslinger/` | `hent_varsler.py` (henter utsendte skredvarsel fra Gmail), `mal_varsler.html` + `bygg_side.py` (lager `site/varsler.html`), `lag_kartdata.py` (kartdata til fanen) |
| `kilde/dashboard/` | `bygg_dashboard.py` + `mal_dashboard.html`: lager `site/dashboard.html` (prøve) av `data.json` fra Værpakke-bygget og `site/varsler/varsler.json` |
| `kilde/engangs/` | `lag_kartbilder.py` (lager kartfliser og bakgrunnsbilder på nytt ved ny geometri) |
| `data/` | Excel- og PowerPoint-filer som brukes av skriptene |
| `.github/workflows/oppdater.yml` | Kjøreplan |

## Kjøreplan
- Hovedstyring: cron-job.org starter **Oppdater data** (workflow_dispatch) kl. 07:00, 10:00, 13:00 og 16:20 norsk tid (16:20 = etter regionale Varsom-varsel). Ingen kjøring om kvelden og natta.
- Samme plan står i `kilde/vaerpakke/config.json` (`kjoreplan`). Endres planen i cron-job.org, endre også `tider` der. Sidehodet i Værpakke viser «neste oppdatering» fra denne lista, og varsler bare når en planlagt oppdatering mangler (gult for én, rødt for to eller flere), ikke om kvelden og natta.
- Morgenbrief: lages én gang per dag, ved første kjøring kl. 07–09 (eller første kjøring med modus `brief`). Den **fryses**: senere kjøringer samme dag oppdaterer bare Værpakke. Hver utgave arkiveres i `site/morgenbrief/<dato>.html` og kan velges under Arkiv i Morgenbrief-fanen.
- Utsendte skredvarsel: hentes fra Gmail ved hver kjøring, og i tillegg kl. xx:08, xx:38 og xx:53 i 10–14 UTC. Sida publiseres bare når det har kommet nye varsel.
- GitHub-planlagte kjøringer (cron i `oppdater.yml`) er reserve. GitHub forsinker eller hopper over dem ofte.
- Manuell kjøring: **Actions → Oppdater data → Run workflow**. Standard er `vaerpakke`. `brief` lager briefen bare hvis dagens mangler; `brief_ny` lager en ny brief selv om den finnes (arkivutgaven for dagen beholdes).

## Oppsett (én gang)
1. Lag et offentlig repo, for eksempel `skredvarsling-veg`, og last opp innholdet i denne mappa.
2. **Settings → Secrets and variables → Actions → New repository secret**. Legg inn hemmelighetene:
   - `FROST_CLIENT_ID`: Frost client-ID
   - `GMAIL_BRUKER`, `GMAIL_APP_PASSORD` (app-passord), `VARSEL_AVSENDER` (avsenderadressen til varslingsverktøyet): for fanen Varslinger. Uten disse hentes ingen varsel.
3. **Settings → Pages → Build and deployment → Source: GitHub Actions**.
4. **Actions**: slå på arbeidsflytene hvis GitHub spør om det. Kjør så **Oppdater data → Run workflow**.
5. Sida ligger på `https://<brukernavn>.github.io/<repo>/`.

Skred AS-stasjonen (Vikafjell cs001) og Wyssen-tårnene er ikke offentlige data og skal ikke ligge i dette repoet eller på Pages. `bygg.py` og `lag_forcing.py` tar dem bare med når `VAERPAKKE_INTERN=1` er satt (intern kjøring med egen config og egne nøkler).

## Endringer
- **Strekninger, stasjoner, kameraer og meteogrampunkter** endres i `kilde/vaerpakke/config.json`. Gjelder fra neste kjøring.
- **Hendelsesbilder**: last opp PowerPoint-fila «Dimensjonerende skredstørrelse_bilder …pptx» til `data/`. Bildene lages da ved hver kjøring.
- **Statiske faner** (Morgenbrief-ramma `start.html`, Stabilitetssolver, Setningskatalog, Notat, Prosjektinfo, Prosedyre) er vanlige filer i `site/`. Erstatt fila for å oppdatere fanen.
- **Ny geometri** (løsneområder, veglinje): kjør `kilde/engangs/lag_kartbilder.py` og last opp `site/fliser`, `site/bakgrunn` og `site/detalj` på nytt.

## Fanen Notat
- Menyrekkefølge: Morgenbrief, Værpakke, Stabilitetssolver, Lengdeprofil (prøve) som varslingsverktøy, deretter gruppen «Informasjon» (Prosjektinfo, Prosedyre, Skredvarsel-viser) med lenke ↗ til `site/oversikt.html`, en egen inngangsside uten verktøymeny som kan deles med andre enn varslere. Fanene i gruppen merkes med `info:true` i `SIDER` i `site/index.html`. Varselskriver og SP-solver er fjernet (25.11.2026). Setningskatalog og Dashboard (prøve) er tatt ut av menyen 15.12.2026; filene (`site/setninger.html`, `site/dashboard.html`) ligger fortsatt og kan åpnes direkte, og dashboardet bygges fortsatt.
- Notat er ikke lenger i menyen (15.12.2026). Knappen **Notat ▸** i menylinja åpner notatet til høyre for fanen man ser på (delt visning, bredden kan dras); **Notat ◂** lukker det. I vindu smalere enn 900 px vises notatet over hele bredden. Gamle lenker til `#notat` åpner notatet til høyre.
- Notatet er ett fritt tekstfelt per strekning, og under det en liste «Overført» med det som sendes fra Stabilitetssolver. Setningskatalogen og meteogramvalget «i varsel» i Værpakke sender ikke lenger noe (fjernet 15.12.2026). En overføring åpner notatet automatisk. Lagres i nettleseren (`skred.notat.<strekning>`, feltet `fri` + listene).
- De faste notatboksene under Observasjoner og Prognose i Værpakke er fjernet. Tekst som lå i dem (`vp_notat_obs_<id>`, `vp_notat_prog_<id>`) flyttes én gang inn i det frie notatet første gang notatet åpnes; de gamle nøklene slettes ikke. Tidligere overførte poster fra boksene vises i «Overført».
- Stabilitet vises med farger som i Stabilitetssolver: utløsbarhet × utbredelse = sannsynlighet, fordeling av utløsbarhet og matrisen med treffet markert.
- Morgenbrief-fanen (`start.html`) har ikke lenger tidsplan, verktøylenker eller timeføring (25.11.2026).
- Dimensjonerende skredstørrelser og konsekvensmatriser vises nederst i Prosjektinfo for valgt strekning (`skredbaner.html?inne=1`), ikke som egen fane.

## Fanen Skredvarsel-viser (for entreprenør)
- Fra 25.11.2026 brukes den nye aktsomhetsmatrisen i gråtoner (✓ som normalt, ! med forbehold, ✕ unngå; mørkere = strengere) og tilhørende tiltak, uansett tiltakstabell i e-posten. Eldre varsel med egen tiltakstabell viser den (`NY_MATRISE` i `mal_varsler.html`).
- Lenke per strekning: `varsler.html#e134`, `#rv13`, `#rv15`, `#tyin`, `#rv85`, `#beisfjord`, `#rv94`, `#e69`.
- Varslene lagres i `site/varsler/` (`varsler.json` er arkivet, `v/` er originalene). Et varsel fjernes ved å slette det fra `varsler.json` og `v/`, og så lage `varsler_data.js` på nytt (`python3 kilde/varslinger/hent_varsler.py --ut site/varsler --fil` uten filer).
- **Eldre varsel**: legg HTML- eller .eml-filene i `data/varsler_import/` (last opp via GitHub). De importeres ved neste kjøring og fjernes fra mappa. Varsel som allerede ligger i Gmail-kontoen hentes automatisk første gang.
- **Historikk fra sesongoversikter (Excel)**: `python3 kilde/varslinger/importer_historikk.py site/varsler <fil.xlsx> …`. Importert 25.11.2026: Rv15 2021/22–2025/26 (dagsnivå; 2021–24 ett samlet nivå for alle delområder), E134 2024/25–2025/26 (dagsnivå), Rv13 2025/26 (55 varsel med dagsnivå og skredproblem). Merket «historisk», uten varseltekst.
- Tidslinje (tidsriktig, kompakt kort over Tiltak ved siden av kartet): hvert varsel vises fra gyldig fra til neste varsel/«neste varsel innen», i 6-timers- eller døgnbolker farget etter høyeste nivå, og går derfor også framover i tid. Standard: siste 7 dager fram til slutten av siste varsel (utenfor sesong: siste 7 dager av forrige vinter). Valg: 30 dager, én vinter, alle vintre. Vinter = 1.8.–31.7., merket med start og slutt. Klikk i stripa velger varsel og tidspunkt; ◀ ▶ og piltaster blar mellom varsel. Rød stiplet linje = nå.
- Eksempelet for rv. 15 (utkast 25.11.2026, merket «test») kan slettes når ekte varsel kommer.
- Ny geometri: `python3 kilde/varslinger/lag_kartdata.py <prosjektinfo data.json> kilde/vaerpakke/config.json site/varsler/kart_data.js`.

## Værpakke og morgenbrief – innhold (fra 01.12.2026)
- **Oversikt**-fanen i Værpakke er fjernet (redundant), også rangeringen av værstasjoner. Værpakke åpner på Prognose og Varsom. Landskartet er fjernet (løsneområdene vises i Prognosekart).
- **Morgenbrief** har ikke egen strekningstabell under «Det store bildet» og ingen automatiske merknader. Briefen beholder MET farevarsler og detaljtabellene per strekning, og fryses kl. 07.
- **Faregrad** vises ikke noe sted (Værpakke, brief, tekstsammendrag).
- **Tid**: alle døgn vises i norsk tid (06–06 UTC = kl. 07–07 vintertid, 08–08 sommertid).
- **Punkt og høyde**: Prognose og Varsom bruker tyngdepunktet av løsneområdene (temperatur for topp og bunn). Meteogram bruker yr-punktene og viser høydeforskjellen til nærmeste delområde.
- **Regn på snø (prøve)**: regn i bunnen av løsneområdet når T ≥ 1 °C og seNorge har ≥ 10 cm snø. Nivå 1/2/3 ved ≥ 5/15/30 mm per døgn (eller ≥ 5/15 mm helt til topps). Observert: RR − nysnø når seNorge Tm ≥ −1 °C. Grensene står i `config.json` (`regn_pa_sno`).
- **Vind (prøve)**: farger og vindrose etter snøtransport (5/8/15/20 m/s) i stedet for Beaufort, timer med middelvind ≥ 8 m/s, og ingen fargekoding av retning. Grensene står i `config.json` (`vind_transport`).
- Tomme kolonner i stasjonstabellene skjules; stasjoner uten data listes under tabellen.

## Skyggevarsel (fra 10.12.2026: flagg, ikke nivåforslag)
- Varsom-varselet kjøres gjennom kjeden skredproblem (høyde, himmelretning) → løsneområde → S (utløsbarhet × utbredelse, God × Mange = S1) → D → relativt utløp (middels, kort ved våt snø) → K fra skredbanens matrise → nivå. Resultatet sammenlignes med nivået i det utsendte varselet for delområdet.
- Fanen Skyggevarsel (fra 11.12.2026) viser hver skredbane og hvert døgn som en diagonalt delt celle: øvre trekant er nivået Varsom-varselet gir gjennom skredbanekjeden, nedre trekant er nivået i det utsendte varselet for delområdet (Grønt/Gult/Oransje/Rødt). Ensfarget celle = samme nivå. ⚑ Varsom-kjeden høyere, ◇ varslet høyere, • treff uten konsekvensmatrise. Periode: alle døgn i arkivet eller 5 døgn rundt valgt dato. Ved siden av står en matrise (utsendt × Varsom-kjeden) med antall skredbane-døgn i perioden. Bakgrunn: baseline 2025/26 (Rv13, Rv15, E134) ga POD 61/106 og FAR 153/214 for gult eller høyere.
- Varsleren kan sette avvikskode per skredbane (lagres i nettleseren, eksporteres som CSV fra fanen). Morgenbriefen viser antall flagg (⚑ n).
- **Avvikslogg** `data/skyggelogg/skyggelogg_<sesong>.jsonl`: én linje per utsendt varsel × skredbane, skrevet første gang varselet sees (arbeidsflyten committer fila). Inneholder varslet nivå per døgn, Varsom-problemene og kjeden for Varsom-varsel publisert før varselet ble mottatt (senere publiseringer merkes `ved_sending: false`), flagg, prognose fra Locationforecast/MEPS (bare når linja skrives innen 6 t etter mottak) og regObs-treff for strekningen. Varslerens komponentvalg (problem, høyde, retning, S, D, utløp, K), avvikskode, «skredproblem gyldig hele perioden» og NVDB 445 står som `null` og må fylles fra varslingsverktøyet eller i etterkant. Slå av med miljøvariabelen `SKYGGELOGG=0`.
- Fanen Skyggevarsel viser POD og FAR for sesongen, regnet ut av bygg.py fra loggen (`skyggestat`). Enhet: delområde × døgn × varsel, kjeden = høyeste nivå blant skredbanene i delområdet, fasit = nivået i utsendt varsel (ikke observerte skred), bare døgn der Varsom var publisert før varselet ble mottatt.
- Delområdenavn i varselet matches mot skyggeconfig med navnelikhet (Breidalen/Breiddalen osv.). Skredbaner uten treff vises med (?) i fanen.

## Merknader
- Repoet er offentlig. Ikke legg inn nøkler, passord eller telefonnumre i filene. Nøkler hører bare hjemme i Secrets.
- Lagrede notater, innstillinger og lærte setninger ligger i nettleseren (localStorage) for hver adresse. Det som er lagret på claude.ai-versjonen, følger ikke med automatisk.
- Bakgrunnskart: © Kartverket. MEPS: MET Norway (CC BY 4.0). Værsymboler: MET Norway (MIT-lisens).

## Fanen Dashboard (prøve)
- Lages i hver kjøring av `kilde/dashboard/bygg_dashboard.py` (steg «Dashboard (prøve)» i `oppdater.yml`, `continue-on-error`, stopper ikke publiseringen). Leser `data.json` (offentlig config + innebygde Værpakke-data) og `site/varsler/varsler.json`. Ingen nøkler leses eller bygges inn.
- Faste plasser: A (tidsakse, bare tidsserier), B1, B2 og C (paneler). Moduler dras fra biblioteket til valgt plass. Låste felt: gjeldende skredvarsel og datastatus. Moduser: Tilbakeblikk, Nowcast, Prognose. Alle strekninger.
- Utsendte varsel vises som tidsserie (nivå per sone) på samme akse som observasjon og prognose.
- Notat lagres i nettleseren under `vp.dash.notat.<strekning>` og deles ikke med Notat-fanen. Oppsett lagres under `vp.dash.proto.v1`.
- Lokalt: `python3 kilde/dashboard/bygg_dashboard.py <data.json eller vaerpakke.html> site/varsler/varsler.json kilde/dashboard/mal_dashboard.html site/dashboard.html`.
- Kobling til prosjektlåsen i menyen (postMessage) er ikke gjort.

## Datatyper og datakvalitet (analyse 14.12.2026)
- Alle visninger merker data som **MÅLT** (værstasjon), **ANALYSE/MODELL** (seNorge, SNOWPACK) eller **PROGNOSE** (MEPS/ECMWF). seNorge er en interpolert analyse og snømodell, ikke observasjon.
- Vindfarger og vindrose bruker grensene for snøtransport i `config.json → vind_transport` (lav 5, transport 8, kraftig 15, sterk 20 m/s) i hele Værpakke, Morgenbrief og dashboard.
- Frost-timesverdier med `qualityCode` ≥ 5 eller utenfor fysiske grenser forkastes (`KV_MAX`, `KV_GRENSER` i `bygg.py`); antallet vises under stasjonstabellen. Døgnverdier lagrer antall timer (`nT`, `nRR`); døgn med færre enn 24 timer vises kursivt med n/24. `?` = mangler, `·` = stasjonen måler ikke elementet.
- Interne kamera-IP-adresser (10.x.x.x) tas bare med ved `VAERPAKKE_INTERN=1`.
- Ikke gjort: klimatologisk persentil for nedbør/nysnø, og avvik MEPS mot stasjon siste 24 t (krever lagret prognosearkiv).
