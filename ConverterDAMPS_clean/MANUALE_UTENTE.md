# Manuale utente

## 1. Scopo

Il progetto converte dataset satellitari nei manifest JSON definiti dai template TDS e crea un delivery ZIP contenente:

- il manifest JSON;
- il prodotto nativo nella cartella `measurements/`;
- il quicklook PNG nella cartella `previews/overviews/`.

Le missioni supportate sono:

- GeoEye-1: `geoeye1`
- WorldView: `worldview`
- QuickBird-2: `quickbird`
- ICEYE: `iceye`
- Pleiades: `pleiades`
- Pleiades NEO: `pneo`
- GEOSAT-1 / GEOSAT-2 (ex Deimos): `geosat`
- COSMO-SkyMed: `cosmoskymed`
- PlanetScope: `planetscope`
- SkySat: `skysat`
- Beijing-1, NigeriaSat-1, UK-DMC-1: `dmc`
- RADARSAT-2: `radarsat2` (in `INBOX` va la cartella prodotto con `product.xml`, o il suo ZIP)
- RapidEye: `rapideye`
- KOMPSAT-1 / KOMPSAT-2: `kompsat`
- IRS-P5 (Cartosat-1) / IRS-P6: `cartosat`
- IKONOS-2: `ikonos`
- ALOS-1 (PRISM): `alos1`
- ALOS-1 (PALSAR): `alos1sar`
- Seasat: `seasat`
- ALOS-2 (PALSAR-2): `alos2` (in `INBOX` va la cartella di consegna JAXA, o il suo ZIP)
- Landsat 1-5, 7: `landsat`
- Landsat 8, 9: `landsat8` (in `INBOX` va il `.tar` USGS)
- SPOT-1 ... SPOT-7: `spot` (in `INBOX` va lo ZIP di consegna così com'è)

## 2. Prerequisiti

Aprire PowerShell e posizionarsi nella root del progetto:

```powershell
cd "C:\Users\DPACCHIAROTT\ptojects\TPM-Converters\ConverterDAMPS_clean"
```

Verificare Python:

```powershell
py --version
```

In questo ambiente Windows il comando `python` può non essere disponibile. Usare `py` oppure l'interprete del virtual environment:

```powershell
..\..\.venv\Scripts\python.exe --version
```

Se il virtual environment non è ancora configurato:

```powershell
py -m venv ..\..\.venv
..\..\.venv\Scripts\python.exe -m pip install -r requirements.txt
..\..\.venv\Scripts\python.exe -m pip install -e .\pylib\eoSip_converter
```

Verificare che venga importato il package del progetto:

```powershell
..\..\.venv\Scripts\python.exe -c "import eoSip_converter; print(eoSip_converter.__file__)"
```

Il percorso stampato deve puntare a `ConverterDAMPS_clean\pylib\eoSip_converter`.

## 3. Struttura delle cartelle

Ogni missione deve avere questa struttura sotto `TDS`:

```text
TDS\<MISSIONE>\
├── DONESPACE\
├── FAILEDSPACE\
├── INBOX\
├── OUTSPACE\
├── PRODUCTS\
└── TMPSPACE\
```

Esempi:

```text
TDS\GEOEYE\INBOX\
TDS\ICEYE\INBOX\
TDS\PLEIADES\INBOX\
```

Le cartelle sono usate nel modo seguente:

| Cartella | Contenuto |
|---|---|
| `INBOX` | Dataset da convertire |
| `TMPSPACE` | File temporanei e prodotti in elaborazione |
| `OUTSPACE` | Manifest JSON generati |
| `PRODUCTS` | Delivery ZIP finali |
| `DONESPACE` | Dataset convertiti e impacchettati correttamente |
| `FAILEDSPACE` | Dataset per cui conversione o packaging hanno fallito |

## 4. Preparazione del dataset

Il dataset può essere copiato in `INBOX` come cartella estratta oppure come archivio `.zip`.

Un `.zip` posto direttamente in `INBOX` viene estratto dal runner all'inizio dello stage `convert`, in `TMPSPACE\STAGE_<nome zip>\`. Se lo ZIP contiene una sola cartella, quella cartella è il dataset; altrimenti i file vengono raccolti in `STAGE_<nome zip>\<nome zip>\`. A fine run in `DONESPACE` finisce solo il dataset estratto: l'archivio originale viene cancellato. Se la conversione o il packaging falliscono, l'archivio originale viene invece spostato in `FAILEDSPACE` insieme al dataset estratto. Uno ZIP corrotto resta in `INBOX` e il runner stampa `unzip: ... FAILED`. Se lo ZIP estratto non contiene nessun file di ingresso (per esempio uno ZIP che contiene altri ZIP), il dataset non viene convertito né segnalato come failure: resta in `TMPSPACE\STAGE_<nome zip>\` e va controllato a mano.

PLEIADES, PNEO, GEOSAT e SPOT usano già lo ZIP come formato nativo: per queste missioni lo ZIP non viene estratto.

Copiare l'intera cartella del prodotto (o il suo ZIP), mantenendo i file nativi e i file metadata.

Esempi di file di ingresso:

| Missione | File individuato |
|---|---|
| GeoEye-1 | `*_README.XML` |
| WorldView | `*_README.XML` dell'ordine (un solo prodotto per ordine, componenti PAN e MUL insieme) |
| QuickBird-2 | secondo il pattern configurato nella missione |
| ICEYE | `*.xml` |
| Pleiades | secondo il pattern configurato nella missione |
| Pleiades NEO | secondo il pattern configurato nella missione |
| COSMO-SkyMed | `*.h5` oppure `*.tgz` |
| PlanetScope | `<item id>_metadata.json` |
| SkySat | `<item id>_metadata.json` |
| Beijing-1 / NigeriaSat-1 / UK-DMC-1 | `<dataset>.dim` |
| RapidEye | `<prodotto>_metadata.xml` |
| KOMPSAT-1 / KOMPSAT-2 | `EOC_*.txt`; `MSC_*PN*_1R.txt` / `MSC_*PN*_1G.txt` |
| IRS-P5 / IRS-P6 | `<consegna>_oid.txt`; `em3d_*_dsm.tif`; `metadata.xml` (IRS-P6) |
| IKONOS-2 | `po_<ordine>_metadata.txt` |
| ALOS-1 (PRISM) | `IVPSM<...>.CSV` (L0); `<P>.MD.XML` (L1B) |
| ALOS-1 (PALSAR) | `<P>.MD.XML` |
| Seasat | `<P>.MD.XML` |
| ALOS-2 (PALSAR-2) | `summary.txt` |
| Landsat 1-7 | `<P>.MTR.XML` |
| Landsat 8-9 | `<ID>_MTL.txt` |
| SPOT-1 ... SPOT-7 | lo ZIP di consegna (`*.zip`) |

Esempio GeoEye:

```text
TDS\GEOEYE\INBOX\GE1_OPER_...\050372013030_01\050372013030_01_README.XML
```

Esempio ICEYE:

```text
TDS\ICEYE\INBOX\ICE_OPER_...\SLH_...\ICEYE_...GRD....xml
```

Il nome e l'estensione del metadata devono rispettare il `[Search]` del file `ingest_<missione>.cfg`.

## 5. Conversione completa

Il comando consigliato esegue in sequenza conversione, packaging e archiviazione:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py geoeye1
```

Sostituire `geoeye1` con la missione desiderata:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py worldview
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py quickbird
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py iceye
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py pleiades
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py pneo
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py geosat
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py cosmoskymed
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py planetscope
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py skysat
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py dmc
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py radarsat2
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py rapideye
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py kompsat
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py cartosat
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py ikonos
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py alos1
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py spot
```

È possibile usare anche `py` se l'ambiente globale contiene tutte le dipendenze:

```powershell
py pylib\converters\run_mission.py geoeye1
```

## 6. Stadi separati

Il runner supporta quattro modalità:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py <missione> --stage convert
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py <missione> --stage package
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py <missione> --stage move
```

- `convert`: genera solo i manifest JSON.
- `package`: crea i delivery ZIP usando i manifest in `OUTSPACE`.
- `move`: archivia i dataset per i quali esistono sia JSON sia ZIP.
- `all`: esegue tutti i passaggi ed è il valore predefinito.

Per una diagnosi è utile eseguire prima:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py iceye --stage convert
```

## 7. Risultati attesi

In caso di successo il terminale mostra un riepilogo simile:

```text
== geoeye1: 1 converted, 1 packaged, 0 failure(s) ==
```

I file risultanti sono:

```text
TDS\GEOEYE\OUTSPACE\<PRODUCT_ID>.JSON
TDS\GEOEYE\PRODUCTS\<PRODUCT_ID>.ZIP
TDS\GEOEYE\DONESPACE\<dataset originale>\
```

Il delivery ZIP ha questa struttura:

```text
<PRODUCT_ID>.ZIP
├── <PRODUCT_ID>.JSON
├── measurements\
└── previews\overviews\<PRODUCT_ID>.PNG
```

Il JSON deve avere la struttura del template della missione in `TDS\template\`. Per GeoEye, WorldView, QuickBird e ICEYE, i template aggiornati usano array nei nodi previsti, ad esempio:

```json
"acquisitionInformation": [
  {
    "acquisitionParameters": [
      {}
    ]
  }
]
```

## 8. Gestione dei failure

Se il runner mostra `failure(s)`, controllare il riepilogo:

```text
converted
packaged
failure(s)
```

Un dataset può essere convertito correttamente ma fallire nel packaging. In quel caso il JSON può essere presente in `OUTSPACE`, mentre il ZIP non viene creato.

Controllare:

```text
TDS\<MISSIONE>\OUTSPACE\
TDS\<MISSIONE>\PRODUCTS\
TDS\<MISSIONE>\FAILEDSPACE\
log\<missione>\<YYYY-MM-DD>\
```

Per ritentare una conversione, spostare l'intera cartella del dataset da `FAILEDSPACE` a `INBOX`, non solo il JSON:

```powershell
Move-Item `
  "TDS\GEOEYE\FAILEDSPACE\<dataset>" `
  "TDS\GEOEYE\INBOX\"
```

Poi rilanciare il comando della missione.

Un JSON già presente in `FAILEDSPACE` può essere un artefatto di una run precedente. Per verificare il formato effettivamente prodotto, leggere il JSON in `OUTSPACE` dopo una nuova conversione.

## 9. Errori comuni

### `Python was not found`

Usare:

```powershell
py --version
py pylib\converters\run_mission.py geoeye1
```

Oppure:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py geoeye1
```

### `invalid choice: 'geoeye'`

Il nome accettato dal runner è `geoeye1`:

```powershell
py pylib\converters\run_mission.py geoeye1
```

### `0 entries`

Il runner non ha trovato un file di ingresso. Verificare:

- ZIP valido, posto direttamente in `INBOX` (non in una sottocartella);
- cartella missione corretta;
- presenza del file metadata;
- nome ed estensione conformi al file `.cfg`;
- ZIP che contiene altri ZIP invece dei file del prodotto: resta in `TMPSPACE\STAGE_*`;
- esecuzione dalla root `ConverterDAMPS_clean`.

### JSON presente ma `0 packaged`

Il packager non trova il dataset nativo. Verificare che il dataset sia in `INBOX`, `TMPSPACE\STAGE_*` o `DONESPACE` e che la `citation` del JSON punti al file metadata corretto.

### Il JSON ha oggetti invece di array

Non usare un JSON rimasto in `FAILEDSPACE` da una run precedente. Eseguire una nuova conversione e controllare il file appena creato in `OUTSPACE`.

## 10. Test automatici del codice

Dalla root del progetto:

```powershell
..\..\.venv\Scripts\python.exe -m pytest pylib\converters -q
```

Il test verifica emitter, template, struttura JSON e packaging logico. Un risultato positivo atteso è:

```text
50 passed
```

## 11. Conversione manuale di un singolo prodotto

Per eseguire solo l'ingester GeoEye su un metadata specifico:

```powershell
$root = (Get-Location).Path
$env:PYTHONPATH = "$root\pylib\xml_nodes\v101;$root\pylib\converters"

..\..\.venv\Scripts\python.exe `
  pylib\converters\geoeye1_json\ingester_geoeye1.py `
  -c pylib\converters\geoeye1_json\ingest_geoeye1.cfg `
  --single "TDS\GEOEYE\INBOX\<dataset>\<metadata>.XML"
```

Per ICEYE il comando equivalente è:

```powershell
..\..\.venv\Scripts\python.exe `
  pylib\converters\iceye_json\ingester_iceye.py `
  -c pylib\converters\iceye_json\ingest_iceye.cfg `
  --single "TDS\ICEYE\INBOX\<dataset>\<metadata>.xml"
```

Il runner resta preferibile perché imposta automaticamente il `PYTHONPATH`, esegue il packaging e gestisce l'archiviazione.

## 12. Checklist operativa

- [ ] Sono nella root `ConverterDAMPS_clean`.
- [ ] Python funziona con `py` o con `.venv`.
- [ ] Il dataset è estratto.
- [ ] Il dataset è nella `INBOX` della missione corretta.
- [ ] Il file metadata rispetta il pattern del relativo `.cfg`.
- [ ] Ho usato il nome missione corretto.
- [ ] Il comando termina con `0 failure(s)`.
- [ ] Il JSON è presente in `OUTSPACE`.
- [ ] Il ZIP è presente in `PRODUCTS`.
- [ ] Il dataset è stato spostato in `DONESPACE`.

## 13. COSMO-SkyMed

Il prodotto nativo COSMO-SkyMed e' la cartella di consegna, con il file prodotto
piu' la nota di consegna DFDN, la scheda DFAS e il checksum. Va copiata dentro
`TDS\COSMO SKYMED\INBOX`. Sono gestiti due formati di consegna.

Consegna HDF5, file di ingresso `.h5`:

```text
TDS\COSMO SKYMED\INBOX\CSKS1_DGM_B_HI_01_HH_RD_SF_20170515172254_20170515172301\
    736299-502923\
        CSKS1_DGM_B_HI_01_HH_RD_SF_20170515172254_20170515172301.h5
        DFDN_CSKS1_DGM_B_HI_01_HH_RD_SF_20170515172254_20170515172301.h5.xml
        DFAS_736299_CSK_AccompanyingSheet.xml
        SHA256_736299_1-1.sha256.sec
```

Consegna GeoTIFF, file di ingresso `.tgz`:

```text
TDS\COSMO SKYMED\INBOX\CSKS1_GEC_B_WR_01_HH_RD_SF_20171007160717_20171007160732\
    1008699-756540\
        CSKS1_GEC_B_WR_01_HH_RD_SF_20171007160717_20171007160732.tgz
        DFDN_CSKS1_GEC_B_WR_01_HH_RD_SF_20171007160717_20171007160732.h5.xml
        DFAS_1008699_CSK_AccompanyingSheet.xml
        SHA256_1008699_1-1.sha256.sec
```

Il `.tgz` non va scompattato a mano: lo legge il convertitore e lo espande il
packager. Dentro ci sono `<nome>.MBI.tif` con il suo `.tfw`, `<nome>.QLK.tif` e
`<nome>.attribs.xml`.

I metadati del manifest vengono sempre dagli attributi del prodotto: l'albero di
attributi HDF5 nel caso `.h5`, il suo dump XML `<nome>.attribs.xml` nel caso
`.tgz`. I nomi degli attributi sono identici nei due casi. Per il formato HDF5
serve `h5py`, incluso in `requirements.txt`.

Conversione completa:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py cosmoskymed
```

Risultato:

- `TDS\COSMO SKYMED\OUTSPACE\<ID>.JSON`, il manifest;
- `TDS\COSMO SKYMED\OUTSPACE\<ID>.PNG`, l'overview, presa dal dataset HDF5
  `S0n/QLK` oppure dal `<nome>.QLK.tif` dentro il `.tgz`;
- `TDS\COSMO SKYMED\PRODUCTS\<ID>.ZIP`, il delivery. In `measurements/` finisce
  il nativo decompresso: il contenuto del `.tgz` viene espanso, come chiede la
  specifica.

`<ID>` segue la convenzione della specializzazione EOPF-EOS, per esempio
`CS__OPER_L1BSM__DGM_20170515T172253_20170515T172301_0001` oppure
`CS__OPER_L1CSC__GEC_20171007T160717_20171007T160732_0001`.

### Codice di tipo prodotto

I dieci codici ammessi dalla specifica, per famiglia di modo (STRIPMAP HIMAGE e
PINGPONG danno SM, SCANSAR WIDEREGION e HUGEREGION danno SC):

| livello | STRIPMAP | SCANSAR |
|---|---|---|
| 1A SCS non bilanciato | `L1ASMU_SCS` | `L1ASCU_SCS` |
| 1A SCS bilanciato | `L1ASMB_SCS` | `L1ASCB_SCS` |
| 1B DGM | `L1BSM__DGM` | `L1BSC__DGM` |
| 1C GEC | `L1CSM__GEC` | `L1CSC__GEC` |
| 1D GTC | `L1DSM__GTC` | `L1DSC__GTC` |

Un tipo prodotto nativo o un modo di acquisizione non previsti fanno fallire la
conversione, senza inventare un codice.

### Limiti attuali

- Provati su dati reali: HIMAGE DGM_B (1B, consegna HDF5) e WIDEREGION GEC_B
  (1C, consegna GeoTIFF in `.tgz`).
- Nessun prodotto PINGPONG ne' Second Generation (CSG) e' stato ancora provato
  su dati reali: le mappature esistono e sono verificate dai test, ma non da una
  conversione.
- L'overview e' riorientata nord in alto / est a destra in base alle coordinate
  geodetiche degli angoli dell'immagine: i prodotti in ground/slant range (es.
  DGM discendente right-looking) vengono specchiati est-ovest, i geocodificati
  GEC/GTC restano come sono (report DAMPS.ACR.FCR.005, convertitore 1.1.1).
- `processStep[0].description` vale `EOPF-EOS Converter for COSMO-SKYMED`
  (maiuscolo, Tabella 18 della specifica); `reference[0].edition` vale `1.01`.

## 14. PlanetScope

Il prodotto nativo PlanetScope e' un *item* Planet: il file metadata
`<item id>_metadata.json` piu' gli asset con lo stesso prefisso (GeoTIFF
immagine, XML `<item id>_<asset>_metadata.xml`, maschere `udm`/`udm2`, RPC).
Va copiato dentro `TDS\PLANETSCOPE\INBOX`. Sono gestiti due layout di consegna.

Consegna Orders API, piu' item nella stessa cartella:

```text
TDS\PLANETSCOPE\INBOX\order_7d1c\
    manifest.json
    PSScene\
        20170424_134911_0e19_metadata.json
        20170424_134911_0e19_3B_Visual.tif
        20170424_134911_0e19_3B_Visual_metadata.xml
        20170424_134911_0e19_3B_udm2.tif
        20210314_070803_29_2262_metadata.json
        20210314_070803_29_2262_3B_AnalyticMS_SR_8b.tif
        20210314_070803_29_2262_3B_AnalyticMS_8b_metadata.xml
        20210314_070803_29_2262_3B_udm2.tif
```

Consegna Data API (legacy), una sottocartella per asset:

```text
TDS\PLANETSCOPE\INBOX\20190801_093015_1018\
    20190801_093015_1018_metadata.json
    basic_analytic_4b\20190801_093015_1018_1B_AnalyticMS.tif
    basic_analytic_4b_xml\20190801_093015_1018_1B_AnalyticMS_metadata.xml
    basic_analytic_4b_rpc\20190801_093015_1018_1B_AnalyticMS_RPC.TXT
```

Ogni `<item id>_metadata.json` produce un prodotto EOPF-EOS. In
`measurements/` finiscono SOLO i file il cui nome inizia con l'id dell'item,
con la loro struttura di sottocartelle: gli altri item della stessa cartella e
i file d'ordine (`manifest.json`) restano fuori.

I metadati vengono dal JSON dell'item (footprint, istante di acquisizione,
strumento, angoli solari, view angle, cloud cover, risoluzione, data di
pubblicazione) e dall'XML dell'asset (periodo di validita', orbit direction,
angolo di incidenza, nome e versione del processore, livello nativo, numero di
bande, codice EPSG). L'XML e' obbligatorio: senza, la conversione fallisce.

Conversione completa:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py planetscope
```

Risultato:

- `TDS\PLANETSCOPE\OUTSPACE\<ID>.JSON`, il manifest;
- `TDS\PLANETSCOPE\OUTSPACE\<ID>.PNG`, l'overview: Planet non consegna un
  browse, quindi viene generata dal GeoTIFF dell'item (l'asset Visual se
  presente, altrimenti bande rosso/verde/blu dell'immagine principale con
  stretch 2-98 percentile; i pixel no-data diventano trasparenti). Serve
  `tifffile` (con `imagecodecs` per i GeoTIFF compressi), in `requirements.txt`;
