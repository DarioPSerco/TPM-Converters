"""ALOS-1 PALSAR scene products (ESA archive package, entry <P>.MD.XML):
structure against TDS/template/AL1SAR-template.json and the values the
specialization fixes. Fixture is SYNTHETIC, modelled on the reference package
AL1_OESA_FBD_RAW_0P_20060502T155150_..._0002 (see
fixtures/SYNTHETIC_FIXTURE_NOTE.md).
"""
import configparser
import importlib
import json
import re
import shutil
import zipfile
from pathlib import Path

import pytest

from eoSip_converter.esaProducts import metadata as M
from common import json_template
from alos1sar_json import alos1sar_files, json_emitter, product_alos1sar

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "synthetic_al1sar"
SCENE = "AL1_OESA_FBD_RAW_0P_20060502T155150"
SCENE_DIR = FIXTURE_DIR / SCENE
MD = SCENE_DIR / (SCENE + ".MD.XML")
TEMPLATE = Path(__file__).resolve().parents[4] / "TDS" / "template" / "AL1SAR-template.json"
CFG = Path(product_alos1sar.__file__).resolve().parent / "ingest_alos1sar.cfg"

EO_NAME = "AL1_OPER_L0_BXF_____20060502T155150_20060502T155206_0000"
FULL = "AL1_OESA_FBD_RAW_0P_20060502T155150_20060502T155206_001438_0475_1970_0002"


def _extract(entry, work):
    prod = product_alos1sar.Product_Alos1Sar(str(entry))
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
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new), encoding="utf-8")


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


