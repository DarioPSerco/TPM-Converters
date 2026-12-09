"""Structural proof: drive ikonos_json extraction on SYNTHETIC native IKONOS
products, emit the JSON manifest via the common template generator, and assert
the output matches TDS/template/IK2-template.json key-path for key-path, plus
the values the specialization fixes.

Fixtures are SYNTHETIC (see fixtures/SYNTHETIC_FIXTURE_NOTE.md): no real
IKONOS product has been run yet. The footprint is the one of the
specialization's example manifest.
"""
import configparser
import importlib
import json
import os
import re
import shutil
from pathlib import Path

import pytest

from eoSip_converter.esaProducts import metadata as M
from common import json_template
from ikonos_json import ikonos_files, json_emitter, product_ikonos

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "synthetic_ik"
BUNDLE_DIR = FIXTURE_DIR / "ik_bundle"
BUNDLE_TXT = BUNDLE_DIR / "po_2023010112_metadata.txt"
TILED_DIR = FIXTURE_DIR / "ik_tiled"
TILED_TXT = TILED_DIR / "po_1999123_metadata.txt"
IK_TEMPLATE = Path(__file__).resolve().parents[4] / "TDS" / "template" / "IK2-template.json"

BUNDLE_EO_NAME = "IK2_OPER_L1_GEO_BDL_20230101T121314_20230101T121314_0000"
TILED_EO_NAME = "IK2_OPER_L1_GEO_BDL_20030301T105100_20030301T105100_0000"

EXAMPLE_RING = [[-66.44291264, -24.15261009], [-66.44136086, -24.23036597],
                [-66.36391186, -24.22904374], [-66.36551048, -24.15129263],
                [-66.44291264, -24.15261009]]

SAR_KEYS = ["polarisationMode", "polarisationChannel", "rangeResolution",
            "azimuthResolution", "antennaLookDirection", "platformSerialIdentifier"]
OTHER_MISSION_TOKENS = ["GeoEye-1", "WorldView", "QuickBird", "Pleiades", "ICEYE", "KOMPSAT",
                        "COSMO", "RADAR", "PlanetScope", "SkySat", "Rapideye", "GEOSAT"]


def _extract(entry, work_folder):
    prod = product_ikonos.Product_Ikonos(str(entry))
    prod.setDebug(0)
    prod.extractToPath(str(work_folder))
    met = M.Metadata(None)
    prod.extractMetadata(met, None)
    return prod, met


def _feature(entry, eo_name, work_folder):
    prod, met = _extract(entry, work_folder)
    mission, dynamic = json_emitter.build_layers(
        met, prod, eo_name, native_product_name=os.path.basename(str(entry)))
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


def _copy_product(tmp_path, source_dir):
    folder = tmp_path / "product"
    shutil.copytree(source_dir, folder)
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


def test_emitted_json_matches_ik2_template_structure(work):
    _, _, feature = _feature(BUNDLE_TXT, BUNDLE_EO_NAME, work)
    json_template.validate(feature)
    with open(IK_TEMPLATE, encoding="utf-8") as fd:
        reference = json.load(fd)
    got = _key_paths(feature)
    want = _key_paths(reference)
    assert got == want, "missing: %s / extra: %s" % (sorted(want - got), sorted(got - want))


