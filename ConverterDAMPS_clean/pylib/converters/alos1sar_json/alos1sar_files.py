"""ALOS-1 PALSAR native product layout (ESA archive package): naming,
archive metadata, product files.

Pure helpers with no eoSip_converter import, shared by the product class and
the packager (the packager must not pull in eoSip_converter and its xml_nodes
PYTHONPATH requirement).

Layout of the ESA archive package of a PALSAR scene, delivered as
``<P>.ZIP`` (unpacked by the runner into a folder named <P>):

- ``<P>.MD.XML``: the archive metadata (OGC EOP 2.1 sar:EarthObservation).
  That file is the conversion entry.
- ``<P>.SI.XML``: the archive package information.
- ``<P>.BI.PNG``: the browse image.
- ``<P>.CEOS/``: the JAXA CEOS product (VOL, LED, IMG-<pol>, TRL).

<P> is AL1_<class>_<mode>_<kind>_<level>_<start>_<stop>_<orbit>_<path>_<frame>_<version>,
e.g. ``AL1_OESA_FBD_RAW_0P_20060502T155150_20060502T155206_001438_0475_1970_0002``.
"""
import os
import re

MD_SUFFIX = ".MD.XML"
# archive product type <mode>_<kind>_<level>: FBD_RAW_0P, PLR_SLC_1P, ...
PRODUCT_TYPE_RE = re.compile(r"^(?P<mode>FBS|FBD|PLR|WB1|WB2)_(?P<kind>[A-Z0-9]{3})_(?P<level>[01])P$",
                             re.IGNORECASE)
SCENE_MD_RE = re.compile(r"^(?P<product>AL1_[A-Z0-9]{4}_(FBS|FBD|PLR|WB1|WB2)_[A-Z0-9]{3}_[01]P(_.+)?)"
                         r"\.MD\.XML$", re.IGNORECASE)
BROWSE_SUFFIXES = (".BI.PNG", ".BID.PNG")
CEOS_SUFFIX = ".CEOS"
# CEOS image file: IMG-<pol>-<scene id>-<level>
IMG_RE = re.compile(r"^IMG-(?P<pol>HH|HV|VH|VV)-", re.IGNORECASE)

NS = {
    "eop": "http://www.opengis.net/eop/2.1",
    "sar": "http://www.opengis.net/sar/2.1",
    "gml": "http://www.opengis.net/gml/3.2",
    "om": "http://www.opengis.net/om/2.0",
}


def scene_product_name(md_path):
    """<P> of a PALSAR archive metadata file <P>.MD.XML, None otherwise."""
    match = SCENE_MD_RE.match(os.path.basename(str(md_path)))
    return match.group("product") if match else None


def parse_md(path):
    """Archive metadata <P>.MD.XML -> dict of the values the converter reads
    (strings, None when absent). Footprint: list of (lat, lon)."""
    import xml.etree.ElementTree as ET

    root = ET.parse(str(path)).getroot()

    def text(xpath):
        node = root.find(xpath, NS)
        return node.text.strip() if node is not None and node.text else None

    acq = ".//eop:acquisitionParameters/sar:Acquisition/"
    proc = ".//eop:processing/eop:ProcessingInformation/"
    pos = text(".//eop:multiExtentOf//gml:posList")
    numbers = [float(v) for v in pos.split()] if pos else []
    return {
        "begin": text(".//om:phenomenonTime//gml:beginPosition"),
        "end": text(".//om:phenomenonTime//gml:endPosition"),
        "platform": text(".//eop:platform/eop:Platform/eop:shortName"),
        "instrument": text(".//eop:instrument/eop:Instrument/eop:shortName"),
        "sensorType": text(".//eop:sensor/eop:Sensor/eop:sensorType"),
        "mode": text(".//eop:sensor/eop:Sensor/eop:operationalMode"),
        "swath": text(".//eop:sensor/eop:Sensor/eop:swathIdentifier"),
        "orbitNumber": text(acq + "eop:orbitNumber"),
        "orbitDirection": text(acq + "eop:orbitDirection"),
        "incidence": text(acq + "eop:acrossTrackIncidenceAngle"),
        "polarisationMode": text(acq + "sar:polarisationMode"),
        "polarisationChannels": text(acq + "sar:polarisationChannels"),
        "antennaLookDirection": text(acq + "sar:antennaLookDirection"),
        "footprint": list(zip(numbers[0::2], numbers[1::2])),
        "identifier": text(".//eop:metaDataProperty//eop:identifier"),
        "acquisitionType": text(".//eop:metaDataProperty//eop:acquisitionType"),
        "productType": text(".//eop:metaDataProperty//eop:productType"),
        "station": text(".//eop:downlinkedTo//eop:acquisitionStation"),
        "processingCenter": text(proc + "eop:processingCenter"),
        "processingDate": text(proc + "eop:processingDate"),
        "processorName": text(proc + "eop:processorName"),
        "processorVersion": text(proc + "eop:processorVersion")
        or text(".//eop:ProductInformation/eop:version"),
    }


def _walk(folder):
    out = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames.sort()
        for name in sorted(filenames):
            out.append(os.path.join(dirpath, name))
    return out


def product_root(entry):
    """Product folder: the folder holding the archive metadata."""
    return os.path.dirname(os.path.abspath(str(entry)))


def product_files(root):
    """Every file of the product folder tree, sorted: all of it is the native
    product that goes to measurements/."""
    return _walk(root)


def ceos_files(files, root, product):
    """Files of the CEOS product folder <P>.CEOS (or of any CEOS-looking
    folder when the package names it otherwise)."""
    ceos = os.path.join(root, product + CEOS_SUFFIX)
    inside = [f for f in files if os.path.dirname(f) == ceos]
    if inside:
        return inside
    return [f for f in files if os.path.basename(f).upper().startswith(("VOL-", "IMG-", "LED-"))]


def browse_file(root, product):
    """Browse image of the package, None when none."""
    for suffix in BROWSE_SUFFIXES:
        path = os.path.join(root, product + suffix)
        if os.path.isfile(path):
            return path
    return None
