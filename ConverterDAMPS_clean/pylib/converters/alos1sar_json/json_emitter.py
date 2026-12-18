"""JSON metadata emitter for ALOS-1 PALSAR scene products.

Mission adapter for the common template-driven generator
(``common/json_template.py``). Keeps the PALSAR extraction (the metadata dict
populated by ``product_alos1sar.Product_Alos1Sar.extractMetadata``), declares
the mission-fixed value map, and hands both layers to the mission-agnostic
generator. Output follows "EOPF-EOS Specialization for ALOS-1 PALSAR
products" 1.0 (draft v1.0C) through its own placeholder template
(``feature_template_al1sar.json``) and matches
``TDS/template/AL1SAR-template.json``.

Spec readings encoded here (the tables win over the example manifests):
- id / title: the package name WITHOUT extension (Tables 3, 6).
- geometry: ``Polygon`` for scene products (Table 4), the archive footprint.
- acquisitionParameters: one entry (Table 12): acquisitionType,
  acquisitionStation (Table 12 code of the archive downlink station, HA ->
  ``HAJ``), operationalMode ``BXF`` / ``PLR`` / ``SC`` (Table 2; the
  example's ``FBSP`` is not a Table 2 value), antennaLookDirection ``RIGHT``
  (optional; PALSAR looks right), polarisationMode / Channels, wavelengths,
  acquisitionAngles.incidenceAngle (the archive across track incidence
  angle; the other angles were removed from Table 14), times, orbit. The
  resolutions are optional and the archive metadata has none: left out.
- wavelengths: ``spectralRange`` "L", ``discreteWavelengths`` [0.236057]
  (Table 16 spells it ``discreteWavelength``; the example and the schema use
  the plural array).
- productType: Table 2 code from the archive product type (FBD_RAW_0P ->
  ``L0_BXF____``). processingLevel ``0`` / ``1`` (Table 2), processedLevel
  code ``L0`` / ``L1``: the level of the cited native product.
- referenceSystemIdentifier: mandatory (Table 17); the archive metadata
  gives no product CRS, so the CRS of the footprint, EPSG:4326, is written.
- processingCenter / processingMode / processorName appear in the examples
  only, not in Tables 17 / 18: left out.
- lineage (Table 20, scene products): step 0 the converter (source = the
  archive product name <P>; stepDateTime = properties.created, as Table 19
  and the examples); step 1 the processing of the archive product
  (processor name / version, centre, date from the archive metadata; source
  and output = <P>: the archive cites no Stripline product). Role
  ``processor`` as in step 0 (Table 20 gives ``ALOS_IPF``, a processor
  name, as example role), like the ALOS-1 Optical converter.
- links: measurements = the VOL file of the CEOS product,
  ``application/octet-stream``; previews = the package browse as PNG,
  ``image/png``. No quality links (no Quality section in this spec).

This replaces the XML / eoSIP .SIP.ZIP output stage. No XML / no eoSIP.
"""
from pathlib import Path

from eoSip_converter.esaProducts import metadata as M

from common import json_template
from alos1sar_json import __version__
from alos1sar_json import product_alos1sar as P

TEMPLATE_PATH = Path(__file__).resolve().parent / "feature_template_al1sar.json"

CONVERTER_NAME = "EOPF-EOS Converter for ALOS-1"
SPEC_TITLE = "EOPF-EOS Specialization for ALOS-1 PALSAR products"
SPEC_EDITION = "1.0"

# ALOS-1 PALSAR mission-fixed values - template slots constant for this
# mission, shaped as a partial tree mirroring the template.
MISSION_VALUES = {
    "properties": {
        "acquisitionInformation": [{
            "platform": {"platformShortName": P.PLATFORM, "orbitType": "LEO"},
            "instrument": {"instrumentShortName": P.INSTRUMENT, "sensorType": P.SENSOR_TYPE},
        }],
        "productInformation": {
            "resourceLineage": [{"processStep": [{
                "description": CONVERTER_NAME,
                "reference": [{"title": SPEC_TITLE, "edition": SPEC_EDITION}],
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
    entry = {
        "beginningDateTime": scene["begin"],
        "endingDateTime": scene["end"] or scene["begin"],
        "acquisitionType": scene["acquisitionType"],
        "operationalMode": scene["mode"],
        "antennaLookDirection": scene["antennaLookDirection"],
        "polarisationMode": scene["polarisationMode"],
        "polarisationChannels": scene["polarisationChannels"],
        "acquisitionAngles": {"incidenceAngle": scene["incidenceAngle"]},
        "orbitDirection": scene["orbitDirection"],
        "wavelengths": scene["wavelengths"],
    }
    if scene.get("station"):
        entry["acquisitionStation"] = scene["station"]
    if scene.get("orbitNumber") is not None:
        entry["orbitNumber"] = scene["orbitNumber"]
    return entry


def processing_step(alos, native_name, created_fallback):
    """Table 20 process step 1: the processing of the archive product."""
    name = alos.get("processor") or "ALOS processor"
    version = alos.get("version")
    description = "%s%s" % (name, " %s" % version if version else "")
    if alos.get("center"):
        description += ", processing at %s" % alos["center"]
    return {
        "description": description,
        "stepDateTime": {"created": alos.get("date") or created_fallback},
        "processor": [{"role": "processor",
                       "party": [{"name": alos.get("center") or "ESA", "type": "CI_Organisation"}]}],
        "reference": [{"title": SPEC_TITLE, "edition": SPEC_EDITION}],
        "source": [{"sourceCitation": {"title": native_name}}],
        "processingInformation": {"softwareReference": {"title": name,
                                                        "edition": version or "unknown"}},
        "output": [{"sourceCitation": {"title": native_name}}],
    }


def build_layers(met, product, eo_product_name, native_product_name=None):
    """ALOS-1 PALSAR per-product dynamic values, from this mission's extraction."""
    native_name = (native_product_name
                   or getattr(product, "productFolderName", None)
                   or eo_product_name)
    created = _gv(met, P.CREATION_TIME)
    begin = _gv(met, M.METADATA_START_DATE_TIME)
    end = _gv(met, M.METADATA_STOP_DATE_TIME) or begin
    ring = _la(met, "footprintRing")
    scene = _la(met, "scene")
    data_file = _la(met, "nativeDataFile")
    alos = _la(met, "alosProcessing") or {}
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
                }, processing_step(alos, native_name, created)]}],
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
