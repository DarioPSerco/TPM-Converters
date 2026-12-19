"""Structural proof: drive alos1_json extraction on a SYNTHETIC ALOS-1 PRISM
Level 0 product, emit the JSON manifest via the common template generator,
and assert the output matches TDS/template/AL1-template.json key-path for
key-path (scene entries and polygons compared by shape, not by count), plus
the values the specialization fixes.

Fixture is SYNTHETIC (see fixtures/SYNTHETIC_FIXTURE_NOTE.md).
"""
import configparser
import importlib
import json
import re
import shutil
from pathlib import Path

import pytest
from PIL import Image

from eoSip_converter.esaProducts import metadata as M
from common import json_template
from alos1_json import alos1_files, json_emitter, product_alos1

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "synthetic_al1"
PRODUCT_NAME = "AL1_OESR_PSM_OB2_0P_20070911T063033_20070911T063045_008682_0212_0001"
PRODUCT_DIR = FIXTURE_DIR / PRODUCT_NAME
INVENTORY = PRODUCT_DIR / "IVPSMHEOC20071114001.CSV"
AL_TEMPLATE = Path(__file__).resolve().parents[4] / "TDS" / "template" / "AL1-template.json"

EO_NAME = "AL1_OPER_L0_MD2_PAN_20070911T063033_20070911T063044_0000"

SAR_KEYS = ["polarisationMode", "polarisationChannel", "rangeResolution",
            "azimuthResolution", "antennaLookDirection", "platformSerialIdentifier"]
OTHER_MISSION_TOKENS = ["GeoEye-1", "WorldView", "QuickBird", "Pleiades", "ICEYE", "KOMPSAT",
                        "COSMO", "RADAR", "PlanetScope", "SkySat", "Rapideye", "GEOSAT", "IKONOS",
                        "IRS-P"]


def _extract(entry, work_folder):
    prod = product_alos1.Product_Alos1(str(entry))
    prod.setDebug(0)
    prod.extractToPath(str(work_folder))
    met = M.Metadata(None)
    prod.extractMetadata(met, None)
    return prod, met


def _feature(entry, work_folder, eo_name=EO_NAME):
    prod, met = _extract(entry, work_folder)
    mission, dynamic = json_emitter.build_layers(
        met, prod, eo_name, native_product_name=prod.productFolderName)
    feature = json_template.build(mission, dynamic, template_path=json_emitter.TEMPLATE_PATH)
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
    return paths


def _shape(paths):
    """Key paths with the scene entries (acquisitionParameters[1..]) and the
    polygons / their points collapsed: compares structure, not counts."""
    out = set()
    for p in paths:
        p = re.sub(r"acquisitionParameters\[[1-9]\d*\]", "acquisitionParameters[N]", p)
        p = re.sub(r"coordinates(\[\d+\])+", "coordinates[...]", p)
        out.add(p)
    return out


def _copy_product(tmp_path):
    folder = tmp_path / PRODUCT_NAME
    shutil.copytree(PRODUCT_DIR, folder)
    return folder


def _edit(path, old, new):
    text = path.read_text(encoding="latin-1")
    assert old in text, old
    path.write_text(text.replace(old, new), encoding="latin-1")


@pytest.fixture
def work(tmp_path):
    folder = tmp_path / "work"
    folder.mkdir()
    return folder


def test_emitted_json_matches_al1_template_structure(work):
    _, _, feature = _feature(INVENTORY, work)
    json_template.validate(feature)
    with open(AL_TEMPLATE, encoding="utf-8") as fd:
        reference = json.load(fd)
    got = _shape(_key_paths(feature))
    want = _shape(_key_paths(reference))
    assert got == want, "missing: %s / extra: %s" % (sorted(want - got), sorted(got - want))


