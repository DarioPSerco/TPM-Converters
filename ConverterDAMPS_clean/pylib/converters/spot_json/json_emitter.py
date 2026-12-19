"""JSON metadata emitter for SPOT-1 to SPOT-7 products.

Mission adapter for the common template-driven generator
(``common/json_template.py``): the metadata extracted by
``product_spot.Product_Spot.extractMetadata``, the SPOT mission-fixed
values and the placeholder template ``feature_template_spot.json``, per
"EOPF-EOS Specialization for SPOT products" 1.02.

Spec readings encoded here:
- status: "ACQUIRED" (Table 7 spells it "AQUIRED").
- title = id (Table 8); date = beginning / ending sensing time (Table 8).
- acquisitionParameters: one entry per component (Table 12
  ``acquisitionParameters[*]``), PAN then MS for a bundle (Table 3
  operational mode order). Sensing times and orbit fields sit flat in each
  entry (Tables 13, 16 paths); the wavelength block is ``wavelengths``
  (Table 15; Table 12 spells it ``wavelenghts``). orbitNumber /
  orbitDirection and each acquisition angle are written only when the
  native product carries them (Tables 14, 16).
- productInformation: processingDate (Table 18) from the native product;
  cloudCover (EOPF-EOS data model [AD01]; not in the SPOT tables) only when
  the native product carries it;
  referenceSystemIdentifier (Table 17) only for a geo-referenced product.
- lineage: one process step, the EOPF-EOS converter (Table 19):
  ``source[0].sourceCitation.title`` = the native product, cited as
  ``<delivery ZIP name>/<metadata document>``, and
  ``source[0].processedLevel.code`` = the native product level; output
  ``<id>.ZIP`` (section 2.2).
- links: Table 21 (``Native EO Product`` / ``DATA``) and Table 22
  (``Previews Image`` / ``OVERVIEW``); one measurements link and one
  overview per component, the overviews in ``/previews/overviews/``
  (section 4): ``<id>.PNG``, ``<id>_PAN.PNG`` + ``<id>_MS.PNG`` for a bundle,
  ``<id>_<n>_PAN.PNG`` + ``<id>_<n>_MS.PNG`` per strip n of a stereo bundle,
  ``<id>_<n>.PNG`` per strip n of a stereo of pansharpened images.

This replaces the XML / eoSIP .SIP.ZIP output stage. No XML / no eoSIP.
"""
from pathlib import Path

from eoSip_converter.esaProducts import metadata as M

from common import json_template
from spot_json import __version__
from spot_json import product_spot as P

TEMPLATE_PATH = Path(__file__).resolve().parent / "feature_template_spot.json"

# SPOT mission-fixed values: template slots constant for this mission,
# shaped as a partial tree mirroring the template (spec Tables 10, 11, 19)
MISSION_VALUES = {
    "properties": {
        "acquisitionInformation": [{
            "platform": {"orbitType": "LEO"},
            "instrument": {"sensorType": "OPTICAL"},
        }],
        "productInformation": {
            "resourceLineage": [{"processStep": [{
                "description": "EOPF-EOS Converter for SPOT",
                "reference": [{"title": "EOPF-EOS Specialization for SPOT products",
                               "edition": "1.02"}],
                "processingInformation": {"softwareReference": {
                    "title": "EOPF-EOS Converter for SPOT",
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


def _acquisition_parameters(components):
    return [{
        "beginningDateTime": c["begin"],
        "endingDateTime": c["end"] or c["begin"],
        "operationalMode": c["operationalMode"],
        "resolution": c["resolution"],
        "acquisitionType": "NOMINAL",
        "acquisitionAngles": dict(c["angles"]) or None,
        "orbitNumber": c["orbitNumber"],
        "orbitDirection": c["orbitDirection"],
        "wavelengths": c["wavelengths"],
    } for c in components]


def build_layers(met, product, eo_product_name, native_product_name=None):
    """SPOT per-product dynamic values, from this mission's extraction."""
    native_name = (native_product_name
                   or getattr(product, "nativeFileName", None)
                   or eo_product_name)
    created = _gv(met, P.CREATION_TIME)
    begin = _gv(met, M.METADATA_START_DATE_TIME)
    end = _gv(met, M.METADATA_STOP_DATE_TIME) or begin
    ring = _la(met, "footprintRing")
    components = _la(met, "components") or []
    measurements = _la(met, "measurements") or []
    size = _gv(met, M.METADATA_PRODUCT_SIZE)

    dynamic = {
        "id": eo_product_name,
        "geometry": {"coordinates": [ring] if ring else None},
        "properties": {
            "title": eo_product_name,
            "date": "%s/%s" % (begin, end) if begin and end else None,
            "created": created,
            "acquisitionInformation": [{
                "platform": {"platformShortName": _la(met, "platformShortName")},
                "instrument": {"instrumentShortName": _la(met, "instrumentShortName")},
                "acquisitionParameters": _acquisition_parameters(components) or None,
            }],
            "productInformation": {
                "size": int(size) if size is not None else None,
                "productType": _gv(met, M.METADATA_TYPECODE),
                "processingLevel": _gv(met, M.METADATA_PROCESSING_LEVEL),
                "processingDate": _gv(met, M.METADATA_PROCESSING_TIME),
                "cloudCover": _la(met, "cloudCover"),
                "referenceSystemIdentifier": _la(met, "referenceSystemIdentifier"),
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
                    "href": "/measurements/%s" % m["href"],
                    "type": m["type"],
                    "title": "Native EO Product",
                    "category": "DATA",
                } for m in measurements] or None,
                "previews": [{
                    "href": "/previews/overviews/%s%s.PNG" % (eo_product_name, c["previewSuffix"]),
                    "type": "image/png",
                    "title": "Previews Image",
                    "category": "OVERVIEW",
                } for c in components] or None,
            },
        },
    }
    return MISSION_VALUES, json_template.prune(dynamic)


def emit(met, product, eo_product_name, out_dir, do_validate=True, **kwargs):
    mission, dynamic = build_layers(met, product, eo_product_name, **kwargs)
    return json_template.emit(out_dir, eo_product_name, mission, dynamic,
                              template_path=TEMPLATE_PATH, do_validate=do_validate)