def test_scene_values(work):
    prod, _, feature = _feature(MD, work)
    props = feature["properties"]
    assert feature["id"] == props["title"] == EO_NAME
    assert feature["geometry"] == {"type": "Polygon", "coordinates": [[
        [-42.56269, 79.344462], [-45.199544, 78.723175], [-42.734091, 78.328843],
        [-40.0487, 78.928373], [-42.56269, 79.344462]]]}
    assert props["status"] == "ACQUIRED"
    assert props["date"] == "2006-05-02T15:51:50.430Z/2006-05-02T15:52:06.830Z"

    ai = props["acquisitionInformation"][0]
    assert ai["platform"] == {"platformShortName": "ALOS-1", "orbitType": "LEO"}
    assert ai["instrument"] == {"instrumentShortName": "PALSAR", "sensorType": "RADAR"}
    assert ai["acquisitionParameters"] == [{
        "beginningDateTime": "2006-05-02T15:51:50.430Z",
        "endingDateTime": "2006-05-02T15:52:06.830Z",
        "acquisitionType": "NOMINAL",
        "acquisitionStation": "HAJ",
        "operationalMode": "BXF",
        "antennaLookDirection": "RIGHT",
        "polarisationMode": "D",
        "polarisationChannels": "HH, HV",
        "acquisitionAngles": {"incidenceAngle": 11.475},
        "orbitNumber": 1438,
        "orbitDirection": "DESCENDING",
        "wavelengths": [{"spectralRange": "L", "discreteWavelengths": [0.236057]}],
    }]

    pi = props["productInformation"]
    assert pi["productType"] == "L0_BXF____"
    assert pi["processingLevel"] == "0"
    assert pi["processingDate"] == "2016-07-27T15:12:31.000Z"
    assert pi["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/4326"
    assert pi["size"] == prod.tmpSize == sum(p.stat().st_size for p in SCENE_DIR.rglob("*") if p.is_file())
    converter, alos = pi["resourceLineage"][0]["processStep"]
    assert converter["description"] == "EOPF-EOS Converter for ALOS-1"
    assert converter["stepDateTime"]["created"] == props["created"]
    assert converter["reference"] == [{"title": "EOPF-EOS Specialization for ALOS-1 PALSAR products",
                                       "edition": "1.0"}]
    assert converter["source"] == [{"sourceCitation": {"title": SCENE}, "processedLevel": {"code": "L0"}}]
    assert converter["output"][0]["sourceCitation"]["title"] == EO_NAME + ".ZIP"
    assert alos["description"] == "ALOS_IPF v04.16p7, processing at ESR"
    assert alos["stepDateTime"]["created"] == "2016-07-27T15:12:31.000Z"
    assert alos["processingInformation"]["softwareReference"] == {"title": "ALOS_IPF", "edition": "v04.16p7"}
    assert json_template.lineage_citation(feature) == SCENE

    links = props["links"]
    assert links["measurements"] == [{
        "href": "/measurements/%s.CEOS/VOL-ALPSRP014381975-H1.0__D" % SCENE,
        "type": "application/octet-stream", "title": "Native EO Product", "category": "DATA"}]
    assert links["previews"] == [{"href": "/previews/overviews/%s.PNG" % EO_NAME, "type": "image/png",
                                  "title": "Preview Image", "category": "OVERVIEW"}]
    assert set(links) == {"measurements", "previews"}


@pytest.mark.parametrize("archive, expected, level", [
    ("FBS_RAW_0P", "L0_BXF____", "0"),
    ("FBD_RAW_0P", "L0_BXF____", "0"),
    ("PLR_RAW_0P", "L0_PLR____", "0"),
    ("WB1_RAW_0P", "L0_SC_____", "0"),
    ("FBS_SLC_1P", "L1_BXF_SLC", "1"),
    ("FBD_GEC_1P", "L1_BXF_GEC", "1"),
    ("PLR_GRD_1P", "L1_PLR_GRD", "1"),
    ("WB2_GEC_1P", "L1_SC__GEC", "1"),
    ("WB1_GRD_1P", "L1_SC__GRD", "1"),
    # ESA archive name of the ground range detected product (GDH = GRD)
    ("FBS_GDH_1P", "L1_BXF_GRD", "1"),
    ("PLR_GDH_1P", "L1_PLR_GRD", "1"),
    ("WB1_GDH_1P", "L1_SC__GRD", "1"),
])
def test_product_types_table_2(archive, expected, level):
    code, mode, got_level = product_alos1sar.product_type(archive, "x")
    assert (code, got_level) == (expected, level)
    assert len(code) == 10 and code[3:6].rstrip("_") == mode


@pytest.mark.parametrize("archive", ["WB1_SLC_1P", "FBD_SLC_0P", "FBD_XYZ_1P", "PSM_OB2_11"])
def test_unsupported_product_types(archive):
    with pytest.raises(Exception, match="unsupported"):
        product_alos1sar.product_type(archive, "x")


def test_polarisation_from_image_files_when_metadata_has_none(tmp_path, work):
    folder = _copy(tmp_path)
    _edit(folder / MD.name, "<sar:polarisationMode>D</sar:polarisationMode>", "")
    _edit(folder / MD.name, "<sar:polarisationChannels>HH, HV</sar:polarisationChannels>", "")
    _, met = _extract(folder / MD.name, work)
    scene = met.getLocalAttributeValue("scene")
    assert (scene["polarisationMode"], scene["polarisationChannels"]) == ("D", "HH, HV")


def test_unknown_station_written_as_is(tmp_path, work):
    folder = _copy(tmp_path)
    _edit(folder / MD.name, "<eop:acquisitionStation>HA<", "<eop:acquisitionStation>XY<")
    _, met = _extract(folder / MD.name, work)
    assert met.getLocalAttributeValue("scene")["station"] == "XY"


@pytest.mark.parametrize("old, new, message", [
    ("FBD_RAW_0P</eop:productType>", "FBD_RAW_1P</eop:productType>", "unsupported"),
    ("<eop:shortName>PALSAR", "<eop:shortName>PRISM", "PALSAR"),
    (">DESCENDING<", ">SIDEWAYS<", "orbitDirection"),
    ("2006-05-02T15:51:50.430Z", "02/05/2006", "beginPosition"),
    ("<sar:polarisationMode>D<", "<sar:polarisationMode>Q<", "polarisationMode"),
    ("HH, HV</sar:polarisationChannels>", "HH, XX</sar:polarisationChannels>", "polarisationChannels"),
    ('<eop:acrossTrackIncidenceAngle uom="degrees">11.475', '<eop:acrossTrackIncidenceAngle uom="degrees">',
     "acrossTrackIncidenceAngle"),
])
def test_invalid_metadata_is_rejected(tmp_path, work, old, new, message):
    folder = _copy(tmp_path)
    _edit(folder / MD.name, old, new)
    with pytest.raises(Exception, match=message):
        _extract(folder / MD.name, work)


def test_missing_ceos_product_is_rejected(tmp_path):
    folder = _copy(tmp_path)
    shutil.rmtree(folder / (SCENE + ".CEOS"))
    with pytest.raises(Exception, match="CEOS"):
        product_alos1sar.Product_Alos1Sar(str(folder / MD.name))


def test_overview_is_the_package_browse(tmp_path, work):
    prod, _ = _extract(MD, work)
    out = tmp_path / "ov.PNG"
    prod.writeQuicklook(str(out))
    assert out.read_bytes() == (SCENE_DIR / (SCENE + ".BI.PNG")).read_bytes()


def test_entry_pattern_selects_palsar_metadata_only():
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(CFG)
    name = re.compile(cfg.get("Search", "FILES_NAMEPATTERN"))
    ext = re.compile(cfg.get("Search", "FILES_EXTPATTERN"))
    assert name.match(FULL + ".MD") and ext.match(".XML")
    assert not name.match(FULL + ".SI")
    # ALOS-1 PRISM packages belong to alos1_json
    assert not name.match("AL1_OESR_PSM_OB2_11_20090619T071437_20090619T071442_018120_0223_3365_0001.MD")
    assert alos1sar_files.scene_product_name(FULL + ".MD.XML") == FULL


def test_eo_name_length_matches_reference():
    ingester = importlib.import_module("alos1sar_json.ingester_alos1sar")
    assert len(EO_NAME) == len(ingester.EO_REF_NAME)


def test_packager_zips_manifest_preview_and_whole_package(tmp_path, monkeypatch, work):
    packager = importlib.import_module("alos1sar_json.package_alos1sar_zips")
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
    assert EO_NAME + ".JSON" in names
    assert "previews/overviews/%s.PNG" % EO_NAME in names
    assert "measurements/%s.CEOS/VOL-ALPSRP014381975-H1.0__D" % SCENE in names
    assert "measurements/%s.MD.XML" % SCENE in names
    assert len(names) == 2 + sum(1 for p in SCENE_DIR.rglob("*") if p.is_file())