- `TDS\PLANETSCOPE\PRODUCTS\<ID>.ZIP`, il delivery.

`<ID>` segue la convenzione della specializzazione EOPF-EOS, per esempio
`PSC_OPER_L3_VO__MS__20170424T134911_20170424T135111_0001`.

### Codice di tipo prodotto

Deciso dall'asset immagine principale dell'item. Se un item ha piu' asset
immagine vale il primo di questa lista (gli altri finiscono comunque in
`measurements/`):

| asset immagine | tipo prodotto | modo |
|---|---|---|
| `_3B_AnalyticMS_8b.tif` | `L3_AO__MS_` | MS8B |
| `_3B_AnalyticMS_SR_8b.tif` | `L3_SRO_MS_` | MS8B |
| `_1B_AnalyticMS_8b.tif` | `L1BAB__MS_` | MS8B |
| `_1A_AnalyticMS_8b.tif` | `L1AAB__MS_` | MS8B |
| `_3B_AnalyticMS.tif` | `L3_AO__MS_` | MS4B |
| `_3B_AnalyticMS_SR.tif` | `L3_SRO_MS_` | MS4B |
| `_1B_AnalyticMS.tif` | `L1BAB__MS_` | MS4B |
| `_1A_AnalyticMS.tif` | `L1AAB__MS_` | MS4B |
| `_3B_Analytic.tif` | `L3_AO__MS_` | MS3B |
| `_3B_Visual.tif` | `L3_VO__MS_` | MS3B |
| `_BGRN_Analytic.tif` / `_BGRN_SR.tif` (item `PSOrthoTile`) | `L3_OT__MS_` | MS4B |

