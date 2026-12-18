# ConverterDAMPS_clean — minimal runtime tree for the eight `_json` converters

Extracted from `ConverterDAMPS` per `CLEAN_PACKAGE_ANALYSIS.md` (12 audit-hook
traces, 3 real conversions). Contains ONLY what these converters need.

## Provenance

Regenerated 2026-07-24 from ORIGINAL at commit
`1b67ec6b698e36c3a89320798b34017c61441c85` + uncommitted working tree
(pylib sources are not git-tracked; rollback reference:
`ConverterDAMPS/_snapshots/pre_measurements_layout_2026-07-24.zip`).
Includes the logging standardization (per-run `log/<MISSION_ID>/<YYYY-MM-DD>/`
tree, `MISSION_ID` cfg key, shared `makeConversionReport`, SUCCESS/FAILED run
markers) and the 2026-07-24 EO-SIP ZIP layout standardization (manifest
verbatim in the ZIP, native under `measurements/`, browse at
`previews/overviews/`). Logs land under `log/<mission>/<date>/` — nothing
writes to a flat `log/` or the repo root.

## Contents

| dir | role |
|---|---|
| `pylib/converters/{geoeye1,worldview,quickbird,iceye,pleiades,pneo,geosat,cosmoskymed,planetscope,radarsat1,terrasarx,skysat,dmc,radarsat2,rapideye,kompsat,cartosat,ikonos,alos1,alos1sar,alos2,seasat,landsat,landsat8,spot}_json/` | the twenty-five converters (code + `ingest_*.cfg` + packager + tests) |
| `pylib/converters/common/` | mission-agnostic JSON template engine + `feature_template.json` + `spaces.py` |
| `pylib/converters/run_mission.py` | one-command runner: convert + package + archive per mission |
| `pylib/eoSip_converter/` | base ingester package — **pruned**: `data/shapefile/` (186 MB) and `proj/` (5 MB) removed, never touched in any trace |
| `pylib/xml_nodes/{v100,v101,v200}/` | versioned XML builders; selected by path, see below |
| `TDS/template/*.json` | reference templates read by the test suites |
| `TDS/<MISSION>/{INBOX,OUTSPACE,TMPSPACE,DONESPACE,FAILEDSPACE}/` | empty workspace skeleton; cfgs point here with RELATIVE paths |
| `_validation/` | regeneration evidence (manifests, ZIP listings, reports, SUCCESS markers) |

## Install

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt
.venv/Scripts/pip install -e pylib/eoSip_converter
```

`eoSip_converter` must be installed FROM THIS TREE (editable). The pip metadata
in any other environment may still point at the old repo. Verify:
`.venv/Scripts/python -c "import eoSip_converter; print(eoSip_converter.__file__)"`
must print a path under THIS tree.

## Running a mission

Run from THIS directory (cfg `[Main]` paths are relative to CWD). Extract
native products into `TDS/<MISSION>/INBOX/` first (a raw `.zip` in INBOX is
silently skipped), then:

```bash
.venv/Scripts/python pylib/converters/run_mission.py <geoeye1|worldview|quickbird|iceye|pleiades|pneo|geosat|cosmoskymed|planetscope|radarsat1|terrasarx|skysat|dmc|radarsat2|rapideye|kompsat|cartosat|ikonos|alos1|alos1sar|alos2|seasat|landsat|landsat8|spot>
```

The runner converts every INBOX product, packages the delivery ZIPs into
`TDS/<M>/PRODUCTS/`, and archives the native to DONESPACE (FAILEDSPACE on
error). Logs + report + SUCCESS/FAILED marker land in `log/<mission>/<date>/`.

Manual single-product conversion still works:

```bash
PYTHONPATH="pylib/xml_nodes/v101;pylib/converters" \
  python pylib/converters/geoeye1_json/ingester_geoeye1.py \
  -c pylib/converters/geoeye1_json/ingest_geoeye1.cfg \
  --single <path to *_README.XML / scene XML>
