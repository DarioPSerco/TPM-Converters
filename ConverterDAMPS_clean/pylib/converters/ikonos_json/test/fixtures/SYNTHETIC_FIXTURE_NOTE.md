# IKONOS test fixtures

`synthetic_ik/` holds two SYNTHETIC native IKONOS-2 products, written by
`make_synthetic_ik.py` (re-runnable, needs `tifffile` and `pillow`). Each
product is the GeoEye product metadata `po_<order>_metadata.txt` and tiny
rasters instead of the real ones, so the whole extraction -> manifest ->
overview -> package pipeline runs in a test.

| folder | order | layout | proves |
|---|---|---|---|
| `ik_bundle/` | `2023010112` | untiled: `pan` image + one 4-band `bgrn` image, world file, `license.txt` | `L1_GEO_BDL`; the footprint of the specialization's example manifest (single component corners); acquisition time with seconds; source image cloud cover; UTM 19S -> EPSG:32719; incidence angles split along / across the track; overview rendered from the `bgrn` image; non-`po_` files packaged |
| `ik_tiled/` | `1999123` | two tiles (`0000000`, `0010000`), one image per MS band (`blu`/`grn`/`red`/`nir`), native `_ovr.jpg` browse | footprint from the product MBR (several components); acquisition time to the minute; cloud cover = mean of the component values; geographic projection -> EPSG:4326; overview from the native browse |

Real-product provenance: NONE. No real IKONOS product has been converted
yet, and the specialization does not describe the native format. The layout,
the file names and the metadata keys are written from memory of the GeoEye /
Space Imaging "Geo" product delivery. They have to be checked against a real
delivery. In particular:

- the entry name `po_<order>_metadata.txt` and the image names
  `po_<order>_<band>_<component>.tif`, band tokens `pan`, `bgrn` / `msi`,
  `blu` / `grn` / `red` / `nir`;
- the metadata layout: `=====` separators, a section title line after each,
  `Key: Value` lines nested by indentation, coordinate blocks of
  `Latitude: <value> degrees` / `Longitude: <value> degrees` lines;
- the keys read: `Sensor`, `Processing Level` (`Standard Geometrically
  Corrected`), `Image Type` (`PAN/MSI`), `Acquisition Date/Time`
  (`YYYY-MM-DD hh:mm[:ss.f] GMT`), `Creation Date` (`MM/DD/YY`), `Sun Angle
  Azimuth` / `Elevation`, `Nominal Collection Azimuth` / `Elevation`,
  `Percent Cloud Cover` or `Percent Component Cloud Cover`, `Map Projection`,
  `Zone Number`, `Hemisphere`, `Datum`, `Component Geographic Corner
  Coordinates`, `Product MBR Geographic Coordinates`;
- the MS band order of a 4-band image (read as B, G, R, NIR), used for the
  overview only;
- the browse name (`*_ovr.jpg` / `*_browse.jpg`): when none is found the
  overview is rendered from the MS images.

Values the native metadata does not carry (see `product_ikonos.py`):

- orbit number: the cfg `METADATA_ORBIT` (0), with a WARNING;
- orbit direction: from the local solar time of the pass (descending node at
  about 10:30, so a daylight pass is DESCENDING);
- along / across track incidence angles: the incidence angle
  (90 - nominal collection elevation) split by the angle between the
  collection azimuth and the ground track heading of the 98.1 deg orbit at
  the scene latitude.
