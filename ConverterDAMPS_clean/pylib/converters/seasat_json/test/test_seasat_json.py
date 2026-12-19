"""Seasat products (ESA archive package, entry <P>.MD.XML): structure against
TDS/template/SE1-template.json and the values the specialization fixes.
Fixture is SYNTHETIC, modelled on the reference package
SE1_OPER_SEA_GEC_1P_19780902T075937_..._B40A (see
fixtures/SYNTHETIC_FIXTURE_NOTE.md).
"""
import configparser
import importlib
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

from eoSip_converter.esaProducts import metadata as M
from common import json_template
from seasat_json import json_emitter, product_seasat, seasat_files

FIXTURES = Path(__file__).resolve().parent / "fixtures"
FIXTURE_DIR = FIXTURES / "synthetic_se1"
SCENE = "SE1_OPER_SEA_GEC_1P_19780902T075937"
SCENE_DIR = FIXTURE_DIR / SCENE
MD = SCENE_DIR / (SCENE + ".MD.XML")
TAR = SCENE_DIR / (SCENE + ".TAR")
TEMPLATE = Path(__file__).resolve().parents[4] / "TDS" / "template" / "SE1-template.json"
CFG = Path(product_seasat.__file__).resolve().parent / "ingest_seasat.cfg"

EO_NAME = "SE1_OPER_L1_IM__GEC_19780902T075937_19780902T075951_0000"
FULL = "SE1_OPER_SEA_GEC_1P_19780902T075937_19780902T075951_000963_0234_1056_B40A"


def _extract(entry, work):
    prod = product_seasat.Product_Seasat(str(entry))
    prod.setDebug(0)
    prod.extractToPath(str(work))
    met = M.Metadata(None)
    prod.extractMetadata(met, None)
    return prod, met


def _feature(entry, work):
    prod, met = _extract(entry, work)
    mission, dynamic = json_emitter.build_layers(met, prod, EO_NAME,
                                                 native_product_name=prod.productFolderName)
    feature = json_template.build(mission, dynamic, template_path=json_emitter.template_path(met))
    return prod, met, feature