Un item senza nessuno di questi asset, o con livello/bande dell'XML in
contrasto con l'asset, fa fallire la conversione.

### Limiti attuali

- Nessun prodotto PlanetScope reale e' stato ancora convertito: converter e
  packager sono provati solo su item sintetici (vedi
  `planetscope_json\test\fixtures\SYNTHETIC_FIXTURE_NOTE.md`).
- Il nome dell'asset L1A (`_1A_AnalyticMS`) non e' confermato da un prodotto
  reale.

## 15. SkySat

Il prodotto nativo SkySat e' un *item* Planet, come per PlanetScope: il file
metadata `<item id>_metadata.json` piu' gli asset con lo stesso prefisso
(GeoTIFF immagine, maschere `udm`/`udm2`, RPC dei prodotti basic). L'item
puo' essere una scena (`SkySatScene`) o una collect (`SkySatCollect`). Va
copiato dentro `TDS\SKYSAT\INBOX`. Valgono gli stessi due layout di consegna
di PlanetScope (Orders API con piu' item nella stessa cartella, Data API con
una sottocartella per asset), per esempio:

```text
TDS\SKYSAT\INBOX\order_5f3a\
    manifest.json
    SkySatScene\
        20180428_125611_ssc3d2_0017_metadata.json
        20180428_125611_ssc3d2_0017_pansharpened.tif
        20180428_125611_ssc3d2_0017_visual.tif
        20180428_125611_ssc3d2_0017_pansharpened_udm2.tif
TDS\SKYSAT\INBOX\20200619_094518_ssc11_u0001\
    20200619_094518_ssc11_u0001_metadata.json
    20200619_094518_ssc11_u0001_visual.tif
    20200619_094518_ssc11_u0001_pansharpened.tif
    20200619_094518_ssc11_u0001_analytic.tif
    20200619_094518_ssc11_u0001_panchromatic.tif
```

