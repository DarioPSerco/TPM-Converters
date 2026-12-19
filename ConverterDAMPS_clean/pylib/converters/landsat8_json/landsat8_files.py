"""Landsat 8-9 native product layout (USGS Collection 2 product): naming, MTL
file, angle file, STAC item, product files.

Pure helpers with no eoSip_converter import, shared by the product class and
the packager (the packager must not pull in eoSip_converter and its xml_nodes
PYTHONPATH requirement).

The native product is the USGS Collection 2 Level 1 / Level 2 product,
delivered as ``<ID>.tar`` (unpacked by the runner into a folder named <ID>),
all files at the top level:

- ``<ID>_MTL.txt``: the product metadata (ODL). That file is the conversion
  entry. ``<ID>_MTL.xml`` / ``<ID>_MTL.json`` carry the same content.
- ``<ID>_ANG.txt``: the angle coefficients file; its EPHEMERIS group holds
  the spacecraft ECEF positions during the acquisition.
- ``<ID>_B<n>.TIF`` (Level 1) / ``<ID>_SR_B<n>.TIF``, ``<ID>_ST_B10.TIF``
  (Level 2): the bands; ``<ID>_QA_*.TIF``: the quality bands.
- ``<ID>_<SR|ST>_stac.json`` (Level 2): the STAC item (data footprint).
- ``<ID>_thumb_large.jpeg`` / ``<ID>_thumb_small.jpeg``: the browses.

<ID> is L<sensor><mission>_<level>_<path><row>_<acquired>_<processed>_<collection>_<category>,
e.g. ``LC08_L2SR_208039_20190329_20201016_02_T2`` (sensor C = OLI and TIRS,
O = OLI only, T = TIRS only).
"""
import json
import os
import re

MTL_SUFFIX = "_MTL.txt"
TIFF_SUFFIXES = (".TIF", ".TIFF")

PRODUCT_ID_RE = re.compile(
    r"^(?P<id>L(?P<sensor>[COT])0(?P<mission>[89])_(?P<level>L1TP|L1GT|L1GS|L2SP|L2SR)_"
    r"(?P<path>\d{3})(?P<row>\d{3})_(?P<acquired>\d{8})_(?P<processed>\d{8})_"
    r"(?P<collection>\d{2})_(?P<category>RT|T1|T2))_MTL\.txt$", re.IGNORECASE)

# browses of the product, by preference: the reduced resolution browse,
# else the thumbnail
BROWSE_SUFFIXES = ("_thumb_large.jpeg", "_thumb_small.jpeg")


def product_id(mtl_path):
    """Match of the product id of a Collection 2 MTL file <ID>_MTL.txt,
    None otherwise."""
    return PRODUCT_ID_RE.match(os.path.basename(str(mtl_path)))


def parse_odl(path):
    """ODL file ('KEY = value' lines in GROUP blocks) -> {KEY: value} for
    every key of every group, quotes removed; the first occurrence of a key
    wins. A value spanning lines (parenthesised list) is joined."""
    values = {}
    pending = None
    with open(str(path), encoding="latin-1") as fd:
        for line in fd:
            if pending is not None:
                key, value = pending
                value += " " + line.strip()
                if value.count("(") <= value.count(")"):
                    values.setdefault(key, value)
                    pending = None
                else:
                    pending = (key, value)
                continue
            if "=" not in line:
                continue
            key, value = (part.strip() for part in line.split("=", 1))
            if key in ("GROUP", "END_GROUP") or not key:
                continue
            if len(value) >= 2 and value[0] == value[-1] == '"':
                value = value[1:-1]
            if value.count("(") > value.count(")"):
                pending = (key.upper(), value)
                continue
            values.setdefault(key.upper(), value.strip())
    return values


parse_mtl = parse_odl


def numbers(value):
    """'( 1.0,  2.0, ...)' -> [1.0, 2.0, ...]."""
    return [float(v) for v in re.findall(r"[-+]?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?", value or "")]


