"""Tests for spot_json: the spec tables, the delivery readers of each
format, the stereo rules, the package names, the packager and the manifest.

Native products are the SYNTHETIC delivery ZIPs of fixtures/synthetic_spot
(see fixtures/SYNTHETIC_FIXTURE_NOTE.md): the names, layouts and element
paths of the real deliveries, synthetic values. Variants and failing
deliveries are edited copies. Manifest tests against
TDS/template/SPOT-template.json fill the metadata by hand.
"""
import configparser
import io
import json
import shutil
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from eoSip_converter.esaProducts import metadata as M
from eoSip_converter.esaProducts.namingConvention_hightres import NamingConvention_HightRes
from common import json_template, spaces
from spot_json import __version__
from spot_json import json_emitter as E
from spot_json import name_registry as NR
from spot_json import package_spot_zips as PKG
from spot_json import product_spot as P
from spot_json import spot_files as F

HERE = Path(__file__).resolve().parent
SYNTHETIC = HERE / "fixtures" / "synthetic_spot"
CFG = HERE.parent / "ingest_spot.cfg"
SPOT_TEMPLATE = HERE.parents[3] / "TDS" / "template" / "SPOT-template.json"

SP1_P_1A = "SP1_OPER_HRV__P__1A_20050411T111120_20050411T111129_000020_0036_0260.ZIP"
SP4_I_2A = "SP4_OPER_HRI__I__2A_20110905T073240_20110905T073249_000339_0142_0366.ZIP"
SP5_J_1A = "SP5_OPER_HRG__J__1A_20150915T152127_20150915T152136_000330_0605_0317.ZIP"
SP5_XS_1A = "SP5_OPER_HRG_XS__1A_20150915T152132_N16-467_W091-382_7071.ZIP"
SPOTVIEW = "SP5_OPER_HRG__PS_1A_20140723T034245_20140723T034254_000000_0239_0925.ZIP"
TAKE5_N1 = "SP4_OPER_HRI_XS__1C_20130619T171741_N33-006_W112-097_2001.ZIP"
TAKE5_N2A = "SP5_OPER_HRG_XS__2A_20150915T120624_S10-895_W045-544_2001.ZIP"
ORTHO_2O = "SP5_OPER_HRG__X__2O_20071007T111702_N61-395_E011-287_7021.ZIP"
SP6_P_1A = "SP6_OPER_NAO_P___1A_20170823T094500_N54-555_E009-952_0001.ZIP"
SP7_BUNDLE = "SP7_OPER_NAO_P_S_3__20220725T030000_N08-726_E104-910_0001.ZIP"
SP6_TRI = "SP6_OPER_NAO_P_S_1A_20211218T041900_N27-908_E090-134_0001.ZIP"

SP1_EO_NAME = "SP1_OPER_L1APRI_PAN_20050411T111125_20050411T111125_0000"
TRI_EO_NAME = "SP6_OPER_L1ASTERBDL_20211218T041836_20211218T041928_0000"
# footprint vertices of the three tri-stereo strips A, B, C
TRI_EXTENTS = [(89.9, 28.1), (89.9, 27.7), (90.4, 27.7), (90.4, 28.1),
               (89.95, 28.15), (89.95, 27.75), (90.45, 27.75), (90.45, 28.15),
               (90.0, 28.2), (90.0, 27.8), (90.5, 27.8), (90.5, 28.2)]

# quicklook colours of the fixtures (make_synthetic_spot.py)
RED, GREEN, BLUE, YELLOW, CYAN, MAGENTA = ((200, 30, 30), (30, 200, 30), (30, 30, 200),
                                           (200, 200, 30), (30, 200, 200), (200, 30, 200))


# -- helpers --------------------------------------------------------------------

def copy_delivery(name, dest):
    """Copy a synthetic delivery ZIP into dest; returns its path."""
    dest.mkdir(parents=True, exist_ok=True)
    return Path(shutil.copy(SYNTHETIC / name, dest / name))


def rewrite(zp, change):
    """Rewrite the delivery ZIP zp: change({member: bytes}) edits the dict."""
    with zipfile.ZipFile(zp) as zf:
        files = {i.filename: zf.read(i) for i in zf.infolist()}
    change(files)
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)


def edit(zp, member_filter, old, new, count=None):
    """Replace old by new in every member whose name contains
    member_filter; count, when given, is the number of members edited."""
    edited = []

    def change(files):
        for name in files:
            if member_filter in name and old.encode() in files[name]:
                files[name] = files[name].replace(old.encode(), new.encode())
                edited.append(name)
    rewrite(zp, change)
    assert edited and (count is None or len(edited) == count), edited


def remove(zp, member_filter):
    def change(files):
        for name in [n for n in files if member_filter in n]:
            del files[name]
    rewrite(zp, change)


def mission_values():
    cfg = configparser.ConfigParser()
    cfg.optionxform = str
    cfg.read(CFG)
    return dict(cfg.items("Mission-specific-values")), cfg.get("Output", "OUTPUT_EO_PATTERN")


def extract(zp, work):
    prod = P.Product_Spot(str(zp))
    prod.setDebug(0)
    prod.extractToPath(str(work))
    met = M.Metadata(mission_values()[0])
    prod.extractMetadata(met)
    return prod, met


def eo_name(prod, met, registry):
    """Package name as the ingester builds it: counter from the registry,
    then the naming convention."""
    pattern = mission_values()[1]
    NR.assign_version(met, prod.deliveryName, pattern, registry_path=str(registry))
    return NamingConvention_HightRes(pattern).buildProductName(met, None)


def convert(zp, work, registry=None):
    """Delivery ZIP -> (product, feature, overview paths), as the ingester
    builds them."""
    prod, met = extract(zp, work)
    name = eo_name(prod, met, registry or work / "spot_names.json")
    feature = json_template.build(*E.build_layers(met, prod, name), template_path=E.TEMPLATE_PATH)
    json_template.validate(feature)
    pngs = prod.writeQuicklooks(str(work), name)
    return prod, feature, [Path(p) for p in pngs]


def acquisition(feature):
    return feature["properties"]["acquisitionInformation"][0]["acquisitionParameters"]


def citation(feature):
    return json_template.lineage_citation(feature)