Planet non consegna XML per SkySat: tutti i metadati vengono dal JSON
dell'item (footprint, istante di acquisizione, angoli solari, view angle usato
come angolo di incidenza, cloud cover, risoluzione, data di pubblicazione). Il
codice EPSG dei prodotti ortho viene letto dal GeoTIFF.

Conversione completa:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py skysat
```

Risultato:

- `TDS\SKYSAT\OUTSPACE\<ID>.JSON`, il manifest;
- `TDS\SKYSAT\OUTSPACE\<ID>.PNG`, l'unica overview, generata dal GeoTIFF
  visual se c'e', altrimenti dalla prima immagine trovata (un'immagine
  pancromatica da' un'overview in grigio);
- `TDS\SKYSAT\PRODUCTS\<ID>.ZIP`, il delivery, con l'overview in
  `previews/overviews/`.

`<ID>` segue la convenzione della specializzazione, per esempio
`SSC_OPER_SYNORT_BDL_20180428T125611_20180428T125611_0001`.

### Codice di tipo prodotto

Dalla specializzazione v1.01C tutti i prodotti SkySat sono bundle:

| item Planet | tipo prodotto |
|---|---|
| `SkySatScene` | `SYNORT_BDL` |
| `SkySatCollect` | `L3_ORT_BDL` |

Livello di processamento `SYN` per entrambi. Ogni immagine trovata e' un
componente, con i propri parametri di acquisizione e il proprio link
`measurements` (gli altri file dell'item finiscono comunque in
`measurements/`):

| asset immagine | modo | solo scena |
|---|---|---|
| `_visual.tif` | MS | no |
| `_pansharpened.tif` | MS | no |
| `_analytic_SR.tif` / `_analytic.tif` / `_analytic_dn.tif` | MS4B | no |
| `_ortho_panchromatic.tif` / `_panchromatic.tif` / `_panchromatic_dn.tif` | PAN | no |
| `_basic_analytic[_dn].tif` | MS4B | si' |
| `_basic_panchromatic[_dn].tif` | PAN | si' |
| `_basic_l1a_panchromatic_dn.tif` | PAN | si' |

### Limiti attuali

- Nessun prodotto SkySat reale e' stato ancora convertito: converter e
  packager sono provati solo su item sintetici (vedi
  `skysat_json\test\fixtures\SYNTHETIC_FIXTURE_NOTE.md`).
- La corrispondenza asset Planet -> tipo prodotto e' un'interpretazione della
  specifica, che non nomina i file nativi; va confermata su dati reali.

## 16. Beijing-1, NigeriaSat-1 e UK-DMC-1

Un solo converter per i tre satelliti (sensore SLIM-6), secondo "EOPF-EOS
Specialization for Beijing-1, Nigeriasat-1 and UK-DMC-1 products" 1.0. Ogni
prodotto arriva come uno ZIP senza sottocartelle, da copiare cosi' com'e' in
`TDS\DMC\INBOX`, per esempio:

```text
TDS\DMC\INBOX\20071105000000000,DC00068e_000000_010499_p_L1R_FI.zip
    DC00068e_000000_010499_p_L1R_FI.dim        metadata DIMAP (file di ingresso)
    DC00068e_000000_010499_p_L1R_FI.tif        immagine
    DC00068e_000000_010499_p_L1R_FI_ql.jpg     quicklook
    DC00068e_000000_010499_p_L1R_FI_meta.sip   ZIP con repository.xml
    DC00068e_000000_010499_p_L1R_FI.htm / .xsl visualizzazione del .dim
```

I metadati vengono dal `.dim` (satellite, livello, istante centrale della
scena, footprint, angoli solari, sistema di riferimento, data di produzione);
risoluzione e cloud cover vengono da `repository.xml` dentro il `_meta.sip`.

Conversione completa:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py dmc
```

Risultato:

- `TDS\DMC\OUTSPACE\<ID>.JSON`, il manifest;
- `TDS\DMC\PRODUCTS\<ID>.ZIP`, il delivery: manifest, tutti i file dello ZIP
  originale in `measurements/` e il quicklook convertito in PNG in
  `previews/overviews/<ID>.PNG`;
