"""Landsat products (ESA archive package, entry <P>.MTR.XML): structure against
TDS/template/L02-, L07-, L08-template.json and the values the two
specializations (LANDSAT 1-7, LANDSAT 8) fix. Fixtures are SYNTHETIC, see
fixtures/SYNTHETIC_FIXTURE_NOTE.md.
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
from landsat_json import json_emitter, landsat_files, product_landsat

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "synthetic_ls"
TEMPLATES = Path(__file__).resolve().parents[4] / "TDS" / "template"
CFG = Path(product_landsat.__file__).resolve().parent / "ingest_landsat.cfg"

LS02 = "LS02_RFUI_MSS_GEO_1P_19780522T063948"
LS07 = "LS07_RFUI_ETM_GTC_1P_19990711T081637"

EO = {
    LS02: "L02_OPER_L1_GEO_MS__19780522T063948_19780522T064018_0000",
    LS07: "L07_OPER_L1_ORT_MSP_19990711T081637_19990711T081705_0000",
}
TEMPLATE = {LS02: "L02-template.json", LS07: "L07-template.json"}


def mtr(scene, root=FIXTURES):
    return root / scene / (scene + ".MTR.XML")


def _extract(entry, work):
    prod = product_landsat.Product_Landsat(str(entry))
    prod.setDebug(0)
    prod.extractToPath(str(work))
    met = M.Metadata(None)
    prod.extractMetadata(met, None)
    return prod, met


def _feature(entry, work, eo_name):
    prod, met = _extract(entry, work)
    feature = json_emitter.build(met, prod, eo_name, native_product_name=prod.productFolderName)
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


def _copy(tmp_path, scene):
    folder = tmp_path / scene
    shutil.copytree(FIXTURES / scene, folder)
    return folder


def _edit(path, old, new):
    text = path.read_text(encoding="latin-1")
    assert old in text, old
    path.write_text(text.replace(old, new), encoding="latin-1")


def _mtl(folder):
    return Path(landsat_files.find_mtl(str(folder)))


@pytest.fixture
def work(tmp_path):
    folder = tmp_path / "work"
    folder.mkdir()
    return folder


@pytest.mark.parametrize("scene", [LS02, LS07])
def test_emitted_json_matches_template_structure(work, scene):
    _, _, feature = _feature(mtr(scene), work, EO[scene])
    json_template.validate(feature)
    with open(TEMPLATES / TEMPLATE[scene], encoding="utf-8") as fd:
        reference = json.load(fd)
    assert _key_paths(feature) == _key_paths(reference)
    assert feature["id"] == reference["id"]


def test_ls07_etm_values(work):
    prod, _, feature = _feature(mtr(LS07), work, EO[LS07])
    props = feature["properties"]
    assert feature["id"] == props["title"] == EO[LS07]
    assert feature["geometry"] == {"type": "Polygon", "coordinates": [[
        [36.5815, 52.6681], [35.913, 51.0829], [38.4368, 50.7142], [39.1911, 52.2862], [36.5815, 52.6681]]]}
    assert props["status"] == "ACQUIRED"
    assert props["date"] == "1999-07-11T08:16:37.000Z/1999-07-11T08:17:05.000Z"

    [ai] = props["acquisitionInformation"]
    assert ai["platform"] == {"platformShortName": "Landsat-7", "orbitType": "LEO"}
    assert ai["instrument"] == {"instrumentShortName": "ETM+", "sensorType": "OPTICAL"}
    [ap] = ai["acquisitionParameters"]
    assert {k: v for k, v in ap.items() if k != "wavelengths"} == {
        "acquisitionType": "NOMINAL",
        "beginningDateTime": "1999-07-11T08:16:37.000Z",
        "endingDateTime": "1999-07-11T08:17:05.000Z",
        "operationalMode": "MS",
        "acquisitionStation": "FUI",
        "resolution": 30.0,
        "orbitNumber": 1263,
        "orbitDirection": "DESCENDING",
        "acquisitionAngles": {"illuminationAzimuthAngle": 145.414, "illuminationElevationAngle": 56.7824},
    }
    # Table 16 (Landsat 7 rows), grouped as the example
    assert ap["wavelengths"] == [
        {"spectralRange": "VNIR", "startWavelength": 520e-09, "endWavelength": 900e-09,
         "discreteWavelengths": [710e-09]},
        {"spectralRange": "VIS", "startWavelength": 450e-09, "endWavelength": 690e-09,
         "discreteWavelengths": [485e-09, 570e-09, 660e-09]},
        {"spectralRange": "NIR", "startWavelength": 770e-09, "endWavelength": 900e-09,
         "discreteWavelengths": [835e-09]},
        {"spectralRange": "SWIR", "startWavelength": 1550e-09, "endWavelength": 2350e-09,
         "discreteWavelengths": [1650e-09, 2215e-09]},
        {"spectralRange": "TIR", "startWavelength": 10.4e-06, "endWavelength": 12.5e-06,
         "discreteWavelengths": [11.45e-06]},
    ]

    pi = props["productInformation"]
    assert pi["productType"] == "L1_ORT_MSP"
    assert pi["processingLevel"] == "1"
    assert pi["processingDate"] == "2020-01-11T07:36:22.000Z"
    assert pi["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/32637"
    assert pi["cloudCover"] == 12.0
    files = [p for p in (FIXTURES / LS07).rglob("*") if p.is_file()]
    assert pi["size"] == prod.tmpSize == sum(p.stat().st_size for p in files)
    [step] = pi["resourceLineage"][0]["processStep"]
    assert step["description"] == "EOPF-EOS Converter for LANDSAT"
    assert step["stepDateTime"]["created"] == props["created"]
    assert step["reference"] == [{"title": "EOPF-EOS Specialization for LANDSAT 1-7 Products", "edition": "1.0"}]
    assert step["source"] == [{"sourceCitation": {"title": LS07}, "processedLevel": {"code": "L1"}}]
    assert step["output"][0]["sourceCitation"]["title"] == EO[LS07] + ".ZIP"
    assert json_template.lineage_citation(feature) == LS07

    links = props["links"]
    assert links["measurements"] == [{
        "href": "/measurements/%s.TIFF/LE71770241999192FUI00_B1.TIF" % LS07,
        "type": "image/tiff", "title": "Native EO Product", "category": "DATA"}]
    assert links["previews"] == [
        {"href": "/previews/overviews/%s_BID.PNG" % EO[LS07], "type": "image/png",
         "title": "Product browse Lower Resolution", "category": "OVERVIEW"},
        {"href": "/previews/overviews/%s_BIF.JPG" % EO[LS07], "type": "image/jpeg",
         "title": "Product browse Full Resolution", "category": "OVERVIEW"},
        {"href": "/previews/overviews/%s_BIQ.PNG" % EO[LS07], "type": "image/png",
         "title": "Product browse Quality Assessment Band", "category": "OVERVIEW"},
    ]
    assert links["quality"] == [
        {"href": "/quality/%s.QR.PDF" % LS07, "type": "application/pdf",
         "title": "%s.QR.PDF" % LS07, "category": "QUALITY"},
        {"href": "/quality/%s.QR.XML" % LS07, "type": "application/xml",
         "title": "%s.QR.XML" % LS07, "category": "QUALITY"},
    ]


def test_ls02_mss_values(tmp_path, work):
    folder = _copy(tmp_path, LS02)
    (folder / (LS02 + ".QA.PNG")).unlink()
    _, _, feature = _feature(mtr(LS02, tmp_path), work, EO[LS02])
    props = feature["properties"]
    [ai] = props["acquisitionInformation"]
    assert ai["platform"]["platformShortName"] == "Landsat-2"
    assert ai["instrument"]["instrumentShortName"] == "MSS"
    [ap] = ai["acquisitionParameters"]
    assert ap["operationalMode"] == "MS4B"
    assert ap["resolution"] == 60.0
    assert (ap["orbitNumber"], ap["orbitDirection"]) == (16954, "DESCENDING")
    assert ap["wavelengths"] == [
        {"spectralRange": "VIS", "startWavelength": 500e-09, "endWavelength": 700e-09,
         "discreteWavelengths": [550e-09, 650e-09]},
        {"spectralRange": "NIR", "startWavelength": 700e-09, "endWavelength": 1100e-09,
         "discreteWavelengths": [750e-09, 950e-09]},
    ]
    pi = props["productInformation"]
    assert (pi["productType"], pi["processingLevel"]) == ("L1_GEO_MS_", "1")
    assert pi["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/32638"
    assert pi["cloudCover"] == 65.0
    # no QA browse in the package: no _BIQ preview
    assert [p["href"].rsplit("_", 1)[-1] for p in props["links"]["previews"]] == ["BID.PNG", "BIF.JPG"]


@pytest.mark.parametrize("scene, archive, data_type, expected, level", [
    (LS02, "MSS_RAW_0P", None, "L0_____MS_", "0"),
    (LS02, "MSS_GTC_1P", None, "L1_ORT_MS_", "1"),
    (LS02, "MSS_XYZ_1P", "L1T", "L1_ORT_MS_", "1"),
    (LS02, "MSS_XYZ_1P", "L1GS", "L1_GEO_MS_", "1"),
    (LS07, "ETM_GEO_1P", None, "L1_GEO_MSP", "1"),
    (LS07, "ETM_RAW_0P", None, "L0_____MSP", "0"),
])
def test_product_types(tmp_path, work, scene, archive, data_type, expected, level):
    folder = _copy(tmp_path, scene)
    entry = mtr(scene, tmp_path)
    text = entry.read_text(encoding="latin-1")
    old = re.search(r"<eop:productType>([^<]+)<", text).group(1)
    _edit(entry, ">%s<" % old, ">%s<" % archive)
    if data_type:
        _edit(_mtl(folder), 'DATA_TYPE = "L1G"', 'DATA_TYPE = "%s"' % data_type)
    _, met = _extract(entry, work)
    assert met.getMetadataValue(M.METADATA_TYPECODE) == expected
    assert met.getMetadataValue(M.METADATA_PROCESSING_LEVEL) == level


def test_tm_and_rbv(tmp_path, work):
    folder = _copy(tmp_path, LS02)
    entry = mtr(LS02, tmp_path)
    _edit(entry, "<eop:shortName>MSS<", "<eop:shortName>TM<")
    with pytest.raises(Exception, match="TM is not on Landsat-2"):
        _extract(entry, work)

    # Landsat-3 RBV: L1_OPT_PAN, orbit and angles optional
    folder3 = tmp_path / "l3"
    folder3.mkdir()
    scene3 = LS02.replace("LS02", "LS03")
    shutil.copytree(folder, folder3 / scene3)
    entry3 = folder3 / scene3 / (scene3 + ".MTR.XML")
    (folder3 / scene3 / (LS02 + ".MTR.XML")).rename(entry3)
    for suffix in (".BP.PNG", ".JPG", ".QA.PNG", ".QR.XML", ".QR.PDF"):
        (folder3 / scene3 / (LS02 + suffix)).rename(folder3 / scene3 / (scene3 + suffix))
    _edit(entry3, "<eop:shortName>TM<", "<eop:shortName>RBV<")
    _edit(entry3, "<eop:serialIdentifier>2<", "<eop:serialIdentifier>3<")
    _edit(entry3, "<eop:orbitNumber>16954</eop:orbitNumber>", "")
    _edit(entry3, "<eop:orbitDirection>DESCENDING</eop:orbitDirection>", "")
    _, _, feature = _feature(entry3, work, EO[LS02].replace("L02", "L03").replace("L1_GEO_MS_", "L1_OPT_PAN"))
    json_template.validate(feature)
    [ap] = feature["properties"]["acquisitionInformation"][0]["acquisitionParameters"]
    assert feature["properties"]["productInformation"]["productType"] == "L1_OPT_PAN"
    assert ap["operationalMode"] == "PAN"
    assert "orbitNumber" not in ap and "orbitDirection" not in ap
    assert ap["wavelengths"] == [{"spectralRange": "VNIR", "startWavelength": 505e-09,
                                  "endWavelength": 750e-09, "discreteWavelengths": [627.5e-09]}]


def test_orbit_is_mandatory_except_pan(tmp_path, work):
    _copy(tmp_path, LS07)
    entry = mtr(LS07, tmp_path)
    _edit(entry, "<eop:orbitNumber>1263</eop:orbitNumber>", "")
    _edit(entry, "<eop:orbitDirection>DESCENDING</eop:orbitDirection>", "")
    with pytest.raises(Exception, match="no orbit"):
        _extract(entry, work)


def test_crs_falls_back_to_mtl_utm_zone(tmp_path, work):
    folder = _copy(tmp_path, LS07)
    band = folder / (LS07 + ".TIFF") / "LE71770241999192FUI00_B1.TIF"
    band.write_bytes(_maker().geotiff(None))
    _, met = _extract(mtr(LS07, tmp_path), work)
    assert met.getLocalAttributeValue("referenceSystemIdentifier") == "http://www.opengis.net/def/crs/EPSG/0/32637"
    _edit(_mtl(folder), "UTM_ZONE = 37", "UTM_ZONE = ")
    with pytest.raises(Exception, match="referenceSystemIdentifier is mandatory"):
        _extract(mtr(LS07, tmp_path), work)


def test_station_and_cloud_cover_are_optional(tmp_path, work):
    folder = _copy(tmp_path, LS07)
    _edit(_mtl(folder), 'STATION_ID = "FUI"', 'STATION_ID = "XXX"')
    _edit(_mtl(folder), "CLOUD_COVER = 12.00", "CLOUD_COVER = -1")
    _edit(mtr(LS07, tmp_path), '<opt:cloudCoverPercentage uom="%">12<', '<opt:cloudCoverPercentage uom="%">-1<')
    _, _, feature = _feature(mtr(LS07, tmp_path), work, EO[LS07])
    json_template.validate(feature)
    [ap] = feature["properties"]["acquisitionInformation"][0]["acquisitionParameters"]
    assert "acquisitionStation" not in ap
    assert "cloudCover" not in feature["properties"]["productInformation"]


@pytest.mark.parametrize("old, new, message", [
    ("<eop:productType>ETM_GTC_1P<", "<eop:productType>BOGUS<", "archive product type"),
    ("<eop:shortName>Landsat<", "<eop:shortName>SPOT<", "Landsat only"),
    ("<eop:serialIdentifier>7<", "<eop:serialIdentifier>5<", "differs from the package name"),
    (">DESCENDING<", ">SIDEWAYS<", "orbitDirection"),
    ("<eop:orbitNumber>1263<", "<eop:orbitNumber>x<", "orbitNumber"),
    ("1999-07-11T08:16:37Z</gml:beginPosition>", "11/07/1999</gml:beginPosition>", "beginPosition"),
    ("<eop:acquisitionType>NOMINAL<", "<eop:acquisitionType>WEIRD<", "acquisitionType"),
    ("<eop:shortName>ETM<", "<eop:shortName>HRV<", "unsupported Landsat instrument"),
])
def test_invalid_metadata_is_rejected(tmp_path, work, old, new, message):
    _copy(tmp_path, LS07)
    _edit(mtr(LS07, tmp_path), old, new)
    with pytest.raises(Exception, match=message):
        _extract(mtr(LS07, tmp_path), work)


def test_missing_quality_or_browse_is_rejected(tmp_path, work):
    folder = _copy(tmp_path, LS07)
    for suffix in (".QR.XML", ".QR.PDF"):
        (folder / (LS07 + suffix)).unlink()
    with pytest.raises(Exception, match="quality report"):
        _extract(mtr(LS07, tmp_path), work)
    folder2 = _copy(tmp_path, LS02)
    for suffix in (".BP.PNG", ".JPG", ".QA.PNG"):
        (folder2 / (LS02 + suffix)).unlink()
    with pytest.raises(Exception, match="no browse"):
        _extract(mtr(LS02, tmp_path), work)


def test_entry_pattern_selects_landsat_reports_only():
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(CFG)
    name = re.compile(cfg.get("Search", "FILES_NAMEPATTERN"))
    ext = re.compile(cfg.get("Search", "FILES_EXTPATTERN"))
    full = "LS07_RFUI_ETM_GTC_1P_19990711T081637_19990711T081705_001263_0177_0024_8783"
    assert name.match(full + ".MTR") and ext.match(".XML")
    assert name.match(LS02 + ".MTR")
    for other in (".BP", ".JPG", ".QR"):
        assert not name.match(full + other)
    assert not name.match(full.replace("LS07", "LS06") + ".MTR")
    assert not name.match(full.replace("LS07", "LS08") + ".MTR")
    assert landsat_files.scene_product_name(full + ".MTR.XML") == full


def test_mtl_parser_reads_collection_1():
    c1 = landsat_files.parse_mtl(_mtl(FIXTURES / LS07))
    assert (c1["SPACECRAFT_ID"], c1["SENSOR_ID"], c1["DATA_TYPE"]) == ("LANDSAT_7", "ETM", "L1T")
    assert landsat_files.band_files(c1)[:2] == [("1", "LE71770241999192FUI00_B1.TIF"),
                                                ("2", "LE71770241999192FUI00_B2.TIF")]
    assert [k for k, _ in landsat_files.band_files(c1)][5:7] == ["6_VCID_1", "6_VCID_2"]


def test_eo_name_length_matches_reference():
    ingester = importlib.import_module("landsat_json.ingester_landsat")
    for eo_name in EO.values():
        assert len(eo_name) == len(ingester.EO_REF_NAME)


def _maker():
    import sys
    fixtures = str(FIXTURES.parent)
    sys.path.insert(0, fixtures)
    try:
        return importlib.import_module("make_synthetic_ls")
    finally:
        sys.path.remove(fixtures)


@pytest.mark.parametrize("scene", [LS02, LS07])
def test_packager_layout(tmp_path, monkeypatch, work, scene):
    packager = importlib.import_module("landsat_json.package_landsat_zips")
    inbox, out, products = tmp_path / "INBOX", tmp_path / "OUT", tmp_path / "PRODUCTS"
    shutil.copytree(FIXTURES / scene, inbox / "STAGE_1" / scene)
    out.mkdir()
    products.mkdir()
    prod, met = _extract(inbox / "STAGE_1" / scene / (scene + ".MTR.XML"), work)
    json_emitter.emit(met, prod, EO[scene], str(out), native_product_name=scene)
    prod.writePreviews(str(out), EO[scene])
    spaces = dict(packager.SPACES, INBOX=inbox, TMPSPACE=tmp_path / "none", DONESPACE=tmp_path / "none")
    monkeypatch.setattr(packager, "SPACES", spaces)
    monkeypatch.setattr(packager, "OUTSPACE", out)
    monkeypatch.setattr(packager, "PRODUCTS", products)
    packager.package_one(out / (EO[scene] + ".JSON"))
    manifest = json.loads((out / (EO[scene] + ".JSON")).read_text(encoding="utf-8"))
    links = manifest["properties"]["links"]
    with zipfile.ZipFile(products / (EO[scene] + ".ZIP")) as zf:
        names = set(zf.namelist())
        assert all(i.compress_type == zipfile.ZIP_STORED for i in zf.infolist())
        assert zf.read(EO[scene] + ".JSON") == (out / (EO[scene] + ".JSON")).read_bytes()
    hrefs = [l["href"].lstrip("/") for group in links.values() for l in group]
    assert set(hrefs) <= names
    natives = {"measurements/%s" % p.relative_to(FIXTURES / scene).as_posix()
               for p in (FIXTURES / scene).rglob("*") if p.is_file()}
    assert natives <= names
    assert names == natives | set(hrefs) | {EO[scene] + ".JSON"}
