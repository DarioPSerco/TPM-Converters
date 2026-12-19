"""JSON metadata emitter for ALOS-1 PRISM Level 0 products.

Mission adapter for the common template-driven generator
(``common/json_template.py``). Keeps ALOS-1's own extraction (the metadata
dict populated by ``product_alos1.Product_Alos1.extractMetadata``), declares
the mission-fixed value map, and hands both layers to the mission-agnostic
generator. Output follows "EOPF-EOS Specialization for ALOS-1 Optical
products" 1.0 (draft v1.0C, tracked changes accepted) through its own
placeholder template (``feature_template_al1.json``) and matches
``TDS/template/AL1-template.json``.

Spec readings encoded here (the tables win over the example manifests):
- id / title: the package name WITHOUT extension (Tables 4, 7).
- geometry: ``MultiPolygon`` for Stripline products (Table 5), one polygon
  per scene, in the order of the scene acquisitionParameters (entry i + 1
  of acquisitionParameters is polygon i). The example shows ``Polygon``
  with three rings: a typo for the MultiPolygon the table asks.
- acquisitionParameters: 1 + N entries (Stripline products). Entry 0 is the
  whole strip (Table 11): acquisitionType, acquisitionStation, operational
  mode ``PAN``, resolution 2.5 m, wavelengths, angles, times, orbit. The N
  scene entries carry only the Table 12 fields: acquisitionType, times,
  orbit, angles. The example writes three ``acquisitionParameters`` keys in
  one object: invalid JSON, read as the one array the text describes.
- acquisitionAngles: the illumination angles (inventory sun azimuth /
  elevation); every angle is optional (Table 15). The inventory has no
  incidence angles: left out. The strip entry takes the angles of its
  middle scene (in time).
- acquisitionStation: Table 11 mapping of the inventory centre code (HEOC ->
  ``HAJ``); an unmapped code leaves it out (optional in entry 0).
- wavelengths: Table 3 PRISM row, VNIR 520-770 nm, discreteWavelengths the
  mean (645 nm, Table 17; the example's 460 nm is outside the range).
- productType: Table 2, ``L0_MD1_PAN`` (native OB1) / ``L0_MD2_PAN``
  (native OB2). processingLevel ``0`` (example; the table's allowed values
  lost their ``L``), processedLevel code ``L0`` (Table 20).
- referenceSystemIdentifier: optional (Table 18) and the Level 0 product is
  in the raw satellite frame: left out. qualityInformation (optional): left
  out, the inventory carries no quality degradation.
- processingDate: the Level 0 generation date (STRP GENERATION_DATE).
- lineage: ONE process step, the converter (Table 20, Stripline). Its
  source follows the table (``sourceCitation.title``), not the example's
  ``citation``; the native product name is the product folder name (the
  ESA archive name); the output citation is the package name with ``.ZIP``.
- links: measurements = the first data file of the lowest PRISM channel,
  ``application/octet-stream`` (raw CCSDS Level 0, not the GeoTIFF Table 24
  lists), title ``Native EO Product``; previews = the overview JPEG,
  ``image/jpeg`` (Table 25, L0), title ``Preview Image`` as for the other
  missions; quality = the scene inventory CSV in ``quality/`` (section 5),
  ``text/csv`` (Table 26 lists PDF / XML only; the file is a CSV), title the
  file name (Table 26).

Level 1B scene products (``feature_template_al1_scene.json``, matching
``TDS/template/AL1-L1B-template.json``), from the archive metadata
``<P>.MD.XML``:
- geometry ``Polygon`` (Table 5), the archive footprint.
- one acquisitionParameters entry (Table 13): acquisitionType, station
  (mandatory), mode ``PAN``, resolution 2.5 m, wavelengths, times, orbit,
  the angles the archive metadata carries (sun azimuth / elevation, across
  track incidence). swathIdentifier was removed from Table 13: left out.
- productType ``L1BMD1_PAN`` / ``L1BMD2_PAN`` (archive PSM_OB1_11 /
  PSM_OB2_11); processingLevel ``1B``; processedLevel code ``L1B`` (Table
  21 says ``L0``, the level of the Stripline the scene comes from: the code
  given is the level of the cited native product).
- qualityInformation.qualityDegradation (optional, Table 22): the archive
  productQualityDegradation, under productInformation as Table 18 and the
  example put it; left out when absent. The quotation mode row was removed.
- lineage (Table 21): step 0 the converter (source = the archive product
  name <P>); step 1 the Level 1B processing before the ESA repackaging
  (description, date, centre, processor name / version from the archive
  metadata; source = the Level 0 product it lists as auxiliary file; output
  = <P>). The processor role is ``processor`` as in step 0 (Table 21 gives
  ``ALOS_IPF`` as an example of a role: a processor name).
- links: measurements = the VOL file of the nadir view CEOS product,
  ``application/octet-stream``; previews = the nadir browse as PNG,
  ``image/png`` (Table 25, L1); quality = ``<P>.QR.PDF`` (application/pdf)
  and ``<P>.QR.XML`` (application/xml) in ``quality/`` (Table 26), title
  the file name.

This replaces the XML / eoSIP .SIP.ZIP output stage. No XML / no eoSIP.
"""
from pathlib import Path