def test_stripline_values(work):
    prod, _, feature = _feature(INVENTORY, work)
    assert json_template.find_placeholders(feature) == []
    props = feature["properties"]
    acq = props["acquisitionInformation"][0]
    params = acq["acquisitionParameters"]

    assert feature["id"] == props["title"] == EO_NAME
    assert props["status"] == "ACQUIRED"
    assert props["date"] == "2007-09-11T06:30:33.996Z/2007-09-11T06:30:44.760Z"
    assert acq["platform"] == {"platformShortName": "ALOS-1", "orbitType": "LEO"}
    assert acq["instrument"] == {"instrumentShortName": "PRISM", "sensorType": "OPTICAL"}

    # 1 strip entry + 6 scenes (3 frames x nadir / backward view)
    assert len(params) == 7
    strip = params[0]
    assert strip["beginningDateTime"] == "2007-09-11T06:30:33.996Z"
    assert strip["endingDateTime"] == "2007-09-11T06:30:44.760Z"
    assert strip["acquisitionType"] == "NOMINAL"
    assert strip["acquisitionStation"] == "HAJ"
    assert strip["operationalMode"] == "PAN"
    assert strip["resolution"] == 2.5
    assert strip["orbitNumber"] == 8682
    assert strip["orbitDirection"] == "DESCENDING"
    assert strip["wavelengths"] == [{"spectralRange": "VNIR", "startWavelength": 520e-9,
                                     "endWavelength": 770e-9, "discreteWavelengths": [645e-9]}]
    # middle scene in time: frame 1975 nadir
    assert strip["acquisitionAngles"] == {"illuminationAzimuthAngle": 203.0,
                                          "illuminationElevationAngle": 16.0}

    first, backward = params[1], params[4]
    assert set(first) == {"beginningDateTime", "endingDateTime", "acquisitionType",
                          "orbitDirection", "orbitNumber", "acquisitionAngles"}
    assert first["beginningDateTime"] == "2007-09-11T06:30:33.996Z"
    assert first["endingDateTime"] == "2007-09-11T06:30:36.552Z"
    assert first["acquisitionAngles"] == {"illuminationAzimuthAngle": 204.0,
                                          "illuminationElevationAngle": 16.0}
    assert backward["acquisitionAngles"] == {"illuminationAzimuthAngle": 215.0,
                                             "illuminationElevationAngle": 13.0}

    pi = props["productInformation"]
    assert pi["productType"] == "L0_MD2_PAN"
    assert pi["processingLevel"] == "0"
    assert pi["timeliness"] == "NOMINAL"
    assert pi["processingDate"] == "2007-09-11T07:17:42.000Z"
    assert pi["size"] == prod.tmpSize == sum(p.stat().st_size for p in PRODUCT_DIR.iterdir())
    assert "referenceSystemIdentifier" not in pi
    step = pi["resourceLineage"][0]["processStep"][0]
    assert step["source"][0]["sourceCitation"]["title"] == PRODUCT_NAME
    assert step["source"][0]["processedLevel"]["code"] == "L0"
    assert step["output"][0]["sourceCitation"]["title"] == "%s.ZIP" % EO_NAME
    assert step["stepDateTime"]["created"] == props["created"]

    links = props["links"]
    assert links["measurements"] == [{
        "href": "/measurements/AL_PSM_33_N_H_W0596212001-06_0000.000",
        "type": "application/octet-stream", "title": "Native EO Product", "category": "DATA"}]
    assert links["previews"][0]["href"] == "/previews/overviews/%s.JPG" % EO_NAME
    assert links["previews"][0]["type"] == "image/jpeg"
    assert links["quality"] == [{"href": "/quality/IVPSMHEOC20071114001.CSV", "type": "text/csv",
                                 "title": "IVPSMHEOC20071114001.CSV", "category": "QUALITY"}]


def test_multipolygon_one_ccw_polygon_per_scene(work):
    _, _, feature = _feature(INVENTORY, work)
    geometry = feature["geometry"]
    assert geometry["type"] == "MultiPolygon"
    assert len(geometry["coordinates"]) == 6
    for polygon in geometry["coordinates"]:
        assert len(polygon) == 1
        ring = polygon[0]
        assert len(ring) == 5 and ring[0] == ring[-1]
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:]))
        assert area > 0
    # first scene: corners UL, UR, LR, LL are clockwise in lon / lat, so the
    # ring is reversed to UL, LL, LR, UR
    assert geometry["coordinates"][0][0] == [[102.754, 78.664], [101.669, 78.438],
                                             [103.997, 77.974], [105.085, 78.191],
                                             [102.754, 78.664]]