def ephemeris_direction(ang_path):
    """Orbit direction from the ANG file EPHEMERIS group: the ECEF Z of the
    spacecraft decreasing (moving south) is DESCENDING, increasing ASCENDING.
    None when the file has no usable ephemeris."""
    try:
        z = numbers(parse_odl(ang_path).get("EPHEMERIS_ECEF_Z"))
    except OSError:
        return None
    if len(z) < 2 or z[-1] == z[0]:
        return None
    return "DESCENDING" if z[-1] < z[0] else "ASCENDING"


def _walk(folder):
    out = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames.sort()
        for name in sorted(filenames):
            out.append(os.path.join(dirpath, name))
    return out


def product_root(entry):
    """Product folder: the folder holding the MTL file."""
    return os.path.dirname(os.path.abspath(str(entry)))


def product_files(root):
    """Every file of the product folder tree, sorted."""
    return _walk(root)


def relative(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def band_files(mtl):
    """[(band key, file name)] of the MTL FILE_NAME_BAND_* entries, in band
    order (1, 2, ..., 10, 11, ST_B10 as 10)."""
    def order(key):
        parts = re.findall(r"\d+", key)
        return [int(p) for p in parts] or [0]
    keys = [k for k in mtl if k.startswith("FILE_NAME_BAND_")]
    return [(k[len("FILE_NAME_BAND_"):], mtl[k]) for k in sorted(keys, key=order)]


def find_file(root, name):
    """Path relative to root of the file called name in the product tree,
    None when absent."""
    for f in product_files(root):
        if os.path.basename(f) == name:
            return relative(root, f)
    return None


def browse_file(root, pid):
    """The browse of the product (reduced resolution, else thumbnail), None
    when there is none."""
    for suffix in BROWSE_SUFFIXES:
        path = os.path.join(root, pid + suffix)
        if os.path.isfile(path):
            return path
    return None


def stac_footprint(root, pid):
    """Data footprint [(lon, lat), ...] of the product STAC item(s)
    (<ID>_SR_stac.json / <ID>_ST_stac.json / <ID>_stac.json), None when
    there is none or it is not a Polygon."""
    for name in sorted(os.listdir(root)):
        if not (name.startswith(pid) and name.lower().endswith("stac.json")):
            continue
        try:
            with open(os.path.join(root, name), encoding="utf-8") as fd:
                geometry = json.load(fd).get("geometry") or {}
        except (OSError, ValueError):
            continue
        if geometry.get("type") == "Polygon" and geometry.get("coordinates"):
            return [tuple(p[:2]) for p in geometry["coordinates"][0]]
    return None


# GeoTIFF GeoKeyDirectory keys: ProjectedCSTypeGeoKey, GeographicTypeGeoKey
GEOKEY_PROJECTED = 3072
GEOKEY_GEOGRAPHIC = 2048
GEOKEY_DIRECTORY_TAG = 34735


def geotiff_epsg(path):
    """EPSG code of a GeoTIFF (projected CRS first, else geographic), None
    when unreadable or when the GeoKeyDirectory has none / is user defined.
    Only the header is read."""
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        with Image.open(str(path)) as im:
            keys = im.tag_v2.get(GEOKEY_DIRECTORY_TAG)
    except Exception:
        return None
    if not keys or len(keys) < 4:
        return None
    entries = {keys[i]: (keys[i + 1], keys[i + 3]) for i in range(4, 4 + 4 * keys[3], 4)
               if i + 3 < len(keys)}
    for key in (GEOKEY_PROJECTED, GEOKEY_GEOGRAPHIC):
        location, value = entries.get(key, (None, None))
        # location 0: the value is the key value itself; 32767 = user defined
        if location == 0 and value and value != 32767:
            return int(value)
    return None


def mtl_epsg(mtl):
    """EPSG code from the MTL projection attributes: UTM / WGS84 only (USGS
    writes the zone positive, northern hemisphere, also for southern scenes;
    a negative zone means southern)."""
    projection = (mtl.get("MAP_PROJECTION") or "").upper()
    datum = (mtl.get("DATUM") or "WGS84").upper()
    zone = mtl.get("UTM_ZONE")
    if projection != "UTM" or datum != "WGS84" or not zone:
        return None
    try:
        zone = int(zone)
    except ValueError:
        return None
    if not 1 <= abs(zone) <= 60:
        return None
    return (32600 if zone > 0 else 32700) + abs(zone)