from eoSip_converter.esaProducts import metadata as M

from common import json_template
from alos1_json import __version__
from alos1_json import product_alos1 as P

TEMPLATE_PATH = Path(__file__).resolve().parent / "feature_template_al1.json"
SCENE_TEMPLATE_PATH = Path(__file__).resolve().parent / "feature_template_al1_scene.json"

CONVERTER_NAME = "EOPF-EOS Converter for ALOS-1"

# ALOS-1 mission-fixed values - template slots constant for this mission,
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
                "reference": [{"title": "EOPF-EOS Specialization for ALOS-1 Optical products",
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


def _strip_parameters(strip):
    entry = {
        "beginningDateTime": strip["begin"],
        "endingDateTime": strip["end"] or strip["begin"],
        "acquisitionType": "NOMINAL",
        "operationalMode": strip["mode"],
        "resolution": strip["resolution"],
        "orbitDirection": strip["orbitDirection"],
        "orbitNumber": strip["orbitNumber"],
        "acquisitionAngles": dict(strip["angles"]),
        "wavelengths": strip["wavelengths"],
    }
    if strip.get("station"):
        entry["acquisitionStation"] = strip["station"]
    return entry


def _scene_parameters(scene):
    return {
        "beginningDateTime": scene["begin"],
        "endingDateTime": scene["end"] or scene["begin"],
        "acquisitionType": "NOMINAL",
        "orbitDirection": scene["orbitDirection"],
        "orbitNumber": scene["orbitNumber"],
        "acquisitionAngles": dict(scene["angles"]),
    }


def acquisition_parameters(met):
    strip = _la(met, "strip")
    if not strip:
        return None
    return [_strip_parameters(strip)] + [_scene_parameters(s) for s in _la(met, "scenes") or []]


QUALITY_TYPES = {".PDF": "application/pdf", ".XML": "application/xml", ".CSV": "text/csv"}


def template_path(met):
    return SCENE_TEMPLATE_PATH if _la(met, "kind") == "scene" else TEMPLATE_PATH


def _scene_parameters_l1(scene):
    entry = {
        "beginningDateTime": scene["begin"],
        "endingDateTime": scene["end"] or scene["begin"],
        "acquisitionType": scene["acquisitionType"],
        "acquisitionStation": scene["station"],
        "operationalMode": scene["mode"],
        "resolution": scene["resolution"],
        "orbitDirection": scene["orbitDirection"],
        "orbitNumber": scene["orbitNumber"],
        "wavelengths": scene["wavelengths"],
    }
    if scene["angles"]:
        entry["acquisitionAngles"] = dict(scene["angles"])
    return entry


def _quality_link(name):
    suffix = "." + name.rsplit(".", 1)[-1].upper()
    return {"href": "/quality/%s" % name,
            "type": QUALITY_TYPES.get(suffix, "application/octet-stream"),
            "title": name, "category": "QUALITY"}


def _alos_step(alos, native_name, created_fallback):
    """Table 21 process step 1: the Level 1B processing of the archive."""
    name = alos.get("processor") or "ALOS processor"
    version = alos.get("version")
    description = "%s%s" % (name, " %s" % version if version else "")
    if alos.get("center"):
        description += ", Level 1B processing at %s" % alos["center"]
    source = alos.get("source")
    if source and source.upper().endswith(".ZIP"):
        source = source[:-4]
    return {
        "description": description,
        "stepDateTime": {"created": alos.get("date") or created_fallback},
        "processor": [{"role": "processor",
                       "party": [{"name": alos.get("center") or "ESA", "type": "CI_Organisation"}]}],
        "reference": [{"title": "EOPF-EOS Specialization for ALOS-1 Optical products",
                       "edition": "1.0"}],
        "source": [{"sourceCitation": {"title": source or native_name}}],
        "processingInformation": {"softwareReference": {"title": name,
                                                        "edition": version or "unknown"}},
        "output": [{"sourceCitation": {"title": native_name}}],
    }


def build_scene_layers(met, product, eo_product_name, native_name):
    created = _gv(met, P.CREATION_TIME)
    begin = _gv(met, M.METADATA_START_DATE_TIME)
    end = _gv(met, M.METADATA_STOP_DATE_TIME) or begin
    ring = _la(met, "footprintRing")
    scene = _la(met, "scene")
    data_file = _la(met, "nativeDataFile")
    quality = _la(met, "qualityFiles") or []
    degradation = _la(met, "qualityDegradation")
    alos = _la(met, "alosProcessing") or {}
    size = getattr(product, "tmpSize", 0) or 0

    product_information = {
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
        }, _alos_step(alos, native_name, created)]}],
    }
    if degradation is not None:
        product_information["qualityInformation"] = {"qualityDegradation": degradation}

    dynamic = {
        "id": eo_product_name,
        "geometry": {"coordinates": [ring] if ring else None},
        "properties": {
            "title": eo_product_name,
            "date": "%s/%s" % (begin, end) if begin and end else None,
            "created": created,
            "acquisitionInformation": [{
                "acquisitionParameters": [_scene_parameters_l1(scene)] if scene else None,
            }],
            "productInformation": product_information,
            "links": {
                "measurements": [{
                    "href": "/measurements/%s" % data_file if data_file else None,
                    "type": _la(met, "measurementsMediaType"),
                }],
                "previews": [{"href": "/previews/overviews/%s.PNG" % eo_product_name}],
                "quality": [_quality_link(q) for q in quality] or None,
            },
        },
    }
    return MISSION_VALUES, json_template.prune(dynamic)