def _key_paths(node, prefix="$"):
    paths = set()
    if isinstance(node, dict):
        for k, v in node.items():
            paths |= _key_paths(v, "%s.%s" % (prefix, k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            paths |= _key_paths(v, "%s[%d]" % (prefix, i))
    else:
        paths.add(prefix)
    return {re.sub(r"coordinates(\[\d+\])+", "coordinates[...]", p) for p in paths}


def _copy(tmp_path):
    folder = tmp_path / SCENE
    shutil.copytree(SCENE_DIR, folder)
    return folder


def _edit(path, old, new):
    text = path.read_text(encoding="latin-1")
    assert old in text, old
    path.write_text(text.replace(old, new), encoding="latin-1")


def _maker():
    sys.path.insert(0, str(FIXTURES))
    try:
        return importlib.import_module("make_synthetic_se1")
    finally:
        sys.path.remove(str(FIXTURES))


@pytest.fixture
def work(tmp_path):
    folder = tmp_path / "work"
    folder.mkdir()
    return folder


def test_emitted_json_matches_template_structure(work):
    _, _, feature = _feature(MD, work)
    json_template.validate(feature)
    with open(TEMPLATE, encoding="utf-8") as fd:
        reference = json.load(fd)
    assert _key_paths(feature) == _key_paths(reference)


def test_gec_values(work):
    prod, _, feature = _feature(MD, work)
    props = feature["properties"]
    assert feature["id"] == props["title"] == EO_NAME
    assert feature["geometry"] == {"type": "Polygon", "coordinates": [[
        [-1.706141, 51.319725], [-1.738614, 50.125763], [0.161897, 50.089542],
        [0.243153, 51.281944], [-1.706141, 51.319725]]]}
    assert props["status"] == "ACQUIRED"
    assert props["date"] == "1978-09-02T07:59:37.000Z/1978-09-02T07:59:51.000Z"

    ai = props["acquisitionInformation"][0]
    assert ai["platform"] == {"platformShortName": "Seasat", "orbitType": "LEO"}
    assert ai["instrument"] == {"instrumentShortName": "SAR", "sensorType": "RADAR"}
    assert ai["acquisitionParameters"] == [{
        "beginningDateTime": "1978-09-02T07:59:37.000Z",
        "endingDateTime": "1978-09-02T07:59:51.000Z",
        "acquisitionType": "NOMINAL",
        "operationalMode": "IM",
        "polarisationMode": "S",
        "polarisationChannels": "HH",
        "antennaLookDirection": "RIGHT",
        "rangeResolution": 25.0,
        "azimuthResolution": 25.0,
        "resolution": 25.0,
        "acquisitionAngles": {"incidenceAngle": 24.8},
        "orbitNumber": 963,
        "orbitDirection": "ASCENDING",
        "wavelengths": [{"spectralRange": "L", "discreteWavelengths": [0.233]}],
    }]

    pi = props["productInformation"]
    assert pi["productType"] == "L1_IM__GEC"
    assert pi["processingLevel"] == "1"
    assert pi["processingDate"] == "2014-10-05T04:51:04.000Z"
    assert pi["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/32630"
    members = seasat_files.tar_members(TAR)
    others = [p for p in SCENE_DIR.iterdir() if p.is_file() and p.suffix != ".TAR"]
    assert pi["size"] == prod.tmpSize == sum(s for _, s in members) + sum(p.stat().st_size for p in others)
    [step] = pi["resourceLineage"][0]["processStep"]
    assert step["description"] == "EOPF-EOS Converter for Seasat"
    assert step["stepDateTime"]["created"] == props["created"]
    assert step["reference"] == [{"title": "EOPF-EOS Specialization for Seasat products", "edition": "1.01"}]
    assert step["source"] == [{"sourceCitation": {"title": SCENE}, "processedLevel": {"code": "L1"}}]
    assert step["output"][0]["sourceCitation"]["title"] == EO_NAME + ".ZIP"
    assert json_template.lineage_citation(feature) == SCENE

    links = props["links"]
    assert links["measurements"] == [{"href": "/measurements/%s.GTIF" % SCENE, "type": "image/tiff",
                                      "title": "Native EO Product", "category": "DATA"}]
    assert links["previews"] == [{"href": "/previews/overviews/%s.PNG" % EO_NAME, "type": "image/png",
                                  "title": "Previews Image", "category": "OVERVIEW"}]


@pytest.mark.parametrize("archive, expected, level", [
    ("SEA_RAW_0P", "L0_IM_____", "0"),
    ("SEA_PRI_1P", "L1_IM__PRI", "1"),
    ("SEA_SLC_1P", "L1_IM__SLC", "1"),
    ("SEA_GEC_1P", "L1_IM__GEC", "1"),
])
def test_product_types_table_2(tmp_path, work, archive, expected, level):
    folder = _copy(tmp_path)
    _edit(folder / MD.name, "SEA_GEC_1P</eop:productType>", "%s</eop:productType>" % archive)
    _, met = _extract(folder / MD.name, work)
    assert met.getMetadataValue(M.METADATA_TYPECODE) == expected
    assert met.getMetadataValue(M.METADATA_PROCESSING_LEVEL) == level


def test_incidence_falls_back_to_min_max_mean(tmp_path, work):
    folder = _copy(tmp_path)
    (folder / (SCENE + ".QR.XML")).unlink()
    _, met = _extract(folder / MD.name, work)
    assert met.getLocalAttributeValue("scene")["incidenceAngle"] == round((19.7 + 28.9) / 2, 3)


def test_gec_without_crs_is_rejected_pri_without_crs_has_none(tmp_path, work):
    folder = _copy(tmp_path)
    maker = _maker()
    maker.write_tar(folder / TAR.name, [(SCENE + ".GTIF", maker.geotiff(geokeys=None))])
    with pytest.raises(Exception, match="referenceSystemIdentifier is mandatory"):
        _extract(folder / MD.name, work)
    _edit(folder / MD.name, "SEA_GEC_1P</eop:productType>", "SEA_PRI_1P</eop:productType>")
    _, _, feature = _feature(folder / MD.name, work)
    assert "referenceSystemIdentifier" not in feature["properties"]["productInformation"]
    json_template.validate(feature)


@pytest.mark.parametrize("old, new, message", [
    ("SEA_GEC_1P</eop:productType>", "SEA_XYZ_1P</eop:productType>", "unsupported Seasat product type"),
    ("<eop:shortName>Seasat", "<eop:shortName>ERS", "Seasat only"),
    (">ASCENDING<", ">SIDEWAYS<", "orbitDirection"),
    ("<eop:orbitNumber>963<", "<eop:orbitNumber><", "orbitNumber"),
    ("1978-09-02T07:59:37Z</gml:beginPosition>", "02/09/1978</gml:beginPosition>", "beginPosition"),
    ("<sar:polarisationChannels>HH<", "<sar:polarisationChannels>VV<", "polarisationChannels"),
    ("<eop:operationalMode>IM<", "<eop:operationalMode>WS<", "mode"),
])
def test_invalid_metadata_is_rejected(tmp_path, work, old, new, message):
    folder = _copy(tmp_path)
    _edit(folder / MD.name, old, new)
    with pytest.raises(Exception, match=message):
        _extract(folder / MD.name, work)


def test_missing_tar_is_rejected(tmp_path):
    folder = _copy(tmp_path)
    (folder / TAR.name).unlink()
    with pytest.raises(Exception, match="TAR"):
        product_seasat.Product_Seasat(str(folder / MD.name))


def test_entry_pattern_selects_seasat_metadata_only():
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(CFG)
    name = re.compile(cfg.get("Search", "FILES_NAMEPATTERN"))
    ext = re.compile(cfg.get("Search", "FILES_EXTPATTERN"))
    assert name.match(FULL + ".MD") and ext.match(".XML")
    for other in (".QR", ".BI", ".SI"):
        assert not name.match(FULL + other)
    assert seasat_files.scene_product_name(FULL + ".MD.XML") == FULL


def test_eo_name_length_matches_reference():
    ingester = importlib.import_module("seasat_json.ingester_seasat")
    assert len(EO_NAME) == len(ingester.EO_REF_NAME)


def test_packager_expands_the_tar_into_measurements(tmp_path, monkeypatch, work):
    packager = importlib.import_module("seasat_json.package_seasat_zips")
    inbox, out, products = tmp_path / "INBOX", tmp_path / "OUT", tmp_path / "PRODUCTS"
    shutil.copytree(SCENE_DIR, inbox / "STAGE_1" / SCENE)
    out.mkdir()
    products.mkdir()
    prod, met = _extract(inbox / "STAGE_1" / SCENE / MD.name, work)
    json_emitter.emit(met, prod, EO_NAME, str(out), native_product_name=SCENE)
    prod.writeQuicklook(str(out / (EO_NAME + ".PNG")))
    spaces = dict(packager.SPACES, INBOX=inbox, TMPSPACE=tmp_path / "none", DONESPACE=tmp_path / "none")
    monkeypatch.setattr(packager, "SPACES", spaces)
    monkeypatch.setattr(packager, "OUTSPACE", out)
    monkeypatch.setattr(packager, "PRODUCTS", products)
    packager.package_one(out / (EO_NAME + ".JSON"))
    with zipfile.ZipFile(products / (EO_NAME + ".ZIP")) as zf:
        names = set(zf.namelist())
        assert all(i.compress_type == zipfile.ZIP_STORED for i in zf.infolist())
        gtif = zf.read("measurements/%s.GTIF" % SCENE)
    assert gtif == _maker().geotiff()
    assert "measurements/%s.TAR" % SCENE not in names
    assert {EO_NAME + ".JSON", "previews/overviews/%s.PNG" % EO_NAME,
            "measurements/%s.MD.XML" % SCENE, "measurements/%s.QR.XML" % SCENE} <= names
