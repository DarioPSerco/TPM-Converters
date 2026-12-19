"""Landsat 8-9 products (USGS Collection 2 product, entry <ID>_MTL.txt):
structure against TDS/template/L08-template.json and the values
"EOPF-EOS Specialization for LANDSAT 8 Products" fixes. Fixture is
SYNTHETIC, modelled on the reference product
LC08_L2SR_208039_20190329_20201016_02_T2 (see
fixtures/SYNTHETIC_FIXTURE_NOTE.md).
"""
import configparser
import importlib
import json
import re
import shutil
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

from eoSip_converter.esaProducts import metadata as M
from common import json_template, spaces
from landsat8_json import json_emitter, landsat8_files, product_landsat8

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "synthetic_ls8"
TEMPLATE = Path(__file__).resolve().parents[4] / "TDS" / "template" / "L08-template.json"
CFG = Path(product_landsat8.__file__).resolve().parent / "ingest_landsat8.cfg"

PID = "LC08_L2SR_208039_20190329_20201016_02_T2"
EO_NAME = "L08_OPER_L2_SP__MSP_20190329T114110_20190329T114110_0000"


def mtl(root=FIXTURES, pid=PID):
    return root / pid / (pid + "_MTL.txt")


def _extract(entry, work):
    prod = product_landsat8.Product_Landsat8(str(entry))
    prod.setDebug(0)
    prod.extractToPath(str(work))
    met = M.Metadata(None)
    prod.extractMetadata(met, None)
    return prod, met


def _feature(entry, work, eo_name=EO_NAME):
    prod, met = _extract(entry, work)
    feature = json_emitter.build(met, prod, eo_name, native_product_name=prod.product)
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


def _copy(tmp_path, pid=PID):
    """Copy of the fixture product, renamed to pid (files and MTL ids)."""
    folder = tmp_path / pid
    shutil.copytree(FIXTURES / PID, folder)
    if pid != PID:
        for p in list(folder.iterdir()):
            p.rename(folder / p.name.replace(PID, pid))
        text = mtl(tmp_path, pid).read_text(encoding="latin-1").replace(PID, pid)
        mtl(tmp_path, pid).write_text(text, encoding="latin-1")
    return folder


def _edit(path, old, new):
    text = path.read_text(encoding="latin-1")
    assert old in text, old
    path.write_text(text.replace(old, new), encoding="latin-1")


def _maker():
    fixtures = str(FIXTURES.parent)
    sys.path.insert(0, fixtures)
    try:
        return importlib.import_module("make_synthetic_ls8")
    finally:
        sys.path.remove(fixtures)


@pytest.fixture
def work(tmp_path):
    folder = tmp_path / "work"
    folder.mkdir()
    return folder


def test_emitted_json_matches_template_structure(work):
    _, _, feature = _feature(mtl(), work)
    json_template.validate(feature)
    with open(TEMPLATE, encoding="utf-8") as fd:
        reference = json.load(fd)
    assert _key_paths(feature) == _key_paths(reference)
    assert feature["id"] == reference["id"]
    assert feature["geometry"] == reference["geometry"]


