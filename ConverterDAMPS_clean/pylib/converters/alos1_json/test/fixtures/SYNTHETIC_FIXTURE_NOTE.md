# ALOS-1 synthetic fixtures

Both products under `synthetic_al1/` are SYNTHETIC, written by
`make_synthetic_al1.py` (run it again after changing it). Their layout and
values are modelled on two real ESA archive products:

- Level 0 Stripline:
  `AL1_OESR_PSM_OB2_0P_20070911T063033_20070911T064558_008682_0212_0002`
  (PRISM OB2, orbit 8682, HEOC, 1155 files, 20.6 GB).
- Level 1B scene:
  `AL1_OESR_PSM_OB2_11_20090619T071437_20090619T071442_018120_0223_3365_0001`
  (PRISM OB2, orbit 18120, nadir + backward view, 0.8 GB).

## Level 0 (`AL1_OESR_PSM_OB2_0P_..._0001/`)

- `IVPSMHEOC20071114001.CSV`: 6 inventory rows, 3 frames x 2 views (nadir
  `W`, backward `B`), 70 columns. The columns read and their meaning are in
  `alos1_files.py` (INVENTORY_COLUMNS ...). The meaning was read off the
  reference product, not from a format document (the ALOS Level 0 format
  description, RD-04 of the spec, was not available):
  - 27 orbit, 28 direction `A` / `D`: constant over the product, match the
    product name.
  - 29 / 30 sun elevation / azimuth: 16 / 204 deg at 78 N 103 E at 13:20
    local solar time (afternoon, sun low and south-west), 62 / 143 deg at
    28 N 60 E at 10:45 (morning, south-east): consistent with the solar
    geometry of September.
  - 31 / 32 scene start / stop (2.556 s apart).
  - 35..42 corners as (lat, lon): upper left, upper right, lower left, lower
    right. Checked on the distances: UL-UR about 70 km (the nadir swath),
    UL-LL about 35 km (the frame step); the ring UL, UR, LR, LL is convex.
  - 63 thumbnail file name, empty for the scenes the archive has no
    browse for (flag column 59 `N`).
- The last nadir scene has no thumbnail: the overview drops it.
- Two PRISM channels (33, 34), two data files each, sizes as in their STRP
  files; one telemetry channel; FRFTP list of every file except the
  thumbnails (as in the reference product).

## Level 1B scene (`AL1_OESR_PSM_OB2_11_20090619T071437/`)

- `<P>` is shortened (the full archive name appears twice in the CEOS
  paths and passes 260 characters on Windows).
- `<P>.MD.XML`: the reference archive metadata, trimmed to the elements
  read (times, platform / instrument, orbit, angles, footprint, product
  type, station, quality degradation, processing information).
- `<P>.QR.PDF` / `.QR.XML` / `.SI.XML`: placeholders.
- Browses: nadir `_BID_0223_3365_W.PNG` (40x60) and backward
  `_BI_0223_3420_B.PNG`.
- CEOS products of the two views: VOL, LED, TRL, SUP, IMG-nn, workreport,
  a few bytes each.

## To check on the next real products

- Level 0 OB1 products (three views): the view letters of the inventory and
  the thumbnails (`N`, `F`, `B` expected).
- Level 0 products from other stations: the inventory centre code (column
  10) and its acquisitionStation mapping (Table 11).
- A Level 0 product delivered as the ESA archive ZIP: whether it also holds
  `<P>.MD.XML` / QR files around the folder. The Level 0 entry is the
  inventory CSV; such wrapper files would end up outside the product folder
  and not be packaged.
- Level 1B OB1 products, and L1C (`L1CMD1_PAN`): archive product type code.
