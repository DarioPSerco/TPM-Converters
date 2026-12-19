"""ALOS-2 PALSAR-2 products (JAXA delivery folder, entry summary.txt):
structure against TDS/template/AL2-template.json and the values
"EOPF-EOS Specialization for ALOS-2 Radar products" fixes. Fixture is
SYNTHETIC, modelled on the reference product
0000324259_001001_ALOS2269782120-190522 (see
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
from alos2_json import alos2_files, json_emitter, product_alos2

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "synthetic_al2"
FOLDER = "0000324259_001001_ALOS2269782120-190522"
STEM = "ALOS2269782120-190522-FBDR1.5GPD"
TEMPLATE = Path(__file__).resolve().parents[4] / "TDS" / "template" / "AL2-template.json"
CFG = Path(product_alos2.__file__).resolve().parent / "ingest_alos2.cfg"

EO_NAME = "AL2_OPER_L1_SMW_GRD_20190522T173642_20190522T173652_0000"


def summary(root=FIXTURES):
    return root / FOLDER / "summary.txt"


def _extract(entry, work):
    prod = product_alos2.Product_Alos2(str(entry))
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
    folder = tmp_path / FOLDER
    shutil.copytree(FIXTURES / FOLDER, folder)
    return folder


def _edit(path, old, new):
    text = path.read_text(encoding="latin-1")
    assert old in text, old
    path.write_text(text.replace(old, new), encoding="latin-1")


def _maker():
    fixtures = str(FIXTURES.parent)
    sys.path.insert(0, fixtures)
    try:
        return importlib.import_module("make_synthetic_al2")
    finally:
        sys.path.remove(fixtures)


@pytest.fixture
def work(tmp_path):
    folder = tmp_path / "work"
    folder.mkdir()
    return folder


def test_emitted_json_matches_template_structure(work):
    _, _, feature = _feature(summary(), work)
    json_template.validate(feature)
    with open(TEMPLATE, encoding="utf-8") as fd:
        reference = json.load(fd)
    assert _key_paths(feature) == _key_paths(reference)
    assert feature["id"] == reference["id"]
    assert feature["geometry"] == reference["geometry"]
    ref_ap = reference["properties"]["acquisitionInformation"][0]["acquisitionParameters"]
    assert feature["properties"]["acquisitionInformation"][0]["acquisitionParameters"] == ref_ap


def test_fbd_level_1_5_values(work):
    prod, _, feature = _feature(summary(), work)
    props = feature["properties"]
    assert feature["id"] == props["title"] == EO_NAME
    assert feature["geometry"]["coordinates"][0] == [
        [-75.247, 74.369], [-75.701, 73.772], [-73.759, 73.651], [-73.237, 74.245], [-75.247, 74.369]]
    assert props["date"] == "2019-05-22T17:36:42.727Z/2019-05-22T17:36:52.727Z"
    [acq] = props["acquisitionInformation"]
    assert acq["platform"] == {"platformShortName": "ALOS-2", "orbitType": "LEO"}
    assert acq["instrument"] == {"instrumentShortName": "PALSAR-2", "sensorType": "RADAR"}
    assert acq["acquisitionParameters"] == [{
        "beginningDateTime": "2019-05-22T17:36:42.727Z",
        "endingDateTime": "2019-05-22T17:36:52.727Z",
        "acquisitionType": "NOMINAL",
        "operationalMode": "SMW",
        "antennaLookDirection": "RIGHT",
        "polarisationMode": "D",
        "polarisationChannels": "HH, HV",
        # Table 3, Fine mode single / dual
        "resolution": 10.0,
        "rangeResolution": 9.1,
        "azimuthResolution": 5.3,
        # from the off-nadir angle 39.7
        "acquisitionAngles": {"incidenceAngle": 44.57},
        "orbitNumber": 26978,
        "orbitDirection": "DESCENDING",
        "wavelengths": [{"spectralRange": "L", "discreteWavelengths": [0.2384035]}],
    }]
    pi = props["productInformation"]
    assert (pi["productType"], pi["processingLevel"]) == ("L1_SMW_GRD", "1")
    assert pi["processingDate"] == "2020-01-09T06:25:52.000Z"
    # user defined polar stereographic: the footprint CRS
    assert pi["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/4326"
    files = [p for p in (FIXTURES / FOLDER).rglob("*") if p.is_file()]
    assert pi["size"] == prod.tmpSize == sum(p.stat().st_size for p in files)
    [step] = pi["resourceLineage"][0]["processStep"]
    assert step["description"] == "EOPF-EOS Converter for ALOS-2"
    assert step["stepDateTime"]["created"] == props["created"]
    assert step["reference"] == [{"title": "EOPF-EOS Specialization for ALOS-2 Radar products", "edition": "1.0"}]
    assert step["source"] == [{"sourceCitation": {"title": FOLDER}, "processedLevel": {"code": "L1.5"}}]
    assert step["output"][0]["sourceCitation"]["title"] == EO_NAME + ".ZIP"
    links = props["links"]
    assert links["measurements"] == [{"href": "/measurements/IMG-HH-%s.tif" % STEM, "type": "image/tiff",
                                      "title": "Native EO Product", "category": "DATA"}]
    assert links["previews"] == [{"href": "/previews/overviews/%s.PNG" % EO_NAME, "type": "image/png",
                                  "title": "Product browse", "category": "OVERVIEW"}]


@pytest.mark.parametrize("product_id, expected", [
    ("SBSL1.1__A", ("L1_SL__SLC", "SL", "1", "L1.1", (3.0, 3.0, 1.0))),
    ("UBDR1.1__D", ("L1_SMF_SLC", "SMF", "1", "L1.1", (3.0, 3.0, 3.0))),
    ("HBQR1.1__A", ("L1_SM__SLC", "SM", "1", "L1.1", (6.0, 5.1, 4.3))),
    ("HBSR1.5GUA", ("L1_SM__GRD", "SM", "1", "L1.5", (6.0, 6.0, 4.3))),
    ("HBDR3.1GUD", ("L3_SM_____", "SM", "3", "L3.1", (6.0, 6.0, 4.3))),
    ("FBSR1.1__A", ("L1_SMW_SLC", "SMW", "1", "L1.1", (10.0, 9.1, 5.3))),
    ("FBQR3.1GUD", ("L3_SMW____", "SMW", "3", "L3.1", (10.0, 8.7, 5.3))),
    ("WBDR1.1__D", ("L1_SC__SLC", "SC", "1", "L1.1", (100.0, 95.1, 77.7))),
    ("VBSR1.5GUA", ("L1_SC__GRD", "SC", "1", "L1.5", (60.0, 47.5, 77.7))),
    ("WBSR2.1GUD", ("L2_SC__GTC", "SC", "2", "L2.1", (100.0, 95.1, 77.7))),
    ("WWDL1.5GUA", ("L1_SCW_GRD", "SCW", "1", "L1.5", (60.0, 44.2, 56.7))),
])
def test_product_types_table_2(product_id, expected):
    typecode, mode, key, level, jaxa, pol = product_alos2.product_type(product_id, "x")
    assert (typecode, mode, level, "L" + jaxa) == expected[:4]
    assert product_alos2.RESOLUTIONS[(key, pol)] == expected[4]


@pytest.mark.parametrize("product_id", [
    "SBSL1.5GUA",   # Spotlight GRD: not in the specialization
    "WWDR1.1__D",   # ScanSAR wide SLC: not in the specialization
    "SBDL1.1__A",   # Spotlight dual: not in Table 3
    "WBQR1.5GUD",   # ScanSAR quad: not in Table 3
    "XXSR1.5GUD",   # unknown mode
    "FBDR1.5",      # truncated
])
def test_unsupported_product_ids_are_rejected(product_id):
    with pytest.raises(Exception):
        product_alos2.product_type(product_id, "x")


def test_level_1_1_left_looking_ascending(tmp_path, work):
    folder = _copy(tmp_path)
    _edit(summary(tmp_path), 'Pds_ProductID="FBDR1.5GPD"', 'Pds_ProductID="FBDL1.1__A"')
    _, met = _extract(summary(tmp_path), work)
    scene = met.getLocalAttributeValue("scene")
    assert (scene["antennaLookDirection"], scene["orbitDirection"]) == ("LEFT", "ASCENDING")
    assert met.getMetadataValue(M.METADATA_TYPECODE) == "L1_SMW_SLC"
    assert met.getMetadataValue(product_alos2.PROCESSED_LEVEL_CODE) == "L1.1"
    assert folder.is_dir()


def test_epsg_projected_geotiff_is_used(tmp_path, work):
    folder = _copy(tmp_path)
    maker = _maker()
    (folder / ("IMG-HH-%s.tif" % STEM)).write_bytes(maker.geotiff(maker.utm_geokeys(32618)))
    _, met = _extract(summary(tmp_path), work)
    assert met.getLocalAttributeValue("referenceSystemIdentifier") == "http://www.opengis.net/def/crs/EPSG/0/32618"


def test_incidence_from_off_nadir():
    assert product_alos2.incidence_from_off_nadir(39.7) == 44.57
    assert product_alos2.incidence_from_off_nadir(0.0) == 0.0


def test_ceos_product_measurement_is_the_volume_file(tmp_path, work):
    folder = _copy(tmp_path)
    for pol in ("HH", "HV"):
        (folder / ("IMG-%s-%s.tif" % (pol, STEM))).rename(folder / ("IMG-%s-%s" % (pol, STEM)))
    (folder / ("VOL-%s" % STEM)).write_bytes(b"\0" * 360)
    _, met = _extract(summary(tmp_path), work)
    assert met.getLocalAttributeValue("nativeDataFile") == "VOL-%s" % STEM
    assert met.getLocalAttributeValue("measurementsMediaType") == "application/octet-stream"


@pytest.mark.parametrize("old, new, message", [
    ('Lbi_Satellite="ALOS2"', 'Lbi_Satellite="ALOS"', "Lbi_Satellite"),
    ('Scs_SceneID="ALOS2269782120-190522"', 'Scs_SceneID="ALPSRP014381975"', "Scs_SceneID"),
    ('Pds_ProductID="FBDR1.5GPD"', 'Pds_ProductID="FBSR1.5GPD"', "does not match the image channels"),
    ('Img_SceneStartDateTime="20190522 17:36:42.727"', 'Img_SceneStartDateTime="2019-05-22"',
     "Img_SceneStartDateTime"),
    ('Odi_SiteDateTime="PROCESS:JAPAN-JAXA-ALOS2-EICS  20200109 062552"', 'Odi_SiteDateTime=""',
     "processing date"),
    ('Img_OffNadirAngle="39.7"', 'Img_OffNadirAngle=""', "Img_OffNadirAngle"),
    ('Img_ImageSceneLeftTopLatitude="74.369"', 'Img_ImageSceneLeftTopLatitude="north"', "not a number"),
])
def test_invalid_summary_is_rejected(tmp_path, work, old, new, message):
    _copy(tmp_path)
    _edit(summary(tmp_path), old, new)
    with pytest.raises(Exception, match=message):
        _extract(summary(tmp_path), work)


def test_missing_browse_or_image_is_rejected(tmp_path, work):
    folder = _copy(tmp_path)
    for p in folder.glob("BRS-*"):
        p.unlink()
    with pytest.raises(Exception, match="no browse"):
        _extract(summary(tmp_path), work)
    for p in folder.glob("IMG-*"):
        p.unlink()
    with pytest.raises(Exception, match="no image file"):
        _extract(summary(tmp_path), work)


def test_entry_pattern_selects_summary_only():
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(CFG)
    name = re.compile(cfg.get("Search", "FILES_NAMEPATTERN"))
    ext = re.compile(cfg.get("Search", "FILES_EXTPATTERN"))
    assert name.match("summary") and ext.match(".txt")
    assert not name.match("LUT-HH-%s" % STEM)
    assert not ext.match(".kml")


def test_summary_parser():
    values = alos2_files.parse_summary(summary())
    assert values["Pds_ProductID"] == "FBDR1.5GPD"
    assert values["Pdi_L15ProductFileName01"] == "IMG-HH-%s.tif" % STEM
    assert alos2_files.SCENE_ID_RE.match(values["Scs_SceneID"]).group("orbit") == "26978"


def test_eo_name_length_matches_reference():
    ingester = importlib.import_module("alos2_json.ingester_alos2")
    assert len(EO_NAME) == len(ingester.EO_REF_NAME)


def test_packager_zips_manifest_preview_and_whole_folder(tmp_path, monkeypatch, work):
    packager = importlib.import_module("alos2_json.package_alos2_zips")
    inbox, out, products = tmp_path / "INBOX", tmp_path / "OUT", tmp_path / "PRODUCTS"
    shutil.copytree(FIXTURES / FOLDER, inbox / "STAGE_1" / FOLDER)
    out.mkdir()
    products.mkdir()
    prod, met = _extract(inbox / "STAGE_1" / FOLDER / "summary.txt", work)
    json_emitter.emit(met, prod, EO_NAME, str(out), native_product_name=FOLDER)
    prod.writeQuicklook(str(out / (EO_NAME + ".PNG")))
    sp = dict(packager.SPACES, INBOX=inbox, TMPSPACE=tmp_path / "none", DONESPACE=tmp_path / "none")
    monkeypatch.setattr(packager, "SPACES", sp)
    monkeypatch.setattr(packager, "OUTSPACE", out)
    monkeypatch.setattr(packager, "PRODUCTS", products)
    packager.package_one(out / (EO_NAME + ".JSON"))
    with zipfile.ZipFile(products / (EO_NAME + ".ZIP")) as zf:
        names = set(zf.namelist())
        assert all(i.compress_type == zipfile.ZIP_STORED for i in zf.infolist())
    natives = {"measurements/%s" % p.name for p in (FIXTURES / FOLDER).iterdir() if p.is_file()}
    assert names == natives | {EO_NAME + ".JSON", "previews/overviews/%s.PNG" % EO_NAME}