def pixel(png, x=None, y=None):
    with Image.open(png) as im:
        im = im.convert("RGB")
        return im.getpixel((im.width // 2 if x is None else x, im.height // 2 if y is None else y))


def near(colour, expected, tolerance=40):
    return all(abs(a - b) <= tolerance for a, b in zip(colour, expected))


@pytest.fixture
def work(tmp_path):
    folder = tmp_path / "work"
    folder.mkdir()
    return folder


# -- spec lookup tables -----------------------------------------------------------

def test_product_types_are_the_specification_ones():
    # spec Table 2 (SPOT-1 to 5) and Table 3 (SPOT-6 / 7)
    assert sorted(P.TYPES_SPOT1_5.values()) == sorted([
        "L1APRI_PAN", "L1BGEO_PAN", "L2APRO_PAN", "L3_ORT_PAN",
        "L1APRI_MS_", "L1BGEO_MS_", "L2APRO_MS_", "L3_ORT_MS_", "L1CORT_MS_",
        "L1APRI_PSH", "L1BGEO_PSH", "L2APRO_PSH", "L3_ORT_PSH"])
    assert sorted(P.TYPES_SPOT6_7.values()) == sorted([
        "L1APRI_MS_", "L3_ORT_MS_", "L1APRI_PAN", "L3_ORT_PAN",
        "L1APRI_PSH", "L2_PRO_PSH", "L3_ORT_PSH",
        "L1APRI_BDL", "L2_PRO_BDL", "L3_ORT_BDL",
        "L1ASTERBDL", "L2_STERBDL", "L3_STR_BDL"])
    for ptype in list(P.TYPES_SPOT1_5.values()) + list(P.TYPES_SPOT6_7.values()):
        assert len(ptype) == 10


@pytest.mark.parametrize("ptype,level", [
    ("L1APRI_PAN", "1A"), ("L1BGEO_MS_", "1B"), ("L1CORT_MS_", "1C"), ("L2APRO_PSH", "2A"),
    ("L2_PRO_BDL", "2"), ("L3_ORT_PAN", "3"),
    ("L1ASTERBDL", "1A"), ("L2_STERBDL", "2"), ("L3_STR_BDL", "3")])
def test_processing_level_follows_table_18(ptype, level):
    assert P.processing_level(ptype) == level


def test_l1c_type_only_for_spot_4_and_5():
    assert P.product_type(4, "1C", "MS") == P.product_type(5, "1C", "MS") == "L1CORT_MS_"
    with pytest.raises(Exception, match="no SPOT-1 product type"):
        P.product_type(1, "1C", "MS")


def test_no_stereo_type_for_pansharpened():
    with pytest.raises(Exception, match="no SPOT-7 product type"):
        P.product_type(7, "2", "STPSH")


def test_wavelengths_follow_table_4():
    assert P.spectral(1, "PAN") == ("PAN", [{"spectralRange": "VNIR", "startWavelength": 510e-09,
                                             "endWavelength": 730e-09, "discreteWavelengths": [620e-09]}])
    mode, ranges = P.spectral(4, "MS4B")
    assert mode == "MS4B"
    assert [r["spectralRange"] for r in ranges] == ["VNIR", "VIS", "NIR", "SWIR"]
    assert ranges[-1]["startWavelength"] == 1.53e-06
    assert P.spectral(5, "MS4B")[1][-1]["startWavelength"] == 1.58e-06
    mode, ranges = P.spectral(6, "MS")
    assert mode == "MS" and [r["spectralRange"] for r in ranges] == ["VIS", "NIR"]
    with pytest.raises(Exception, match="no spec Table 4 row"):
        P.spectral(1, "MS4B")


def test_crs_and_projection_uris():
    uri = "http://www.opengis.net/def/crs/EPSG/0/%d"
    for code in ("epsg:32630", "EPSG:32630", "urn:ogc:def:crs:EPSG::32630", "32630"):
        assert P.crs_uri(code) == uri % 32630
    assert P.crs_uri("WGS84") is None
    assert P.projection_uri("UTM12N") == uri % 32612
    assert P.projection_uri("UTM 23S") == uri % 32723
    assert P.projection_uri("European") == uri % 3035
    assert P.projection_uri("Lambert") is None
    with pytest.raises(Exception, match="invalid UTM zone"):
        P.projection_uri("UTM61N")


def test_footprint_ring_is_closed_and_counter_clockwise():
    clockwise = [(0, 0), (0, 1), (1, 1), (1, 0)]
    ring = P.footprint_ring(clockwise, "t")
    assert ring[0] == ring[-1]
    assert sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:])) > 0
    with pytest.raises(Exception, match="can not find footprint vertices"):
        P.footprint_ring([(0, 0), (1, 1)], "t")


def test_convex_hull_ring():
    points = [(0, 0), (2, 0), (1, 1), (2, 2), (0, 2), (1, 3)]
    assert P.convex_hull_ring(points, "t") == [[0.0, 0.0], [2.0, 0.0], [2.0, 2.0], [1.0, 3.0],
                                               [0.0, 2.0], [0.0, 0.0]]


def test_utc_datetimes_are_rfc3339_with_milliseconds():
    assert P.normalise_utc("2015-09-15T15:21:31.5") == "2015-09-15T15:21:31.500Z"
    assert P.normalise_utc("2013-06-19 17:17:41") == "2013-06-19T17:17:41.000Z"
    assert P.normalise_utc("2023-03-02T12:54:33.0Z") == "2023-03-02T12:54:33.000Z"
    with pytest.raises(Exception, match="unexpected SPOT datetime format"):
        P.normalise_utc("15/09/2015")


def test_measurements_link_types():
    assert P.media_type("a/IMAGERY.TIF") == "image/tiff"
    assert P.media_type("a/b.JP2") == "application/octet-stream"
    assert P.media_type("imagery.bil") == "application/octet-stream"
    assert P.media_type("METADATA.DIM") == "application/xml"
    with pytest.raises(Exception, match="no measurements link type"):
        P.media_type("a.hdf")


# -- name registry --------------------------------------------------------------

def test_registry_counts_first_come_first_served(tmp_path):
    registry = NR.NameRegistry(str(tmp_path / "names.json"))
    name_for = lambda version: "SP5_OPER_L1APRI_MS__X_%s" % version
    assert registry.version_for("a.ZIP", name_for) == "0000"
    assert registry.version_for("b.ZIP", name_for) == "0001"
    # read back from the file: a delivery converted again gets its name back
    again = NR.NameRegistry(str(tmp_path / "names.json"))
    assert again.version_for("a.ZIP", name_for) == "0000"
    assert again.names == {"a.ZIP": "SP5_OPER_L1APRI_MS__X_0000", "b.ZIP": "SP5_OPER_L1APRI_MS__X_0001"}


