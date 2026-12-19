"""Landsat 1-7 native product layout (ESA archive package): naming, archive
metadata report, USGS MTL file, product files.

Pure helpers with no eoSip_converter import, shared by the product class and
the packager (the packager must not pull in eoSip_converter and its xml_nodes
PYTHONPATH requirement).

Layout of the ESA archive package of a Landsat product, delivered as
``<P>.ZIP`` (unpacked by the runner into a folder named <P>):

- ``<P>.MTR.XML``: the archive metadata report (ngEO metadataReport holding
  an OGC EOP 2.0 eop:EarthObservation). That file is the conversion entry.
- ``<P>.TIFF/``: the product itself, the USGS Level 1 GeoTIFF product (one
  ``<scene>_B<n>.TIF`` per band, ``<scene>_BQA.TIF``, the metadata file
  ``<scene>_MTL.txt``, ``<scene>_GCP.txt`` for terrain corrected products).
- ``<P>.BP.PNG`` / ``<P>.BP.XML``: the low resolution browse and its report.
- ``<P>.JPG`` / ``<P>.JPG.XML``: the full resolution browse and its report.
- ``<P>.QA.PNG``: the 8 bit image of the quality band (not always there).
- ``<P>.QR.XML`` / ``<P>.QR.PDF``: the quality report.

<P> is LS<nn>_<class>_<instrument>_<kind>_<level>P_<start>_<stop>_<orbit>_<path>_<row>_<crc>,
<nn> is 01-05 or 07, e.g. ``LS07_RFUI_ETM_GTC_1P_19990711T081637_19990711T081705_001263_0177_0024_8783``.
"""
import os
import re

MTR_SUFFIX = ".MTR.XML"
QUALITY_SUFFIXES = (".QR.XML", ".QR.PDF", ".QR.CSV")
TIFF_SUFFIXES = (".TIF", ".TIFF", ".GTIF")
MTL_RE = re.compile(r"^.+_MTL\.txt$", re.IGNORECASE)

# archive product type <instrument>_<kind>_<level>P, e.g. MSS_GEO_1P,
# ETM_GTC_1P, TM__GTC_1P
PRODUCT_TYPE_RE = re.compile(r"^(?P<instrument>[A-Z0-9]+(?:_[A-Z0-9]+)??)_+(?P<kind>[A-Z0-9]{2,3})_(?P<level>[0-9])P$",
                             re.IGNORECASE)
SCENE_MTR_RE = re.compile(r"^(?P<product>LS(?P<mission>0[1-57])_(?P<class>[A-Z0-9]{4})_.+)\.MTR\.XML$",
                          re.IGNORECASE)

# previews of the package, by EOPF-EOS trailing tag (spec section 3), the
# first file found wins: low resolution browse, full resolution browse,
# quality band browse
PREVIEW_SOURCES = {
    "BID": (".BP.PNG", ".BID.PNG", ".BI.PNG"),
    "BIF": (".JPG", ".BIF.JPG"),
    "BIQ": (".QA.PNG", ".BIQ.PNG"),
}


def scene_product_name(path):
    """<P> of a Landsat archive metadata report <P>.MTR.XML, None otherwise."""
    match = SCENE_MTR_RE.match(os.path.basename(str(path)))
    return match.group("product") if match else None


def mission_number(product):
    """Landsat number of <P> (LS07_... -> 7)."""
    match = SCENE_MTR_RE.match(product + MTR_SUFFIX)
    return int(match.group("mission")) if match else None


def product_class(product):
    """<class> of <P> (LS07_RFUI_... -> RFUI)."""
    match = SCENE_MTR_RE.match(product + MTR_SUFFIX)
    return match.group("class").upper() if match else None


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _find(root, *path):
    """First element at the local-name path below root (namespace agnostic:
    the archive reports declare 'http:/www...' namespace URIs)."""
    node = root
    for name in path:
        nxt = None
        for el in node.iter():
            if el is not node and _local(el.tag) == name:
                nxt = el
                break
        if nxt is None:
            return None
        node = nxt
    return node


def _text(root, *path):
    node = _find(root, *path)
    return node.text.strip() if node is not None and node.text and node.text.strip() else None