def test_l2sr_values(work):
    prod, _, feature = _feature(mtl(), work)
    props = feature["properties"]
    assert feature["id"] == props["title"] == EO_NAME
    # STAC data footprint, counter-clockwise
    assert feature["geometry"]["coordinates"][0][0] == [-18.235497338382746, 31.350571852503666]
    assert len(feature["geometry"]["coordinates"][0]) == 5
    assert props["date"] == "2019-03-29T11:41:10.962Z/2019-03-29T11:41:10.962Z"

    oli, tirs = props["acquisitionInformation"]
    assert oli["platform"] == tirs["platform"] == {"platformShortName": "Landsat-8", "orbitType": "LEO"}
    assert oli["instrument"] == {"instrumentShortName": "OLI", "sensorType": "OPTICAL"}
    assert tirs["instrument"] == {"instrumentShortName": "TIRS", "sensorType": "OPTICAL"}
    [oli_ap], [tirs_ap] = oli["acquisitionParameters"], tirs["acquisitionParameters"]
    assert {k: v for k, v in oli_ap.items() if k != "wavelengths"} == {
        "acquisitionType": "NOMINAL",
        "beginningDateTime": "2019-03-29T11:41:10.962Z",
        "endingDateTime": "2019-03-29T11:41:10.962Z",
        "operationalMode": "MS",
        "resolution": 30.0,
        # no absolute orbit in the product: the WRS-2 path
        "orbitNumber": 208,
        # ANG ephemeris: ECEF Z decreasing
        "orbitDirection": "DESCENDING",
        "acquisitionAngles": {"illuminationAzimuthAngle": 136.04421135,
                              "illuminationElevationAngle": 55.13191254},
    }
    # USGS station LGN is not in the allowed list
    assert "acquisitionStation" not in oli_ap
    assert tirs_ap["operationalMode"] == "MS2B"
    # Table 15, grouped as the example
    assert oli_ap["wavelengths"] == [
        {"spectralRange": "VNIR", "startWavelength": 500e-09, "endWavelength": 680e-09,
         "discreteWavelengths": [590e-09]},
        {"spectralRange": "VIS", "startWavelength": 430e-09, "endWavelength": 670e-09,
         "discreteWavelengths": [440e-09, 480e-09, 560e-09, 655e-09]},
        {"spectralRange": "NIR", "startWavelength": 850e-09, "endWavelength": 880e-09,
         "discreteWavelengths": [865e-09]},
        {"spectralRange": "SWIR", "startWavelength": 1360e-09, "endWavelength": 2290e-09,
         "discreteWavelengths": [1370e-09, 1610e-09, 2200e-09]},
    ]
    assert tirs_ap["wavelengths"] == [
        {"spectralRange": "TIR", "startWavelength": 10600e-09, "endWavelength": 12500e-09,
         "discreteWavelengths": [10900e-09, 12000e-09]}]

    pi = props["productInformation"]
    assert (pi["productType"], pi["processingLevel"]) == ("L2_SP__MSP", "2")
    assert pi["processingDate"] == "2020-10-16T05:22:15.000Z"
    assert pi["cloudCover"] == 13.94
    assert pi["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/32628"
    files = [p for p in (FIXTURES / PID).rglob("*") if p.is_file()]
    assert pi["size"] == prod.tmpSize == sum(p.stat().st_size for p in files)
    [step] = pi["resourceLineage"][0]["processStep"]
    assert step["description"] == "EOPF-EOS Converter for LANDSAT"
    assert step["stepDateTime"]["created"] == props["created"]
    assert step["reference"] == [{"title": "EOPF-EOS Specialization for LANDSAT 8 Products", "edition": "1.0"}]
    assert step["source"] == [{"sourceCitation": {"title": PID}, "processedLevel": {"code": "L2"}}]
    assert step["output"][0]["sourceCitation"]["title"] == EO_NAME + ".ZIP"

    links = props["links"]
    assert links["measurements"] == [{"href": "/measurements/%s_SR_B1.TIF" % PID, "type": "image/tiff",
                                      "title": "Native EO Product", "category": "DATA"}]
    assert links["previews"] == [{"href": "/previews/overviews/%s_BID.JPG" % EO_NAME, "type": "image/jpeg",
                                  "title": "Product browse Default Quicklook", "category": "OVERVIEW"}]
    assert "quality" not in links


@pytest.mark.parametrize("level, expected, processing", [
    ("L1TP", "L1_ORT_MSP", "1"),
    ("L1GT", "L1_GEO_MSP", "1"),
    ("L1GS", "L1_GEO_MSP", "1"),
    ("L2SP", "L2_SP__MSP", "2"),
    ("L2SR", "L2_SP__MSP", "2"),
])
def test_product_types_table_2(tmp_path, work, level, expected, processing):
    pid = PID.replace("L2SR", level)
    _copy(tmp_path, pid)
    text = mtl(tmp_path, pid).read_text(encoding="latin-1").replace('PROCESSING_LEVEL = "L2SR"', 'PROCESSING_LEVEL = "%s"' % level)
    mtl(tmp_path, pid).write_text(text, encoding="latin-1")
    _, met = _extract(mtl(tmp_path, pid), work)
    assert met.getMetadataValue(M.METADATA_TYPECODE) == expected
    assert met.getMetadataValue(M.METADATA_PROCESSING_LEVEL) == processing
    assert met.getMetadataValue(product_landsat8.PROCESSED_LEVEL_CODE) == "L%s" % processing


@pytest.mark.parametrize("letter, sensor, expected", [
    ("O", "OLI", ["OLI"]),
    ("T", "TIRS", ["TIRS"]),
])
def test_single_instrument_products(tmp_path, work, letter, sensor, expected):
    pid = PID.replace("LC08", "L%s08" % letter)
    _copy(tmp_path, pid)
    _edit(mtl(tmp_path, pid), 'SENSOR_ID = "OLI_TIRS"', 'SENSOR_ID = "%s"' % sensor)
    _, _, feature = _feature(mtl(tmp_path, pid), work)
    json_template.validate(feature)
    assert [a["instrument"]["instrumentShortName"]
            for a in feature["properties"]["acquisitionInformation"]] == expected


def test_landsat9(tmp_path, work):
    pid = PID.replace("LC08", "LC09")
    _copy(tmp_path, pid)
    _edit(mtl(tmp_path, pid), 'SPACECRAFT_ID = "LANDSAT_8"', 'SPACECRAFT_ID = "LANDSAT_9"')
    _, met = _extract(mtl(tmp_path, pid), work)
    assert met.getMetadataValue(M.METADATA_PLATFORM) == "Landsat-9"
    assert met.getMetadataValue(M.METADATA_PLATFORM_ID) == "9"


def test_direction_falls_back_to_wrs_row(tmp_path, work):
    folder = _copy(tmp_path)
    (folder / (PID + "_ANG.txt")).unlink()
    _, met = _extract(mtl(tmp_path), work)
    assert met.getLocalAttributeValue("acquisitions")[0]["orbitDirection"] == "DESCENDING"
    _edit(mtl(tmp_path), "WRS_ROW = 39", "WRS_ROW = 180")
    _, met = _extract(mtl(tmp_path), work)
    assert met.getLocalAttributeValue("acquisitions")[0]["orbitDirection"] == "ASCENDING"


def test_ephemeris_direction(tmp_path):
    ang = tmp_path / "x_ANG.txt"
    ang.write_text("GROUP = EPHEMERIS\n  EPHEMERIS_ECEF_Z = ( 1.0,  2.0,\n   3.0)\nEND_GROUP = EPHEMERIS\n")
    assert landsat8_files.ephemeris_direction(ang) == "ASCENDING"
    assert landsat8_files.ephemeris_direction(FIXTURES / PID / (PID + "_ANG.txt")) == "DESCENDING"


def test_footprint_falls_back_to_mtl_corners(tmp_path, work):
    folder = _copy(tmp_path)
    (folder / (PID + "_SR_stac.json")).unlink()
    _, met = _extract(mtl(tmp_path), work)
    ring = met.getLocalAttributeValue("footprintRing")
    assert sorted(ring[:-1]) == sorted([[-18.7538, 31.34023], [-18.67334, 29.20599],
                                        [-16.27716, 29.25036], [-16.30521, 31.38854]])


def test_crs_falls_back_to_mtl_utm_zone(tmp_path, work):
    folder = _copy(tmp_path)
    (folder / (PID + "_SR_B1.TIF")).write_bytes(_maker().geotiff(None))
    _, met = _extract(mtl(tmp_path), work)
    assert met.getLocalAttributeValue("referenceSystemIdentifier") == "http://www.opengis.net/def/crs/EPSG/0/32628"


def test_station_in_allowed_list_is_written(tmp_path, work):
    _copy(tmp_path)
    _edit(mtl(tmp_path), 'STATION_ID = "LGN"', 'STATION_ID = "KSE"')
    _, met = _extract(mtl(tmp_path), work)
    assert met.getLocalAttributeValue("acquisitions")[0]["acquisitionStation"] == "KSE"


@pytest.mark.parametrize("old, new, message", [
    ('SPACECRAFT_ID = "LANDSAT_8"', 'SPACECRAFT_ID = "LANDSAT_7"', "SPACECRAFT_ID"),
    ('SENSOR_ID = "OLI_TIRS"', 'SENSOR_ID = "ETM"', "SENSOR_ID"),
    ('PROCESSING_LEVEL = "L2SR"', 'PROCESSING_LEVEL = "L1TP"', "PROCESSING_LEVEL"),
    ("DATE_ACQUIRED = 2019-03-29", "DATE_ACQUIRED = 29/03/2019", "DATE_ACQUIRED"),
    ("WRS_PATH = 208", "WRS_PATH = ", "WRS_PATH"),
])
def test_invalid_metadata_is_rejected(tmp_path, work, old, new, message):
    _copy(tmp_path)
    _edit(mtl(tmp_path), old, new)
    with pytest.raises(Exception, match=message):
        _extract(mtl(tmp_path), work)


def test_missing_browse_is_rejected(tmp_path, work):
    folder = _copy(tmp_path)
    (folder / (PID + "_thumb_large.jpeg")).unlink()
    with pytest.raises(Exception, match="no browse"):
        _extract(mtl(tmp_path), work)


def test_not_a_landsat8_mtl_is_rejected():
    with pytest.raises(Exception, match="not a Landsat 8-9"):
        product_landsat8.Product_Landsat8("LE07_L1TP_177024_19990711_20200111_02_T1_MTL.txt")


def test_entry_pattern_selects_landsat8_mtl_only():
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(CFG)
    name = re.compile(cfg.get("Search", "FILES_NAMEPATTERN"))
    ext = re.compile(cfg.get("Search", "FILES_EXTPATTERN"))
    assert name.match(PID + "_MTL") and ext.match(".txt")
    assert name.match("LC09_L1TP_191029_20230615_20230623_02_T1_MTL")
    for other in ("_ANG", "_MTL.xml", "_SR_stac"):
        assert not name.match(PID + other)
    assert not name.match("LE07_L1TP_177024_19990711_20200111_02_T1_MTL")
    assert not ext.match(".xml")


def test_eo_name_length_matches_reference():
    ingester = importlib.import_module("landsat8_json.ingester_landsat8")
    assert len(EO_NAME) == len(ingester.EO_REF_NAME)


def test_tar_delivery_is_staged(tmp_path):
    """A <ID>.tar in INBOX (files at the top level) is unpacked into
    TMPSPACE/STAGE_<n>/<ID>/."""
    inbox, tmp = tmp_path / "INBOX", tmp_path / "TMP"
    inbox.mkdir()
    tmp.mkdir()
    with tarfile.open(inbox / (PID + ".tar"), "w") as tf:
        for p in sorted((FIXTURES / PID).iterdir()):
            tf.add(p, p.name)
    sp = {"INBOX": inbox, "TMPSPACE": tmp, "EXTPATTERN": r"(?i)^\.txt$"}
    [(archive, unit)] = spaces.expand_zips(sp)
    assert unit == tmp / "STAGE_1" / PID
    assert (unit / (PID + "_MTL.txt")).is_file()


def test_packager_layout(tmp_path, monkeypatch, work):
    packager = importlib.import_module("landsat8_json.package_landsat8_zips")
    inbox, out, products = tmp_path / "INBOX", tmp_path / "OUT", tmp_path / "PRODUCTS"
    shutil.copytree(FIXTURES / PID, inbox / "STAGE_1" / PID)
    out.mkdir()
    products.mkdir()
    prod, met = _extract(inbox / "STAGE_1" / PID / (PID + "_MTL.txt"), work)
    json_emitter.emit(met, prod, EO_NAME, str(out), native_product_name=PID)
    prod.writePreviews(str(out), EO_NAME)
    sp = dict(packager.SPACES, INBOX=inbox, TMPSPACE=tmp_path / "none", DONESPACE=tmp_path / "none")
    monkeypatch.setattr(packager, "SPACES", sp)
    monkeypatch.setattr(packager, "OUTSPACE", out)
    monkeypatch.setattr(packager, "PRODUCTS", products)
    packager.package_one(out / (EO_NAME + ".JSON"))
    links = json.loads((out / (EO_NAME + ".JSON")).read_text(encoding="utf-8"))["properties"]["links"]
    with zipfile.ZipFile(products / (EO_NAME + ".ZIP")) as zf:
        names = set(zf.namelist())
        assert all(i.compress_type == zipfile.ZIP_STORED for i in zf.infolist())
    hrefs = {l["href"].lstrip("/") for group in links.values() for l in group}
    natives = {"measurements/%s" % p.name for p in (FIXTURES / PID).iterdir() if p.is_file()}
    assert names == natives | hrefs | {EO_NAME + ".JSON"}