def test_ob1_is_md1(tmp_path, work):
    folder = _copy_product(tmp_path)
    for p in folder.iterdir():
        if p.name.endswith("_STRP") or p.suffix.upper() == ".CSV":
            _edit(p, "OB2", "OB1")
    _, met = _extract(folder / INVENTORY.name, work)
    assert met.getMetadataValue(M.METADATA_TYPECODE) == "L0_MD1_PAN"


def test_overview_stacks_nadir_thumbnails(tmp_path, work):
    prod, _ = _extract(INVENTORY, work)
    # the last nadir scene has no thumbnail: trimmed
    paths = prod.overview_thumbnails()
    assert [Path(p).name for p in paths] == ["TNALPSMW086821970.jpg", "TNALPSMW086821975.jpg"]
    out = tmp_path / "ov.JPG"
    prod.writeQuicklook(str(out))
    with Image.open(out) as im:
        assert im.format == "JPEG"
        assert im.size == (80, 68)


def test_overview_gap_is_a_black_band(tmp_path, work):
    folder = _copy_product(tmp_path)
    (folder / "TNALPSMW086821975.jpg").unlink()
    Image.new("L", (80, 34), 200).save(folder / "TNALPSMW086821980.jpg", "JPEG")
    text = (folder / INVENTORY.name).read_text(encoding="latin-1")
    rows = text.splitlines()
    fields = rows[2].split(",")
    fields[63] = "TNALPSMW086821980.jpg"
    rows[2] = ",".join(fields)
    (folder / INVENTORY.name).write_text("\n".join(rows) + "\n", encoding="latin-1")
    prod, _ = _extract(folder / INVENTORY.name, work)
    out = tmp_path / "ov.JPG"
    prod.writeQuicklook(str(out))
    with Image.open(out) as im:
        assert im.size == (80, 102)
        assert im.getpixel((40, 51)) < 20      # missing middle thumbnail
        assert im.getpixel((40, 85)) > 150


def test_missing_data_file_is_rejected(tmp_path):
    folder = _copy_product(tmp_path)
    (folder / "AL_PSM_34_N_H_W0596212001-06_0001.001").unlink()
    with pytest.raises(Exception, match="missing"):
        product_alos1.Product_Alos1(str(folder / INVENTORY.name))


def test_truncated_data_file_is_rejected(tmp_path):
    folder = _copy_product(tmp_path)
    (folder / "AL_PSM_33_N_H_W0596212001-06_0000.000").write_bytes(b"x")
    with pytest.raises(Exception, match="bytes"):
        product_alos1.Product_Alos1(str(folder / INVENTORY.name))


def test_file_of_the_delivery_list_missing_is_rejected(tmp_path):
    folder = _copy_product(tmp_path)
    (folder / "L0RNW0596212001-06_HEOC_PSM_HEOC").unlink()
    with pytest.raises(Exception, match="delivery list"):
        product_alos1.Product_Alos1(str(folder / INVENTORY.name))


def test_no_status_file_is_rejected(tmp_path):
    folder = _copy_product(tmp_path)
    for p in folder.glob("*_STRP"):
        p.unlink()
    _edit(folder / "FRFTP000000W0596212001-06PSM.001", "AL_PSM_33_N_H_W0596212001-06_STRP", "x")
    with pytest.raises(Exception, match="status file"):
        product_alos1.Product_Alos1(str(folder / INVENTORY.name))