- `TDS\DMC\DONESPACE\<nome zip>\`, il prodotto estratto (lo ZIP originale
  viene cancellato).

`<ID>` segue la convenzione della specializzazione, per esempio
`BJ1_OPER_L1_OPT_MS__20070808T082321_20070808T082321_0001`.

### Codice di tipo prodotto e contatore

| `.dim` | valore | risultato |
|---|---|---|
| `MISSION` | `BEIJING` | `BJ1`, Beijing-1 |
| `MISSION` | `NIGERIASAT` | `NG1`, NigeriaSat-1 |
| `MISSION` | `UK-DMC` | `UK1`, UK-DMC-1 |
| `MISSION_INDEX` | assente oppure `1` | accettato; un altro valore fa fallire la conversione |
| `GEOMETRIC_PROCESSING` | `1R_...` | `L1R`, tipo `L1_OPT_MS_` |
| `GEOMETRIC_PROCESSING` | `1T_...` | `L1T`, tipo `L1_ORT_MS_` |

Le varianti della stessa acquisizione (vista `p` / `s`, regione `_FI` /
`_SE` / `_NO`, sistema di riferimento, copia QL) hanno lo stesso satellite,
livello e istante: le ultime quattro cifre del nome, `<bbvv>`, le
distinguono. `bb` e' la baseline (`00`), `vv` il contatore (`01`, `02`, ...).
Il primo prodotto che riceve un certo nome prende il contatore `01` (nome che
termina con `0001`), il successivo con lo stesso nome `02` (`0002`),
nell'ordine di elaborazione (ordine alfabetico dei nomi ZIP in una run). I
nomi assegnati sono registrati in
`TDS\DMC\dmc_names.json`: un prodotto convertito di nuovo riprende il suo
nome. Il file va conservato insieme ai risultati: se viene cancellato, un
nome gia' consegnato puo' essere riassegnato.

## 17. RapidEye

Il prodotto nativo RapidEye e' descritto dal file metadata
`<prodotto>_metadata.xml`, che e' il file d'ingresso. Fanno parte del prodotto
tutti i file il cui nome inizia con `<prodotto>`, quindi una cartella di
consegna puo' contenerne piu' di uno. La cartella va copiata dentro
`TDS\RAPIDEYE\INBOX`:

```text
TDS\RAPIDEYE\INBOX\consegna_re\
  2017-04-24T134911_RE1_3A-NAC_12345678_123456.tif
  2017-04-24T134911_RE1_3A-NAC_12345678_123456_metadata.xml
  2017-04-24T134911_RE1_3A-NAC_12345678_123456_udm.tif
  2012-03-05T101530_RE5_1B-NAC_22334455_778899_band1.ntf  (... band5.ntf)
  2012-03-05T101530_RE5_1B-NAC_22334455_778899_browse.tif
  2012-03-05T101530_RE5_1B-NAC_22334455_778899_metadata.xml
```

Avvio, dalla cartella `ConverterDAMPS_clean`:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py rapideye
```

Risultati:

- `TDS\RAPIDEYE\OUTSPACE\<ID>.JSON`, il manifest;
- `TDS\RAPIDEYE\OUTSPACE\<ID>.PNG`, l'overview;
- `TDS\RAPIDEYE\PRODUCTS\<ID>.ZIP`, il delivery, con l'overview in
  `previews\overviews\`.

Il tipo di prodotto viene dal livello nativo:

| Livello nativo | Tipo prodotto | Immagine | Bande |
|---|---|---|---|
| `L1B` | `L1BOPT_MS_` | `<prodotto>_band<n>.ntf`, una per banda | 5 |
| `L3A` | `L3_ORT_MS_` | `<prodotto>.tif` | 3 o 5 |

Limiti noti:

- Un prodotto L1B senza `<prodotto>_browse.tif` fallisce: l'overview non si
  puo' generare dai file NITF.
- Nessun prodotto RapidEye reale e' stato ancora convertito: la specializzazione
  non descrive il formato nativo e converter e test sono verificati solo su
  fixture sintetiche (vedere
  `rapideye_json\test\fixtures\SYNTHETIC_FIXTURE_NOTE.md`). Al primo prodotto
  reale controllare il manifest e, se la conversione fallisce per un metadato
  mancante, segnalare l'errore.

## 18. KOMPSAT-1 / KOMPSAT-2

Il file d'ingresso e' il metadata ASCII `<immagine>.txt` (righe
`AUX_<NOME> <valore>`). Per KOMPSAT-2 e' quello della componente PAN (token
`PN` nel nome): la componente MS dello stesso bundle (token `MS`, oppure
`M1`..`M4` con un'immagine per banda) entra nello stesso pacchetto. Le due
componenti possono stare nella stessa cartella o in due sottocartelle della
stessa scena. La cartella (o il suo ZIP) va copiata dentro
`TDS\KOMPSAT\INBOX`:

```text
TDS\KOMPSAT\INBOX\MSC_100607044108_21000_10731074_1G\
  MSC_100607044108_21000_10731074PN11_1G.tif
  MSC_100607044108_21000_10731074PN11_1G.txt
  MSC_100607044108_21000_10731074MS11_1G.tif
  MSC_100607044108_21000_10731074MS11_1G.txt
TDS\KOMPSAT\INBOX\EOC_020101121314_00042_L1B\
  EOC_020101121314_00042_L1B.tif
  EOC_020101121314_00042_L1B.txt
```

Avvio, dalla cartella `ConverterDAMPS_clean`:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py kompsat
```

Risultati in `TDS\KOMPSAT\OUTSPACE\` (manifest e overview) e
`TDS\KOMPSAT\PRODUCTS\` (delivery ZIP, overview in `previews\overviews\`).

| Satellite | Livello nativo | Tipo prodotto | Componenti |
|---|---|---|---|
| KOMPSAT-1 (EOC) | L1B | `L1BORT_PAN` | PAN 6.6 m |
| KOMPSAT-2 (MSC) | 1R | `L1_OPT_BDL` | PAN 1 m + MS4B 4 m |
| KOMPSAT-2 (MSC) | 1G | `L1_GEO_BDL` | PAN 1 m + MS4B 4 m |

Limiti noti:

- Un bundle KOMPSAT-2 senza componente MS fallisce; un prodotto con la sola
  componente MS non viene selezionato.
- Direzione d'orbita e coordinate dei quattro angoli del footprint sono
  obbligatorie: se mancano nel file AUX la conversione fallisce. Per
  KOMPSAT-1 serve almeno un angolo di acquisizione (sole o incidenza).
- Nessun prodotto KOMPSAT reale e' stato ancora convertito: la specializzazione
  non descrive il formato nativo e converter e test sono verificati solo su
  fixture sintetiche (vedere
  `kompsat_json\test\fixtures\SYNTHETIC_FIXTURE_NOTE.md`). Al primo prodotto
  reale controllare il manifest e, se la conversione fallisce per un metadato
  mancante, segnalare l'errore.

## 19. IRS-P5 (Cartosat-1) / IRS-P6

Un solo converter per IRS-P5 (Cartosat-1) e IRS-P6 (ResourceSat-1, sensore
LISS-III), secondo "EOPF-EOS Specialization for IRS-P5 (Cartosat-1)
products" 1.0, applicata anche a IRS-P6. Ogni consegna arriva come ZIP, da
copiare cosi' com'e' in `TDS\CARTOSAT\INBOX`. Tre tipi di consegna:

```text
TDS\CARTOSAT\INBOX\140330P502590214PF_00O4.zip         ortho IRS-P5 (Euro-Maps)
    140330P502590214PF_00O4\
        140330P502590214PF_00O4_oid.txt                 file di ingresso
        140330P502590214PF_00O4_ql.tif / _ql.tfw        quicklook
        EM_Ortho_Image_1\..._imagery.tif / _metadata.xml
TDS\CARTOSAT\INBOX\121978P5002E048NPA___G4.zip         tile DSM IRS-P5 (Euro-Maps 3D)
    121978P5002E048NPA___G4\p5bproductformatter\
        em3d_121978_20200402_002E048NPA_dsm.tif         file di ingresso
        em3d_..._acv.tif / _num.tif / _qc.tif / _src.tif
TDS\CARTOSAT\INBOX\IR06_LI3_ORT_1O_..._PRCS.BIL.ZIP     ortho IRS-P6 (ZIP senza cartella)
    metadata.xml                                        file di ingresso
    imagery.bil / .hdr / .blw, geolayer.bil, calib.dat, <scena>_ssd.txt