def build_layers(met, product, eo_product_name, native_product_name=None):
    """ALOS-1 per-product dynamic values, from this mission's extraction."""
    native_name = (native_product_name
                   or getattr(product, "productFolderName", None)
                   or eo_product_name)
    if _la(met, "kind") == "scene":
        return build_scene_layers(met, product, eo_product_name, native_name)
    created = _gv(met, P.CREATION_TIME)
    begin = _gv(met, M.METADATA_START_DATE_TIME)
    end = _gv(met, M.METADATA_STOP_DATE_TIME) or begin
    rings = _la(met, "footprintRings")
    data_file = _la(met, "nativeDataFile")
    quality = _la(met, "qualityFile")
    size = getattr(product, "tmpSize", 0) or 0

    dynamic = {
        "id": eo_product_name,
        "geometry": {"coordinates": [[ring] for ring in rings] if rings else None},
        "properties": {
            "title": eo_product_name,
            "date": "%s/%s" % (begin, end) if begin and end else None,
            "created": created,
            "acquisitionInformation": [{
                "acquisitionParameters": acquisition_parameters(met),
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
            },
            "links": {
                "measurements": [{
                    "href": "/measurements/%s" % data_file if data_file else None,
                    "type": _la(met, "measurementsMediaType"),
                }],
                "previews": [{"href": "/previews/overviews/%s.JPG" % eo_product_name}],
                "quality": [{
                    "href": "/quality/%s" % quality if quality else None,
                    "title": quality,
                }],
            },
        },
    }
    return MISSION_VALUES, json_template.prune(dynamic)


def emit(met, product, eo_product_name, out_dir, do_validate=True, **kwargs):
    mission, dynamic = build_layers(met, product, eo_product_name, **kwargs)
    return json_template.emit(out_dir, eo_product_name, mission, dynamic,
                              template_path=template_path(met), do_validate=do_validate)
