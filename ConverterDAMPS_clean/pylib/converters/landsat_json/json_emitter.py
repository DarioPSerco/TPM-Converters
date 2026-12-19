"""JSON metadata emitter for Landsat 1-7 products.

Mission adapter for the common template-driven generator
(``common/json_template.py``). Keeps the Landsat 1-7 extraction (the
metadata dict populated by ``product_landsat.Product_Landsat.extractMetadata``)
and hands it to the mission-agnostic generator through the placeholder
template ``feature_template_landsat.json``. Output follows "EOPF-EOS
Specialization for LANDSAT 1-7 Products" 1.0 (v1.0C), Landsat 1 to 7 (MSS,
TM, RBV, ETM+), and matches ``TDS/template/L02-template.json`` (MSS) and
``TDS/template/L07-template.json`` (ETM+).

Spec readings encoded here (the tables win over the example manifests):
- id / title: the package name WITHOUT extension.
- geometry: ``Polygon``, the archive report footprint (gml:posList).
- acquisitionInformation: one entry, the instrument (MSS, TM, RBV, ETM+).
- acquisitionParameters: one entry: acquisitionType (archive report),
  begin / end (archive report), operationalMode (MS4B MSS, MS7B TM, PAN RBV,
  MS ETM+), acquisitionStation (optional: the MTL
  STATION_ID when in the allowed list), resolution (MTL grid cell size, else
  the nominal one), orbitNumber / orbitDirection (archive report;
  optional for L1_OPT_PAN only), acquisitionAngles (illumination azimuth /
  elevation, the only angles the archive has), wavelengths.
- wavelengths: one object per spectral range of the instrument (Table 16),
  startWavelength the first band start, endWavelength
  the last band end, discreteWavelengths the band means, in metres - the
  grouping of the example. Table 11 puts wavelengths under
  productInformation: a typo for acquisitionParameters (Table 15, example).
- productType / processingLevel: see product_landsat.py; lineage
  processedLevel code ``L0`` / ``L1``.
- referenceSystemIdentifier: EPSG URI of the measurement GeoTIFF (else the
  MTL UTM zone); mandatory, left out for a Level 0 product only.
- cloudCover (optional): MTL CLOUD_COVER, else the archive report; a
  negative value (not assessed) is left out. qualityInformation (only in the
  example, no table row): left out.
- lineage: ONE process step, the converter; description ``EOPF-EOS Converter
  for LANDSAT`` (Table 19 fixed value), source ``sourceCitation.title``
  (tables; the examples' ``citation`` is the old shape) = the archive
  package name <P>.
- links: measurements = the first band GeoTIFF of the MTL, ``image/tiff``;
  previews = the package browses with the spec trailing tags (``_BID`` low
  resolution PNG, ``_BIF`` full resolution JPG, ``_BIQ`` quality band PNG) -
  the spec text, not the example's ``.BID.PNG`` / ``.BI_F.JPG``; quality = the quality report
  ``<P>.QR.XML`` / ``.QR.PDF`` in ``quality/`` (the package has no CSV:
  ``application/xml`` / ``application/pdf``), title the file name; mandatory
  (Table 21).

This replaces the XML / eoSIP .SIP.ZIP output stage. No XML / no eoSIP.
"""
from pathlib import Path

from eoSip_converter.esaProducts import metadata as M

from common import json_template
from landsat_json import __version__
from landsat_json import product_landsat as P

TEMPLATE_PATH = Path(__file__).resolve().parent / "feature_template_landsat.json"

# Table 19: fixed description
CONVERTER_NAME = "EOPF-EOS Converter for LANDSAT"

QUALITY_TYPES = {".PDF": "application/pdf", ".XML": "application/xml", ".CSV": "text/csv"}

# template keys a product may lack: dropped when still a placeholder
OPTIONAL = frozenset((
    "acquisitionStation", "orbitNumber", "orbitDirection", "acquisitionAngles",
    "illuminationAzimuthAngle", "illuminationElevationAngle",
    "referenceSystemIdentifier", "cloudCover", "quality",
))


def _gv(met, key):
    v = met.getMetadataValue(key)
    if not met.valueExists(v):
        return None
    return v


def _la(met, key):
    return met.getLocalAttributeValue(key)


def template_path(met=None):
    return TEMPLATE_PATH