```

Conversione completa:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py cartosat
```

Risultato:

- `TDS\CARTOSAT\OUTSPACE\<ID>.JSON`, il manifest, e `<ID>.PNG`, l'overview;
- `TDS\CARTOSAT\PRODUCTS\<ID>.ZIP`, il delivery: manifest, la consegna
  estratta in `measurements/` e l'overview in `previews/overviews/<ID>.PNG`;
- `TDS\CARTOSAT\DONESPACE\<nome>\`, la consegna estratta (lo ZIP originale
  viene cancellato);
- `TDS\CARTOSAT\cartosat_names.json`, il registro dei nomi assegnati.

| Consegna | Tipo prodotto | Modo | Risoluzione | Esempio di `<ID>` |
|---|---|---|---|---|
| ortho IRS-P5 | `L3_ORT_PAN` | `PAN` | 2.5 m | `IR5_OPER_L3_ORT_PAN_20140330T085820_20140330T085824_0001` |
| tile DSM IRS-P5 | `L3_DSM____` | `STER` | 2.5 m | `IR5_OPER_L3_DSM_____20200402T000000_20200402T000000_0001` |
| ortho IRS-P6 | `L3_ORT_PAN` | `PAN` | 20 m | `IR6_OPER_L3_ORT_PAN_20060320T094438_20060320T094500_0001` |

### Valori senza fonte nel prodotto

- Tile DSM: il prodotto non contiene istante di acquisizione, numero e
  direzione d'orbita. Inizio, fine e data di processing sono la data nel
  nome em3d alle `00:00:00`; la direzione d'orbita e' `DESCENDING`; il
  numero d'orbita e' il valore `METADATA_ORBIT` del cfg (`0`) e nel log
  compare un WARNING.
- Ortho IRS-P5: la direzione d'orbita non e' nel prodotto e viene ricavata
  dall'ora solare locale (06-18 = `DESCENDING`).
- Ortho IRS-P6: angoli solari, footprint e direzione d'orbita vengono dal
  file `<scena>_ssd.txt`; il sistema di riferimento `CS` del metadata viene
  scritto come EPSG:3909 (MGI 1901 / Balkans zone 7).

### Contatore del nome

Le tile DSM con la stessa data hanno lo stesso nome fino al contatore: le
ultime quattro cifre `<bbvv>` le distinguono (`bb` = `00`, `vv` = `01`,
`02`, ... nell'ordine di elaborazione). I nomi assegnati sono registrati in
`TDS\CARTOSAT\cartosat_names.json`: un prodotto convertito di nuovo riprende
il suo nome. Il file va conservato insieme ai risultati: se viene
cancellato, un nome gia' consegnato puo' essere riassegnato.

Limiti noti:

- Una consegna ortho senza `_oid.txt` non viene selezionata; una tile DSM
  senza uno dei cinque layer, o in un sistema di riferimento diverso da
  EPSG:3035, fallisce.
- Una consegna IRS-P6 senza `<scena>_ssd.txt` non viene riconosciuta; un
  `PROJECTION` diverso da `CS` fa fallire la conversione.
- I campioni reali non contengono consegne ortho con piu' immagini
  (`EM_Ortho_Image_2`, ...): il caso e' verificato solo con fixture
  sintetiche (`cartosat_json\test\fixtures\SYNTHETIC_FIXTURE_NOTE.md`).

## 20. IKONOS-2

Il file d'ingresso e' il metadata GeoEye `po_<ordine>_metadata.txt`. Le
immagini dello stesso ordine entrano nello stesso pacchetto: la PAN
(`po_<ordine>_pan_<tile>.tif`) e la componente MS, come un'unica immagine a 4
bande (`bgrn` o `msi`) oppure come un'immagine per banda (`blu`, `grn`, `red`,
`nir`). La cartella dell'ordine (o il suo ZIP) va copiata dentro
`TDS\IKONOS\INBOX`:

```text
TDS\IKONOS\INBOX\po_123456\
  po_123456_metadata.txt
  po_123456_pan_0000000.tif
  po_123456_bgrn_0000000.tif
  license.txt
```

Avvio, dalla cartella `ConverterDAMPS_clean`:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py ikonos
```

Risultati in `TDS\IKONOS\OUTSPACE\` (manifest e overview) e
`TDS\IKONOS\PRODUCTS\` (delivery ZIP, overview in `previews\overviews\`).

| Livello nativo | Tipo prodotto | Componenti |
|---|---|---|
| Standard Geometrically Corrected (PAN/MSI) | `L1_GEO_BDL` | PAN 1 m + MS4B 4 m |

Limiti noti:

- Sono accettati solo prodotti Standard Geometrically Corrected con PAN e MS:
  altri livelli, o un ordine senza PAN o senza MS, falliscono.
- Il metadata non contiene il numero d'orbita: nel manifest va il valore
  `METADATA_ORBIT` del cfg (0), con un WARNING nel log. La direzione d'orbita
  e' ricavata dall'ora solare locale; gli angoli di incidenza along / across
  track sono calcolati da azimut ed elevazione nominali di acquisizione.
- Copertura nuvolosa, angoli del sole, angoli nominali di acquisizione e
  coordinate del footprint sono obbligatori: se mancano la conversione
  fallisce.
- Nessun prodotto IKONOS reale e' stato ancora convertito: la specializzazione
  non descrive il formato nativo e converter e test sono verificati solo su
  fixture sintetiche (vedere
  `ikonos_json\test\fixtures\SYNTHETIC_FIXTURE_NOTE.md`). Al primo prodotto
  reale controllare il manifest e, se la conversione fallisce per un metadato
  mancante, segnalare l'errore.

## 21. ALOS-1 (PRISM)

Un solo converter per i prodotti ottici ALOS-1 PRISM, secondo "EOPF-EOS
Specialization for ALOS-1 Optical products" 1.0. Due tipi di prodotto
nativo, da copiare in `TDS\ALOS1\INBOX` (lo ZIP cosi' com'e', oppure la
cartella gia' estratta):

```text
TDS\ALOS1\INBOX\AL1_OESR_PSM_OB2_11_<...>_0001.ZIP     scena Level 1B (pacchetto ESA)
    <P>.MD.XML                                         file di ingresso
    <P>.QR.PDF / <P>.QR.XML                            report di qualita'
    <P>.SI.XML, <P>_BID_..._W.PNG, <P>_BI_..._B.PNG
    <P>\ALPSMW...\VOL-..., IMG-..., ...                prodotto CEOS per vista
TDS\ALOS1\INBOX\AL1_OESR_PSM_OB2_0P_<...>_0002\        stripline Level 0
    IVPSM<...>.CSV                                     file di ingresso (inventario scene)
    AL_PSM_<n>_..._STRP, AL_PSM_<n>_..._<nnnn>.<nnn>   canali PRISM
    FRFTP<...>, L0RN<...>, AL_TL*_..., TN*.jpg
```

Conversione completa:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py alos1
```

