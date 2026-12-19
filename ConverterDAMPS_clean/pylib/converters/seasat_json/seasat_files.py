"""Seasat native product layout (ESA archive package): naming, archive
metadata, product files.

Pure helpers with no eoSip_converter import, shared by the product class and
the packager (the packager must not pull in eoSip_converter and its xml_nodes
PYTHONPATH requirement).

Layout of the ESA archive package of a Seasat SAR product, delivered as
``<P>.ZIP`` (unpacked by the runner into a folder named <P>):

- ``<P>.MD.XML``: the archive metadata (OGC EOP 2.1 sar:EarthObservation).
  That file is the conversion entry.
- ``<P>.QR.XML``: the quality report (incidence angles, orbit state vector).
- ``<P>.BI.PNG`` / ``<P>.BI.XML``: the browse image and its report.
- ``<P>.SI.XML``: the archive package information.
- ``<P>.TAR``: the product itself (an uncompressed TAR holding, for a GEC
  product, the GeoTIFF ``<P>.GTIF``).

<P> is SE1_<class>_SEA_<kind>_<level>P_<start>_<stop>_<orbit>_<track>_<frame>_<version>,
e.g. ``SE1_OPER_SEA_GEC_1P_19780902T075937_19780902T075951_000963_0234_1056_B40A``.

The spec wants the native product uncompressed in measurements/ (section 3):
the packager expands every TAR of the package there, in place of the TAR.
"""
import os
import re
import tarfile

MD_SUFFIX = ".MD.XML"
QR_SUFFIX = ".QR.XML"
BROWSE_SUFFIXES = (".BI.PNG", ".BID.PNG")
# archive product type SEA_<kind>_<level>P
PRODUCT_TYPE_RE = re.compile(r"^SEA_(?P<kind>[A-Z0-9]{3})_(?P<level>[01])P$", re.IGNORECASE)
SCENE_MD_RE = re.compile(r"^(?P<product>SE1_[A-Z0-9]{4}_SEA_[A-Z0-9]{3}_[01]P(_.+)?)\.MD\.XML$",
                         re.IGNORECASE)
TIFF_SUFFIXES = (".GTIF", ".TIF", ".TIFF")

NS = {
    "eop": "http://www.opengis.net/eop/2.1",
    "sar": "http://www.opengis.net/sar/2.1",
    "gml": "http://www.opengis.net/gml/3.2",
    "om": "http://www.opengis.net/om/2.0",
    "qr": "http://www.eoportal.org/LTDP/QR/1.0",
}


def scene_product_name(md_path):
    """<P> of a Seasat archive metadata file <P>.MD.XML, None otherwise."""
    match = SCENE_MD_RE.match(os.path.basename(str(md_path)))
    return match.group("product") if match else None


def _text(root, xpath):
    node = root.find(xpath, NS)
    return node.text.strip() if node is not None and node.text else None


def parse_md(path):
    """Archive metadata <P>.MD.XML -> dict of the values the converter reads
    (strings, None when absent). Footprint: list of (lat, lon)."""
    import xml.etree.ElementTree as ET

    root = ET.parse(str(path)).getroot()

    def text(xpath):
        return _text(root, xpath)

    acq = ".//eop:acquisitionParameters/sar:Acquisition/"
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
        "polarisationMode": text(acq + "sar:polarisationMode"),
        "polarisationChannels": text(acq + "sar:polarisationChannels"),
        "antennaLookDirection": text(acq + "sar:antennaLookDirection"),
        "minimumIncidence": text(acq + "sar:minimumIncidenceAngle"),
        "maximumIncidence": text(acq + "sar:maximumIncidenceAngle"),
        "footprint": list(zip(numbers[0::2], numbers[1::2])),
        "identifier": text(".//eop:metaDataProperty//eop:identifier"),
        "acquisitionType": text(".//eop:metaDataProperty//eop:acquisitionType"),
        "productType": text(".//eop:metaDataProperty//eop:productType"),
        "processingCenter": text(proc + "eop:processingCenter"),
        "processingDate": text(proc + "eop:processingDate"),
        "processorVersion": text(proc + "eop:processorVersion"),
    }


def parse_qr(path):
    """Quality report <P>.QR.XML -> {"midIncidence": str or None}."""
    import xml.etree.ElementTree as ET

    root = ET.parse(str(path)).getroot()
    return {"midIncidence": _text(root, ".//qr:instrument/qr:incidenceAngle/qr:midRange")}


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
    """Every file of the product folder tree, sorted."""
    return _walk(root)


def is_tar(path):
    return str(path).upper().endswith(".TAR")


def tar_members(path):
    """[(member name, size)] of the regular files of a TAR, in archive order."""
    with tarfile.open(str(path), "r:") as tf:
        return [(m.name[2:] if m.name.startswith("./") else m.name, m.size)
                for m in tf.getmembers() if m.isfile()]


def measurement_entries(root):
    """[(path relative to root, size, (tar path, member name) or None)] of
    what lands in measurements/: every file of the package, a TAR replaced
    by its members (placed next to it)."""
    entries = []
    for f in product_files(root):
        rel_dir = os.path.relpath(os.path.dirname(f), root)
        if is_tar(f):
            for name, size in tar_members(f):
                rel = os.path.normpath(os.path.join(rel_dir, name)).replace(os.sep, "/")
                if rel.startswith("../") or os.path.isabs(rel):
                    raise Exception("TAR member %s of %s escapes the package folder" % (name, f))
                entries.append((rel, size, (f, name)))
        else:
            entries.append((os.path.relpath(f, root).replace(os.sep, "/"), os.stat(f).st_size, None))
    return entries


def measurement_href(entries):
    """The native data file among the measurement entries: the GeoTIFF of
    the product TAR, else its largest member, else the largest file."""
    from_tar = [e for e in entries if e[2] is not None]
    pool = from_tar or entries
    tiffs = [e for e in pool if e[0].upper().endswith(TIFF_SUFFIXES)]
    return max(tiffs or pool, key=lambda e: e[1])[0] if pool else None


def browse_file(root, product):
    """Browse image of the package, None when none."""
    for suffix in BROWSE_SUFFIXES:
        path = os.path.join(root, product + suffix)
        if os.path.isfile(path):
            return path
    return None
