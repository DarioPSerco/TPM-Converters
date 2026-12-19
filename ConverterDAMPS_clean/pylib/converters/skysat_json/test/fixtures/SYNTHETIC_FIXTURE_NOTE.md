# SkySat test fixtures

`synthetic_ssc/` holds five SYNTHETIC native SkySat items, written by
`make_synthetic_ssc.py` (re-runnable, needs `tifffile`). Each item is the Planet
item metadata `<id>_metadata.json` and 16x12 GeoTIFF rasters instead of the
real ones (the ortho ones carry GeoKeys with their EPSG code), so the whole
extraction -> manifest -> overview -> package pipeline runs in a test. Planet
ships no asset XML for SkySat.

| item | layout | assets | product type | proves |
|---|---|---|---|---|
| `20180428_125611_ssc3d2_0017` | Orders API, flat `order_5f3a/SkySatScene/` | `_pansharpened.tif`, `_visual.tif` | `SYNORT_BDL`, 2 components (MS, MS) | values of the specialization's example manifest (footprint, sun angles, incidence 0.7, cloud 56); visual overview; EPSG from the GeoKeys; item files picked by prefix out of a shared folder |
| `20190612_101530_ssc7d3_0042` | same folder as above | `_panchromatic_dn.tif` | `SYNORT_BDL`, PAN | `cloud_percent`, grey overview of a 1-band image |
| `20160501_144606_ssc1d1_0005` | legacy Data API, one sub-folder per asset | `_basic_panchromatic_dn.tif`, `_basic_analytic_dn.tif` | `SYNORT_BDL`, 2 components (MS4B, PAN) | basic images, no CRS and no cloud cover (both left out), `gsd` as resolution, clockwise footprint turned counter-clockwise |
| `20160501_144606_ssc1d1_0006` | one folder | `_basic_l1a_panchromatic_dn.tif` | `SYNORT_BDL`, PAN | basic L1A image (incidence 35.1) |
| `20200619_094518_ssc11_u0001` | `collect/<id>/` | `_visual`, `_pansharpened`, `_analytic`, `_panchromatic` | `L3_ORT_BDL` | `SkySatCollect` item: four components, four acquisitionParameters / measurements, one overview, MultiPolygon footprint -> bounding box |

The tests also derive scenes with a visual or analytic image only, a basic
analytic scene, a collect with two components, and a collect with a basic
image (ignored), by copying subsets of these files.

Real-product provenance: NONE. No real SkySat TDS product has been converted
yet. The JSON property names follow the Planet Data API item properties of
`SkySatScene` / `SkySatCollect` and the asset file names follow the Planet
SkySat product specification ([RD01] of the specialization); both still have
to be checked against a real delivery. In particular the asset -> component
mapping (`product_skysat.COMPONENTS`) is an assumption.

`order_5f3a/manifest.json` is an order-level file: it must stay out of every
item's measurements/.