Risultati in `TDS\ALOS1\OUTSPACE\` (manifest e overview) e
`TDS\ALOS1\PRODUCTS\` (delivery ZIP: manifest, prodotto in `measurements\`,
overview in `previews\overviews\`, report di qualita' in `quality\`). Lo ZIP
originale viene cancellato dopo il successo; `DONESPACE` contiene il
prodotto estratto.

| Nativo | Tipo prodotto | Geometria | Overview | Qualita' |
|---|---|---|---|---|
| PSM_OB1_0P / PSM_OB2_0P (L0) | `L0_MD1_PAN` / `L0_MD2_PAN` | MultiPolygon, uno per scena | `.JPG` | inventario `.CSV` |
| PSM_OB1_11 / PSM_OB2_11 (L1B) | `L1BMD1_PAN` / `L1BMD2_PAN` | Polygon | `.PNG` | `.QR.PDF` + `.QR.XML` |

Limiti noti:

- AVNIR-2 (`L0_OPT_MS_`, `L1BRPC_MS_`, `L1CGEO_MS_`) e `L1CMD1_PAN` non sono
  ancora supportati: la conversione fallisce indicando il tipo prodotto.
- Level 0: se manca un file elencato nei file di stato STRP o nella lista
  FRFTP, oppure un file dati ha una dimensione diversa, la conversione
  fallisce. Il packaging del Level 0 e' verificato solo su fixture
  sintetiche: un prodotto reale pesa circa 20 GB e lo ZIP finale altrettanto,
  controllare lo spazio su disco.
- Level 1B: la stazione (`eop:acquisitionStation`) e i report di qualita'
  sono obbligatori.

## 22. ALOS-1 (PALSAR)

Converter per i prodotti radar ALOS-1 PALSAR, secondo "EOPF-EOS
Specialization for ALOS-1 PALSAR products" 1.0. Copiare il pacchetto ESA in
`TDS\ALOS1SAR\INBOX` (lo ZIP cosi' com'e', oppure la cartella gia' estratta):

```text
TDS\ALOS1SAR\INBOX\AL1_OESA_FBD_RAW_0P_<...>_0002.ZIP
    <P>.MD.XML                          file di ingresso
    <P>.SI.XML, <P>.BI.PNG
    <P>.CEOS\VOL-..., LED-..., IMG-HH-..., IMG-HV-..., TRL-...
```

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py alos1sar
```

| Nativo | Tipo prodotto |
|---|---|
| FBS_RAW_0P / FBD_RAW_0P | `L0_BXF____` |
| PLR_RAW_0P | `L0_PLR____` |
| WB1_RAW_0P / WB2_RAW_0P | `L0_SC_____` |
| <modo>_SLC_1P / _GEC_1P / _GDH_1P / _GRD_1P | `L1_BXF_SLC`, `L1_PLR_GEC`, `L1_SC__GRD`, ... (GDH -> GRD) |

Limiti noti: i prodotti Stripline (`L0_<modo>_STL`) e il pacchetto di downlink
grezzo `AL1_OESR_<modo>_DWL_0P` non sono supportati (il DWL finisce in
`FAILEDSPACE`). Verificato end to end sui 13 pacchetti scena reali del TDS.

## 23. Seasat

Converter per i prodotti Seasat SAR, secondo "EOPF-EOS Specialization for
Seasat products" 1.01. Copiare il pacchetto ESA in `TDS\SEASAT\INBOX`:

```text
TDS\SEASAT\INBOX\SE1_OPER_SEA_GEC_1P_<...>_B40A.ZIP
    <P>.MD.XML                          file di ingresso
    <P>.QR.XML, <P>.BI.PNG, <P>.BI.XML, <P>.SI.XML
    <P>.TAR                             prodotto (GEC: GeoTIFF <P>.GTIF)
```

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py seasat
```

Tipi prodotto: `SEA_RAW_0P` -> `L0_IM_____`, `SEA_PRI_1P` -> `L1_IM__PRI`,
`SEA_SLC_1P` -> `L1_IM__SLC`, `SEA_GEC_1P` -> `L1_IM__GEC`. Il TAR viene
estratto dentro `measurements\` al posto del TAR stesso.

Limiti noti: rangeResolution e azimuthResolution sono il valore nominale
25 m (il pacchetto non li contiene); un GEC senza codice EPSG nel GeoTIFF
fallisce. Verificato end to end solo su un prodotto reale GEC.

## 24. Landsat 1-7

Converter per i prodotti Landsat 1-5 e 7 (MSS, TM, RBV, ETM+), secondo
"EOPF-EOS Specialization for LANDSAT 1-7 Products" 1.0 (manuale
DAMPS.SER.MAN.076, tool DAMPS.SER.TOO.072). Copiare il pacchetto ESA in
`TDS\LANDSAT\INBOX`:

```text
TDS\LANDSAT\INBOX\LS07_RFUI_ETM_GTC_1P_<...>_8783.ZIP
    <P>.MTR.XML                         file di ingresso
    <P>.TIFF\                           prodotto USGS (bande GeoTIFF, *_MTL.txt)
    <P>.BP.PNG, <P>.JPG, <P>.QA.PNG     browse
    <P>.QR.XML, <P>.QR.PDF              quality report
```

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py landsat
```

Tipi prodotto: MSS / TM -> `L0_____MS_`, `L1_GEO_MS_` (archivio GEO),
`L1_ORT_MS_` (archivio GTC); RBV -> `L1_OPT_PAN`; ETM+ -> `L0_____MSP`,
`L1_GEO_MSP`, `L1_ORT_MSP`. Nome pacchetto
`L0<n>_OPER_<tipo>_<start>_<stop>_0000`.

Nel pacchetto: tutto il nativo in `measurements\`, i browse rinominati
`<id>_BID.PNG`, `<id>_BIF.JPG`, `<id>_BIQ.PNG` in `previews\overviews\`, il
quality report in `quality\`.

Limiti noti: verificato end to end su due prodotti reali (Landsat-2 MSS L1G,
Landsat-7 ETM+ L1T); TM, RBV e Level 0 solo su fixture. Un prodotto senza
quality report (`<P>.QR.*`) fallisce (link quality obbligatorio).

## 25. Landsat 8

Converter per i prodotti Landsat 8 e 9 (OLI, TIRS), secondo "EOPF-EOS
Specialization for LANDSAT 8 Products" 1.0 (manuale DAMPS.SER.MAN.054, tool
DAMPS.SER.TOO.050). Il nativo e' il prodotto USGS Collection 2 `<ID>.tar`:
copiarlo cosi' com'e' in `TDS\LANDSAT8\INBOX` (il runner lo estrae):

```text
TDS\LANDSAT8\INBOX\LC08_L2SR_208039_20190329_20201016_02_T2.tar
    <ID>_MTL.txt                        file di ingresso
    <ID>_SR_B1.TIF ... <ID>_QA_*.TIF    bande
    <ID>_ANG.txt, <ID>_SR_stac.json     effemeridi, footprint
    <ID>_thumb_large.jpeg               browse
```

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py landsat8
```

Tipi prodotto (da `PROCESSING_LEVEL` del MTL): L1GT / L1GS ->
`L1_GEO_MSP`, L1TP -> `L1_ORT_MSP`, L2SP / L2SR -> `L2_SP__MSP`. Nome
pacchetto `L0<8|9>_OPER_<tipo>_<t>_<t>_0000`.

