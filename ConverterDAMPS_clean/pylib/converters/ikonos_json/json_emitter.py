"""JSON metadata emitter for IKONOS-2 products.

Mission adapter for the common template-driven generator
(``common/json_template.py``). Keeps IKONOS's own extraction (the metadata
dict populated by ``product_ikonos.Product_Ikonos.extractMetadata``),
declares the mission-fixed value map, and hands both layers to the
mission-agnostic generator. Output follows "EOPF-EOS SPECIALIZATION FOR
IKONOS-2 PRODUCTS" 1.0 through its own placeholder template
(``feature_template_ik.json``) and matches ``TDS/template/IK2-template.json``.

Spec readings encoded here (the tables win over the example manifest):
- id / title: the package name WITHOUT extension (Tables 3, 6).
- status: ``ACQUIRED`` (Table 5).
- acquisitionParameters: two entries, PAN then MS4B (the L1_GEO_BDL
  example), with the same times, orbit and angles.
- resolution: 1 (PAN) / 4 (MS4B) m (Table 10).
- wavelengths: the key of Table 14 and of the example (Table 10 misspells it
  ``wavelenghts``); the Table 15 spectral ranges (MS4B: VIS 450-530, VNIR
  520-610 + 640-720, NIR 760-860 nm), outer bounds per range and the band
  means as discreteWavelengths. The example groups the bands differently
  (VNIR 450-610 with means 590 / 560): a typo.
- acquisitionAngles: the four Table 12 keys, all mandatory. The native
  metadata gives the sun angles and the nominal collection azimuth /
  elevation: the incidence angle (90 - elevation) is split along / across
  the ground track (see product_ikonos.incidence_components).
- orbitNumber / orbitDirection: in every acquisitionParameters entry
  (Table 13). The native metadata has neither: the orbit number is the cfg
  METADATA_ORBIT (WARNING in the log), the direction comes from the local
  solar time of the pass.
- productType: ``L1_GEO_BDL`` (Table 2); the example's ``OAT_GTC_1P`` is a
  typo.
- processingLevel ``1`` (Table 17); processedLevel code ``L1`` (Table 18).
- referenceSystemIdentifier: the EPSG URI of the product map projection (UTM
  WGS84 zone), else EPSG:4326 (Table 16 asks for the product CRS).
- cloudCover: mandatory (Table 19).
- lineage: ONE process step, the converter (Table 18). Its source follows
  Table 18 (``sourceCitation.title``), not the example's ``citation``; the
  output citation is the package name with ``.ZIP`` (example).
- links titles: ``Native EO Product`` (Table 21) and ``Preview Image`` as
  for the other missions (the example says ``Native File`` / ``Product
  browse Default Quicklook``); preview type ``image/png``, the format of the
  file (Table 22 says ``image/jpeg``, the example ``image/png``).
- the native product name is the metadata file the conversion starts from
  (``po_<order>_metadata.txt``), as for the other missions, so the packager
  and the runner can find the native product again from the manifest.

This replaces the XML / eoSIP .SIP.ZIP output stage. No XML / no eoSIP.
"""
from pathlib import Path

from eoSip_converter.esaProducts import metadata as M

from common import json_template
from ikonos_json import __version__
from ikonos_json import product_ikonos as P

TEMPLATE_PATH = Path(__file__).resolve().parent / "feature_template_ik.json"

CONVERTER_NAME = "EOPF-EOS Converter for IKONOS"

# IKONOS mission-fixed values - template slots constant for this mission,
# shaped as a partial tree mirroring the template.
MISSION_VALUES = {
    "properties": {
        "acquisitionInformation": [{
            "platform": {"platformShortName": P.PLATFORM, "orbitType": "LEO"},
            "instrument": {"instrumentShortName": P.INSTRUMENT, "sensorType": "OPTICAL"},
        }],
        "productInformation": {
            "resourceLineage": [{"processStep": [{
                "description": CONVERTER_NAME,
                "reference": [{"title": "EOPF-EOS Specialization for IKONOS products",
                               "edition": "1.0"}],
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


def _float_or_none(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _acquisition_parameters(components):
    return [{
        "beginningDateTime": c["begin"],
        "endingDateTime": c["end"] or c["begin"],
        "acquisitionType": "NOMINAL",
        "operationalMode": c["mode"],
        "resolution": c["resolution"],
        "orbitDirection": c["orbitDirection"],
        "orbitNumber": c["orbitNumber"],
        "acquisitionAngles": dict(c["angles"]),
        "wavelengths": c["wavelengths"],
    } for c in components]


def build_layers(met, product, eo_product_name, native_product_name=None):
    """IKONOS per-product dynamic values, from this mission's extraction."""
    native_name = (native_product_name
                   or getattr(product, "origName", None)
                   or eo_product_name)
    created = _gv(met, P.CREATION_TIME)
    begin = _gv(met, M.METADATA_START_DATE_TIME)
    end = _gv(met, M.METADATA_STOP_DATE_TIME) or begin
    ring = _la(met, "footprintRing")
    image = _la(met, "nativeDataFile")
    components = _la(met, "components") or []
    size = getattr(product, "tmpSize", 0) or 0

    dynamic = {
        "id": eo_product_name,
        "geometry": {"coordinates": [ring] if ring else None},
        "properties": {
            "title": eo_product_name,
            "date": "%s/%s" % (begin, end) if begin and end else None,
            "created": created,
            "acquisitionInformation": [{
                "acquisitionParameters": _acquisition_parameters(components) or None,
            }],
            "productInformation": {
                "size": int(size),
                "cloudCover": _float_or_none(_gv(met, M.METADATA_CLOUD_COVERAGE)),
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
                    "href": "/measurements/%s" % image if image else None,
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
