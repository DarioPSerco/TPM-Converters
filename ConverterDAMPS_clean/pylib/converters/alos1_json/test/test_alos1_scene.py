"""ALOS-1 PRISM Level 1B scene products (ESA archive package, entry
<P>.MD.XML): structure against TDS/template/AL1-L1B-template.json and the
values the specialization fixes. Fixture is SYNTHETIC, modelled on the
reference package AL1_OESR_PSM_OB2_11_20090619T071437_..._0001 (see
fixtures/SYNTHETIC_FIXTURE_NOTE.md); its <P> is shortened to keep the paths
under 260 characters.
"""
import importlib
import json
import re
import shutil
from pathlib import Path

import pytest
from PIL import Image

from eoSip_converter.esaProducts import metadata as M
from common import json_template
from alos1_json import alos1_files, json_emitter, product_alos1_scene

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "synthetic_al1"
SCENE = "AL1_OESR_PSM_OB2_11_20090619T071437"
SCENE_DIR = FIXTURE_DIR / SCENE
MD = SCENE_DIR / (SCENE + ".MD.XML")
TEMPLATE = Path(__file__).resolve().parents[4] / "TDS" / "template" / "AL1-L1B-template.json"

EO_NAME = "AL1_OPER_L1BMD2_PAN_20090619T071437_20090619T071442_0000"

# optional angles (Table 15) the archive metadata does not carry
OPTIONAL_PATHS = {"$.properties.acquisitionInformation[0].acquisitionParameters[0]"
                  ".acquisitionAngles.alongTrackIncidenceAngle"}


def _extract(entry, work):
    prod = product_alos1_scene.Product_Alos1Scene(str(entry))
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


def test_emitted_json_matches_l1b_template_structure(work):
    _, _, feature = _feature(MD, work)
    json_template.validate(feature)
    with open(TEMPLATE, encoding="utf-8") as fd:
        reference = json.load(fd)
    got = _key_paths(feature)
    want = _key_paths(reference) - OPTIONAL_PATHS
    assert got == want, "missing: %s / extra: %s" % (sorted(want - got), sorted(got - want))


def test_scene_values(work):
    prod, _, feature = _feature(MD, work)
    assert json_template.find_placeholders(feature) == []
    props = feature["properties"]
    assert feature["geometry"] == {"type": "Polygon", "coordinates": [[
        [50.491, 11.934], [50.424, 11.625], [51.08, 11.486], [51.147, 11.795], [50.491, 11.934]]]}
    assert props["date"] == "2009-06-19T07:14:37.470Z/2009-06-19T07:14:42.650Z"

    params = props["acquisitionInformation"][0]["acquisitionParameters"]
    assert params == [{
        "beginningDateTime": "2009-06-19T07:14:37.470Z",
        "endingDateTime": "2009-06-19T07:14:42.650Z",
        "acquisitionType": "NOMINAL",
        "acquisitionStation": "HAJ",
        "operationalMode": "PAN",
        "resolution": 2.5,
        "orbitDirection": "DESCENDING",
        "orbitNumber": 18120,
        "wavelengths": [{"spectralRange": "VNIR", "startWavelength": 520e-9,
                         "endWavelength": 770e-9, "discreteWavelengths": [645e-9]}],
        "acquisitionAngles": {"illuminationAzimuthAngle": 56.0, "illuminationElevationAngle": 68.0,
                              "acrossTrackIncidenceAngle": 0.0},
    }]

    pi = props["productInformation"]
    assert pi["productType"] == "L1BMD2_PAN"
    assert pi["processingLevel"] == "1B"
    assert pi["processingDate"] == "2015-09-21T18:26:08.809Z"
    assert pi["qualityInformation"] == {"qualityDegradation": 0.0}
    assert pi["size"] == prod.tmpSize == sum(p.stat().st_size for p in SCENE_DIR.rglob("*") if p.is_file())
    converter, alos = pi["resourceLineage"][0]["processStep"]
    assert converter["description"] == "EOPF-EOS Converter for ALOS-1"
    assert converter["source"] == [{"sourceCitation": {"title": SCENE}, "processedLevel": {"code": "L1B"}}]
    assert converter["output"][0]["sourceCitation"]["title"] == EO_NAME + ".ZIP"
    assert alos["description"] == "ALOS Converter 1.4.4, Level 1B processing at ESR"
    assert alos["stepDateTime"]["created"] == "2015-09-21T18:26:08.809Z"
    assert alos["source"][0]["sourceCitation"]["title"] == \
        "AL1_OESR_PSM_OB2_0P_20090619T071437_20090619T071442_018120_0223_0002"
    assert alos["processingInformation"]["softwareReference"] == {"title": "ALOS Converter",
                                                                  "edition": "1.4.4"}
    assert alos["output"][0]["sourceCitation"]["title"] == SCENE
    assert json_template.lineage_citation(feature) == SCENE

    links = props["links"]
    assert links["measurements"][0]["href"] == \
        "/measurements/%s/ALPSMW181203365/VOL-ALPSMW181203365-O1B1___W" % SCENE
    assert links["measurements"][0]["type"] == "application/octet-stream"
    assert links["previews"][0] == {"href": "/previews/overviews/%s.PNG" % EO_NAME,
                                    "type": "image/png", "title": "Preview Image",
                                    "category": "OVERVIEW"}
    assert [(q["href"], q["type"]) for q in links["quality"]] == [
        ("/quality/%s.QR.PDF" % SCENE, "application/pdf"),
        ("/quality/%s.QR.XML" % SCENE, "application/xml")]