def test_registry_refuses_a_changed_name(tmp_path):
    registry = NR.NameRegistry(str(tmp_path / "names.json"))
    registry.version_for("a.ZIP", lambda v: "OLD_%s" % v)
    with pytest.raises(Exception, match="its metadata changed"):
        registry.version_for("a.ZIP", lambda v: "NEW_%s" % v)


def test_registry_counter_limit(tmp_path):
    registry = NR.NameRegistry(str(tmp_path / "names.json"))
    registry.names = {"d%02d.ZIP" % i: "N_00%02d" % i for i in range(100)}
    with pytest.raises(Exception, match="counter limit 99"):
        registry.version_for("new.ZIP", lambda v: "N_%s" % v)


def test_registry_refuses_an_unreadable_file(tmp_path):
    path = tmp_path / "names.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(Exception, match="not valid JSON"):
        NR.NameRegistry(str(path))


def test_registry_path_comes_from_the_cfg():
    values, _ = mission_values()
    assert values[NR.REGISTRY_KEY] == r"TDS\SPOT\spot_names.json"


# -- delivery archives --------------------------------------------------------------

@pytest.mark.parametrize("name,kind", [(SP1_P_1A, "zip"), (SP4_I_2A, "inner-zip"),
                                       (SP5_XS_1A, "inner-tar"), (TAKE5_N1, "inner-tar")])
def test_delivery_wrappers(name, kind):
    with F.Delivery(SYNTHETIC / name) as delivery:
        assert delivery.kind == kind
        assert all(not n.startswith(("/", "./")) for n in delivery.names)
        doc = next(n for n in delivery.names if n.lower().endswith(("metadata.dim", ".xml")))
        assert delivery.read([doc])[doc].startswith(b"<?xml")


# -- conversions of the synthetic deliveries ------------------------------------------

@pytest.mark.parametrize("name,ptype,level,eo_name_start", [
    (SP1_P_1A, "L1APRI_PAN", "1A", "SP1_OPER_L1APRI_PAN_20050411T111125_20050411T111125_"),
    (SP4_I_2A, "L2APRO_MS_", "2A", "SP4_OPER_L2APRO_MS__20110905T073245_20110905T073245_"),
    (SP5_J_1A, "L1APRI_MS_", "1A", "SP5_OPER_L1APRI_MS__20150915T152131_20150915T152131_"),
    (SPOTVIEW, "L3_ORT_PSH", "3", "SP5_OPER_L3_ORT_PSH_20140723T034249_20140723T034249_"),
    (TAKE5_N1, "L1CORT_MS_", "1C", "SP4_OPER_L1CORT_MS__20130619T171741_20130619T171741_"),
    (TAKE5_N2A, "L2APRO_MS_", "2A", "SP5_OPER_L2APRO_MS__20150915T120624_20150915T120624_"),
    (ORTHO_2O, "L3_ORT_MS_", "3", "SP5_OPER_L3_ORT_MS__20071007T111706_20071007T111706_"),
    (SP6_P_1A, "L1APRI_PAN", "1A", "SP6_OPER_L1APRI_PAN_20170823T094518_20170823T094524_"),
    (SP7_BUNDLE, "L3_ORT_BDL", "3", "SP7_OPER_L3_ORT_BDL_20220725T030020_20220725T030025_"),
    (SP6_TRI, "L1ASTERBDL", "1A", "SP6_OPER_L1ASTERBDL_20211218T041836_20211218T041928_"),
])
def test_delivery_product_type_and_name(tmp_path, work, name, ptype, level, eo_name_start):
    _, feature, pngs = convert(copy_delivery(name, tmp_path / "in"), work)
    info = feature["properties"]["productInformation"]
    assert (info["productType"], info["processingLevel"]) == (ptype, level)
    assert feature["id"] == eo_name_start + "0000"
    assert len(feature["id"]) == 56
    assert all(p.is_file() for p in pngs)


def test_scene_values(tmp_path, work):
    zp = copy_delivery(SP1_P_1A, tmp_path / "in")
    prod, feature, pngs = convert(zp, work)
    props = feature["properties"]
    acq_info = props["acquisitionInformation"][0]
    acq = acquisition(feature)
    info = props["productInformation"]
    assert feature["id"] == SP1_EO_NAME
    assert feature["geometry"]["coordinates"] == [[
        [-66.44291264, -24.15261009], [-66.44136086, -24.23036597], [-66.36391186, -24.22904374],
        [-66.36551048, -24.15129263], [-66.44291264, -24.15261009]]]
    assert props["date"] == "2005-04-11T11:11:25.000Z/2005-04-11T11:11:25.000Z"
    assert acq_info["platform"] == {"platformShortName": "SPOT-1", "orbitType": "LEO"}
    assert acq_info["instrument"] == {"instrumentShortName": "HRV", "sensorType": "OPTICAL"}
    assert len(acq) == 1
    assert acq[0]["operationalMode"] == "PAN" and acq[0]["resolution"] == 10.0
    assert acq[0]["acquisitionAngles"] == {"illuminationAzimuthAngle": 146.25,
                                           "illuminationElevationAngle": 55.5,
                                           "acrossTrackIncidenceAngle": -4.5}
    assert acq[0]["orbitNumber"] == 20
    assert info["size"] == sum(F.Delivery(zp).sizes.values())
    assert info["processingDate"] == "2008-07-18T18:36:42.000Z"
    assert citation(feature) == SP1_P_1A + "/scene01/metadata.dim"
    step = info["resourceLineage"][0]["processStep"][0]
    assert step["source"][0]["processedLevel"] == {"code": "1A"}
    assert props["links"]["measurements"][0]["href"] == "/measurements/scene01/imagery.tif"
    text = json.dumps(feature)
    for key in ("orbitDirection", "referenceSystemIdentifier", "cloudCover", "alongTrackIncidenceAngle"):
        assert '"%s"' % key not in text
    assert [p.name for p in pngs] == [SP1_EO_NAME + ".PNG"]
    assert near(pixel(pngs[0]), GREEN)