def test_bundle_values(work):
    prod, _, feature = _feature(BUNDLE_TXT, BUNDLE_EO_NAME, work)
    assert json_template.find_placeholders(feature) == []
    props = feature["properties"]
    acq = props["acquisitionInformation"][0]
    pan, ms = acq["acquisitionParameters"]

    assert feature["id"] == props["title"] == BUNDLE_EO_NAME
    assert feature["geometry"] == {"type": "Polygon", "coordinates": [EXAMPLE_RING]}
    assert props["status"] == "ACQUIRED"
    assert props["date"] == "2023-01-01T12:13:14.800Z/2023-01-01T12:13:14.800Z"
    assert props["created"].endswith("Z") and len(props["created"]) == 24
    assert acq["platform"] == {"platformShortName": "IKONOS-2", "orbitType": "LEO"}
    assert acq["instrument"] == {"instrumentShortName": "OSA", "sensorType": "OPTICAL"}

    assert pan["operationalMode"] == "PAN" and ms["operationalMode"] == "MS4B"
    assert pan["resolution"] == 1.0 and ms["resolution"] == 4.0
    for par in (pan, ms):
        assert par["acquisitionType"] == "NOMINAL"
        assert par["beginningDateTime"] == par["endingDateTime"] == "2023-01-01T12:13:14.800Z"
        assert par["orbitNumber"] == 0 and isinstance(par["orbitNumber"], int)
        assert par["orbitDirection"] == "DESCENDING"  # 12:13 UTC at 66.4 W: morning pass
        angles = par["acquisitionAngles"]
        assert angles["illuminationAzimuthAngle"] == 25.0
        assert angles["illuminationElevationAngle"] == 23.0
        assert angles["alongTrackIncidenceAngle"] == pytest.approx(-3.4237, abs=1e-4)
        assert angles["acrossTrackIncidenceAngle"] == pytest.approx(17.4633, abs=1e-4)
    assert pan["wavelengths"] == [{"spectralRange": "VNIR", "startWavelength": 450e-9,
                                   "endWavelength": 900e-9, "discreteWavelengths": [675e-9]}]
    assert ms["wavelengths"] == [
        {"spectralRange": "VIS", "startWavelength": 450e-9, "endWavelength": 530e-9,
         "discreteWavelengths": [490e-9]},
        {"spectralRange": "VNIR", "startWavelength": 520e-9, "endWavelength": 720e-9,
         "discreteWavelengths": [565e-9, 680e-9]},
        {"spectralRange": "NIR", "startWavelength": 760e-9, "endWavelength": 860e-9,
         "discreteWavelengths": [810e-9]},
    ]

    pinfo = props["productInformation"]
    assert pinfo["productType"] == "L1_GEO_BDL"
    assert pinfo["processingLevel"] == "1"
    assert pinfo["processingDate"] == "2023-01-02T00:00:00.000Z"  # Creation Date 01/02/23
    assert pinfo["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/32719"
    assert pinfo["cloudCover"] == 22.0
    assert pinfo["size"] == sum(p.stat().st_size for p in BUNDLE_DIR.iterdir())
    assert len(prod.files) == 5  # metadata, PAN, MS, world file, licence

    step = pinfo["resourceLineage"][0]["processStep"]
    assert len(step) == 1
    step = step[0]
    assert step["description"] == "EOPF-EOS Converter for IKONOS"
    assert step["stepDateTime"]["created"] == props["created"]
    assert step["processor"] == [{"role": "processor", "party": [
        {"name": "EOF-EOS External Data Handling", "type": "CI_Organisation"}]}]
    assert step["reference"] == [{"title": "EOPF-EOS Specialization for IKONOS products",
                                  "edition": "1.0"}]
    assert step["source"] == [{"sourceCitation": {"title": BUNDLE_TXT.name},
                               "processedLevel": {"code": "L1"}}]
    assert step["processingInformation"]["softwareReference"] == {
        "title": "EOPF-EOS Converter for IKONOS", "edition": "1.0.0"}
    assert step["output"] == [{"sourceCitation": {"title": "%s.ZIP" % BUNDLE_EO_NAME}}]

    assert props["links"] == {
        "measurements": [{"href": "/measurements/po_2023010112_pan_0000000.tif",
                          "type": "image/tiff", "title": "Native EO Product", "category": "DATA"}],
        "previews": [{"href": "/previews/overviews/%s.PNG" % BUNDLE_EO_NAME,
                      "type": "image/png", "title": "Preview Image", "category": "OVERVIEW"}],
    }


def test_tiled_values(work):
    prod, _, feature = _feature(TILED_TXT, TILED_EO_NAME, work)
    assert json_template.find_placeholders(feature) == []
    props = feature["properties"]
    pan, ms = props["acquisitionInformation"][0]["acquisitionParameters"]
    pinfo = props["productInformation"]

    assert len(prod.files) == 12
    assert [os.path.basename(f) for f in prod.components[1].images][:4] == [
        "po_1999123_blu_0000000.tif", "po_1999123_blu_0010000.tif",
        "po_1999123_grn_0000000.tif", "po_1999123_grn_0010000.tif"]
    assert pan["beginningDateTime"] == "2003-03-01T10:51:00.000Z"  # minutes only
    assert pinfo["processingDate"] == "2003-03-05T00:00:00.000Z"
    assert pinfo["cloudCover"] == 20.0  # mean of the component values
    assert pinfo["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/4326"
    assert feature["geometry"]["coordinates"] == [EXAMPLE_RING]  # product MBR, two tiles
    assert props["links"]["measurements"][0]["href"] == "/measurements/po_1999123_pan_0000000.tif"


def test_lineage_citation_is_the_entry_file(work):
    _, _, feature = _feature(TILED_TXT, TILED_EO_NAME, work)
    assert json_template.lineage_citation(feature) == TILED_TXT.name


@pytest.mark.parametrize("entry,source,size", [
    (BUNDLE_TXT, "bgrn_0000000.tif", (16, 12)),
    (TILED_TXT, "_ovr.jpg", (16, 12))])
def test_overview_png(tmp_path, entry, source, size, capsys):
    prod = product_ikonos.Product_Ikonos(str(entry))
    png = tmp_path / "overview.PNG"
    prod.writeQuicklook(str(png))
    assert source in capsys.readouterr().out

    from PIL import Image
    with Image.open(png) as im:
        assert im.format == "PNG" and im.mode == "RGBA"
        assert im.size == size
        if entry == BUNDLE_TXT:  # rendered: the zero first column is transparent
            assert im.getpixel((0, 5))[3] == 0
            assert im.getpixel((8, 5))[3] == 255


def test_overview_from_ms_band_images(tmp_path, capsys):
    folder = _copy_product(tmp_path, TILED_DIR)
    (folder / "po_1999123_rgb_0000000_ovr.jpg").unlink()
    prod = product_ikonos.Product_Ikonos(str(folder / TILED_TXT.name))
    assert prod.browse_file is None
    png = tmp_path / "overview.PNG"
    prod.writeQuicklook(str(png))
    assert "red_0000000.tif" in capsys.readouterr().out
    from PIL import Image
    with Image.open(png) as im:
        assert im.size == (16, 12) and im.getpixel((0, 5))[3] == 0


def test_bundle_without_ms_is_rejected(tmp_path):
    folder = _copy_product(tmp_path, BUNDLE_DIR)
    (folder / "po_2023010112_bgrn_0000000.tif").unlink()
    with pytest.raises(Exception, match="without MS component"):
        product_ikonos.Product_Ikonos(str(folder / BUNDLE_TXT.name))


def test_bundle_without_pan_is_rejected(tmp_path):
    folder = _copy_product(tmp_path, BUNDLE_DIR)
    (folder / "po_2023010112_pan_0000000.tif").unlink()
    with pytest.raises(Exception, match="without PAN image"):
        product_ikonos.Product_Ikonos(str(folder / BUNDLE_TXT.name))


@pytest.mark.parametrize("old,new,message", [
    ("Processing Level: Standard Geometrically Corrected", "Processing Level: Precision",
     "only the Standard Geometrically Corrected"),
    ("Image Type: PAN/MSI", "Image Type: PAN", "not a PAN/MSI bundle"),
    ("Sensor: IKONOS-2", "Sensor: QuickBird", "IKONOS-2 only"),
    ("Percent Cloud Cover: 22", "Percent Cloud Cover: 120", "no valid cloud cover"),
    ("Sun Angle Elevation: 23.0 degrees\n", "", "missing Sun Angle Elevation"),
    ("Acquisition Date/Time: 2023-01-01 12:13:14.8 GMT", "Acquisition Date/Time: 01-01-2023",
     "unexpected IKONOS acquisition date/time"),
    ("Latitude: -24.1526100900 degrees", "Latitude: -124.1526100900 degrees", "out of range"),
])
def test_invalid_metadata_is_rejected(tmp_path, work, old, new, message):
    folder = _copy_product(tmp_path, BUNDLE_DIR)
    entry = folder / BUNDLE_TXT.name
    _edit(entry, old, new)
    with pytest.raises(Exception, match=message):
        _extract(entry, work)


def test_component_cloud_cover_needed_without_source_value(tmp_path, work):
    folder = _copy_product(tmp_path, TILED_DIR)
    entry = folder / TILED_TXT.name
    text = "".join(line for line in entry.read_text(encoding="utf-8").splitlines(True)
                   if "Cloud Cover" not in line)
    entry.write_text(text, encoding="utf-8")
    with pytest.raises(Exception, match="no valid cloud cover"):
        _extract(entry, work)


def test_missing_corners_are_rejected(tmp_path, work):
    folder = _copy_product(tmp_path, BUNDLE_DIR)
    entry = folder / BUNDLE_TXT.name
    text = "".join(line for line in entry.read_text(encoding="utf-8").splitlines(True)
                   if "Latitude" not in line)
    entry.write_text(text, encoding="utf-8")
    with pytest.raises(Exception, match="no footprint corners"):
        _extract(entry, work)


def test_entry_must_be_the_product_metadata(tmp_path):
    with pytest.raises(Exception, match="not an IKONOS product metadata file"):
        product_ikonos.Product_Ikonos(str(tmp_path / "po_1_readme.txt"))
    bogus = tmp_path / "po_1_metadata.txt"
    bogus.write_text("hello world\n", encoding="utf-8")
    with pytest.raises(Exception, match="no Sensor"):
        product_ikonos.Product_Ikonos(str(bogus))


def test_other_orders_in_the_folder_are_left_out(tmp_path):
    folder = _copy_product(tmp_path, BUNDLE_DIR)
    for p in TILED_DIR.iterdir():
        shutil.copy(p, folder / p.name)
    prod = product_ikonos.Product_Ikonos(str(folder / BUNDLE_TXT.name))
    names = [os.path.basename(f) for f in prod.files]
    assert names == ["po_2023010112_bgrn_0000000.tif", "po_2023010112_metadata.txt",
                     "po_2023010112_pan_0000000.tfw", "po_2023010112_pan_0000000.tif"]


def test_metadata_parser_sections_and_blocks():
    entries = ikonos_files.parse_metadata(BUNDLE_TXT)
    assert ikonos_files.value(entries, "Sensor") == "IKONOS-2"
    assert ikonos_files.value(entries, "Zone Number", section="Product Order Metadata") == "19"
    assert ikonos_files.value(entries, "Zone Number", section="Source Image Metadata") is None
    (corners,) = ikonos_files.block(entries, "Component Geographic Corner Coordinates")
    assert ikonos_files.coordinates(corners)[0] == (-66.44291264, -24.15261009)
    assert len(ikonos_files.coordinates(corners)) == 4


@pytest.mark.parametrize("text,expected", [
    ("2023-01-01 12:13:14.8 GMT", "2023-01-01T12:13:14.800Z"),
    ("2003-03-01 10:51 GMT", "2003-03-01T10:51:00.000Z"),
    ("2001/07/04T09:05:01Z", "2001-07-04T09:05:01.000Z"),
])
def test_acquisition_parsing(text, expected):
    assert product_ikonos.parse_acquisition(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("01/02/23", "2023-01-02T00:00:00.000Z"),
    ("12/31/99", "1999-12-31T00:00:00.000Z"),
    ("2003-03-05", "2003-03-05T00:00:00.000Z"),
    ("05-Mar-2003", "2003-03-05T00:00:00.000Z"),
    ("someday", None),
])
def test_creation_date_parsing(text, expected):
    assert product_ikonos.parse_creation(text) == expected


def test_incidence_components():
    heading = product_ikonos.track_heading(0.0, "DESCENDING")
    assert heading == pytest.approx(188.1, abs=1e-6)  # 180 + (98.1 - 90) at the equator
    # satellite right of the track: all across, nothing along
    along, across = product_ikonos.incidence_components(heading + 90.0, 60.0, heading)
    assert along == pytest.approx(0.0, abs=1e-4) and across == pytest.approx(30.0, abs=1e-4)
    # satellite ahead: all along
    along, across = product_ikonos.incidence_components(heading, 70.0, heading)
    assert along == pytest.approx(20.0, abs=1e-4) and across == pytest.approx(0.0, abs=1e-4)
    # nadir view: both zero
    assert product_ikonos.incidence_components(10.0, 90.0, heading) == (0.0, 0.0)
    assert product_ikonos.track_heading(0.0, "ASCENDING") == pytest.approx(351.9, abs=1e-6)
    # at the highest latitude of the orbit (180 - 98.1 = 81.9) the track runs west
    assert product_ikonos.track_heading(81.9, "DESCENDING") == pytest.approx(270.0, abs=1.0)


def test_daylight_direction():
    assert product_ikonos.daylight_direction("2003-03-01T10:51:00.000Z", -66.4) == "DESCENDING"
    assert product_ikonos.daylight_direction("2003-03-01T02:00:00.000Z", -66.4) == "ASCENDING"


def test_entry_pattern_selects_the_metadata_only():
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(Path(product_ikonos.__file__).resolve().parent / "ingest_ikonos.cfg")
    name = re.compile(cfg.get("Search", "FILES_NAMEPATTERN"))
    ext = re.compile(cfg.get("Search", "FILES_EXTPATTERN"))
    assert name.match("po_2023010112_metadata")
    assert name.match("PO_1999123_METADATA")
    assert not name.match("po_2023010112_pan_0000000")
    assert not name.match("po_2023010112_readme")
    assert ext.match(".txt") and ext.match(".TXT") and not ext.match(".tif")


def test_packager_selects_the_same_product_files():
    packager = importlib.import_module("ikonos_json.package_ikonos_zips")
    for entry in (BUNDLE_TXT, TILED_TXT):
        prod = product_ikonos.Product_Ikonos(str(entry))
        root = packager.F.product_root(entry)
        assert root == prod.EO_FOLDER
        assert packager.F.product_files(entry, root) == prod.files


def test_wavelength_and_resolution_tables():
    assert set(product_ikonos.WAVELENGTHS) == set(product_ikonos.RESOLUTIONS) == {"PAN", "MS4B"}
    assert sum(len(b) for _, b in product_ikonos.WAVELENGTHS["MS4B"]) == 4
    assert len(product_ikonos.TYPECODE) == 10


def test_sar_fields_and_other_missions_absent(work):
    _, _, feature = _feature(BUNDLE_TXT, BUNDLE_EO_NAME, work)
    paths = _key_paths(feature)
    for key in SAR_KEYS:
        assert not any(key in p for p in paths), "field leaked: %s" % key
    blob = json.dumps(feature)
    for tok in OTHER_MISSION_TOKENS:
        assert tok not in blob, "other-mission token leaked: %s" % tok


def test_only_json_written_to_output_dir(tmp_path, work):
    out = tmp_path / "out"
    out.mkdir()
    prod, met = _extract(BUNDLE_TXT, work)
    json_emitter.emit(met, prod, BUNDLE_EO_NAME, str(out), native_product_name=BUNDLE_TXT.name)
    assert [p.name for p in out.iterdir()] == ["%s.JSON" % BUNDLE_EO_NAME]