```

### PYTHONPATH rules (cfg `VERSION` gate, `ingester.py` `checkTypologyOk`)

| converter                                                | xml_nodes version on PYTHONPATH |
|----------------------------------------------------------|---------------------------------|
| geoeye1_json, worldview_json, quickbird_json, iceye_json, cosmoskymed_json, planetscope_json, radarsat1_json, terrasarx_json, skysat_json, dmc_json, radarsat2_json, rapideye_json, kompsat_json, cartosat_json, ikonos_json, alos1_json, alos1sar_json, alos2_json, seasat_json, landsat_json, landsat8_json, spot_json | `pylib/xml_nodes/v101` |
| pleiades_json, pneo_json, geosat_json                    | `pylib/xml_nodes/v100`          |

`v200` is used only by the geoeye1/worldview/quickbird test conftests.
`run_mission.py` sets the right PYTHONPATH itself.

### TRAP — never put `pylib/` itself on sys.path

The outer `pylib/eoSip_converter/` folder would shadow the installed
`eoSip_converter` package as an empty namespace package and every
`eoSip_converter.*` import breaks. PYTHONPATH gets `pylib/xml_nodes/<vN>` and
`pylib/converters` — never `pylib`.

## Tests

```bash
.venv/Scripts/python -m pytest pylib/converters -q
```

735 tests (GE1 3, WV 2, QB2 3, ICEYE 4, PL1 22, PNEO 28, GEOSAT 47, CSK 16, PSC 19, RS1 14,
TSX 19, SSC 29, DMC 60, RS2 39, RE 37, KO 30, IR5 69, IK 36, AL1 40, AL1SAR 32, AL2 35, SE1 19, LS 28, L8 26, SPOT 78). The
iceye/pleiades/pneo/geosat/cosmoskymed/planetscope/skysat/dmc/rapideye/kompsat/cartosat/ikonos/alos1/alos1sar/alos2/seasat/landsat/landsat8/spot suites read `TDS/template/*.json` via a relative
`parents[4]` hop — keep the tree depth as-is.

## Delivery-ZIP layout (all packagers)

```
<PRODUCT_ID>.ZIP            (all entries STORED)
├── <PRODUCT_ID>.JSON       manifest, byte-identical to the OUTSPACE JSON
├── measurements/           full native product tree (a COSMO-SkyMed .tgz
│                           delivery is expanded here, uncompressed)
└── previews/overviews/<PRODUCT_ID>.PNG
```

The manifest `links` hrefs (`measurements/...`, `previews/overviews/...`)
resolve inside the ZIP — packagers copy the manifest verbatim, no rewrite.

## Known limits

- ICEYE validated on real TDS (SM/SC/SLH). Pleiades and Pleiades NEO: see
  their sections below (PNEO: synthetic fixtures only, no real TDS yet).
- GEOSAT: synthetic fixtures only, no real TDS yet, see its section below.
- RADARSAT-2: synthetic fixtures only, no real TDS yet, see its section below.
- KOMPSAT-1 / KOMPSAT-2: synthetic fixtures only, no real TDS yet, see its section below.
- IRS-P5 (Cartosat-1) / IRS-P6: validated end to end (`run_mission.py cartosat`) on the eight
  real TDS samples (one IRS-P5 ortho delivery, six DSM tiles, one IRS-P6 delivery); see its
  section below.
- IKONOS-2: synthetic fixtures only, no real TDS yet, see its section below.
- ALOS-1 PRISM: Level 1B validated end to end on one real package, Level 0 on one
  real product (packaging on fixtures only); AVNIR-2 and L1C not supported yet; see
  its section below.
- ALOS-1 PALSAR: validated end to end (`run_mission.py alos1sar`) on the 13
  real scene packages of the TDS (FBS / FBD / PLR / WB1, RAW / SLC / GEC / GDH:
  every scene product type of Table 2); Stripline products and the raw downlink
  package (`AL1_OESR_FBD_DWL_0P`) not supported; see its section below.
- Seasat: validated end to end (`run_mission.py seasat`) on one real package
  (GEC Level 1); RAW / PRI / SLC on fixtures only; see its section below.
- Landsat 1-7: validated end to end (`run_mission.py landsat`) on two real
  packages (Landsat-2 MSS L1G, Landsat-7 ETM+ L1T); TM, RBV and Level 0 on
  fixtures only; see its section below.
- Landsat 8: validated end to end (`run_mission.py landsat8`) on one real
  USGS Collection 2 product (L2SR `.tar`); Level 1 and Landsat 9 on
  fixtures only; see its section below.
- ALOS-2: validated end to end (`run_mission.py alos2`) on one real JAXA
  delivery (FBD Level 1.5 GeoTIFF); the other modes / levels and CEOS
  deliveries on fixtures only; see its section below.
- COSMO-SkyMed validated end to end on two real TDS products: CSK HIMAGE
  DGM_B (Level 1B, HDF5 delivery) and CSK WIDEREGION GEC_B (Level 1C,
  GeoTIFF-in-`.tgz` delivery). Open points: no PINGPONG and no Second
  Generation (CSG) product seen yet — those mappings are covered by fixtures
  and table assertions only. Converter 1.1.1 closes check report
  DAMPS.ACR.FCR.005 (preview orientation, upper-case processStep
  description, specialization edition 1.01).

## COSMO-SkyMed specifics (`cosmoskymed_json`)

Per "EOPF-EOS SPECIALIZATION FOR COSMO-SKYMED PRODUCTS". Differences worth
knowing, all in `pylib/converters/cosmoskymed_json/`:

- **Entry file**: the native `.h5`, or the `.tgz` of a GeoTIFF delivery (cfg
  `[Search] FILES_EXTPATTERN=^\.(h5|tgz)$`). Both carry the SAME attribute
  names: the HDF5 attribute tree (root + `S0n` beam group + image dataset), or
  its XML dump `<name>.attribs.xml` inside the `.tgz`. Needs `h5py` for the
  HDF5 form. The DFDN / DFAS XML sidecars are only carried over as delivered
  content.
- **GeoTIFF deliveries**: the packager expands the `.tgz` INTO
  `measurements/` (the spec wants the native product uncompressed), so the ZIP
  holds `<name>.MBI.tif`, its `.tfw` / `.aux.xml`, the QLK GeoTIFF and
  `<name>.attribs.xml`. The lineage cites the delivered `.tgz`; the
  measurements link points at the `.MBI.tif` (`image/tiff`).
- **Polarisation**: one channel per DISTINCT `S0n` `Polarisation` — a ScanSAR
  product has one `S0n` group per subswath, all with the same polarisation, so
  it stays single-pol (`S`).
- **Product type code**: the ten codes the spec allows, keyed by mode family
  (STRIPMAP HIMAGE/PINGPONG -> SM, SCANSAR WIDEREGION/HUGEREGION -> SC) in
  `product_cosmoskymed.TYPECODE_MAP`: `L1ASMU_SCS`, `L1ASMB_SCS`,
  `L1BSM__DGM`, `L1CSM__GEC`, `L1DSM__GTC`, `L1ASCU_SCS`, `L1ASCB_SCS`,
  `L1BSC__DGM`, `L1CSC__GEC`, `L1DSC__GTC`. An unknown native product type or
  acquisition mode fails the conversion instead of inventing a code.
- **Overview**: COSMO-SkyMed ships its quicklook as an HDF5 dataset, so the
  converter writes `<EO name>.PNG` next to the manifest in OUTSPACE and the
  packager zips that file — it does not look for a browse file in the native
  delivery. The quicklook is re-oriented north up / east right from the image
  geodetic corners (`Product_CosmoSkymed.preview_flips`): ground / slant range
  products keep the acquisition geometry (lines EARLY-LATE, columns NEAR-FAR),
  so a descending right-looking scene is flipped east-west; geocoded GEC / GTC
  products (NORTH-SOUTH / WEST-EAST) are written as they are.
- **Lineage fixed values**: `processStep[0].description` is
  `EOPF-EOS Converter for COSMO-SKYMED` (upper case, as spec Table 18 fixes
  it) and `reference[0].edition` is `1.01`, the specialization version the
  converter implements.
- **Manifest shapes chosen where the spec contradicts itself**: the wavelength
  block is `acquisitionParameters[0].wavelengths[0]` (plural), and the lineage
  source follows the normative Table 16
  (`source[0].sourceCitation.title` + `source[0].processedLevel.code`), not the
  spec's own example. `wavelengths[0]` holds only `spectralRange` "X" and
  `discreteWavelengths` `[0.0312284]` (Table 15); `polarisationChannels` is
  plural (Table 10). `operationalMode` is `HI` / `PP` / `SCW` / `SCH` and
  `resolution` is fixed per mode by Table 11 (3 / 15 / 30 / 100);
  `acquisitionAngles.incidenceAngle` is the mean of the image near and far
  incidence angles.
- **Overview path**: `previews/overviews/` (plural, spec section on the
  previews component), both in the manifest href and inside the ZIP.

## PlanetScope specifics (`planetscope_json`)

Per "EOPF-EOS SPECIALIZATION FOR PLANETSCOPE PRODUCTS" 1.0. Differences worth
knowing, all in `pylib/converters/planetscope_json/`:

- **Entry file**: the Planet item metadata `<item id>_metadata.json` (cfg
  `[Search] FILES_NAMEPATTERN=^.*_metadata$`, `FILES_EXTPATTERN=^\.json$`).
  One item = one EOPF-EOS product. The item files are every file under the
  entry folder whose name starts with the item id, so both the Orders API
  layout (several items flat in one folder) and the legacy Data API layout
  (one sub-folder per asset) work; the packager copies exactly that set into
  `measurements/`, sub-folders kept, and nothing else (no order
  `manifest.json`, no other item).
- **Metadata**: item JSON (footprint, `acquired`, `instrument`, sun angles,
  `view_angle`, `cloud_percent` / `cloud_cover`, `pixel_resolution` / `gsd`,
  `published`) plus the asset XML `<item id>_<asset>_metadata.xml`
  (`ps:EarthObservation`: validity period, orbit direction, incidence angle,
  processor name/version, native level, `numBands`, EPSG code). The XML is
  required. When both name the same second, the start time takes the item
  JSON milliseconds (the XML gives whole seconds).
- **Product type**: fixed by the main image asset, first match in
  `product_planetscope.IMAGE_ASSETS` (8 bands before 4, analytic before SR,
  basic, then 3-band analytic, visual) or `ORTHO_TILE_ASSETS` for a
  `PSOrthoTile` item. Mode MS3B/MS4B/MS8B from the band count, checked against
  spec Table 2; the XML `productType` must agree (it may only move a basic
  product between L1A and L1B).
- **Overview**: Planet delivers no browse, so the converter renders
  `<EO name>.PNG` (RGBA, max 1000 px) next to the manifest in OUTSPACE: the
  visual asset when the item has one, else the red/green/blue bands of the
  main image with a 2-98 percentile stretch; no-data is transparent. Reads the
  GeoTIFF with `tifffile` (+ `imagecodecs` for LZW/deflate), taking the
  smallest internal overview that is still >= 1000 px.
- **Manifest shapes chosen where the spec contradicts itself**: two lineage
  process steps (Planet processor, then the converter); `wavelengths`
  (plural) with `endWavelength`, one entry per spectralRange of Table 14;
  `orbitDirection` (camelCase); processedLevel code `L1A`/`L1B`/`L3B` (`L3A`
  for an ortho tile) in both steps. `cloudCover` and
  `referenceSystemIdentifier` only when the native item carries them; a
  MultiPolygon footprint becomes the bounding box Polygon. The lineage cites
  the entry file `<item id>_metadata.json`, so `run_mission.py` and the
  packager can find the native item back (`common.json_template.lineage_citation`
  now skips process steps whose source has no citation).
- **Not yet validated on a real product**: synthetic fixtures only, see
  `planetscope_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`.

## TerraSAR-X / TanDEM-X specifics (`terrasarx_json`)

Per "EOPF-EOS SPECIALIZATION FOR TERRASAR-X / TANDEM-X PRODUCTS" 1.01. Run
with `run_mission.py terrasarx`. Differences worth knowing, all in
`pylib/converters/terrasarx_json/`:

- **Entry file**: the main annotation `<product name>.xml` (cfg `[Search]
  FILES_NAMEPATTERN=^T[SD]X1_SAR__.*`, `FILES_EXTPATTERN=^\.xml$`). Extract
  the DLR DIMS `.tar.gz` into `INBOX/` first; the whole
  `dims_op_oc_dfd2_<order>/` folder is the unit moved to DONESPACE.
- **Measurements**: only the product folder
  (`TSX-1.SAR.L1B/<product name>/`) is the native product. The packager
  stores it as `measurements/<product name>/`; the DIMS `readme.html`,
  `iif/` and `tools/` are not packaged. `size` is the product folder size.
  The link points at the first image data file (GeoTIFF, or COSAR `.cos` as
  `application/octet-stream`).
- **Product type**: `(productVariant, imagingMode)` in
  `product_terrasarx.TYPECODE_MAP`. SL / HS / ST -> `SL`, SM -> `SM`,
  SC -> `SC`, WS -> `SCW`; SSC -> `SLC`. The spotlight MGD product is
  `L1BSL__MGC`, as the spec writes it.
- **Platform**: annotation mission TSX-1 -> package prefix `TSX`,
  `TerraSAR-X` / `TSX-1`; TDX-1 -> `TDX`, `TanDEM-X` / `TOR`.
- **Overview**: the native `PREVIEW/BROWSE.tif` re-encoded as
  `<EO name>.PNG` next to the manifest in OUTSPACE, orientation as delivered.
- **Manifest shapes chosen where the spec contradicts itself or is silent**:
  `wavelengths[0].discreteWavelengths` = `[0.0310666]`; lineage source per
  Table 16 (`sourceCitation.title` = annotation file name); no
  `wrsLatitudeGrid` (example only); `resolution` = worse of ground range
  and azimuth resolution; `referenceSystemIdentifier` = UTM / UPS EPSG code
  for GEC / EEC, EPSG:4326 for SSC / MGD.
- **Path length**: native paths reach ~252 characters under `INBOX/`; a
  deeper checkout can hit the Windows 260-character limit.
- Validated end to end on five real products (SSC SL, SSC HS, TDX MGD SL,
  GEC SC, EEC SC). No StripMap, Wide ScanSAR, staring spotlight or
  multi-polarisation product seen yet.

## SkySat specifics (`skysat_json`)

Per "EOPF-EOS SPECIALIZATION FOR SKYSAT PRODUCTS" 1.01 (draft v1.01C). Run
with `run_mission.py skysat`. Same Planet delivery as PlanetScope, so the
same entry file and item-file rule; differences worth knowing, all in
`pylib/converters/skysat_json/`:

- **Entry file**: the Planet item metadata `<item id>_metadata.json` of a
  `SkySatScene` or `SkySatCollect` item. All metadata come from the item JSON
  (Planet ships no asset XML for SkySat); the CRS comes from the GeoKeys of
  the first ortho GeoTIFF.
- **Product type**: bundles only (section 1.1). A `SkySatScene` item is
  `SYNORT_BDL`, a `SkySatCollect` item `L3_ORT_BDL`. processingLevel and
  processedLevel code `SYN` (Tables 16 / 17).
- **Components**: one per image kind found, in `product_skysat.COMPONENTS`
  order (Table 2 / Table 14): `_visual` (MS, VNIR + VIS), `_pansharpened`
  (MS, VNIR + VIS + NIR), `_analytic[_sr|_dn]` (MS4B, VIS + NIR),
  `_ortho_panchromatic` / `_panchromatic[_dn]` (PAN, VNIR); for a scene only, also
  `_basic_analytic[_dn]` (MS4B), `_basic_panchromatic[_dn]` (PAN),
  `_basic_l1a_panchromatic_dn` (PAN). One acquisitionParameters entry and
  one measurements link per component.
- **Overview**: ONE `<EO name>.PNG` (section 4 and the example; Table 19
  says "two for bundle products", not followed), rendered from the visual
  image when delivered, else from the first component (a panchromatic image
  gives a grey overview). The packager stores it under
  `previews/overviews/`.
- **Manifest shapes chosen where the spec contradicts itself or is silent**:
  one lineage process step, source per Table 17 (`sourceCitation.title` =
  the entry file); `processingDate` written (mandatory in Table 16);
  `endWavelength`, one entry per spectral range, discreteWavelengths = band
  centres (NIR 820 nm, the example says 870); `acrossTrackIncidenceAngle` =
  item `view_angle`; start = end = item `acquired`; link titles from Tables
  20 / 21. `cloudCover` and `referenceSystemIdentifier` only when available
  (a scene of basic images only has no CRS).
- **Not yet validated on a real product**: synthetic fixtures only, see
  `skysat_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`.

## Beijing-1 / NigeriaSat-1 / UK-DMC-1 specifics (`dmc_json`)

Per "EOPF-EOS Specialization for Beijing-1, Nigeriasat-1 and UK-DMC-1
products" 1.0, one converter for the three satellites. Run with
`run_mission.py dmc`; workspace `TDS/DMC/`. Differences worth knowing, all in
`pylib/converters/dmc_json/`:

- **Delivery**: one flat `.zip` per product in INBOX, holding `<dataset>.dim`
  (DIMAP 1.1), `.tif`, `<dataset>_ql.jpg`, `<dataset>_meta.sip` (a zip with
  `repository.xml`), `.htm` and `.xsl`. The runner unzips it into
  `TMPSPACE/STAGE_<zip>/<zip>/`; the whole folder goes to `measurements/`.
- **Entry file**: the `.dim`. Platform, level, scene time, footprint, sun
  angles, CRS and production date come from it; resolution and cloud cover
  from `repository.xml` inside the `_meta.sip`.
- **Platform and product type**: `.dim` `MISSION`: `BEIJING` -> `BJ1`
  (Beijing-1), `NIGERIASAT` -> `NG1` (NigeriaSat-1), `UK-DMC` -> `UK1`
  (UK-DMC-1); any other value fails with "unsupported MISSION".
  `MISSION_INDEX` is optional (the NigeriaSat-1 / UK-DMC-1 `.dim` files have
  none); when present it must be `1`, as the spec covers only the -1
  satellites. `GEOMETRIC_PROCESSING` code before the first `_`: `1R` -> `L1R`
  -> `L1_OPT_MS_`, `1T` -> `L1T` -> `L1_ORT_MS_` (the rest, e.g. `_FI`,
  `_EPSG_4258_FI`, `_QL_EPSG_2393_FI`, is region / CRS / QL).
- **Package name counter**: the variants of one acquisition (`p` / `s`
  view, region `_FI` / `_SE` / `_NO`, CRS, reduced-resolution `QL` copy,
  converted as a normal product) share platform, level and scene time.
  `<bbvv>` = `00` + a counter [01..99]: the first native product to need a
  name gets `01`, the next one with the same name `02`, and so on, in
  processing order (alphabetical by zip name within a run). The names given
  are kept in the registry `TDS/DMC/dmc_names.json` (cfg
  `DMC_NAME_REGISTRY`), {native `DATASET_NAME`: package name}: a product
  converted again gets its name back. Keep that file with the outputs;
  deleting it lets a name be given again (`dmc_json/name_registry.py`).
- **Footprint**: the `Dataset_Frame` corners, `FRAME_LON` / `FRAME_LAT` when
  present (projected products, whose `FRAME_X` / `FRAME_Y` are metres), else
  `FRAME_X` / `FRAME_Y` in degrees; used as delivered, without coordinate
  conversion (ETRS89 is within 1 m of WGS 84, and projected products give
  their corners in degrees on the same basis).
- **Overview**: the JPEG named by the `.dim` `DATASET_QL_PATH`, re-encoded
  by the packager as `previews/overviews/<ID>.PNG` (plural, as this
  specialization writes it).
- **Manifest choices**: begin = end = `SCENE_CENTER_TIME`, taken as UTC,
  milliseconds `.000`; `processingDate` = `.dim` `DATASET_PRODUCTION_DATE`
  (the `repository.xml` date differs and is not used); measurements link and
  lineage source = the `.dim` (`application/xml`); `cloudCover` only when
  `repository.xml` fills it; `VIEWING_ANGLE` not mapped (the `.dim` does not
  say along or across track); no orbit fields. The readings chosen where
  the spec tables and its example differ are listed in `json_emitter.py`.
- **Validated** end to end on fifteen real Beijing-1 products (2007; L1R and
  L1T, regions FI / SE / NO, QL copies, two CRS) and three NigeriaSat-1 /
  UK-DMC-1 L1T products (one QL copy); the tests use synthetic fixtures, see
  `dmc_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`.
- **A zip with no `.dim`** (e.g. a zip of zips) is neither converted nor
  counted as a failure: it stays in `TMPSPACE/STAGE_*`. This holds for every
  mission whose zip the runner unpacks; check TMPSPACE after a run.

## Pleiades specifics (`pleiades_json`)

Per "EOPF-EOS SPECIALIZATION FOR PLEIADES PRODUCTS" 1.01. Run with
`run_mission.py pleiades`. Differences worth knowing, all in
`pylib/converters/pleiades_json/`:

- **Entry file**: the Airbus DIMAP delivery `.zip` itself (not unpacked by
  `run_mission`). It holds one `DIM_PHR1*.XML` per component: one for a
  PAN / MS / pansharpened product, two (P + MS) for a bundle. Orbit number
  and direction come from each component's `LINEAGE/STRIP_DS_*_DIM.XML`.
- **Product type** (Table 2): DIMAP `DATASET_TYPE` `RASTER_SENSOR` /
  `RASTER_PROJECTED` / `RASTER_ORTHO` -> `L1APRI` / `L2_PRO` / `L3_ORT`,
  `SPECTRAL_PROCESSING` `P` / `MS` / `PMS` (any `-N`/`-X` variant) -> `PAN`
  / `MS_` / `PSH`, P + MS -> `BDL`. Bundle types are `L2_PRO_BDL` /
  `L3_ORT_BDL` (Table 2 and the example), not Table 1's `L2_BNDLPRO` /
  `L3_BNDLORT`. A projected PAN or MS product, or any other component set,
  is outside the specialization and fails.
- **Package name**: `PL1_OPER_<type>_<start>_<stop>_0001`, start / stop the
  outer bounds of the scene times (`Located_Geometric_Values/TIME`).
- **Bundle**: one acquisitionParameters entry, one measurements link and one
  overview per component, MS first; overviews `<EO name>_MS.PNG` /
  `_PAN.PNG` (section 4.3).
- **Measurements**: the delivery ZIP is unpacked into `measurements/`
  (layout kept). Each link points at the component image; a tiled image links
  its DIMAP document (`application/xml`) instead. Link type from the EOF-EOS
  schema thesaurus: JPEG 2000 -> `application/octet-stream` (no `image/jp2`
  entry), TIFF -> `image/tiff` (the only GeoTIFF entry is cloud-optimized).
- **Overview**: the component `DATASET_QL_PATH` quicklook as PNG, written
  next to the manifest; the packager stores it under `previews/overviews/`.
- **Manifest shapes chosen where the spec contradicts itself or is silent**:
  one lineage step, source per Table 19 (`sourceCitation.title` = a file of
  the native product, the DIMAP document `DIM_PHR1*.XML` of the first
  component - the MS one in a bundle; same rule for PNEO with
  `DIM_PNEO*.XML` and for GEOSAT with the `.dim`; the runner and the
  packagers find the delivery ZIP again with
  `common/spaces.find_native_archive`; processedLevel `L1A`/`L2`/`L3`); processingLevel
  `1A`/`2`/`3`; `processingDate` = DIMAP `PRODUCTION_DATE`; `created` =
  conversion time; angles from the `Center` located values, each left out
  when absent; resolution = `RESAMPLING_SPACING`; wavelengths per Tables
  15/16, the PSH NIR row applied as written in Table 15 (480-820 nm,
  discreteWavelengths 650 nm, per check report DAMPS.ACR.FCR.007 issue 2.1;
  MS / bundle NIR stays 775-915 nm); link titles from Tables 21/22;
  `referenceSystemIdentifier` (EPSG URI from `PROJECTED_CRS_CODE`) for level
  2/3 only.
- **Validated** on one real L3 PMS delivery (`TDS/PLEIADES/INBOX`) end to
  end (convert + package) and on synthetic fixtures for every product type,
  see `pleiades_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`. No real
  bundle, L1A or L2 delivery seen yet.

## Pleiades NEO specifics (`pneo_json`)

Per "EOPF-EOS SPECIALIZATION FOR PLEIADES NEO PRODUCTS" 1.01. Run with
`run_mission.py pneo`. Same Airbus DIMAP family and same code layout as
`pleiades_json`; the differences, all in `pylib/converters/pneo_json/`:

- **Entry file**: the DIMAP delivery `.zip` itself (not unpacked by
  `run_mission`), one `DIM_PNEO*.XML` per component: one for a PAN / MS /
  pansharpened product, two (PAN + MS) for a bundle.
- **Product type** (Tables 1/2): `DATASET_TYPE` `RASTER_SENSOR` /
  `RASTER_PROJECTED` / `RASTER_ORTHO` -> `L1APRI` / `L2_PRO` / `L3_ORT`,
  `SPECTRAL_PROCESSING` `PAN` (or `P`) / `MS` / `PMS` (any `-FS`/`-N`/`-X`
  variant) -> `PAN` / `MS_` / `PSH`, PAN + MS -> `BDL`. All twelve types of
  the spec; the ortho bundle is `L2_ORT_BDL`, as the spec writes it in every
  table (not `L3_ORT_BDL`).
- **Package name**: `PLN_OPER_<type>_<start>_<stop>_0001` (`PLN` whatever
  the satellite).
- **Platform**: `MISSION_INDEX` 3 / 4 -> `Pleiades Neo-3` / `Pleiades Neo-4`
  (any other index fails); instrument `PNEO`.
- **Orbit** (mandatory): first `*ORBIT_NUMBER` / `*ORBIT_DIRECTION` element
  found in the DIMAP document or its `LINEAGE/*.XML` documents; if none, the
  cfg fallback `METADATA_ORBIT` / `METADATA_ORBIT_DIRECTION` (0 /
  DESCENDING) with a WARNING. To check on the first real delivery.
- **Wavelengths**: one entry per row of Table 15 (Table 16 for a bundle),
  discreteWavelengths = mean of the row's range (Table 14). Table 15 still
  names the old types (`L1AOPT_*`, `L2_GEO_*`): rows matched by PAN / MS /
  PSH. The bundle example's MS VNIR 525 nm and PAN 450-800 nm disagree with
  Table 16: the table is used (575 nm, 480-820 nm).
- **Manifest shapes**: processingLevel and processedLevel both
  `L1A`/`L2`/`L3` (Table 18; the example's `1A` is not an allowed value);
  `cloudCover` mandatory (Table 20, DIMAP `CLOUD_COVERAGE`, missing -> fail);
  `incidenceAngle` added to the Pleiades angle set (Table 13);
  `referenceSystemIdentifier` for L2/L3 from `PROJECTED_CRS_CODE`, else
  `GEODETIC_CRS_CODE`; lineage reference edition `1.01`. Bundle, links,
  overviews, measurements and packaging as Pleiades.
- **Not yet validated on a real product**: synthetic fixtures only, see
  `pneo_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`; also run end to end
  (`run_mission.py pneo`, convert + package) on synthetic bundle and PSH
  deliveries.

## GEOSAT specifics (`geosat_json`)

Per "EOPF-EOS SPECIALIZATION FOR GEOSAT PRODUCTS" 1.01 (GEOSAT-1 ex Deimos-1
SLIM6, GEOSAT-2 ex Deimos-2 HiRAIS). Run with `run_mission.py geosat`. Same
code layout as `pneo_json`; the differences, all in
`pylib/converters/geosat_json/`:

- **Entry file**: the DIMAP delivery `.zip` itself (not unpacked by
  `run_mission`), holding one `.dim` per product, or one per component (PAN +
  MS4 bundle, two-view stereo pair), the GeoTIFF image(s) and quicklook(s). A
  PM4 / STP product described by a single `.dim` is split by its image
  files (`DE2_PAN_...tif`, `DE2_MS4_...tif`).
- **Mode / level**: read from `DATASET_NAME` (else the `.dim` or ZIP name):
  `DE01_SL6_<22P|22S|22T>_<1R|1T|2T>_...` (GEOSAT-1),
  `DE2_<PAN|MS4|PSH|PS4|PM4|STP>_L<1B|1C|1D>_...` (GEOSAT-2), cross-checked
  with `Production/PRODUCT_TYPE` and `MISSION_INDEX`.
- **Product type** (Tables 2/3): GEOSAT-1 1R / 1T / 2T -> `L1_GEO_MS_` /
  `L1_ORT_MS_` / `L2_ORT_MS_`; GEOSAT-2 PAN `L1BORTRPAN` / `L1CORT_PAN`, MS4
  `L1BORTRMS_` / `L1CORT_MS_`, PSH (and PS4) `L1BORTRPSH` / `L1CORT_PSH` /
  `L1DORTEPSH`, bundle `L1BORTRBDL` / `L1CORT_BDL` / `L1DORTEBDL`, stereo
  `SYNSTERPAN` / `SYNSTERPSH`. Table 3 spells two of them `L1CRPC_PSH` and
  `L1DORT_PSH`; section 1.1's `L1CORT_PSH` / `L1DORTEPSH` are used (same
  pattern as the other types). PS3 (3-band pansharpened) has no type: fails.
- **Package name**: `DE1_` / `DE2_OPER_<type>_<start>_<stop>_0001` (cfg
  `METADATA_PLATFORM=DEIMOS` + `MISSION_INDEX`).
- **Levels**: processingLevel L1 (1R, 1T), L2 (2T), L1B / L1C / L1D, SYN
  (stereo); processedLevel code the native level (L1, L2T, L1B, L1C, L1D).
- **Orbit**: number mandatory: `*ORBIT_NUMBER` element or `*:ORB` quality
  parameter, else the `..._DE2_<orbit>_<id>` name part, else the cfg
  `METADATA_ORBIT` (0) with a WARNING (GEOSAT-1 names carry none). Direction
  from `GEOSAT:ORD` / `DEIMOS-IMAGING:ORD` / `SPACEMETRIC:HEADING`: mandatory
  for GEOSAT-2 (missing -> fail), left out for GEOSAT-1 when absent.
- **Optional values left out when absent**: cloudCover (`GEOSAT:CCP` /
  `DEIMOS-IMAGING:CCP`, negative = not computed), sun azimuth / elevation,
  `INCIDENCE_ANGLE`. referenceSystemIdentifier from `HORIZONTAL_CS_CODE`
  (else the WKT authority); missing on an ortho level (1T, 2T, 1C, 1D) -> fail.
- **Resolution**: `PIXEL_RESOLUTION_X`, else `THEORETICAL_RESOLUTION`, else
  the nominal value of Tables 2/3.
- **Wavelengths**: Table 16 rows by kind (MS3B 3 rows, PAN 1, MS4B / PSH 4);
  a bundle gets two entries (MS then PAN, both operationalMode `MS`), Table
  17's five rows split between them.
- **Manifest shapes** (tables over examples): lineage description `GEOSAT
  processor`, `source[0].sourceCitation.title` + `processedLevel.code`,
  output title the package name without extension, link titles `Native EO
  Product` / `Preview Image`. Overviews: `<ID>.PNG`, `<ID>_MS/_PAN.PNG`
  (bundle), `<ID>_1/_2.PNG` (stereo); from the quicklook, else from the
  GeoTIFF.
- **Not yet validated on a real product**: synthetic fixtures only, see
  `geosat_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`; also run end to end
  (`run_mission.py geosat`, convert + package) on synthetic GEOSAT-1, PAN and
  bundle deliveries.

## RADARSAT-2 specifics (`radarsat2_json`)

Per "EOPF-EOS SPECIALIZATION FOR RADARSAT-2 PRODUCTS" 1.0. Run with
`run_mission.py radarsat2`. Differences worth knowing, all in
`pylib/converters/radarsat2_json/`:

- **Entry file**: `product.xml` (cfg `[Search] FILES_NAMEPATTERN=^product$`,
  `FILES_EXTPATTERN=^\.xml$`) inside the MDA product folder
  `RS2_OK..._PK..._DK..._<beam>_<date>_<time>_<pols>_<type>/`; a ZIP of it in
  `INBOX/` is unpacked first. Every product has the same entry name, so the
  lineage citation (and the key the runner and packager use) is the entry
  file with its folder, `<product folder>/product.xml`:
  `common/spaces.find_native` returns the folder of the cited file and
  `run_mission.py` matches an entry by file name or by folder/file name.
- **Operational mode**: `sourceAttributes/beamModeMnemonic` folded on the
  spec's modes by `product_radarsat2.MODE_RULES`: Standard / Extended High-Low
  / Standard Quad-Pol -> `BS`; Fine / Ultra-Fine / Fine Quad-Pol -> `BSF`;
  Wide / Wide Standard Quad-Pol -> `BSW`; Wide Fine / Wide Ultra-Fine /
  Extra-Fine / Wide Fine Quad-Pol -> `BSWF`; Multi-Look Fine -> `ML`, Wide
  -> `MLW`; Spotlight -> `SL`; ScanSAR Narrow / Wide -> `SCN` / `SCW`. An
  unknown beam fails the conversion.
- **Product type**: `L<level>_<mode field><native type>`, 41 codes
  (`TYPECODE_MAP`): SLC / SGF / SGX level 1, SSG / SPG level 2; ScanSAR SCN /
  SCW (plain, `L1_SCN____`), SCF, SCS. `processingLevel` "1" / "2", lineage
  `processedLevel.code` "L1" / "L2". Polarisation mode S / D / Q from the
  number of channels, checked against Table 2 (ML / MLW / SL single only,
  ScanSAR no quad); channels in the schema's order (`"HH, HV"`).
- **Orbit number**: not in `product.xml`; the leading number of
  `orbitDataFile` (`13034_DEF.ORB`), else the `Orbit Number` line of a
  `*.prodReport`, else cfg `METADATA_ORBIT` (0) with a WARNING.
- **Resolution**: `product.xml` gives none; ground range =
  c / (2 rangeLookBandwidth sin(incidence)), azimuth = ground speed /
  azimuthLookBandwidth (state vector speed scaled to the ground);
  `resolution` the worse of the two. Incidence = mean of near / far range.
- **CRS**: UTM zone of an SSG / SPG map image (WGS84), else EPSG:4326.
  Footprint: the 4 corner tie points of the geolocation grid, CCW.
- **Manifest shapes** (tables over examples): wavelength `C`,
  `discreteWavelengths` `[0.0554658]` (Table 15; the example's 55.4558E-03
  is a typo); `source[0].sourceCitation.title` + `processedLevel.code`;
  `<bbvv>` = `0000` (Table 1 defaults); overview the native
  `BrowseImage.tif` as PNG.
- **Not yet validated on a real product**: synthetic fixtures only, see
  `radarsat2_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`; also run end to
  end (`run_mission.py radarsat2`, convert + package + move) on the four
  synthetic products.

## RapidEye specifics (`rapideye_json`)

Per "EOPF-EOS SPECIALIZATION FOR RAPIDEYE PRODUCTS" 1.01. Run with
`run_mission.py rapideye`; workspace `TDS/RAPIDEYE/`. Differences worth
knowing, all in `pylib/converters/rapideye_json/`:

- **Entry file**: the product metadata `<stem>_metadata.xml`
  (`re:EarthObservation`). The native product is every file named after the
  stem, so one delivery folder may hold several products.
- **Product type**: from the XML `eop:productType`, else the file name: `L1B`
  -> `L1BOPT_MS_` (5 bands, one `<stem>_band<n>.ntf` per band, the first is the
  measurements link, media type `application/octet-stream`), `L3A` ->
  `L3_ORT_MS_` (3 or 5 bands, `<stem>.tif`). Any other level is rejected.
- **Overview**: the native `<stem>_browse.tif`, else rendered from the
  multiband GeoTIFF. NITF images cannot be rendered, so an L1B product without
  its browse fails. Stored under `previews/overviews/`.
- **Manifest shapes chosen where the spec contradicts itself** (tables over
  the example, full list at the top of `json_emitter.py`): product type
  `L1BOPT_MS_`, not Table 2's `L1B_OPT_MS`; status `ACQUIRED`, not Table 5's
  `AQUIRED`; one lineage process step, processedLevel code `L1B`/`L3`;
  `acrossTrackIncidenceAngle` = native spacecraft view angle, the example's
  `incidenceAngle` is not written; `discreteWavelengths` band means (657.5 nm,
  the example says 657); a 3-band product carries the VIS range only.
  `cloudCover` and `referenceSystemIdentifier` only when available.
- **Not yet validated on a real product**: the specialization does not describe
  the native format, so its names and XML are written from memory of the
  RapidEye documentation; synthetic fixtures only, see
  `rapideye_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`, which lists what to
  check first. Also run end to end (`run_mission.py rapideye`, convert +
  package + move) on the three synthetic products.

## KOMPSAT-1 / KOMPSAT-2 specifics (`kompsat_json`)

Per "EOPF-EOS SPECIALIZATION FOR KOMPSAT PRODUCTS" 1.0. Run with
`run_mission.py kompsat`; workspace `TDS/KOMPSAT/`. Differences worth
knowing, all in `pylib/converters/kompsat_json/`:

- **Entry file**: the ASCII AUX metadata `<image stem>.txt` (`AUX_<NAME>
  <value>` lines, optional `BEGIN_`/`END_` groups). KOMPSAT-1: `EOC_*.txt`.
  KOMPSAT-2: only the PAN component metadata
  (`MSC_<yymmddhhmmss>_<orbit>_<path/row>PN<nn>_<1R|1G>.txt`); the MS
  component (mode `MS`, or `M1`..`M4` one image per band) goes in the same
  package. `_rpc` / `_readme` texts are not entries.
- **Native product**: KOMPSAT-2, every file of the scene (any mode token, same
  level) in the entry folder, or in the folder above when the bundle is split
  in sibling `PAN/` + `MS/` folders; KOMPSAT-1, the files named after the
  metadata stem. Layout kept under `measurements/`. The shared rules live in
  `kompsat_files.py` (no eoSip import), used by product class and packager.
- **Product type**: KOMPSAT-1 -> `L1BORT_PAN` (processing level `1B`, code
  `L1B`); KOMPSAT-2 level `1R` -> `L1_OPT_BDL`, `1G` -> `L1_GEO_BDL`
  (processing level `1`, codes `L1R` / `L1G`). Package names `KO1_` / `KO2_`,
  `<bbvv>` = `0000` (spec Table 1: version 00, counter from 00).
- **Bundle**: two `acquisitionParameters` entries, PAN then MS4B, each with its
  own times when its component has an AUX file. A KOMPSAT-2 entry without MS
  component is rejected.
- **Overview**: the native browse (`*_br|_browse|_ql.*`) as delivered, else
  rendered from the MS component (R, G, B), else the PAN image (grey). Stored
  under `previews/overviews/`.
- **Manifest shapes chosen where the spec contradicts itself** (tables over the
  examples, full list at the top of `json_emitter.py`): `id` without `.ZIP`;
  resolution from Table 2 (6.6 / 1 / 4 m), not the examples' 0.5;
  processingLevel `1B` for `L1BORT_PAN`; `wavelengths` key (Table 10 misspells
  it); lineage source `sourceCitation.title`; link titles of Tables 22/23.
  `referenceSystemIdentifier` always the EPSG:4326 URI (Table 17). Acquisition
  angles each written when available, at least one mandatory for KOMPSAT-1.
  `cloudCover` only when 0-100. Processing date falls back on the start of
  sensing (Table 18); orbit number on the file name.
- **Not yet validated on a real product**: the specialization does not describe
  the native format; synthetic fixtures only, see
  `kompsat_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`, which lists what to
  check first. Also run end to end (`run_mission.py kompsat`, convert +
  package + move, one bundle as `.zip`) on the three synthetic products.

## IRS-P5 (Cartosat-1) / IRS-P6 specifics (`cartosat_json`)

Per "EOPF-EOS Specialization for IRS-P5 (Cartosat-1) products" 1.0, applied
to IRS-P6 (ResourceSat-1 LISS-III) products as well. Run with
`run_mission.py cartosat`; workspace `TDS/CARTOSAT/`. Differences worth
knowing, all in `pylib/converters/cartosat_json/`:

- **Deliveries and entry files**, one entry per delivery (the runner unzips
  each INBOX zip; the whole delivery folder goes to `measurements/`, layout
  kept):
  - IRS-P5 ortho (Euro-Maps): `<delivery>_oid.txt` (entry), `_ql.tif` +
    `.tfw`, `EM_Ortho_Image_<n>/<...>_imagery.tif` + `_metadata.xml`. All the
    images of a delivery go in one package, one `acquisitionParameters`
    entry each.
  - IRS-P5 DSM (Euro-Maps 3D tile): `p5bproductformatter/em3d_<id>_<yyyymmdd>_<tile>_<layer>.tif`,
    layers `dsm` (entry), `acv`, `num`, `qc`, `src`, all five required.
  - IRS-P6 ortho: flat zip unpacked into `<zip stem>/`: `metadata.xml`
    (entry), `imagery.bil` + `.hdr` + `.blw`, `geolayer.bil`, `calib.dat`,
    `<scene>_ssd.txt`.
  Layouts and parsers live in `cartosat_files.py` (no eoSip import), used by
  product class and packager.
- **Product types**: IRS-P5 and IRS-P6 orthoimages -> `L3_ORT_PAN` (mode
  `PAN`), DSM tile -> `L3_DSM____` (mode `STER`); processing level `3`, code
  `L3`; package names `IR5_` / `IR6_`; platform `IRS-P5` / `IRS-P6`,
  instrument `PAN`. Resolution 2.5 (IRS-P5, Table 10) / 20 (IRS-P6 pixel
  size); wavelengths VNIR 500-850 nm (Table 14) / the LISS-III VIS, NIR and
  SWIR bands.
- **Where the values come from**:
  - IRS-P5 ortho: times and orbit from `DATASET_NAME` (orbit checked against
    `Orbit_no`); sun angles `Sun_azimuth` / `Sun_elevation`; processing date
    `DATASET_PRODUCTION_DATE` at `T00:00:00.000Z`; orbit direction from the
    local solar time (06-18 h = `DESCENDING`), the product has none;
    `Tilt_angle` not mapped (it does not say along or across track).
  - IRS-P6: times and orbit from `DATASET_NAME`, processing date from
    `DATASET_PRODUCTION_DATE`; sun angles, footprint (scene corners), orbit
    (cross-check) and orbit direction (satellite heading, 90-270 deg =
    `DESCENDING`) from the header record of the `_ssd.txt`.
  - DSM tile: the product has no sensing time, orbit number or direction.
    Begin = end = processing date = the em3d name date at `00:00:00`;
    orbitDirection `DESCENDING`; orbitNumber the cfg `METADATA_ORBIT` (`0`),
    with a WARNING in the log.
- **Footprint and CRS**: IRS-P5 from the GeoTIFF raster corners (several
  images: the rectangle around them), converted from EPSG:3035 by a built-in
  inverse LAEA (no GDAL / pyproj). The ortho GeoTIFFs carry a user-defined
  CRS with the EPSG:3035 parameters, accepted as 3035; any other CRS fails.
  IRS-P6 `PROJECTION` `CS` (no definition in the product) -> EPSG:3909
  (MGI 1901 / Balkans zone 7), checked against its eastings; the footprint
  is the ssd scene corners. `referenceSystemIdentifier` is the EPSG URI.
- **Package name counter**: the DSM tiles of one date share every name
  field. `<bbvv>` = `00` + a counter [01..99] from the registry
  `TDS/CARTOSAT/cartosat_names.json` (cfg `CARTOSAT_NAME_REGISTRY`),
  {lineage citation: package name}, for every product; a product converted
  again gets its name back. Keep that file with the outputs
  (`cartosat_json/name_registry.py`).
- **Lineage and links**: citation = the entry file name, for IRS-P6
  `<delivery folder>/metadata.xml` (every delivery has the same
  `metadata.xml`); description "EOPF-EOS Converter for IRS-P5" (Table 17)
  or "... for IRS-P6". Measurements link: the first orthoimage or the
  `_dsm.tif` (`image/tiff`), the IRS-P6 `metadata.xml` (`application/xml`).
  The spec readings are listed at the top of `json_emitter.py`.
- **Overview**: IRS-P5 ortho `_ql.tif` (else the first orthoimage), DSM the
  `_dsm.tif`, grey with a 2-98 % stretch; IRS-P6 `imagery.bil` in false
  colour NIR / red / green; no-data transparent.
- **Validated** end to end (`run_mission.py cartosat`) on the eight real TDS
  samples (one IRS-P5 ortho delivery, six DSM tiles, one IRS-P6 delivery);
  the tests use synthetic fixtures, see
  `cartosat_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`. The em3d name
  tokens and the `acv` / `num` / `qc` / `src` layers are not read.

## IKONOS-2 specifics (`ikonos_json`)

Per "EOPF-EOS SPECIALIZATION FOR IKONOS-2 PRODUCTS" 1.0. Run with
`run_mission.py ikonos`; workspace `TDS/IKONOS/`. Differences worth knowing,
all in `pylib/converters/ikonos_json/`:

- **Entry file**: the GeoEye product metadata `po_<order>_metadata.txt`
  (`=====` separated sections, `Key: Value` lines nested by indentation).
  The images are `po_<order>_<band>_<component>.tif`: `pan`, and the MS
  component as one 4-band `bgrn` / `msi` image or one image per band
  (`blu`, `grn`, `red`, `nir`); several tiles are allowed.
- **Native product**: every file of the entry folder tree (licence and world
  files included), only the `po_<order>_*` files when the folder holds other
  orders. Layout kept under `measurements/`. The shared rules live in
  `ikonos_files.py` (no eoSip import), used by product class and packager.
- **Product type**: only `L1_GEO_BDL` (Table 2): `Processing Level` must be
  `Standard Geometrically Corrected` and `Image Type` a PAN/MSI bundle;
  PAN and MS images are both required. Processing level `1`, code `L1`.
  Package names `IK2_OPER_L1_GEO_BDL_<start>_<stop>_0000`.
- **Bundle**: two `acquisitionParameters` entries, PAN (1 m) then MS4B (4 m),
  same times (`Acquisition Date/Time`, to the minute or the second), orbit and
  angles. `wavelengths` from Table 15 grouped as the table groups them (MS4B:
  VIS 450-530, VNIR 520-610 + 640-720, NIR 760-860 nm), not as the example.
- **Values the native metadata does not carry**: orbit number = cfg
  `METADATA_ORBIT` (0) with a WARNING; orbit direction from the local solar
  time of the pass (descending node at about 10:30); along / across track
  incidence angles = incidence (90 - `Nominal Collection Elevation`) split by
  the angle between `Nominal Collection Azimuth` and the ground track heading
  of the 98.1 deg orbit at the scene latitude. Sun angles as delivered. All
  four angles are mandatory (Table 12).
- **Other values**: `cloudCover` mandatory (`Percent Cloud Cover`, else the mean
  of `Percent Component Cloud Cover`); `processingDate` = `Creation Date`, else
  the start of sensing; `referenceSystemIdentifier` = EPSG of the UTM WGS84
  zone of the product, else EPSG:4326; footprint = the component corners, or
  the product MBR when the product has several tiles.
- **Overview**: the native browse (`*_ovr|_browse|_br.jpg`) as delivered, else
  rendered from the MS images (R, G, B, first tile).
- **Manifest shapes chosen where the spec contradicts itself**: listed at the
  top of `json_emitter.py` (productType `L1_GEO_BDL`, not the example's
  `OAT_GTC_1P`; preview type `image/png`; link titles as for the other
  missions; lineage source `sourceCitation.title`).
- **Not yet validated on a real product**: the specialization does not describe
  the native format; synthetic fixtures only, see
  `ikonos_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`, which lists what to
  check first. Also run end to end (`run_mission.py ikonos`, convert +
  package + move, one product as `.zip`) on the two synthetic products.

## ALOS-1 Optical (PRISM) specifics (`alos1_json`)

Per "EOPF-EOS Specialization for ALOS-1 Optical products" 1.0 (draft
v1.0C, tracked changes accepted). Run with `run_mission.py alos1`;
workspace `TDS/ALOS1/`. Two native layouts, two entry files, all in
`pylib/converters/alos1_json/` (layouts and parsers in `alos1_files.py`, no
eoSip import):

- **PRISM Level 0 Stripline** (`product_alos1.py`): ESA ADEN archive folder
  of one JAXA downlink segment (`AL1_OESR_PSM_OB<n>_0P_...`). Entry: the
  scene inventory `IVPSM<...>.CSV` (one row per scene and view, 70 columns,
  the columns read are listed in `alos1_files.py`). Next to it: the PRISM
  channel status files `AL_PSM_<n>_..._STRP` (`KEY=VALUE;`), their data files
  `..._<nnnn>.<nnn>`, telemetry, the delivery list `FRFTP*`, thumbnails
  `TN*.jpg`. Every data file the STRP files list must be there at its size,
  every file of the FRFTP list must be there.
  - Product type `L0_MD1_PAN` / `L0_MD2_PAN` (native OB1 / OB2), processing
    level `0`, code `L0`.
  - Geometry `MultiPolygon`, one polygon per inventory row (scene and
    view); acquisitionParameters = 1 + N (Tables 11, 12): entry 0 the strip
    (first scene start, last scene stop, station `HEOC` -> `HAJ`, mode
    `PAN`, 2.5 m, VNIR 520-770 nm, the sun angles of the middle scene),
    then one reduced entry per scene in inventory order (polygon i = entry
    i + 1). Processing date = STRP `GENERATION_DATE`.
  - Overview: `.JPG` (Table 25, L0), the nadir-view thumbnails stacked in
    time order (a scene without one = a black band).
  - Quality: the inventory CSV, copied to `quality/` (`text/csv`).
  - Measurements link: first data file of the lowest PRISM channel,
    `application/octet-stream`.
- **PRISM Level 1B scene** (`product_alos1_scene.py`): ESA archive package
  `<P>.ZIP` (`AL1_OESR_PSM_OB<n>_11_...`), unpacked by the runner. Entry:
  the archive metadata `<P>.MD.XML` (OGC EOP 2.1); next to it `<P>.QR.PDF` /
  `.QR.XML` (quality reports), `<P>.SI.XML`, one browse PNG per view, and
  `<P>/<scene id>/` the CEOS product of each view.
  - Product type `L1BMD1_PAN` / `L1BMD2_PAN` (archive `PSM_OB1_11` /
    `PSM_OB2_11`), processing level `1B`, code `L1B`.
  - Geometry `Polygon` (archive footprint); one acquisitionParameters entry
    with station (mandatory), the archive angles (sun, across-track
    incidence); qualityInformation.qualityDegradation from the archive
    (left out when absent).
  - Lineage: converter step, then the Level 1B processing step before the
    ESA repackaging (archive processor / version / centre / date; source =
    the Level 0 product listed as auxiliary file).
  - Overview: the nadir browse as `.PNG`; quality: QR.PDF + QR.XML copied to
    `quality/`; measurements link: the VOL file of the nadir view.
- **Common**: native product name (lineage citation) = the product folder
  name (the ESA archive name); `measurements/` = the whole product folder,
  layout kept; no `referenceSystemIdentifier` (raw / not geocoded products).
  The spec readings are listed at the top of `json_emitter.py`.
- **Validated**: the Level 1B path end to end (`run_mission.py alos1`,
  unzip + convert + package + move) on one real package
  (`AL1_OESR_PSM_OB2_11_20090619T071437_..._0001`); the Level 0 path
  (extraction, manifest, overview) on one real product
  (`AL1_OESR_PSM_OB2_0P_20070911T063033_..._0002`, 1155 files, 20.6 GB),
  packaging on synthetic fixtures only. Tests use synthetic fixtures, see
  `alos1_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`.
- **Not supported yet** (no native sample): AVNIR-2 (`L0_OPT_MS_`,
  `L1BRPC_MS_`, `L1CGEO_MS_`) and `L1CMD1_PAN`: the conversion fails with the
  product type in the error.

## ALOS-1 PALSAR specifics (`alos1sar_json`)

Per "EOPF-EOS Specialization for ALOS-1 PALSAR products" 1.0 (draft v1.0C).
Run with `run_mission.py alos1sar` (workspace `TDS/ALOS1SAR/`). A separate
converter from `alos1_json` (Optical): other spec, other entry pattern; both
name their packages `AL1_...`.

- **Entry**: the ESA archive package `<P>.ZIP`, unpacked by the runner;
  entry file `<P>.MD.XML` (OGC EOP 2.1 `sar:EarthObservation`), next to
  `<P>.SI.XML`, the browse `<P>.BI.PNG` and the CEOS product `<P>.CEOS/`
  (VOL, LED, IMG-<pol>, TRL). <P> = `AL1_<class>_<mode>_<kind>_<level>P_...`.
- **Product type** (Table 2) from the archive product type: mode FBS / FBD ->
  `BXF`, PLR -> `PLR`, WB1 / WB2 -> `SC`; `RAW_0P` -> Level 0 scene
  (`L0_BXF____`, ...), `SLC_1P` / `GEC_1P` / `GRD_1P` -> `L1_<mode>_SLC|GEC|GRD`;
  `GDH_1P` (the ESA archive name of the ground range detected product) -> `GRD`.
  Stripline products (`L0_<mode>_STL`, MultiPolygon) are not supported: the
  ESA archive delivers scenes. The raw downlink package `AL1_OESR_<mode>_DWL_0P`
  (a whole pass, no scene, browse or CEOS product) is rejected as an unsupported
  Level 0 product type and goes to FAILEDSPACE.
- **Values**: polarisation from the archive metadata (else from the IMG file
  names), checked against Table 2; station mapped to the Table 12 code (HA ->
  `HAJ`, unknown codes written as is); incidence angle = archive across track
  incidence; antennaLookDirection `RIGHT`; resolutions left out (optional, not
  in the archive); `referenceSystemIdentifier` = EPSG:4326 (mandatory in
  Table 17, the archive gives no product CRS); lineage = converter step +
  archive processing step (processor / version / centre / date).
- **Package**: `measurements/` = the whole package folder (href = the CEOS
  VOL file, `application/octet-stream`); overview = the browse PNG.
- **Validated**: end to end on the 13 real scene packages of the TDS (orbits
  1438, 1712, 2032, 3125), one manifest per product type of Table 2 except the
  Stripline ones. Tests use a
  synthetic fixture, see `alos1sar_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`.

## Seasat specifics (`seasat_json`)

Per "EOPF-EOS Specialization for Seasat products" 1.01 (draft, 09/12/2026). Run
with `run_mission.py seasat` (workspace `TDS/SEASAT/`).

- **Entry**: the ESA archive package `<P>.ZIP`, unpacked by the runner;
  entry file `<P>.MD.XML`, next to `<P>.QR.XML`, `<P>.BI.PNG` / `.BI.XML`,
  `<P>.SI.XML` and the product `<P>.TAR` (GEC: the GeoTIFF `<P>.GTIF`).
- **Product type** (Table 2): `SEA_RAW_0P` -> `L0_IM_____`, `SEA_PRI_1P` ->
  `L1_IM__PRI`, `SEA_SLC_1P` -> `L1_IM__SLC`, `SEA_GEC_1P` -> `L1_IM__GEC`;
  processingLevel `0` / `1` (Table 16, schema enum); lineage processedLevel
  code `L0` / `L1` (Table 17).
- **Values**: Table 10 fixed values checked against the archive metadata;
  incidence angle = quality report mid range (else min / max mean);
  `referenceSystemIdentifier` = EPSG URI of the GeoTIFF ProjectedCSTypeGeoKey,
  mandatory for GEC (missing = error); rangeResolution / azimuthResolution =
  nominal 25 m (mandatory, not in the archive: to confirm).
- **Package**: the TAR is expanded into `measurements/` in place of itself
  (spec section 3: native product uncompressed), streamed, no temp copy;
  href = the GeoTIFF, `image/tiff`; overview = the browse PNG, title
  `Previews Image` (Table 21).
- **Validated**: end to end on
  `SE1_OPER_SEA_GEC_1P_19780902T075937_..._B40A` (0.23 GB, EPSG:32630).
  Tests use a synthetic fixture, see
  `seasat_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`.

## Landsat 1-7 specifics (`landsat_json`)

"EOPF-EOS Specialization for LANDSAT 1-7 Products" 1.0 (v1.0C), Landsat 1-5
and 7 (MSS, TM, RBV, ETM+). Run with `run_mission.py landsat` (workspace
`TDS/LANDSAT/`). Landsat 8-9: `landsat8_json`, below.

- **Entry**: the ESA archive package `<P>.ZIP`, unpacked by the runner;
  entry file the archive metadata report `<P>.MTR.XML`, next to the USGS
  product folder `<P>.TIFF/` (band GeoTIFFs, `<scene>_MTL.txt`), the browses
  `<P>.BP.PNG` / `<P>.JPG` / `<P>.QA.PNG` and the quality report
  `<P>.QR.XML` / `<P>.QR.PDF`.
- **Product type**: from the archive product type `<instr>_<kind>_<level>P`
  (kind `GEO` -> `L1_GEO_*`, `GTC` -> `L1_ORT_*`, else the MTL `DATA_TYPE`:
  L1G / L1GS / L1GT -> GEO, L1T / L1TP -> ORT). MSS / TM: `L0_____MS_`,
  `L1_GEO_MS_`, `L1_ORT_MS_`; RBV: `L1_OPT_PAN`; ETM+: `L0_____MSP`,
  `L1_GEO_MSP`, `L1_ORT_MSP`. Package name
  `L0<n>_OPER_<type>_<start>_<stop>_0000`.
- **Values**: times, orbit, footprint, sun angles, acquisition type from
  the archive report; station, grid cell size (resolution), processing
  date, cloud cover from the MTL; `referenceSystemIdentifier` = EPSG of the
  first band GeoTIFF (else MTL UTM zone), mandatory except Level 0;
  operational mode MS4B (MSS), MS7B (TM), PAN (RBV), MS (ETM+);
  wavelengths grouped per spectral range as the spec examples.
- **Package**: the whole native package in `measurements/` (href = first
  band GeoTIFF of the MTL, `image/tiff`); previews `<id>_BID.PNG`,
  `<id>_BIF.JPG`, `<id>_BIQ.PNG` in `previews/overviews/`; the quality
  report again in `quality/` (`application/xml`, `application/pdf`: the
  package has no CSV). A package without quality report fails.
- **Validated**: end to end on
  `LS02_RFUI_MSS_GEO_1P_19780522T063948_..._CF26` (0.09 GB, EPSG:32638) and
  `LS07_RFUI_ETM_GTC_1P_19990711T081637_..._8783` (0.83 GB, EPSG:32637).
  Tests use synthetic fixtures, see
  `landsat_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`.

## Landsat 8 specifics (`landsat8_json`)

"EOPF-EOS Specialization for LANDSAT 8 Products" 1.0 (v1.0C), Landsat 8 and
9 (OLI, TIRS). Run with `run_mission.py landsat8` (workspace
`TDS/LANDSAT8/`).

- **Entry**: the USGS Collection 2 product `<ID>.tar` (e.g.
  `LC08_L2SR_208039_20190329_20201016_02_T2.tar`), unpacked by the runner
  into `<ID>/` (`.tar` is a staged archive suffix, `common/spaces.py`);
  entry file `<ID>_MTL.txt`. No ESA archive report.
- **Product type**: from the MTL `PROCESSING_LEVEL`: L1GT / L1GS ->
  `L1_GEO_MSP`, L1TP -> `L1_ORT_MSP`, L2SP / L2SR -> `L2_SP__MSP`. Package
  name `L0<8|9>_OPER_<type>_<t>_<t>_0000`.
- **Values**: begin = end = `DATE_ACQUIRED` + `SCENE_CENTER_TIME` (the
  product has no start / stop); `orbitNumber` = `WRS_PATH` (no absolute
  orbit in the product; agreed reading); `orbitDirection` from the
  `<ID>_ANG.txt` ephemeris (ECEF Z decreasing = DESCENDING), else the WRS-2
  row (1-122 descending); acquisitionType `NOMINAL`; station
  `STATION_ID` only when in the allowed list (USGS `LGN` is not: left
  out); sun angles, cloud cover, grid cell size, `DATE_PRODUCT_GENERATED`
  from the MTL; footprint from the STAC item `<ID>_SR_stac.json`, else the
  MTL corners; `referenceSystemIdentifier` = EPSG of the first band
  GeoTIFF (else MTL UTM zone). One acquisitionInformation entry per
  instrument of `SENSOR_ID` (OLI_TIRS: OLI MS + TIRS MS2B).
- **Package**: the whole product in `measurements/` (href = first band
  GeoTIFF of the MTL); one preview `<id>_BID.JPG` from
  `<ID>_thumb_large.jpeg` (no thermal / quality browse in the product); no
  quality link (no quality report).
- **Validated**: end to end on
  `LC08_L2SR_208039_20190329_20201016_02_T2` (0.7 GB, EPSG:32628). Level 1
  and Landsat 9 on fixtures only. Tests use a synthetic fixture, see
  `landsat8_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`.

## ALOS-2 specifics (`alos2_json`)

"EOPF-EOS Specialization for ALOS-2 Radar products" 1.0 (draft v1.0C),
ALOS-2 PALSAR-2. Run with `run_mission.py alos2` (workspace `TDS/ALOS2/`).

- **Entry**: the JAXA delivery folder `<order>_<nnnnnn>_<scene id>/` (or its
  ZIP), entry file `summary.txt`; next to it `IMG-<pol>-*.tif` (GeoTIFF; a
  CEOS delivery has `IMG-<pol>-*` and `VOL-*`), `BRS-<pol>-*.jpg`,
  `LUT-<pol>-*.txt`, `*.kml`. The product checks `Lbi_Satellite="ALOS2"`.
- **Product type**: from the JAXA product id `<mode><pol><look><level>...`
  (e.g. `FBDR1.5GPD`): mode SB -> `SL`, UB -> `SMF`, HB -> `SM`, FB ->
  `SMW`, WB / VB -> `SC`, WW -> `SCW`; level 1.1 -> `L1_*_SLC`, 1.5 ->
  `L1_*_GRD`, 2.1 -> `L2_SC__GTC`, 3.1 -> `L3_*____`; only the eleven
  product types of the specialization are accepted. processingLevel = first
  digit; processedLevel code `L1.1` / `L1.5` / `L2.1` / `L3.1`. Package name
  `AL2_OPER_<type>_<start>_<stop>_0000`.
- **Values**: times (scene start / end), footprint (image scene corners),
  processing date (`Odi_SiteDateTime`) from `summary.txt`; orbitNumber from
  the scene id (`ALOS2<orbit:5><frame:4>`); look direction, polarisation
  mode and orbit direction from the product id; polarisation channels from
  the `IMG-<pol>-*` files; resolution / range / azimuth resolution = Table 3
  nominal values (ScanSAR nominal: 100 m WB, 60 m VB); incidenceAngle
  derived from `Img_OffNadirAngle` (sin i = (R + h) / R sin off-nadir,
  R 6371 km, h 628 km: 39.7 -> 44.57; agreed reading, the product has no
  incidence angle); wavelengths L, [0.2384035];
  `referenceSystemIdentifier` = EPSG projected CRS of the image GeoTIFF,
  else EPSG:4326 (JAXA polar stereographic / slant range have no EPSG
  code; agreed reading).
- **Package**: the whole delivery folder in `measurements/` (href = first
  image GeoTIFF, `IMG-HH-*` first, `image/tiff`; CEOS: the `VOL-*` file,
  `application/octet-stream`); preview `<id>.PNG` from the first browse,
  title "Product browse"; one lineage step (Table 18).
- **Validated**: end to end on `0000324259_001001_ALOS2269782120-190522`
  (FBDR1.5GPD, 0.65 GB). Tests use a synthetic fixture, see
  `alos2_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`.

## SPOT-1 to SPOT-7 specifics (`spot_json`)

Per "EOPF-EOS Specialization for SPOT products" 1.02, one converter for
SPOT-1 to SPOT-7. Run with `run_mission.py spot`; workspace `TDS/SPOT/`.
Differences worth knowing, all in `pylib/converters/spot_json/`:

- **Entry file**: the delivery `.ZIP` itself, dropped in INBOX and read as it
  is (cfg `FILES_EXTPATTERN` `.zip`, not unpacked by `run_mission`). A ZIP
  whose only file is itself an archive (an inner ZIP of any name, a `.tgz` /
  `.tar.gz`) is a wrapper: its content is the native product
  (`spot_files.py`, no eoSip import, shared by product class and packager).
  Exactly one delivery format must be recognised:
  - SPOT Scene DIMAP 1.1 (`scene01/metadata.dim`, METADATA_PROFILE
    `SPOTSCENE_1A` / `1B` / `2A`), SPOT-1 to 5;
  - SPOTView (one `METADATA.DIM` per map tile), SPOT-4 / 5;
  - Take5 XML (`HEADER/LEVEL` `N1_TUILE` / `N2A`), SPOT-4 / 5;
  - European orthoimage 2O (`metadata.xml` + the `metadata.dim` of its
    source scene + `imagery.bil`), SPOT-4 / 5;
  - DIMAP v2 (`DIM_SPOT6_*` / `DIM_SPOT7_*` per component, `STRIP_DS_*`
    lineage documents), SPOT-6 / 7.
- **Product type** (Tables 2 / 3), from mission, level and kind. SPOT-1 to
  5: `L1APRI_` / `L1BGEO_` / `L2APRO_` / `L3_ORT_` + `PAN` / `MS_` / `PSH`,
  and `L1CORT_MS_` (Take5 `N1_TUILE`, SPOT-4 / 5 only); SPOTView and 2O are
  level 3, Take5 `N2A` is `L2APRO_MS_`. SPOT-6 / 7: `L1APRI_` / `L2_PRO_` /
  `L3_ORT_` by DATASET_TYPE (SENSOR / PROJECTED / ORTHO) + `PAN` / `MS_` /
  `PSH` (PMS) / `BDL` (P + MS of one strip), only the combinations of
  Table 3.
- **Stereo** (SPOT-6 / 7): 2 or 3 strips of the same area (overlapping
  footprints) of the same level and CRS, all P + MS bundles (Table 3) or
  all one pansharpened (PMS) image -> `L1ASTERBDL` / `L2_STERBDL` /
  `L3_STR_BDL`. Strips of different areas, more than 3 strips, stereo of
  single PAN or MS images and strips mixing the two forms fail.
- **Components**: one `acquisitionParameters` entry, one measurements link
  and one overview per component, each entry with its own times, angles,
  resolution and orbit. Bundle: PAN then MS (Table 3 operational mode
  order). Stereo: strips by acquisition time, PAN then MS in each. The first
  component gives the lineage citation, footprint, cloud cover and
  processing date; for stereo the footprint is the convex hull of the strip
  footprints and the cloud cover the largest MS or pansharpened value.
- **Package name counter**: `<bbvv>` = `00` + a counter from `00`. Two
  deliveries building the same name (the same scene delivered twice, e.g.
  flat and in its Take5 `.tar.gz`) get `00`, `01`, ... in processing order.
  Registry `TDS/SPOT/spot_names.json` (cfg `SPOT_NAME_REGISTRY`), {delivery
  ZIP name: package name}: a delivery converted again gets its name back; a
  delivery whose metadata now builds another name fails ("its metadata
  changed": rename its registry entry). Keep the file with the outputs.
- **Lineage citation**: `<delivery ZIP name>/<metadata document path>`; the
  packager and the runner find the delivery ZIP by that name
  (`common.spaces.find_native_archive`).
- **Values**: times from SCENE_CENTER_TIME (Scene, begin = end),
  IMAGING_DATE / IMAGING_TIME (SPOTView), DATE_PDV (Take5), the earliest /
  latest located TIME (DIMAP v2). Resolution: XDIM (2A, SPOTView), the
  nominal value per mission and SENSOR_CODE (1A / 1B), XCELLRES (2O),
  RESOLUTION (Take5), RESAMPLING_SPACING (DIMAP v2). Orbit: number from
  REVOLUTION_NUMBER (Scene, no direction), number and direction from
  STRIP_DS (DIMAP v2). Angles each written when present: Scene
  INCIDENCE_ANGLE as across-track incidence, DIMAP v2 centre along /
  across-track incidence, Take5 sun angles only (elevation 90 - THETA_S).
  `referenceSystemIdentifier` only for a geo-referenced product (EPSG code,
  `UTM<zone><N|S>`, 2O `European` -> EPSG:3035). `cloudCover` only when
  delivered (DIMAP v2).
- **Overviews**: the native quicklook (SPOTView tiles joined west to east;
  Take5 `N2A` the `ORTHO_SURF_CORR_PENTE` one), else built from the image
  (Take5 tile without quicklook, 2O BIL image). Names `<ID>.PNG`,
  `<ID>_PAN.PNG` + `<ID>_MS.PNG` (bundle), `<ID>_<n>_PAN.PNG` +
  `<ID>_<n>_MS.PNG` (stereo strip n), `<ID>_<n>.PNG` (pansharpened stereo
  strip n).
- **Manifest shapes**: the section 1-5 tables; the section 6 JSON examples
  contain errors and are not followed where they differ. Full list at the
  top of `json_emitter.py`. Edition `1.02`.
- **Validated** end to end (`run_mission.py spot`) on 57 real deliveries
  (SPOT-1 to 7: Scene 1A / 1B / 2A flat and wrapped, SPOTView, Take5
  `N1_TUILE` / `N2A`, 2O, DIMAP v2 single, bundle, stereo, tri-stereo and
  pansharpened stereo). The tests use synthetic fixtures, see
  `spot_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`.
