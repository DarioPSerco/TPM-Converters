"""ALOS-1 PRISM Level 0 native product layout: naming, metadata files,
product files.

Pure helpers with no eoSip_converter import, shared by the product class and
the packager (the packager must not pull in eoSip_converter and its xml_nodes
PYTHONPATH requirement).

Native layout handled (ESA ADEN archive of the JAXA Level 0 downlink
segments, one folder per product, named after the product, e.g.
``AL1_OESR_PSM_OB2_0P_20070911T063033_20070911T064558_008682_0212_0002``):

- ``IV<sensor><station><yyyymmdd><nnn>.CSV``: the scene inventory, one row
  per scene and view (PRISM OB2: nadir ``W`` and backward ``B``), 70 columns
  (see INVENTORY_COLUMNS). That file is the conversion entry.
- ``AL_PSM_<descriptor>_N_H_<segment>_STRP``: one ``KEY=VALUE;`` status file
  per PRISM channel, listing its data files ``..._<nnnn>.<nnn>`` (name,
  size, first VCDU time) and the generation date.
- ``AL_TL<n>_..._STR`` / ``AL_TED_..._STR`` and their ``..._000`` files:
  telemetry, same ``KEY=VALUE;`` format.
- ``FRFTP<...>.<nnn>``: the delivery file list (one ``<name> <number> <flag>``
  line per file after a header line).
- ``L0RN<segment>_<station>_<sensor>_<centre>``: the Level 0 result notice.
- ``BN*.jpg`` / ``TN*.jpg``: scene browse and thumbnail images.
"""
import os
import re

# entry file: the scene inventory
INVENTORY_RE = re.compile(r"^IV(?P<sensor>PSM|AV2)[A-Z0-9]*\.csv$", re.IGNORECASE)
# PRISM channel status file
STRP_RE = re.compile(r"^AL_PSM_(?P<descriptor>\d+)_.*_STRP$", re.IGNORECASE)
# delivery file list
FILE_LIST_RE = re.compile(r"^FRFTP.*\.\d{3}$", re.IGNORECASE)

# inventory columns (zero-based) read by the converter, as found in the ESA
# ADEN Level 0 inventory: the meaning of each one was checked against the
# values of the reference product (see test/fixtures/SYNTHETIC_FIXTURE_NOTE.md)
INVENTORY_COLUMNS = 70
COL_SEGMENT = 0          # downlink segment number, e.g. W0596212001-06
COL_SENSOR = 7           # PSM (PRISM) / AV2 (AVNIR-2)
COL_STATION = 10         # receiving / processing centre code, e.g. HEOC
COL_MODE = 13            # PRISM observation mode: OB1 / OB2
COL_SCENE_ID = 17        # scene id, e.g. ALPSMW086821970 (view letter at index 5)
COL_ORBIT = 27           # orbit (revolution) number
COL_DIRECTION = 28       # A / D
COL_SUN_ELEVATION = 29   # degrees
COL_SUN_AZIMUTH = 30     # degrees
COL_START = 31           # scene start, 'YYYYMMDD hh:mm:ss.sss' UTC
COL_STOP = 32            # scene stop
COL_CENTER = (33, 34)    # scene centre lat, lon
# scene corners lat, lon: upper left, upper right, lower left, lower right
COL_CORNERS = ((35, 36), (37, 38), (39, 40), (41, 42))
COL_THUMBNAIL = 63       # thumbnail file name (empty when none)


def parse_keyvalues(path):
    """``KEY=VALUE;`` status file (STRP / STR) -> dict, values unquoted."""
    values = {}
    with open(path, "r", encoding="latin-1") as fd:
        for raw in fd:
            line = raw.strip()
            if not line or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().rstrip(";").strip().strip('"')
    return values


def strp_files(values):
    """[(file name, size)] of the data files a STRP status file lists."""
    count = int(values.get("NUMBER_OF_FILES", "0") or 0)
    files = []
    for i in range(count):
        name = values.get("FILE%03d_FILE_NAME" % i)
        size = values.get("FILE%03d_FILE_SIZE" % i)
        if name:
            files.append((name, int(size) if size not in (None, "") else None))
    return files


def parse_file_list(path):
    """FRFTP delivery file list -> [file name], header line skipped."""
    names = []
    with open(path, "r", encoding="latin-1") as fd:
        lines = fd.read().splitlines()
    for line in lines[1:]:
        fields = line.split()
        if fields:
            names.append(fields[0])
    return names


