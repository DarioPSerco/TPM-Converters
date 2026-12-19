# ALOS-2 synthetic fixture

`synthetic_al2/0000324259_001001_ALOS2269782120-190522/` is a SYNTHETIC
copy of the reference JAXA delivery folder
`0000324259_001001_ALOS2269782120-190522` (ALOS-2 PALSAR-2, product id
`FBDR1.5GPD`: Fine mode dual polarisation HH/HV, right looking, Level 1.5
geo-coded, polar stereographic, descending; orbit 26978, frame 2120;
0.65 GB).

Copied as they are from the reference product: `summary.txt` (the
conversion entry) and `ALOS2269782120-190522_FBDR1.5GPD.kml`. The two
`LUT-<pol>-*.txt` calibration tables are cut to their first 3 lines.

`make_synthetic_al2.py` writes the binary parts: 16 x 16 GeoTIFF images
`IMG-HH-*.tif` / `IMG-HV-*.tif` with the GeoKeys of the reference product
(JAXA user defined polar stereographic, no EPSG projected CRS) and small
browses `BRS-HH-*.jpg` / `BRS-HV-*.jpg`.

The reference product was converted end to end with `run_mission.py alos2`;
its manifest is `TDS/template/AL2-template.json`.
