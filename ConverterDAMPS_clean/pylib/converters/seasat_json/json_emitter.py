"""JSON metadata emitter for Seasat products.

Mission adapter for the common template-driven generator
(``common/json_template.py``). Keeps the Seasat extraction (the metadata dict
populated by ``product_seasat.Product_Seasat.extractMetadata``), declares the
mission-fixed value map, and hands both layers to the mission-agnostic
generator. Output follows "EOPF-EOS Specialization for Seasat products" 1.01
(draft, 09/12/2026) through its own placeholder template
(``feature_template_se1.json``) and matches ``TDS/template/SE1-template.json``.

Spec readings encoded here (the tables win over the example manifest):
- id / title: the package name WITHOUT extension (Tables 3, 6).
- geometry: ``Polygon`` (Table 4), the archive footprint.
- acquisitionParameters: one entry (Table 10) with the fixed values
  acquisitionType ``NOMINAL``, operationalMode ``IM``, polarisationMode
  ``S``, polarisationChannels ``HH``, antennaLookDirection ``RIGHT``,
  resolution 25. rangeResolution / azimuthResolution are mandatory but the
  archive package has neither: the nominal 25 m Seasat SAR resolution.
- acquisitionAngles.incidenceAngle (Table 12): the mid range incidence of
  the quality report, else the mean of the archive minimum / maximum.
- wavelengths: ``spectralRange`` "L", ``discreteWavelengths`` [0.233]
  (Table 14: 233E-03; the example's 23.5 is in cm; the schema uses the
  plural array).
- productType: Table 2 code from the archive product type (SEA_GEC_1P ->
  ``L1_IM__GEC``). processingLevel ``0`` / ``1`` (Table 16, the schema
  processing-level-types enum); lineage processedLevel code ``L0`` / ``L1``
  (Table 17).
- referenceSystemIdentifier (Table 15, mandatory for L1_IM__GEC): the EPSG
  URI of the GeoTIFF CRS (ProjectedCSTypeGeoKey); written whenever the
  product has one, missing for a GEC product is an error.
- cloudCover (CoverageDescription, copied from the KOMPSAT-2 spec): SAR, no
  cloud cover: left out, as the table allows.
- lineage: ONE process step, the converter (Table 17). Source
  ``sourceCitation.title`` (table) not the example's ``citation``; the
  native product name is the archive package name <P>.
- links: measurements = the product GeoTIFF, expanded from the package TAR
  (the spec wants the native product uncompressed), ``image/tiff``;
  previews = the package browse as PNG, title ``Previews Image`` (Table 21).

This replaces the XML / eoSIP .SIP.ZIP output stage. No XML / no eoSIP.
"""
from pathlib import Path

from eoSip_converter.esaProducts import metadata as M

from common import json_template
from seasat_json import __version__
from seasat_json import product_seasat as P

TEMPLATE_PATH = Path(__file__).resolve().parent / "feature_template_se1.json"

CONVERTER_NAME = "EOPF-EOS Converter for Seasat"
SPEC_TITLE = "EOPF-EOS Specialization for Seasat products"
SPEC_EDITION = "1.01"

# Seasat mission-fixed values - template slots constant for this mission,
# shaped as a partial tree mirroring the template.
MISSION_VALUES = {
    "properties": {
        "acquisitionInformation": [{
            "platform": {"platformShortName": P.PLATFORM, "orbitType": "LEO"},
            "instrument": {"instrumentShortName": P.INSTRUMENT, "sensorType": P.SENSOR_TYPE},
            "acquisitionParameters": [{
                "operationalMode": P.OPERATIONAL_MODE,
                "polarisationMode": P.POLARISATION_MODE,
                "polarisationChannels": P.POLARISATION_CHANNELS,
                "antennaLookDirection": P.ANTENNA_LOOK_DIRECTION,
                "rangeResolution": P.RANGE_RESOLUTION,
                "azimuthResolution": P.AZIMUTH_RESOLUTION,
                "resolution": P.RESOLUTION,
                "wavelengths": [{"spectralRange": P.SPECTRAL_RANGE,
                                 "discreteWavelengths": [P.DISCRETE_WAVELENGTH]}],
            }],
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


def build_layers(met, product, eo_product_name, native_product_name=None):
    """Seasat per-product dynamic values, from this mission's extraction."""
    native_name = (native_product_name
                   or getattr(product, "productFolderName", None)
                   or eo_product_name)
    created = _gv(met, P.CREATION_TIME)
    begin = _gv(met, M.METADATA_START_DATE_TIME)
    end = _gv(met, M.METADATA_STOP_DATE_TIME) or begin
    ring = _la(met, "footprintRing")
    scene = _la(met, "scene") or {}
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
                "acquisitionParameters": [{
                    "beginningDateTime": scene.get("begin"),
                    "endingDateTime": scene.get("end") or scene.get("begin"),
                    "acquisitionAngles": {"incidenceAngle": scene.get("incidenceAngle")},
                    "orbitNumber": scene.get("orbitNumber"),
                    "orbitDirection": scene.get("orbitDirection"),
                }],
            }],
            "productInformation": {
                "size": int(size),
                "productType": _gv(met, M.METADATA_TYPECODE),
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
                "referenceSystemIdentifier": _la(met, "referenceSystemIdentifier"),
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