def parse_mtr(path):
    """Archive metadata report <P>.MTR.XML -> dict of the values the
    converter reads (strings, None when absent). Footprint: list of
    (lat, lon)."""
    import xml.etree.ElementTree as ET

    root = ET.parse(str(path)).getroot()
    pos = _text(root, "featureOfInterest", "posList")
    numbers = [float(v) for v in pos.split()] if pos else []
    return {
        "reportDate": _text(root, "dateTime"),
        "begin": _text(root, "phenomenonTime", "beginPosition"),
        "end": _text(root, "phenomenonTime", "endPosition"),
        "platform": _text(root, "platform", "shortName"),
        "serial": _text(root, "platform", "serialIdentifier"),
        "instrument": _text(root, "instrument", "shortName"),
        "mode": _text(root, "sensor", "operationalMode"),
        "orbitNumber": _text(root, "acquisitionParameters", "orbitNumber"),
        "orbitDirection": _text(root, "acquisitionParameters", "orbitDirection"),
        "path": _text(root, "acquisitionParameters", "wrsLongitudeGrid"),
        "row": _text(root, "acquisitionParameters", "wrsLatitudeGrid"),
        "sunAzimuth": _text(root, "acquisitionParameters", "illuminationAzimuthAngle"),
        "sunElevation": _text(root, "acquisitionParameters", "illuminationElevationAngle"),
        "footprint": list(zip(numbers[0::2], numbers[1::2])),
        "cloudCover": _text(root, "result", "cloudCoverPercentage"),
        "identifier": _text(root, "metaDataProperty", "identifier"),
        "acquisitionType": _text(root, "metaDataProperty", "acquisitionType"),
        "productType": _text(root, "metaDataProperty", "productType"),
    }


def parse_mtl(path):
    """USGS MTL file (ODL 'KEY = value' lines in GROUP blocks) -> {KEY: value}
    for every key of every group, quotes removed; the first occurrence of a
    key wins. Collection 1 (L1_METADATA_FILE) and Collection 2
    (LANDSAT_METADATA_FILE) files have the same syntax."""
    values = {}
    with open(str(path), encoding="latin-1") as fd:
        for line in fd:
            if "=" not in line:
                continue
            key, value = (part.strip() for part in line.split("=", 1))
            if key in ("GROUP", "END_GROUP") or not key:
                continue
            if len(value) >= 2 and value[0] == value[-1] == '"':
                value = value[1:-1]
            values.setdefault(key.upper(), value.strip())
    return values


def _walk(folder):
    out = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames.sort()
        for name in sorted(filenames):
            out.append(os.path.join(dirpath, name))
    return out


def product_root(entry):
    """Package folder: the folder holding the archive metadata report."""
    return os.path.dirname(os.path.abspath(str(entry)))


def product_files(root):
    """Every file of the package folder tree, sorted."""
    return _walk(root)


def find_mtl(root):
    """The MTL file of the package (the first in sorted order), None when
    there is none (Level 0 products)."""
    found = [f for f in product_files(root) if MTL_RE.match(os.path.basename(f))]
    return found[0] if found else None


def band_files(mtl):
    """[(band key, file name)] of the MTL FILE_NAME_BAND_* entries, in band
    order (B1, B2, ..., B6_VCID_1, B6_VCID_2, ..., B10, B11)."""
    def order(key):
        parts = re.findall(r"\d+", key)
        return [int(p) for p in parts] or [0]
    keys = [k for k in mtl if k.startswith("FILE_NAME_BAND_")]
    return [(k[len("FILE_NAME_BAND_"):], mtl[k]) for k in sorted(keys, key=order)]


def relative(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def find_file(root, name):
    """Path relative to root of the file called name in the package tree,
    None when absent."""
    for f in product_files(root):
        if os.path.basename(f) == name:
            return relative(root, f)
    return None


def preview_files(root, product, tags):
    """{tag: path} of the package previews for the wanted tags (keys of
    PREVIEW_SOURCES), in tag order; a tag without a file is left out."""
    names = {os.path.basename(f).upper(): f for f in product_files(root)
             if os.path.dirname(f) == os.path.abspath(root)}
    found = {}
    for tag in tags:
        for suffix in PREVIEW_SOURCES[tag]:
            path = names.get((product + suffix).upper())
            if path and path not in found.values():
                found[tag] = path
                break
    return found


def quality_files(root, product):
    """Quality reports of the package (<P>.QR.XML / .QR.PDF / .QR.CSV),
    file names, sorted."""
    out = []
    for suffix in QUALITY_SUFFIXES:
        path = os.path.join(root, product + suffix)
        if os.path.isfile(path):
            out.append(os.path.basename(path))
    return sorted(out)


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
    """EPSG code from the MTL projection parameters: UTM / WGS84 only
    (USGS writes the zone positive, northern hemisphere, also for southern
    scenes; a negative zone means southern)."""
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