def test_scene_level_1b(tmp_path, work):
    zp = copy_delivery(SP1_P_1A, tmp_path / "in")
    edit(zp, "metadata.dim", "SPOTSCENE_1A", "SPOTSCENE_1B")
    edit(zp, "metadata.dim", "<PROCESSING_LEVEL>1A<", "<PROCESSING_LEVEL>1B<")
    _, feature, _ = convert(zp, work)
    assert feature["properties"]["productInformation"]["productType"] == "L1BGEO_PAN"


def test_scene_in_an_inner_zip(tmp_path, work):
    _, feature, _ = convert(copy_delivery(SP4_I_2A, tmp_path / "in"), work)
    info = feature["properties"]["productInformation"]
    acq = acquisition(feature)[0]
    assert info["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/32737"
    assert acq["operationalMode"] == "MS4B" and acq["resolution"] == 20.0
    assert [w["spectralRange"] for w in acq["wavelengths"]] == ["VNIR", "VIS", "NIR", "SWIR"]
    assert info["processingDate"] == "2011-09-20T00:00:00.000Z"
    # the clockwise frame, turned counter-clockwise
    assert feature["geometry"]["coordinates"] == [[[36.0, -7.0], [35.9, -7.5], [36.5, -7.6],
                                                   [36.6, -7.1], [36.0, -7.0]]]
    assert citation(feature) == SP4_I_2A + "/scene01/metadata.dim"


def test_same_scene_in_two_deliveries_gets_two_counters(tmp_path, work):
    registry = work / "names.json"
    _, first, _ = convert(copy_delivery(SP5_J_1A, tmp_path / "in"), work, registry)
    _, second, _ = convert(copy_delivery(SP5_XS_1A, tmp_path / "in"), work, registry)
    assert first["id"][:-4] == second["id"][:-4]
    assert (first["id"][-4:], second["id"][-4:]) == ("0000", "0001")
    assert citation(second) == (SP5_XS_1A + "/diskA/SPOT5_TAKE5/N1A/S5T5_Synthetic_20150915/"
                                "SCENE01/METADATA.DIM")
    # converted again, each gets its own name back
    _, again, _ = convert(copy_delivery(SP5_XS_1A, tmp_path / "in2"), work, registry)
    assert again["id"] == second["id"]


@pytest.mark.parametrize("old,new,message", [
    ("SPOTSCENE_1A", "SPOTSCENE_9Z", "not a SPOT delivery of a supported format"),
    ("<SENSOR_CODE>P<", "<SENSOR_CODE>Q<", "unsupported SPOT-1 SENSOR_CODE 'Q'"),
    ("<PROCESSING_LEVEL>1A<", "<PROCESSING_LEVEL>2A<", "PROCESSING_LEVEL 2A does not match"),
    ("<MISSION_INDEX>1<", "<MISSION_INDEX>8<", "not a SPOT-1 to 5 scene source"),
    ("<SCENE_CENTER_TIME>", "<OTHER_TIME>", "no SCENE_CENTER_TIME"),
])
def test_unsupported_or_missing_scene_values_fail(tmp_path, work, old, new, message):
    zp = copy_delivery(SP1_P_1A, tmp_path / "in")
    edit(zp, "metadata.dim", old, new)
    if new == "<OTHER_TIME>":
        edit(zp, "metadata.dim", "</SCENE_CENTER_TIME>", "</OTHER_TIME>")
    with pytest.raises(Exception, match=message):
        convert(zp, work)


def test_spotview_two_tiles(tmp_path, work):
    _, feature, pngs = convert(copy_delivery(SPOTVIEW, tmp_path / "in"), work)
    acq = acquisition(feature)[0]
    # pansharpened (M+I): SPOT-5 operational mode MS3B, Table 4 pansharpened row
    assert acq["operationalMode"] == "MS3B" and acq["resolution"] == 2.5
    # the scene source frame, not one tile frame
    assert feature["geometry"]["coordinates"][0][:4] == [[117.8, 14.6], [117.7, 14.0],
                                                          [118.3, 13.9], [118.4, 14.5]]
    assert feature["properties"]["links"]["measurements"] == [{
        "href": "/measurements/DATA_N1427.80_E117.85/SPVIEW__2015_0/METADATA.DIM",
        "type": "application/xml", "title": "Native EO Product", "category": "DATA"}]
    assert feature["properties"]["productInformation"]["resourceLineage"][0]["processStep"][0][
        "source"][0]["processedLevel"] == {"code": "ORTHO"}
    # quicklooks joined west (yellow) to east (cyan)
    with Image.open(pngs[0]) as im:
        assert (im.width, im.height) == (32, 12)
    assert near(pixel(pngs[0], 4), YELLOW) and near(pixel(pngs[0], 28), CYAN)


def test_spotview_one_tile(tmp_path, work):
    zp = copy_delivery(SPOTVIEW, tmp_path / "in")
    remove(zp, "DATA_N1427.80_E118.05")
    _, feature, pngs = convert(zp, work)
    assert feature["properties"]["links"]["measurements"][0]["href"] == \
        "/measurements/DATA_N1427.80_E117.85/SPVIEW__2015_0/IMAGERY.TIF"
    assert feature["geometry"]["coordinates"][0][0] == [117.7, 14.6]
    assert near(pixel(pngs[0]), YELLOW)


def test_spotview_tiles_of_different_scenes_fail(tmp_path, work):
    zp = copy_delivery(SPOTVIEW, tmp_path / "in")
    edit(zp, "E118.05/SPVIEW__2015_0/METADATA.DIM", "52391140714034245", "52391140714034299")
    with pytest.raises(Exception, match="SPOTView tiles of different scene sources"):
        convert(zp, work)


def test_take5_n1_tile(tmp_path, work):
    _, feature, pngs = convert(copy_delivery(TAKE5_N1, tmp_path / "in"), work)
    info = feature["properties"]["productInformation"]
    acq = acquisition(feature)[0]
    assert info["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/32612"
    # sun elevation = 90 - THETA_S; the viewing angles are not written
    assert acq["acquisitionAngles"] == {"illuminationAzimuthAngle": 120.25,
                                        "illuminationElevationAngle": 67.5}
    assert info["resourceLineage"][0]["processStep"][0]["source"][0]["processedLevel"] == \
        {"code": "N1_TUILE"}
    assert feature["properties"]["links"]["measurements"][0]["href"] == \
        "/measurements/SPOT4_HRVIR_XS_20130619_N1_TUILE_Synthetic/SPOT4_HRVIR_XS_20130619_N1_TUILE_Synthetic.TIF"
    # no quicklook: the overview is made from the image, no-data transparent
    with Image.open(pngs[0]) as im:
        assert im.mode == "RGBA" and im.size == (8, 6)


def test_take5_n2a_tile(tmp_path, work):
    _, feature, pngs = convert(copy_delivery(TAKE5_N2A, tmp_path / "in"), work)
    assert feature["properties"]["productInformation"]["referenceSystemIdentifier"] == \
        "http://www.opengis.net/def/crs/EPSG/0/32723"
    # two images: the metadata document is the measurements link
    assert feature["properties"]["links"]["measurements"][0]["href"] == (
        "/measurements/diskE/SPOT5_TAKE5/N2A_TUILE/SPOT5_HRG2_XS_20150915_N2A_Synthetic/"
        "SPOT5_HRG2_XS_20150915_N2A_Synthetic.xml")
    # the ORTHO_SURF_CORR_PENTE quicklook (magenta), not the Mosaic one (red)
    assert near(pixel(pngs[0]), MAGENTA)


def test_european_orthoimage(tmp_path, work):
    _, feature, pngs = convert(copy_delivery(ORTHO_2O, tmp_path / "in"), work)
    info = feature["properties"]["productInformation"]
    acq = acquisition(feature)[0]
    assert info["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/3035"
    assert acq["resolution"] == 25.0 and acq["operationalMode"] == "MS4B"
    # time, angles and orbit of the source scene
    assert acq["beginningDateTime"] == "2007-10-07T11:17:06.250Z"
    assert acq["acquisitionAngles"]["acrossTrackIncidenceAngle"] == -21.5
    assert acq["orbitNumber"] == 42
    assert info["processingDate"] == "2007-12-20T00:00:00.000Z"
    assert citation(feature) == ORTHO_2O + "/metadata.xml"
    assert feature["properties"]["links"]["measurements"][0] == {
        "href": "/measurements/imagery.bil", "type": "application/octet-stream",
        "title": "Native EO Product", "category": "DATA"}
    with Image.open(pngs[0]) as im:
        assert im.mode == "RGBA" and im.size == (8, 6)


def test_european_orthoimage_of_a_wrong_size_fails(tmp_path, work):
    zp = copy_delivery(ORTHO_2O, tmp_path / "in")
    edit(zp, "metadata.xml", "<COLUMNS>8<", "<COLUMNS>9<")
    with pytest.raises(Exception, match="imagery.bil is 192 bytes, not 9 x 6 x 4"):
        convert(zp, work)


def test_dimap_v2_single_image(tmp_path, work):
    _, feature, pngs = convert(copy_delivery(SP6_P_1A, tmp_path / "in"), work)
    acq = acquisition(feature)
    info = feature["properties"]["productInformation"]
    assert len(acq) == 1
    assert (acq[0]["beginningDateTime"], acq[0]["endingDateTime"]) == \
        ("2017-08-23T09:45:18.125Z", "2017-08-23T09:45:24.875Z")
    assert acq[0]["acquisitionAngles"] == {"illuminationAzimuthAngle": 160.5,
                                           "illuminationElevationAngle": 45.25,
                                           "acrossTrackIncidenceAngle": -2.75,
                                           "alongTrackIncidenceAngle": 5.25}
    assert (acq[0]["orbitNumber"], acq[0]["orbitDirection"]) == (232, "DESCENDING")
    assert acq[0]["resolution"] == 1.5
    assert feature["properties"]["acquisitionInformation"][0]["instrument"]["instrumentShortName"] == "NAOMI"
    assert info["cloudCover"] == 1.5
    assert "referenceSystemIdentifier" not in info
    assert feature["properties"]["links"]["measurements"][0]["type"] == "application/octet-stream"
    assert near(pixel(pngs[0]), GREEN)


def test_bundle_is_pan_then_ms(tmp_path, work):
    _, feature, pngs = convert(copy_delivery(SP7_BUNDLE, tmp_path / "in"), work)
    eo = feature["id"]
    acq = acquisition(feature)
    links = feature["properties"]["links"]
    info = feature["properties"]["productInformation"]
    assert [a["operationalMode"] for a in acq] == ["PAN", "MS"]
    assert [a["resolution"] for a in acq] == [1.5, 6.0]
    assert [p["href"] for p in links["previews"]] == [
        "/previews/overviews/%s_PAN.PNG" % eo, "/previews/overviews/%s_MS.PNG" % eo]
    assert [p.name for p in pngs] == ["%s_PAN.PNG" % eo, "%s_MS.PNG" % eo]
    assert near(pixel(pngs[0]), YELLOW) and near(pixel(pngs[1]), CYAN)
    # the PAN image, then the MS document: its image is in two tiles
    assert [m["href"].rsplit("/", 1)[1] for m in links["measurements"]] == [
        "IMG_SPOT7_P_202207250300202_ORT_6619228101_R1C1.TIF",
        "DIM_SPOT7_MS_202207250300202_ORT_6619228101.XML"]
    assert info["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/32648"
    # first component: the PAN one
    assert info["cloudCover"] == 4.81
    assert citation(feature).endswith("/IMG_SPOT7_P_001_A/DIM_SPOT7_P_202207250300202_ORT_6619228101.XML")


def test_tri_stereo_bundle(tmp_path, work):
    _, feature, pngs = convert(copy_delivery(SP6_TRI, tmp_path / "in"), work)
    eo = feature["id"]
    acq = acquisition(feature)
    info = feature["properties"]["productInformation"]
    assert eo == TRI_EO_NAME
    # strips by acquisition time, PAN then MS in each, each with its own values
    assert [a["operationalMode"] for a in acq] == ["PAN", "MS"] * 3
    assert [a["beginningDateTime"] for a in acq[::2]] == [
        "2021-12-18T04:18:36.324Z", "2021-12-18T04:19:06.125Z", "2021-12-18T04:19:22.900Z"]
    assert [a["acquisitionAngles"]["alongTrackIncidenceAngle"] for a in acq[::2]] == \
        [-17.625, 1.875, 11.875]
    assert feature["properties"]["date"] == "2021-12-18T04:18:36.324Z/2021-12-18T04:19:28.600Z"
    assert [p.name[len(eo):] for p in pngs] == ["_1_PAN.PNG", "_1_MS.PNG", "_2_PAN.PNG",
                                                "_2_MS.PNG", "_3_PAN.PNG", "_3_MS.PNG"]
    assert [p["href"] for p in feature["properties"]["links"]["previews"]] == \
        ["/previews/overviews/%s" % p.name for p in pngs]
    assert near(pixel(pngs[0]), RED) and near(pixel(pngs[5]), MAGENTA)
    assert len(feature["properties"]["links"]["measurements"]) == 6
    # footprint: the convex hull of the three strip footprints
    assert feature["geometry"]["coordinates"] == [P.convex_hull_ring(TRI_EXTENTS, "t")]
    # cloud cover: the largest MS value (2.0), not a PAN one (2.50)
    assert info["cloudCover"] == 2.0
    assert "referenceSystemIdentifier" not in info
    assert citation(feature) == (SP6_TRI + "/PROD_SPOT6_001/VOL_SPOT6_001_A/IMG_SPOT6_P_001_A/"
                                 "DIM_SPOT6_P_202112180418336_SEN_6654385101.XML")


def _projected(zp, volume_filter=""):
    """Turn the DIMAP v2 documents (of one volume) into PROJECTED ones with
    a CRS."""
    edit(zp, volume_filter, "RASTER_SENSOR", "RASTER_PROJECTED")
    edit(zp, volume_filter, "<PROCESSING_LEVEL>SENSOR<", "<PROCESSING_LEVEL>PROJECTED<")
    edit(zp, volume_filter, "  <Processing_Information>",
         "  <Coordinate_Reference_System>\n    <Projected_CRS>\n      <PROJECTED_CRS_CODE>"
         "urn:ogc:def:crs:EPSG::32646</PROJECTED_CRS_CODE>\n    </Projected_CRS>\n"
         "  </Coordinate_Reference_System>\n  <Processing_Information>")


def test_stereo_bundle_of_two_projected_strips(tmp_path, work):
    zp = copy_delivery(SP6_TRI, tmp_path / "in")
    remove(zp, "VOL_SPOT6_001_C")
    _projected(zp)
    _, feature, pngs = convert(zp, work)
    info = feature["properties"]["productInformation"]
    assert info["productType"] == "L2_STERBDL" and info["processingLevel"] == "2"
    assert info["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/32646"
    assert [p.name[len(feature["id"]):] for p in pngs] == ["_1_PAN.PNG", "_1_MS.PNG",
                                                           "_2_PAN.PNG", "_2_MS.PNG"]


def _pansharpened(zp, count):
    """Turn every strip of the tri-stereo delivery into one pansharpened
    image: drop the MS images, the PAN ones become PMS."""
    remove(zp, "IMG_SPOT6_MS_")
    edit(zp, "DIM_SPOT6_P_", "<SPECTRAL_PROCESSING>P<", "<SPECTRAL_PROCESSING>PMS<", count=count)


def test_tri_stereo_of_pansharpened_images(tmp_path, work):
    zp = copy_delivery(SP6_TRI, tmp_path / "in")
    _pansharpened(zp, 3)
    _, feature, pngs = convert(zp, work)
    info = feature["properties"]["productInformation"]
    acq = acquisition(feature)
    assert info["productType"] == "L1ASTERBDL" and info["processingLevel"] == "1A"
    # one component per strip, by acquisition time, pansharpened = MS mode (Table 4)
    assert [a["operationalMode"] for a in acq] == ["MS"] * 3
    assert [a["beginningDateTime"] for a in acq] == [
        "2021-12-18T04:18:36.324Z", "2021-12-18T04:19:06.125Z", "2021-12-18T04:19:22.900Z"]
    assert [p.name[len(feature["id"]):] for p in pngs] == ["_1.PNG", "_2.PNG", "_3.PNG"]
    assert [p["href"] for p in feature["properties"]["links"]["previews"]] == \
        ["/previews/overviews/%s" % p.name for p in pngs]
    assert len(feature["properties"]["links"]["measurements"]) == 3
    # cloud cover: the largest pansharpened value (2.50)
    assert info["cloudCover"] == 2.5
    assert feature["geometry"]["coordinates"] == [P.convex_hull_ring(TRI_EXTENTS, "t")]
    assert citation(feature) == (SP6_TRI + "/PROD_SPOT6_001/VOL_SPOT6_001_A/IMG_SPOT6_P_001_A/"
                                 "DIM_SPOT6_P_202112180418336_SEN_6654385101.XML")


def test_stereo_of_two_projected_pansharpened_strips(tmp_path, work):
    zp = copy_delivery(SP6_TRI, tmp_path / "in")
    remove(zp, "VOL_SPOT6_001_C")
    _pansharpened(zp, 2)
    _projected(zp)
    _, feature, pngs = convert(zp, work)
    info = feature["properties"]["productInformation"]
    assert info["productType"] == "L2_STERBDL" and info["processingLevel"] == "2"
    assert info["referenceSystemIdentifier"] == "http://www.opengis.net/def/crs/EPSG/0/32646"
    assert [p.name[len(feature["id"]):] for p in pngs] == ["_1.PNG", "_2.PNG"]
    assert info["cloudCover"] == 2.5


def test_stereo_of_pansharpened_and_bundle_strips_fails(tmp_path, work):
    zp = copy_delivery(SP6_TRI, tmp_path / "in")
    remove(zp, "IMG_SPOT6_MS_001_C")
    edit(zp, "IMG_SPOT6_P_001_C", "<SPECTRAL_PROCESSING>P<", "<SPECTRAL_PROCESSING>PMS<", count=1)
    with pytest.raises(Exception, match="stereo delivery: 3 strips of the same area of MS/PAN/PSH"
                                        " components"):
        convert(zp, work)


def test_stereo_of_single_pan_images_fails(tmp_path, work):
    zp = copy_delivery(SP6_TRI, tmp_path / "in")
    remove(zp, "IMG_SPOT6_MS_")
    with pytest.raises(Exception, match="stereo delivery: 3 strips of the same area of PAN components"):
        convert(zp, work)


def test_strips_of_different_areas_fail(tmp_path, work):
    zp = copy_delivery(SP6_TRI, tmp_path / "in")
    edit(zp, "VOL_SPOT6_001_C", "<LON>90.", "<LON>95.")
    with pytest.raises(Exception, match="multi-strip delivery: 3 strips"):
        convert(zp, work)


def test_four_strips_fail(tmp_path, work):
    zp = copy_delivery(SP6_TRI, tmp_path / "in")

    def add_volume_d(files):
        for name in [n for n in files if "VOL_SPOT6_001_C" in n]:
            files[name.replace("_001_C", "_001_D").replace("202112180419229", "202112180419400")] = \
                files[name].replace(b"202112180419229", b"202112180419400")
    rewrite(zp, add_volume_d)
    with pytest.raises(Exception, match="stereo delivery: 4 strips of the same area"):
        convert(zp, work)


def test_stereo_strips_of_different_levels_fail(tmp_path, work):
    zp = copy_delivery(SP6_TRI, tmp_path / "in")
    _projected(zp, "VOL_SPOT6_001_B")
    with pytest.raises(Exception, match="stereo strips with different DATASET_TYPE or CRS"):
        convert(zp, work)


def test_bundle_of_two_pan_images_fails(tmp_path, work):
    zp = copy_delivery(SP7_BUNDLE, tmp_path / "in")
    edit(zp, "DIM_SPOT7_MS_", "<SPECTRAL_PROCESSING>MS<", "<SPECTRAL_PROCESSING>P<")
    with pytest.raises(Exception, match="only P \\+ MS bundles"):
        convert(zp, work)


def test_no_recognised_format_fails(tmp_path, work):
    zp = tmp_path / "in" / SP1_P_1A
    zp.parent.mkdir()
    with zipfile.ZipFile(zp, "w") as zf:
        zf.writestr("readme.htm", b"synthetic")
    with pytest.raises(Exception, match="0 formats recognised"):
        convert(zp, work)


def test_spotview_and_scene_together_fail(tmp_path, work):
    zp = copy_delivery(SPOTVIEW, tmp_path / "in")
    with zipfile.ZipFile(SYNTHETIC / SP1_P_1A) as zf:
        dim = zf.read("scene01/metadata.dim")
    rewrite(zp, lambda files: files.update({"scene01/metadata.dim": dim}))
    with pytest.raises(Exception, match="SPOTView and SPOT Scene documents"):
        convert(zp, work)


# -- native archive lookup and packager --------------------------------------------

@pytest.fixture
def spaces_in(tmp_path, monkeypatch):
    sp = {k: tmp_path / k for k in ("INBOX", "TMPSPACE", "OUTSPACE", "DONESPACE", "PRODUCTS")}
    for p in sp.values():
        p.mkdir()
    monkeypatch.setattr(PKG, "SPACES", dict(PKG.SPACES, **sp))
    monkeypatch.setattr(PKG, "OUTSPACE", sp["OUTSPACE"])
    monkeypatch.setattr(PKG, "PRODUCTS", sp["PRODUCTS"])
    return sp


def write_manifest(feature, out_dir):
    mf = out_dir / ("%s.JSON" % feature["id"])
    mf.write_text(json.dumps(feature, indent=2), encoding="utf-8")
    return mf


def test_citation_finds_the_delivery_zip_by_name(spaces_in):
    # a decoy ZIP holding the same scene01/metadata.dim member comes first
    decoy = copy_delivery(SP1_P_1A, spaces_in["INBOX"] / "a")
    decoy.rename(decoy.with_name("A_DECOY.ZIP"))
    native = copy_delivery(SP1_P_1A, spaces_in["DONESPACE"])
    found = spaces.find_native_archive(SP1_P_1A + "/scene01/metadata.dim", PKG.SPACES)
    assert found == native


def test_packager_builds_the_tri_stereo_package(spaces_in, work):
    zp = copy_delivery(SP6_TRI, spaces_in["INBOX"])
    _, feature, pngs = convert(zp, work)
    for png in pngs:
        shutil.copy(png, spaces_in["OUTSPACE"])
    mf = write_manifest(feature, spaces_in["OUTSPACE"])
    assert PKG.package_one(mf) == zp

    with zipfile.ZipFile(spaces_in["PRODUCTS"] / ("%s.ZIP" % TRI_EO_NAME)) as zf, \
            zipfile.ZipFile(zp) as native:
        assert {i.compress_type for i in zf.infolist()} == {zipfile.ZIP_STORED}
        assert zf.read("%s.JSON" % TRI_EO_NAME) == mf.read_bytes()
        measurements = {"measurements/%s" % n for n in native.namelist()}
        previews = {"previews/overviews/%s" % p.name for p in pngs}
        assert len(previews) == 6
        assert set(zf.namelist()) == measurements | previews | {"%s.JSON" % TRI_EO_NAME}
        first = "previews/overviews/%s_1_PAN.PNG" % TRI_EO_NAME
        assert near(pixel(io.BytesIO(zf.read(first))), RED)


def test_packager_unwraps_an_inner_tar(spaces_in, work):
    zp = copy_delivery(TAKE5_N2A, spaces_in["INBOX"])
    _, feature, pngs = convert(zp, work)
    shutil.copy(pngs[0], spaces_in["OUTSPACE"])
    mf = write_manifest(feature, spaces_in["OUTSPACE"])
    PKG.package_one(mf)
    with zipfile.ZipFile(spaces_in["PRODUCTS"] / ("%s.ZIP" % feature["id"])) as zf, \
            F.Delivery(zp) as delivery:
        measurements = {n for n in zf.namelist() if n.startswith("measurements/")}
        assert measurements == {"measurements/%s" % n for n in delivery.names}
        assert not any(n.endswith(".tar.gz") for n in measurements)


def test_packager_rejects_a_measurements_href_outside_the_delivery(spaces_in, work):
    zp = copy_delivery(SP1_P_1A, spaces_in["INBOX"])
    _, feature, pngs = convert(zp, work)
    shutil.copy(pngs[0], spaces_in["OUTSPACE"])
    feature["properties"]["links"]["measurements"][0]["href"] = "/measurements/missing.tif"
    with pytest.raises(Exception, match="not in the delivery"):
        PKG.package_one(write_manifest(feature, spaces_in["OUTSPACE"]))


def test_packager_needs_every_overview(spaces_in, work):
    zp = copy_delivery(SP7_BUNDLE, spaces_in["INBOX"])
    _, feature, pngs = convert(zp, work)
    shutil.copy(pngs[0], spaces_in["OUTSPACE"])
    with pytest.raises(Exception, match="no overview %s_MS.PNG in OUTSPACE" % feature["id"]):
        PKG.package_one(write_manifest(feature, spaces_in["OUTSPACE"]))


# -- manifest against the reference template ------------------------------------------

OPTIONAL_KEYS = ["orbitNumber", "orbitDirection", "cloudCover", "referenceSystemIdentifier",
                 "acrossTrackIncidenceAngle", "alongTrackIncidenceAngle"]
SAR_KEYS = ["polarisationMode", "polarisationChannels", "antennaLookDirection",
            "rangeResolution", "azimuthResolution"]


def _reference():
    with open(SPOT_TEMPLATE, encoding="utf-8") as fd:
        return json.load(fd)


def _filled_metadata(ref, optional=True):
    """Metadata filled by hand with the reference template's values, as
    product_spot.extractMetadata fills it."""
    props = ref["properties"]
    info = props["productInformation"]
    acq = props["acquisitionInformation"][0]["acquisitionParameters"][0]
    step = info["resourceLineage"][0]["processStep"][0]
    met = M.Metadata(None)
    for key, value in ((P.CREATION_TIME, props["created"]),
                       (M.METADATA_START_DATE_TIME, acq["beginningDateTime"]),
                       (M.METADATA_STOP_DATE_TIME, acq["endingDateTime"]),
                       (M.METADATA_PRODUCT_SIZE, info["size"]),
                       (M.METADATA_TYPECODE, info["productType"]),
                       (M.METADATA_PROCESSING_LEVEL, info["processingLevel"]),
                       (M.METADATA_PROCESSING_TIME, info["processingDate"]),
                       (P.PROCESSED_LEVEL_CODE, step["source"][0]["processedLevel"]["code"])):
        met.setMetadataPair(key, value)
    mode, wavelengths = P.spectral(1, "PAN")
    angles = dict(acq["acquisitionAngles"])
    component = {"operationalMode": mode, "wavelengths": wavelengths, "kind": "PAN",
                 "begin": acq["beginningDateTime"], "end": acq["endingDateTime"],
                 "resolution": acq["resolution"], "angles": angles,
                 "orbitNumber": acq["orbitNumber"] if optional else None,
                 "orbitDirection": acq["orbitDirection"] if optional else None,
                 "previewSuffix": ""}
    met.addLocalAttribute("platformShortName", "SPOT-1")
    met.addLocalAttribute("instrumentShortName", "HRV")
    met.addLocalAttribute("footprintRing", ref["geometry"]["coordinates"][0])
    met.addLocalAttribute("components", [component])
    met.addLocalAttribute("measurements", [{"href": "scene01/imagery.tif", "type": "image/tiff"}])
    if optional:
        met.addLocalAttribute("cloudCover", info["cloudCover"])
    return met, step["source"][0]["sourceCitation"]["title"]


def _manifest_feature(met, native, eo_name):
    feature = json_template.build(*E.build_layers(met, None, eo_name, native_product_name=native),
                                  template_path=E.TEMPLATE_PATH)
    json_template.validate(feature)
    return feature


def test_reference_template_fills_the_placeholder_template():
    ref = _reference()
    merged = json_template.build(ref, template_path=E.TEMPLATE_PATH)
    json_template.validate(merged)
    assert merged == ref


def test_emitted_manifest_equals_the_reference_template():
    ref = _reference()
    met, native = _filled_metadata(ref)
    assert _manifest_feature(met, native, ref["id"]) == ref


def test_optional_fields_are_left_out_when_absent():
    ref = _reference()
    met, native = _filled_metadata(ref, optional=False)
    text = json.dumps(_manifest_feature(met, native, ref["id"]))
    for key in OPTIONAL_KEYS:
        assert '"%s"' % key not in text


def test_missing_mandatory_value_fails_with_its_path():
    ref = _reference()
    met, native = _filled_metadata(ref)
    met.setMetadataPair(M.METADATA_PROCESSING_TIME, None)
    with pytest.raises(ValueError, match=r"productInformation\.processingDate"):
        _manifest_feature(met, native, ref["id"])


def test_fixed_values_follow_the_specification():
    ref = _reference()
    met, native = _filled_metadata(ref)
    props = _manifest_feature(met, native, ref["id"])["properties"]
    acq_info = props["acquisitionInformation"][0]
    step = props["productInformation"]["resourceLineage"][0]["processStep"][0]
    links = props["links"]
    assert props["status"] == "ACQUIRED"
    assert acq_info["platform"]["orbitType"] == "LEO"
    assert acq_info["instrument"]["sensorType"] == "OPTICAL"
    assert acq_info["acquisitionParameters"][0]["acquisitionType"] == "NOMINAL"
    assert step["description"] == "EOPF-EOS Converter for SPOT"
    assert step["processor"] == [{"role": "processor", "party": [
        {"name": "EOF-EOS External Data Handling", "type": "CI_Organisation"}]}]
    assert step["reference"] == [{"title": "EOPF-EOS Specialization for SPOT products",
                                  "edition": "1.02"}]
    assert step["processingInformation"]["softwareReference"] == {
        "title": "EOPF-EOS Converter for SPOT", "edition": __version__}
    assert step["stepDateTime"]["created"] == props["created"]
    assert step["output"] == [{"sourceCitation": {"title": "%s.ZIP" % ref["id"]}}]
    assert links["measurements"] == [{"href": "/measurements/scene01/imagery.tif",
                                      "type": "image/tiff", "title": "Native EO Product",
                                      "category": "DATA"}]
    assert links["previews"] == [{"href": "/previews/overviews/%s.PNG" % ref["id"],
                                  "type": "image/png", "title": "Previews Image",
                                  "category": "OVERVIEW"}]


def test_no_sar_fields_and_lineage_citation_round_trip():
    ref = _reference()
    met, native = _filled_metadata(ref)
    feature = _manifest_feature(met, native, ref["id"])
    text = json.dumps(feature)
    for key in SAR_KEYS:
        assert '"%s"' % key not in text
    # the packager and run_mission find the delivery ZIP back through it
    assert citation(feature) == native
    assert native.split("/", 1)[0].endswith(".ZIP")