Nel pacchetto: tutto il nativo in `measurements\`, il browse
`<id>_BID.JPG` in `previews\overviews\`; nessun link quality.

Scelte di lettura (il prodotto USGS non ha questi dati):
- inizio = fine acquisizione = ora centro scena (`SCENE_CENTER_TIME`);
- `orbitNumber` = WRS path (orbita relativa; l'orbita assoluta manca);
- `orbitDirection` dalle effemeridi di `<ID>_ANG.txt`;
- stazione omessa se non nella lista ammessa (USGS `LGN`).

Limiti noti: verificato end to end su un prodotto reale (Landsat-8 L2SR);
Level 1 e Landsat 9 solo su fixture.

## 26. ALOS-2 (PALSAR-2)

Converter per i prodotti ALOS-2 PALSAR-2, secondo "EOPF-EOS Specialization
for ALOS-2 Radar products" 1.0 (manuale DAMPS.SER.MAN.073, tool
DAMPS.SER.TOO.069). Il nativo e' la cartella di consegna JAXA: copiarla (o il suo ZIP) in `TDS\ALOS2\INBOX`:

```text
TDS\ALOS2\INBOX\0000324259_001001_ALOS2269782120-190522\
    summary.txt                         file di ingresso
    IMG-HH-<...>.tif, IMG-HV-<...>.tif  immagini
    BRS-HH-<...>.jpg, BRS-HV-<...>.jpg  browse
    LUT-<pol>-<...>.txt, <...>.kml
```

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py alos2
```

Tipi prodotto (dal product id JAXA, es. `FBDR1.5GPD`): SB -> `SL`, UB ->
`SMF`, HB -> `SM`, FB -> `SMW`, WB / VB -> `SC`, WW -> `SCW`; livello 1.1 ->
`L1_*_SLC`, 1.5 -> `L1_*_GRD`, 2.1 -> `L2_SC__GTC`, 3.1 -> `L3_*____`. Solo
gli undici tipi della specializzazione sono accettati. Nome pacchetto
`AL2_OPER_<tipo>_<start>_<stop>_0000`.

Nel pacchetto: tutta la cartella in `measurements\`, il browse della prima
polarizzazione convertito in `<id>.PNG` in `previews\overviews\`.

Scelte di lettura (il prodotto JAXA non ha questi dati):
- `incidenceAngle` calcolato dall'off-nadir (`Img_OffNadirAngle`), Terra
  sferica, quota 628 km;
- risoluzioni = valori nominali della Table 3;
- `referenceSystemIdentifier` = EPSG:4326 quando il GeoTIFF non ha un
  codice EPSG proiettato (stereografica polare JAXA, slant range).

Limiti noti: verificato end to end su un prodotto reale (FBD Level 1.5
GeoTIFF); altri modi, livelli e consegne CEOS solo su fixture.

## 27. SPOT-1 ... SPOT-7

Un solo converter per SPOT-1 ... SPOT-7, secondo "EOPF-EOS Specialization for
SPOT products" 1.02. Il file d'ingresso e' lo ZIP di consegna, da copiare
cosi' com'e' in `TDS\SPOT\INBOX`: non viene estratto. Uno ZIP che contiene
un solo file, a sua volta archivio (ZIP interno, `.tgz` / `.tar.gz`), e' un
involucro: il prodotto nativo e' il suo contenuto. Per esempio:

```text
TDS\SPOT\INBOX\
  SP1_OPER_HRV__P__1A_20050411T111120_20050411T111129_000020_0036_0260.ZIP
  SP5_OPER_HRG_XS__1A_20150915T152132_N16-467_W091-382_7071.ZIP   (.tar.gz interno)
  SP6_OPER_NAO_P_S_1A_20211218T041900_N27-908_E090-134_0001.ZIP   (tri-stereo)
```

Lo ZIP deve contenere esattamente uno dei formati di consegna:

| Formato | Missioni | Metadata letto |
|---|---|---|
| SPOT Scene DIMAP 1.1 (1A / 1B / 2A) | SPOT-1 ... 5 | `scene01\metadata.dim` |
| SPOTView | SPOT-4 / 5 | `METADATA.DIM` di ogni tile |
| Take5 (`N1_TUILE` / `N2A`) | SPOT-4 / 5 | XML Take5 |
| Ortoimmagine europea 2O | SPOT-4 / 5 | `metadata.xml` + `metadata.dim` |
| DIMAP v2 | SPOT-6 / 7 | `DIM_SPOT6_*` / `DIM_SPOT7_*` per componente |

Conversione completa:

```powershell
..\..\.venv\Scripts\python.exe pylib\converters\run_mission.py spot
```

Risultato:

- `TDS\SPOT\OUTSPACE\<ID>.JSON`, il manifest;
- `TDS\SPOT\PRODUCTS\<ID>.ZIP`, il delivery: manifest, prodotto nativo in
  `measurements/` e overview PNG in `previews/overviews/`;
- `TDS\SPOT\DONESPACE\<nome zip>`, lo ZIP di consegna.

### Tipo prodotto

| Missione | Prodotto | Tipo prodotto |
|---|---|---|
| SPOT-1 ... 5 | Scene 1A / 1B / 2A | `L1APRI_` / `L1BGEO_` / `L2APRO_` + `PAN` / `MS_` / `PSH` |
| SPOT-1 ... 5 | SPOTView, 2O | `L3_ORT_` + `PAN` / `MS_` / `PSH` |
| SPOT-4 / 5 | Take5 `N1_TUILE` / `N2A` | `L1CORT_MS_` / `L2APRO_MS_` |
| SPOT-6 / 7 | DATASET_TYPE SENSOR / PROJECTED / ORTHO | `L1APRI_` / `L2_PRO_` / `L3_ORT_` + `PAN` / `MS_` / `PSH` / `BDL` |
| SPOT-6 / 7 | stereo / tri-stereo (bundle P + MS o pansharpened) | `L1ASTERBDL` / `L2_STERBDL` / `L3_STR_BDL` |

Sono accettate solo le combinazioni delle Tabelle 2 e 3 della
specializzazione. Un bundle (`BDL`) ha le componenti PAN e MS della stessa
strip; uno stereo ha 2 o 3 strip della stessa area, dello stesso livello e
sistema di riferimento, tutte bundle P + MS oppure tutte una sola immagine
pansharpened (PMS). Nel manifest c'e' una voce
per componente, prima PAN poi MS (per lo stereo: strip in ordine di
acquisizione). Gli overview si chiamano `<ID>.PNG`, `<ID>_PAN.PNG` +
`<ID>_MS.PNG` (bundle), `<ID>_<n>_PAN.PNG` + `<ID>_<n>_MS.PNG` (strip n di
uno stereo), `<ID>_<n>.PNG` (strip n di uno stereo pansharpened).

### Contatore e registro dei nomi

Le ultime quattro cifre del nome, `<bbvv>`, sono `00` + un contatore che
parte da `00`. Due consegne che producono lo stesso nome (per esempio la
stessa scena consegnata in chiaro e dentro un `.tar.gz`) ricevono `00`,
`01`, ... nell'ordine di elaborazione. I nomi assegnati sono registrati in
`TDS\SPOT\spot_names.json` ({nome ZIP di consegna: nome del pacchetto}):
una consegna convertita di nuovo riprende il suo nome. Se i metadati di
una consegna producono ora un nome diverso, la conversione fallisce con
"its metadata changed": correggere a mano la sua voce nel registro. Il file
va conservato insieme ai risultati.

Limiti noti:

- Consegne DIMAP v2 con strip di aree diverse (multi-strip), con piu' di 3
  strip, stereo di singole immagini PAN o MS, o stereo che mescolano strip
  bundle e strip pansharpened falliscono: la Tabella 3 non ha un tipo
  prodotto per loro.
- Uno ZIP senza nessun formato riconosciuto, o con piu' di uno, fallisce.
