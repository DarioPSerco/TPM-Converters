"""JSON metadata emitter for SkySat products.

Mission adapter for the common template-driven generator
(``common/json_template.py``). Keeps SkySat's own extraction (the metadata
dict populated by ``product_skysat.Product_Skysat.extractMetadata``),
declares the mission-fixed value map, and hands both layers to the
mission-agnostic generator. Output follows "EOPF-EOS SPECIALIZATION FOR
SKYSAT PRODUCTS" 1.01 through its own placeholder template
(``feature_template_ssc.json``) and matches ``TDS/template/SSC-template.json``.

Spec readings encoded here (specialization 1.01, draft v1.01C):
- product types: bundles only, ``SYNORT_BDL`` for a SkySatScene item and
  ``L3_ORT_BDL`` for a SkySatCollect item (section 1.1).
- lineage: ONE process step, the EOPF-EOS converter (Table 17). Its source
  follows Table 17 (``sourceCitation.title`` + ``processedLevel.code``), not
  the example's ``citation``; ``common.json_template.lineage_citation``
  reads both.
- the native product name is the item metadata file the conversion starts
  from (``<item id>_metadata.json``), as for PlanetScope, so the packager and
  the runner can find the native item again from the manifest.
- processingLevel (Table 16) and processedLevel code (Table 17): ``SYN``,
  the only allowed value (the example's ``1`` / ``L1A`` are leftovers).
- processingDate: mandatory in Table 16 although the example leaves it out.
- acquisitionParameters: one entry per component (image kind) of the
  bundle, in the example's order (3-band pansharpened, 4-band
  pansharpened, 4-band analytic, panchromatic, then the basic images of a
  scene).
- wavelengths: one entry per spectral range of Table 14, start / end the
  outer bounds of its bands, discreteWavelengths the band centres (the
  example's VIS entry: 450-695 nm, 482.5 / 555 / 650 nm; NIR 820 nm, the
  example says 870).
- acquisitionAngles: acrossTrackIncidenceAngle from the item view angle;
  the optional alongTrackIncidenceAngle is left out (not delivered).
- links: one measurements link per component image (Table 19: more than
  one for a bundle), titles from Tables 20 / 21 (``Native EO Product`` /
  ``Preview Image``), not the example's ``Native File`` / ``Product
  browse``. ONE overview ``/previews/overviews/<package name>.PNG``
  (section 4 and the example), although Table 19 says two for bundles.
- cloudCover (Table 18, optional) and referenceSystemIdentifier (Table 15,
  geo-referenced products only) are written only when available.

This replaces the XML / eoSIP .SIP.ZIP output stage. No XML / no eoSIP.
"""
from pathlib import Path

from eoSip_converter.esaProducts import metadata as M

from common import json_template
from skysat_json import __version__
from skysat_json import product_skysat as P

TEMPLATE_PATH = Path(__file__).resolve().parent / "feature_template_ssc.json"

# SkySat mission-fixed values - template slots constant for this mission,
# shaped as a partial tree mirroring the template.
MISSION_VALUES = {
    "properties": {
        "acquisitionInformation": [{
            "platform": {"platformShortName": "SkySat", "orbitType": "LEO"},
            "instrument": {"instrumentShortName": "SkySat Camera", "sensorType": "OPTICAL"},
        }],
        "productInformation": {
            "resourceLineage": [{"processStep": [{
                "description": "EOPF-EOS Converter for SkySat",
                "reference": [{"title": "EOPF-EOS Specialization for SkySat products",
                               "edition": "1.01"}],
                "processingInformation": {"softwareReference": {
                    "title": "EOPF-EOS Converter for SkySat",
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


def _acquisition_parameters(met, components, begin, end):
    angles = {
        "illuminationAzimuthAngle": _float_or_none(_gv(met, M.METADATA_SUN_AZIMUTH)),
        "illuminationElevationAngle": _float_or_none(_gv(met, M.METADATA_SUN_ELEVATION)),
        "acrossTrackIncidenceAngle": _float_or_none(_gv(met, M.METADATA_INSTRUMENT_INCIDENCE_ANGLE)),
    }
    resolution = _float_or_none(_gv(met, M.METADATA_RESOLUTION))
    return [{
        "beginningDateTime": begin,
        "endingDateTime": end,
        "operationalMode": c["operationalMode"],
        "resolution": resolution,
        "acquisitionType": "NOMINAL",
        "acquisitionAngles": dict(angles),
        "wavelengths": P.wavelengths(c["spectralRanges"]),
    } for c in components]


def build_layers(met, product, eo_product_name, native_product_name=None):
    """SkySat per-product dynamic values, from this mission's extraction."""
    native_name = (native_product_name
                   or getattr(product, "origName", None)
                   or eo_product_name)
    level_code = _gv(met, P.PROCESSED_LEVEL_CODE)
    created = _gv(met, P.CREATION_TIME)
    begin = _gv(met, M.METADATA_START_DATE_TIME)
    end = _gv(met, M.METADATA_STOP_DATE_TIME) or begin
    ring = _la(met, "footprintRing")
    components = _la(met, "components") or []
    measurements = _la(met, "measurements") or []
    size = getattr(product, "tmpSize", 0) or 0

    dynamic = {
        "id": eo_product_name,
        "geometry": {"coordinates": [ring] if ring else None},
        "properties": {
            "title": eo_product_name,
            "date": "%s/%s" % (begin, end) if begin and end else None,
            "created": created,
            "acquisitionInformation": [{
                "acquisitionParameters": _acquisition_parameters(met, components, begin, end) or None,
            }],
            "productInformation": {
                "size": int(size),
                "referenceSystemIdentifier": _la(met, "referenceSystemIdentifier"),
                "cloudCover": _float_or_none(_gv(met, M.METADATA_CLOUD_COVERAGE)),
                "processingLevel": _gv(met, M.METADATA_PROCESSING_LEVEL),
                "productType": _gv(met, M.METADATA_TYPECODE),
                "processingDate": _gv(met, M.METADATA_PROCESSING_TIME),
                "resourceLineage": [{"processStep": [{
                    "stepDateTime": {"created": created},
                    "source": [{
                        "sourceCitation": {"title": native_name},
                        "processedLevel": {"code": level_code},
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
                    "href": "/previews/overviews/%s" % name,
                    "type": "image/png",
                    "title": "Preview Image",
                    "category": "OVERVIEW",
                } for name in product.overview_names(eo_product_name)],
            },
        },
    }
    return MISSION_VALUES, json_template.prune(dynamic)


def emit(met, product, eo_product_name, out_dir, do_validate=True, **kwargs):
    mission, dynamic = build_layers(met, product, eo_product_name, **kwargs)
    return json_template.emit(out_dir, eo_product_name, mission, dynamic,
                              template_path=TEMPLATE_PATH, do_validate=do_validate)