def test_overview_is_the_nadir_browse(tmp_path, work):
    prod, _ = _extract(MD, work)
    out = tmp_path / "ov.PNG"
    prod.writeQuicklook(str(out))
    with Image.open(out) as im:
        assert im.format == "PNG" and im.size == (40, 60)


def test_ob1_is_md1(tmp_path, work):
    folder = _copy(tmp_path)
    _edit(folder / MD.name, "PSM_OB2_11</eop:productType>", "PSM_OB1_11</eop:productType>")
    _, met = _extract(folder / MD.name, work)
    assert met.getMetadataValue(M.METADATA_TYPECODE) == "L1BMD1_PAN"


def test_no_quality_degradation_no_object(tmp_path, work):
    folder = _copy(tmp_path)
    _edit(folder / MD.name, '<eop:productQualityDegradation uom="%">0</eop:productQualityDegradation>', "")
    _, _, feature = _feature(folder / MD.name, work)
    assert "qualityInformation" not in feature["properties"]["productInformation"]
    json_template.validate(feature)


@pytest.mark.parametrize("old, new, message", [
    ("PSM_OB2_11</eop:productType>", "PSM_OB2_1C</eop:productType>", "product type"),
    ("<eop:shortName>PRISM", "<eop:shortName>AVNIR-2", "PRISM"),
    (">HAJ<", ">XYZ<", "station"),
    (">DESCENDING<", ">SIDEWAYS<", "orbitDirection"),
    ("2009-06-19T07:14:37.470Z", "19/06/2009", "beginPosition"),
])
def test_invalid_metadata_is_rejected(tmp_path, work, old, new, message):
    folder = _copy(tmp_path)
    _edit(folder / MD.name, old, new)
    with pytest.raises(Exception, match=message):
        _extract(folder / MD.name, work)


def test_missing_quality_reports_are_rejected(tmp_path):
    folder = _copy(tmp_path)
    for suffix in alos1_files.QUALITY_SUFFIXES:
        (folder / (SCENE + suffix)).unlink()
    with pytest.raises(Exception, match="quality report"):
        product_alos1_scene.Product_Alos1Scene(str(folder / MD.name))


def test_missing_ceos_product_is_rejected(tmp_path):
    folder = _copy(tmp_path)
    shutil.rmtree(folder / SCENE)
    with pytest.raises(Exception, match="CEOS"):
        product_alos1_scene.Product_Alos1Scene(str(folder / MD.name))


def test_level0_metadata_is_not_a_scene_entry():
    assert alos1_files.scene_product_name(MD.name) == SCENE
    assert alos1_files.scene_product_name(
        "AL1_OESR_PSM_OB2_0P_20070911T063033_20070911T064558_008682_0212_0002.MD.XML") is None
    with pytest.raises(Exception, match="Level 1"):
        product_alos1_scene.Product_Alos1Scene(str(SCENE_DIR / (SCENE + ".QR.XML")))


def test_entry_pattern_selects_scene_metadata_only():
    import configparser
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(Path(product_alos1_scene.__file__).resolve().parent / "ingest_alos1.cfg")
    name = re.compile(cfg.get("Search", "FILES_NAMEPATTERN"))
    ext = re.compile(cfg.get("Search", "FILES_EXTPATTERN"))
    full = "AL1_OESR_PSM_OB2_11_20090619T071437_20090619T071442_018120_0223_3365_0001"
    assert name.match(full + ".MD") and ext.match(".XML")
    assert not name.match(full + ".QR")
    assert not name.match(full + ".SI")
    assert not name.match("AL1_OESR_PSM_OB2_0P_20070911T063033_20070911T064558_008682_0212_0002.MD")


def test_packager_finds_the_scene_entry():
    packager = importlib.import_module("alos1_json.package_alos1_zips")
    assert packager.entry_of(SCENE_DIR, SCENE) == MD


def test_packager_skips_a_bare_ceos_folder_of_the_same_name(tmp_path, monkeypatch):
    """A folder named like the package but holding only the CEOS product
    (no <P>.MD.XML) must not be taken for the package."""
    packager = importlib.import_module("alos1_json.package_alos1_zips")
    inbox = tmp_path / "INBOX"
    shutil.copytree(SCENE_DIR / SCENE, inbox / "a" / SCENE)      # bare CEOS copy, found first
    shutil.copytree(SCENE_DIR, inbox / "b" / SCENE)               # the package
    spaces = dict(packager.SPACES, INBOX=inbox, TMPSPACE=tmp_path / "none",
                  DONESPACE=tmp_path / "none")
    monkeypatch.setattr(packager, "SPACES", spaces)
    assert packager.find_product(SCENE, "L1BMD2_PAN") == inbox / "b" / SCENE


def test_only_json_written_to_output_dir(tmp_path, work):
    out = tmp_path / "out"
    out.mkdir()
    prod, met = _extract(MD, work)
    json_emitter.emit(met, prod, EO_NAME, str(out), native_product_name=SCENE)
    assert [p.name for p in out.iterdir()] == ["%s.JSON" % EO_NAME]