@pytest.mark.parametrize("old, new, message", [
    (",PSM,", ",AV2,", "PRISM"),
    (",OB2,", ",OB3,", "observation mode"),
    (",8682,D,", ",8682,X,", "orbit direction"),
    ("20070911 06:30:33.996", "2007-09-11 bad", "date/time"),
])
def test_invalid_inventory_is_rejected(tmp_path, work, old, new, message):
    folder = _copy_product(tmp_path)
    _edit(folder / INVENTORY.name, old, new)
    if old == ",OB2,":
        for p in folder.glob("*_STRP"):
            _edit(p, "OPERATION_MODE=OB2", "OPERATION_MODE=OB3")
    with pytest.raises(Exception, match=message):
        _extract(folder / INVENTORY.name, work)


def test_mode_mismatch_with_status_files_is_rejected(tmp_path, work):
    folder = _copy_product(tmp_path)
    _edit(folder / "AL_PSM_33_N_H_W0596212001-06_STRP", "OPERATION_MODE=OB2", "OPERATION_MODE=OB1")
    with pytest.raises(Exception, match="status files"):
        _extract(folder / INVENTORY.name, work)


def test_unmapped_station_is_left_out(tmp_path, work, capsys):
    folder = _copy_product(tmp_path)
    _edit(folder / INVENTORY.name, ",HEOC,", ",XXXX,")
    _, _, feature = _feature(folder / INVENTORY.name, work)
    assert "acquisitionStation" not in feature["properties"]["acquisitionInformation"][0][
        "acquisitionParameters"][0]
    assert "WARNING" in capsys.readouterr().out


def test_entry_must_be_the_inventory(tmp_path):
    with pytest.raises(Exception, match="inventory"):
        product_alos1.Product_Alos1(str(PRODUCT_DIR / "AL_PSM_33_N_H_W0596212001-06_STRP"))


def test_inventory_time_parsing():
    assert product_alos1.parse_inventory_time("20070911 06:30:33.996") == "2007-09-11T06:30:33.996Z"
    assert product_alos1.parse_inventory_time("20070911 06:30:33") == "2007-09-11T06:30:33.000Z"
    assert product_alos1.parse_generation_date("2007-09-11T07:17:42Z") == "2007-09-11T07:17:42.000Z"


def test_entry_pattern_selects_the_inventory_only():
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(Path(product_alos1.__file__).resolve().parent / "ingest_alos1.cfg")
    name = re.compile(cfg.get("Search", "FILES_NAMEPATTERN"))
    ext = re.compile(cfg.get("Search", "FILES_EXTPATTERN"))
    assert name.match("IVPSMADEN20071114003")
    assert name.match("IVPSMHEOC20071114001")
    assert not name.match("FRFTP000000W0596212001-06PSM")
    assert not name.match("TNALPSMW086821970")
    assert ext.match(".CSV") and ext.match(".csv") and not ext.match(".jpg")


def test_packager_selects_the_same_product_files():
    packager = importlib.import_module("alos1_json.package_alos1_zips")
    prod = product_alos1.Product_Alos1(str(INVENTORY))
    assert packager.F.product_root(INVENTORY) == prod.EO_FOLDER
    assert packager.F.product_files(INVENTORY, prod.EO_FOLDER) == prod.files
    assert packager.inventory_of(PRODUCT_DIR) == INVENTORY


def test_typecodes_are_ten_characters():
    assert all(len(t) == 10 for t in product_alos1.TYPECODES.values())
    assert set(product_alos1.TYPECODES.values()) == {"L0_MD1_PAN", "L0_MD2_PAN"}


def test_sar_fields_and_other_missions_absent(work):
    _, _, feature = _feature(INVENTORY, work)
    paths = _key_paths(feature)
    for key in SAR_KEYS:
        assert not any(key in p for p in paths), "field leaked: %s" % key
    blob = json.dumps(feature)
    for tok in OTHER_MISSION_TOKENS:
        assert tok not in blob, "other-mission token leaked: %s" % tok


def test_only_json_written_to_output_dir(tmp_path, work):
    out = tmp_path / "out"
    out.mkdir()
    prod, met = _extract(INVENTORY, work)
    json_emitter.emit(met, prod, EO_NAME, str(out), native_product_name=PRODUCT_NAME)
    assert [p.name for p in out.iterdir()] == ["%s.JSON" % EO_NAME]
