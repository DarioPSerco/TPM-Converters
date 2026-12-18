# Landsat synthetic fixtures

`synthetic_ls/` holds two SYNTHETIC ESA archive packages (Landsat 1-7; Landsat 8: see
`landsat8_json/test/fixtures/SYNTHETIC_FIXTURE_NOTE.md`). `<P>` is
shortened in each of them to keep the fixture paths under 260 characters.

- `LS02_RFUI_MSS_GEO_1P_19780522T063948/`: copy of the reference package
  `LS02_RFUI_MSS_GEO_1P_19780522T063948_19780522T064018_016954_0183_0027_CF26`
  (Landsat-2 MSS, L1G, UTM 38N, 0.09 GB). `<P>.MTR.XML` and the MTL file are
  copied as they are.
- `LS07_RFUI_ETM_GTC_1P_19990711T081637/`: copy of the reference package
  `LS07_RFUI_ETM_GTC_1P_19990711T081637_19990711T081705_001263_0177_0024_8783`
  (Landsat-7 ETM+, L1T, UTM 37N, 0.83 GB). `<P>.MTR.XML`, the MTL and GCP
  files are copied as they are.

`make_synthetic_ls.py` writes the binary parts: 16 x 16 GeoTIFF bands with
the GeoKeys of the reference products, small grey browses (`.BP.PNG`,
`.JPG`, `.QA.PNG`) and stub quality reports (`.QR.XML`, `.QR.PDF`).

The two reference packages were converted end to end with
`run_mission.py landsat`; their manifests are
`TDS/template/L02-template.json` and `TDS/template/L07-template.json`.