# -- Level 1 scene products (ESA archive package) ---------------------------
#
# Layout of the ESA archive package of a PRISM Level 1B scene, delivered as
# ``<P>.ZIP`` (unpacked by the runner into a folder named <P>):
#
# - ``<P>.MD.XML``: the archive metadata (OGC EOP 2.1 opt:EarthObservation).
#   That file is the conversion entry.
# - ``<P>.QR.PDF`` / ``<P>.QR.XML``: the quality reports.
# - ``<P>.SI.XML``: the archive package information.
# - ``<P>_BI[D]_<path>_<frame>_<view>.PNG``: one browse per view.
# - ``<P>/<scene id>/``: the CEOS product of each view (VOL, LED, IMG-nn,
#   SUP, TRL, workreport).
#
# <P> is AL1_<class>_PSM_OB<n>_<level>_<start>_<stop>_<orbit>_<path>_<frame>_<version>.

MD_SUFFIX = ".MD.XML"
SCENE_MD_RE = re.compile(r"^(?P<product>AL1_[A-Z0-9]{4}_PSM_OB[12]_1[A-Z0-9]*_.+)\.MD\.XML$",
                         re.IGNORECASE)
QUALITY_SUFFIXES = (".QR.PDF", ".QR.XML")
BROWSE_RE = re.compile(r"_BID?_\d+_\d+_(?P<view>[A-Z])\.PNG$", re.IGNORECASE)

NS = {
    "eop": "http://www.opengis.net/eop/2.1",
    "opt": "http://www.opengis.net/opt/2.1",
    "gml": "http://www.opengis.net/gml/3.2",
    "om": "http://www.opengis.net/om/2.0",
}


def scene_product_name(md_path):
    """<P> of a scene archive metadata file <P>.MD.XML, None otherwise."""
    match = SCENE_MD_RE.match(os.path.basename(str(md_path)))
    return match.group("product") if match else None


def parse_scene_md(path):
    """Archive metadata <P>.MD.XML -> dict of the values the converter
    reads (strings, None when absent). Footprint: list of (lat, lon)."""
    import xml.etree.ElementTree as ET

    root = ET.parse(str(path)).getroot()

    def text(xpath):
        node = root.find(xpath, NS)
        return node.text.strip() if node is not None and node.text else None

    acq = ".//eop:acquisitionParameters/eop:Acquisition/"
    proc = ".//eop:processing/eop:ProcessingInformation/"
    pos = text(".//eop:multiExtentOf//gml:posList")
    numbers = [float(v) for v in pos.split()] if pos else []
    return {
        "begin": text(".//om:phenomenonTime//gml:beginPosition"),
        "end": text(".//om:phenomenonTime//gml:endPosition"),
        "platform": text(".//eop:platform/eop:Platform/eop:shortName"),
        "instrument": text(".//eop:instrument/eop:Instrument/eop:shortName"),
        "mode": text(".//eop:sensor/eop:Sensor/eop:operationalMode"),
        "orbitNumber": text(acq + "eop:orbitNumber"),
        "orbitDirection": text(acq + "eop:orbitDirection"),
        "sunAzimuth": text(acq + "eop:illuminationAzimuthAngle"),
        "sunElevation": text(acq + "eop:illuminationElevationAngle"),
        "acrossTrackIncidence": text(acq + "eop:acrossTrackIncidenceAngle"),
        "alongTrackIncidence": text(acq + "eop:alongTrackIncidenceAngle"),
        "footprint": list(zip(numbers[0::2], numbers[1::2])),
        "identifier": text(".//eop:metaDataProperty//eop:identifier"),
        "acquisitionType": text(".//eop:metaDataProperty//eop:acquisitionType"),
        "productType": text(".//eop:metaDataProperty//eop:productType"),
        "station": text(".//eop:downlinkedTo//eop:acquisitionStation"),
        "qualityDegradation": text(".//eop:metaDataProperty/eop:EarthObservationMetaData/"
                                   "eop:productQualityDegradation"),
        "processingCenter": text(proc + "eop:processingCenter"),
        "processingDate": text(proc + "eop:processingDate"),
        "processorName": text(proc + "eop:processorName"),
        "processorVersion": text(proc + "eop:processorVersion"),
        "auxiliaryFiles": [n.text.strip() for n in root.findall(proc + "eop:auxiliaryDataSetFileName", NS)
                           if n.text and n.text.strip()],
    }


def scene_quality_files(root, product):
    """Quality reports of a scene package, [] when none."""
    return [os.path.join(root, product + s) for s in QUALITY_SUFFIXES
            if os.path.isfile(os.path.join(root, product + s))]


def _walk(folder):
    out = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames.sort()
        for name in sorted(filenames):
            out.append(os.path.join(dirpath, name))
    return out


def product_root(entry):
    """Product folder: the folder holding the inventory."""
    return os.path.dirname(os.path.abspath(str(entry)))


def product_files(entry, root=None):
    """Every file of the product folder tree, sorted: all of it is the native
    product that goes to measurements/."""
    return _walk(root or product_root(entry))