def _acquisition(platform, entry):
    parameters = {
        "acquisitionType": entry["acquisitionType"],
        "beginningDateTime": entry["begin"],
        "endingDateTime": entry["end"] or entry["begin"],
        "operationalMode": entry["operationalMode"],
        "acquisitionStation": entry.get("acquisitionStation"),
        "resolution": entry["resolution"],
        "orbitNumber": entry.get("orbitNumber"),
        "orbitDirection": entry.get("orbitDirection"),
        "acquisitionAngles": entry.get("acquisitionAngles"),
        "wavelengths": entry["wavelengths"],
    }
    return {
        "platform": {"platformShortName": platform, "orbitType": "LEO"},
        "instrument": {"instrumentShortName": entry["instrument"], "sensorType": "OPTICAL"},
        "acquisitionParameters": [parameters],
    }


def _preview_link(href, title):
    kind = "image/jpeg" if href.upper().endswith(".JPG") else "image/png"
    return {"href": href, "type": kind, "title": title, "category": "OVERVIEW"}


def _quality_link(name):
    suffix = "." + name.rsplit(".", 1)[-1].upper()
    return {"href": "/quality/%s" % name,
            "type": QUALITY_TYPES.get(suffix, "application/octet-stream"),
            "title": name, "category": "QUALITY"}


def preview_links(product, eo_product_name):
    return [_preview_link("/previews/overviews/%s" % product.preview_name(eo_product_name, tag, source), title)
            for tag, title, source in product.previews()]


def build_layers(met, product, eo_product_name, native_product_name=None):
    """Landsat per-product values, from this mission's extraction."""
    native_name = (native_product_name
                   or getattr(product, "productFolderName", None)
                   or eo_product_name)
    created = _gv(met, P.CREATION_TIME)
    begin = _gv(met, M.METADATA_START_DATE_TIME)
    end = _gv(met, M.METADATA_STOP_DATE_TIME) or begin
    ring = _la(met, "footprintRing")
    data_file = _la(met, "nativeDataFile")
    platform = _gv(met, M.METADATA_PLATFORM)
    size = getattr(product, "tmpSize", 0) or 0

    dynamic = {
        "id": eo_product_name,
        "geometry": {"coordinates": [ring] if ring else None},
        "properties": {
            "title": eo_product_name,
            "date": "%s/%s" % (begin, end) if begin and end else None,
            "created": created,
            "acquisitionInformation": [_acquisition(platform, e) for e in _la(met, "acquisitions") or []]
            or None,
            "productInformation": {
                "size": int(size),
                "productType": _gv(met, M.METADATA_TYPECODE),
                "processingLevel": _gv(met, M.METADATA_PROCESSING_LEVEL),
                "processingDate": _gv(met, M.METADATA_PROCESSING_TIME),
                "referenceSystemIdentifier": _la(met, "referenceSystemIdentifier"),
                "cloudCover": _la(met, "cloudCover"),
                "resourceLineage": [{"processStep": [{
                    "description": CONVERTER_NAME,
                    "stepDateTime": {"created": created},
                    "reference": [{"title": P.SPEC_TITLE, "edition": P.SPEC_EDITION}],
                    "source": [{
                        "sourceCitation": {"title": native_name},
                        "processedLevel": {"code": _gv(met, P.PROCESSED_LEVEL_CODE)},
                    }],
                    "processingInformation": {"softwareReference": {
                        "title": CONVERTER_NAME,
                        "edition": __version__}},
                    "output": [{"sourceCitation": {"title": "%s.ZIP" % eo_product_name}}],
                }]}],
            },
            "links": {
                "measurements": [{
                    "href": "/measurements/%s" % data_file if data_file else None,
                    "type": _la(met, "measurementsMediaType"),
                }],
                "previews": preview_links(product, eo_product_name) or None,
                "quality": [_quality_link(q) for q in _la(met, "qualityFiles") or []] or None,
            },
        },
    }
    return json_template.prune(dynamic)


def drop_optional(node):
    """Remove the OPTIONAL keys still holding a template placeholder (or
    left empty), bottom up."""
    if isinstance(node, dict):
        for key in list(node):
            drop_optional(node[key])
            if key in OPTIONAL and (node[key] in ({}, []) or json_template.find_placeholders(node[key])):
                del node[key]
    elif isinstance(node, list):
        for item in node:
            drop_optional(item)
    return node


def build(met, product, eo_product_name, **kwargs):
    dynamic = build_layers(met, product, eo_product_name, **kwargs)
    return drop_optional(json_template.build(dynamic, template_path=TEMPLATE_PATH))


def emit(met, product, eo_product_name, out_dir, do_validate=True, **kwargs):
    feature = build(met, product, eo_product_name, **kwargs)
    if do_validate:
        json_template.validate(feature)
    return json_template.write_json(feature, out_dir, eo_product_name)
