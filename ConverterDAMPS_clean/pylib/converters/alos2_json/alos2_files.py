"""ALOS-2 PALSAR-2 native product layout (JAXA delivery folder): naming,
summary file, product files.

Pure helpers with no eoSip_converter import, shared by the product class and
the packager (the packager must not pull in eoSip_converter and its xml_nodes
PYTHONPATH requirement).

The native product is the JAXA PALSAR-2 delivery folder
``<order>_<nnnnnn>_<scene id>/`` (e.g.
``0000324259_001001_ALOS2269782120-190522``), all files at the top level:

- ``summary.txt``: the product summary (``Key="value"`` lines). That file is
  the conversion entry.
- ``IMG-<pol>-<scene id>-<product id>[.tif]``: the image of each
  polarisation (GeoTIFF format: ``.tif``; CEOS format: no extension, next to
  ``VOL-`` / ``LED-`` / ``TRL-`` files).
- ``BRS-<pol>-<scene id>-<product id>.jpg``: the browse of each
  polarisation.
- ``LUT-<pol>-...txt`` (calibration look up table), ``<scene id>_<product
  id>.kml`` (footprint).

<scene id> is ``ALOS2<orbit:5><frame:4>-<yymmdd>`` (e.g.
``ALOS2269782120-190522``: orbit 26978, frame 2120).

<product id> is ``<mode:3><look:1><level:3><option:1><projection:1><direction:1>``
(e.g. ``FBDR1.5GPD``: Fine dual, right looking, level 1.5, geo-coded, polar
stereographic, descending; a level 1.1 product has ``__`` as option and
projection: ``SBSL1.1__A``).
"""
import os
import re

SUMMARY_NAME = "summary.txt"

SCENE_ID_RE = re.compile(r"^ALOS2(?P<orbit>\d{5})(?P<frame>\d{4})-(?P<date>\d{6})$")

PRODUCT_ID_RE = re.compile(
    r"^(?P<mode>[A-Z]{2})(?P<pol>[SDQC])(?P<look>[LR])(?P<level>\d\.\d)"
    r"(?P<option>[A-Z_])(?P<projection>[A-Z_])(?P<direction>[AD])$")

IMG_RE = re.compile(r"^IMG-(?P<pol>HH|HV|VH|VV)-", re.IGNORECASE)
BRS_RE = re.compile(r"^BRS-(?P<pol>HH|HV|VH|VV)-.+\.(jpg|jpeg|png)$", re.IGNORECASE)

# the order used for the polarisation channels and to choose the browse
CHANNEL_ORDER = ("HH", "HV", "VH", "VV")


def parse_summary(path):
    """summary.txt (``Key="value"`` lines) -> {Key: value}, quotes removed;
    the first occurrence of a key wins."""
    values = {}
    with open(str(path), encoding="latin-1") as fd:
        for line in fd:
            if "=" not in line:
                continue
            key, value = (part.strip() for part in line.split("=", 1))
            if len(value) >= 2 and value[0] == value[-1] == '"':
                value = value[1:-1]
            if key:
                values.setdefault(key, value.strip())
    return values


def product_root(entry):
    """Delivery folder: the folder holding summary.txt."""
    return os.path.dirname(os.path.abspath(str(entry)))


def product_files(root):
    """Every file of the delivery folder tree, sorted."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            out.append(os.path.join(dirpath, name))
    return out


def relative(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def _pol_key(pattern):
    def key(path):
        match = pattern.match(os.path.basename(path))
        pol = match.group("pol").upper() if match else "ZZ"
        return (CHANNEL_ORDER.index(pol) if pol in CHANNEL_ORDER else 9, os.path.basename(path))
    return key


def image_files(files):
    """IMG-<pol>-* files, in CHANNEL_ORDER."""
    hits = [f for f in files if IMG_RE.match(os.path.basename(f))]
    return sorted(hits, key=_pol_key(IMG_RE))


def browse_files(files):
    """BRS-<pol>-*.jpg files, in CHANNEL_ORDER."""
    hits = [f for f in files if BRS_RE.match(os.path.basename(f))]
    return sorted(hits, key=_pol_key(BRS_RE))


def image_channels(files):
    """Polarisations of the IMG-<pol>-* files, in CHANNEL_ORDER."""
    found = {IMG_RE.match(os.path.basename(f)).group("pol").upper() for f in image_files(files)}
    return [c for c in CHANNEL_ORDER if c in found]


# GeoTIFF GeoKeyDirectory keys: ProjectedCSTypeGeoKey
GEOKEY_PROJECTED = 3072
GEOKEY_DIRECTORY_TAG = 34735


def geotiff_projected_epsg(path):
    """EPSG code of the projected CRS of a GeoTIFF, None when unreadable,
    absent or user defined (32767: e.g. the JAXA polar stereographic
    products). Only the header is read."""
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        with Image.open(str(path)) as im:
            keys = im.tag_v2.get(GEOKEY_DIRECTORY_TAG)
    except Exception:
        return None
    if not keys or len(keys) < 4:
        return None
    for i in range(4, 4 + 4 * keys[3], 4):
        if i + 3 < len(keys) and keys[i] == GEOKEY_PROJECTED:
            location, value = keys[i + 1], keys[i + 3]
            if location == 0 and value and value != 32767:
                return int(value)
    return None
