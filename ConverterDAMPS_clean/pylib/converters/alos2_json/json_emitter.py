"""JSON metadata emitter for ALOS-2 PALSAR-2 products.

Mission adapter for the common template-driven generator
(``common/json_template.py``). Keeps the PALSAR-2 extraction (the metadata
dict populated by ``product_alos2.Product_Alos2.extractMetadata``), declares
the mission-fixed value map, and hands both layers to the mission-agnostic
generator. Output follows "EOPF-EOS Specialization for ALOS-2 Radar
products" 1.0 (draft v1.0C) through its own placeholder template
(``feature_template_al2.json``) and matches ``TDS/template/AL2-template.json``.

Spec readings encoded here (the tables win over the example manifest, which
still carries RS1 / ALOS-1 names):
- id / title: the package name WITHOUT extension (Tables 4, 7).
- geometry: ``Polygon`` (Table 5), the image scene corners of summary.txt.
- acquisitionParameters: one entry (Table 11): acquisitionType ``NOMINAL``
  (the only allowed value), operationalMode (Table 2 / Table 3: SL, SMF, SM,
  SMW, SC, SCW from the JAXA observation mode), antennaLookDirection (the
  product id look letter), polarisationMode (product id) /
  polarisationChannels (the IMG-<pol>-* files), resolution /
  rangeResolution / azimuthResolution (Table 3 nominal values: the product
  gives pixel spacing only), incidenceAngle (Table 13, mandatory: derived
  from the summary off-nadir angle at the scene centre, spherical Earth,
  628 km altitude - the product has no incidence angle), begin / end
  (summary scene start / end), orbitNumber (the scene id orbit),
  orbitDirection (the product id direction letter), wavelengths.
- wavelengths: ``spectralRange`` "L", ``discreteWavelengths`` [0.2384035]
  (Table 15 fixed value; Table 15 spells it ``discreteWavelength``, the
  schema and the example use the plural array; the example's three values
  are not in the table).
- productType / processingLevel: see product_alos2.py; processingLevel the
  first digit of the product type (Table 2 gives ``3`` for L1_SM__GRD and
  leaves cells blank); processedLevel code the JAXA level ``L1.1`` /
  ``L1.5`` / ``L2.1`` / ``L3.1`` (Table 18).
- referenceSystemIdentifier (mandatory): the EPSG projected CRS of the
  measurement GeoTIFF, else EPSG:4326 (the footprint CRS: level 1.1 slant
  range and the JAXA user defined polar stereographic have no EPSG code).
- processingDate: the JAXA processing date of ``Odi_SiteDateTime``.
- lineage (Table 18): ONE process step, the converter; source = the JAXA
  delivery folder name.
- links: measurements = the first image GeoTIFF (``IMG-HH-*.tif`` first),
  ``image/tiff``; previews = the browse of the first polarisation as PNG,
  ``<id>.PNG``, ``image/png``, title "Product browse" (the example).

This replaces the XML / eoSIP .SIP.ZIP output stage. No XML / no eoSIP.
"""
from pathlib import Path

from eoSip_converter.esaProducts import metadata as M

from common import json_template
from alos2_json import __version__
from alos2_json import product_alos2 as P

TEMPLATE_PATH = Path(__file__).resolve().parent / "feature_template_al2.json"

# Table 18: fixed description
CONVERTER_NAME = "EOPF-EOS Converter for ALOS-2"

MISSION_VALUES = {
    "properties": {
        "acquisitionInformation": [{
            "platform": {"platformShortName": P.PLATFORM, "orbitType": "LEO"},
            "instrument": {"instrumentShortName": P.INSTRUMENT, "sensorType": P.SENSOR_TYPE},
        }],
        "productInformation": {
            "resourceLineage": [{"processStep": [{
                "description": CONVERTER_NAME,
                "reference": [{"title": P.SPEC_TITLE, "edition": P.SPEC_EDITION}],
                "processingInformation": {"softwareReference": {
                    "title": CONVERTER_NAME,
                    "edition": __version__}},
            }]}],
        },
    },
}


def _gv(met, key):
    v = met.getMetadataValue(key)
    if not met.valueExists(v):
        return None
    return v


def _la(met, key):
    return met.getLocalAttributeValue(key)


def template_path(met=None):
    return TEMPLATE_PATH


def scene_parameters(scene):
    return {
        "beginningDateTime": scene["begin"],
        "endingDateTime": scene["end"] or scene["begin"],
        "acquisitionType": scene["acquisitionType"],
        "operationalMode": scene["mode"],
        "antennaLookDirection": scene["antennaLookDirection"],
        "polarisationMode": scene["polarisationMode"],
        "polarisationChannels": scene["polarisationChannels"],
        "resolution": scene["resolution"],
        "rangeResolution": scene["rangeResolution"],
        "azimuthResolution": scene["azimuthResolution"],
        "acquisitionAngles": {"incidenceAngle": scene["incidenceAngle"]},
        "orbitNumber": scene["orbitNumber"],
        "orbitDirection": scene["orbitDirection"],
        "wavelengths": scene["wavelengths"],
    }


def build_layers(met, product, eo_product_name, native_product_name=None):
    """ALOS-2 per-product dynamic values, from this mission's extraction."""
    native_name = (native_product_name
                   or getattr(product, "productFolderName", None)
                   or eo_product_name)
    created = _gv(met, P.CREATION_TIME)
    begin = _gv(met, M.METADATA_START_DATE_TIME)
    end = _gv(met, M.METADATA_STOP_DATE_TIME) or begin
    ring = _la(met, "footprintRing")
    scene = _la(met, "scene")
    data_file = _la(met, "nativeDataFile")
    size = getattr(product, "tmpSize", 0) or 0

    dynamic = {
        "id": eo_product_name,
        "geometry": {"coordinates": [ring] if ring else None},
        "properties": {
            "title": eo_product_name,
            "date": "%s/%s" % (begin, end) if begin and end else None,
            "created": created,
            "acquisitionInformation": [{
                "acquisitionParameters": [scene_parameters(scene)] if scene else None,
            }],
            "productInformation": {
                "size": int(size),
                "productType": _gv(met, M.METADATA_TYPECODE),
                "referenceSystemIdentifier": _la(met, "referenceSystemIdentifier"),
                "processingDate": _gv(met, M.METADATA_PROCESSING_TIME),
                "processingLevel": _gv(met, M.METADATA_PROCESSING_LEVEL),
                "resourceLineage": [{"processStep": [{
                    "stepDateTime": {"created": created},
                    "source": [{
                        "sourceCitation": {"title": native_name},
                        "processedLevel": {"code": _gv(met, P.PROCESSED_LEVEL_CODE)},
                    }],
                    "output": [{"sourceCitation": {"title": "%s.ZIP" % eo_product_name}}],
                }]}],
            },
            "links": {
                "measurements": [{
                    "href": "/measurements/%s" % data_file if data_file else None,
                    "type": _la(met, "measurementsMediaType"),
                }],
                "previews": [{"href": "/previews/overviews/%s.PNG" % eo_product_name}],
            },
        },
    }
    return MISSION_VALUES, json_template.prune(dynamic)


def emit(met, product, eo_product_name, out_dir, do_validate=True, **kwargs):
    mission, dynamic = build_layers(met, product, eo_product_name, **kwargs)
    return json_template.emit(out_dir, eo_product_name, mission, dynamic,
                              template_path=TEMPLATE_PATH, do_validate=do_validate)
