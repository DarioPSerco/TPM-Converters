# Landsat 8 synthetic fixture

`synthetic_ls8/LC08_L2SR_208039_20190329_20201016_02_T2/` is a SYNTHETIC
copy of the reference product `LC08_L2SR_208039_20190329_20201016_02_T2.tar`
(USGS Collection 2, Landsat 8 OLI/TIRS, Level 2 Surface Reflectance,
WRS-2 path 208 row 39, UTM 28N, 0.7 GB).

Copied as they are from the reference product:

- `<ID>_MTL.txt` (the conversion entry);
- `<ID>_SR_stac.json` (the data footprint);
- `<ID>_ANG.txt`, first 71 lines only (header, projection and ephemeris;
  the RPC groups are cut).

`make_synthetic_ls8.py` writes the binary parts: one 16 x 16 GeoTIFF band
`<ID>_SR_B1.TIF` with the GeoKeys of the reference product (EPSG:32628) and
a small reduced resolution browse `<ID>_thumb_large.jpeg`. The other bands,
the QA bands, `<ID>_MTL.xml` / `<ID>_MTL.json` and the thumbnail of the
reference product are left out.

The reference product was converted end to end with
`run_mission.py landsat8`; its manifest is `TDS/template/L08-template.json`.
