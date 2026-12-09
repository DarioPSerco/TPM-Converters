"""IKONOS native product layout: naming, metadata file, product files.

Pure helpers with no eoSip_converter import, shared by the product class and
the packager (the packager must not pull in eoSip_converter and its xml_nodes
PYTHONPATH requirement).

Native layout handled (the specialization does not describe it, see
test/fixtures/SYNTHETIC_FIXTURE_NOTE.md): the GeoEye / Space Imaging
"Geo" product delivery of one order,

- ``po_<order>_metadata.txt``: the ASCII product metadata, sections separated
  by ``=====`` lines, one ``Key: Value`` per line, nesting given by the
  indentation. That file is the conversion entry.
- ``po_<order>_<band>_<component>.tif``: the images, ``<band>`` being ``pan``
  (panchromatic) or ``bgrn`` / ``msi`` (4-band multispectral image), or
  ``blu`` / ``grn`` / ``red`` / ``nir`` (one multispectral band per image);
  ``<component>`` is the 7-digit tile id (``0000000`` for an untiled product).
- other order files (``po_<order>_*``: world files, RPC, browse, component
  shapefiles) and delivery files (licence, readme) sit next to them.
"""
import os
import re

METADATA_EXT = ".txt"

# entry file name
METADATA_RE = re.compile(r"^po_(?P<order>\d+)_metadata\.txt$", re.IGNORECASE)
# image file name: po_<order>_<band>_<component>[...].<ext>
IMAGE_RE = re.compile(r"^po_(?P<order>\d+)_(?P<band>[a-z]+)_(?P<component>\d+)", re.IGNORECASE)

PAN_BANDS = ("pan",)
MS_BUNDLE_BANDS = ("bgrn", "msi")
MS_SINGLE_BANDS = ("blu", "grn", "red", "nir")
MS_BANDS = MS_BUNDLE_BANDS + MS_SINGLE_BANDS

SEPARATOR_RE = re.compile(r"^\s*={5,}\s*$")
LINE_RE = re.compile(r"^(?P<indent>\s*)(?P<key>[^:]+?)\s*:\s*(?P<value>.*?)\s*$")


class Entry:
    """One metadata line: its section, indentation, key and value. A line
    without a colon is a heading (value None)."""

    __slots__ = ("section", "indent", "key", "value")

    def __init__(self, section, indent, key, value):
        self.section = section
        self.indent = indent
        self.key = key
        self.value = value

    def __repr__(self):
        return "Entry(%r, %d, %r, %r)" % (self.section, self.indent, self.key, self.value)


def parse_metadata(path):
    """po_<order>_metadata.txt -> list of Entry, in file order. The line
    after a ``=====`` separator names the section of the lines below it."""
    entries = []
    section = None
    expect_section = False
    with open(path, "r", encoding="utf-8", errors="replace") as fd:
        for raw in fd:
            line = raw.rstrip("\r\n").expandtabs(4)
            if not line.strip():
                continue
            if SEPARATOR_RE.match(line):
                expect_section = True
                continue
            indent = len(line) - len(line.lstrip())
            match = LINE_RE.match(line)
            if expect_section and not match:
                section = line.strip()
                expect_section = False
                continue
            expect_section = False
            if match:
                entries.append(Entry(section, indent, match.group("key").strip(),
                                     match.group("value")))
            else:
                entries.append(Entry(section, indent, line.strip(), None))
    return entries


def values(entries, key, section=None):
    """Every value of key (case-insensitive), in file order, optionally only
    in the given section."""
    key = key.lower()
    return [e.value for e in entries
            if e.value is not None and e.key.lower() == key
            and (section is None or (e.section or "").lower() == section.lower())]


def value(entries, key, section=None):
    """First non-empty value of key, or None."""
    return next((v for v in values(entries, key, section) if v), None)


def block(entries, heading):
    """Entries nested under every line whose key starts with heading
    (case-insensitive): a list of entry lists, one per occurrence."""
    heading = heading.lower()
    blocks = []
    for i, e in enumerate(entries):
        if not e.key.lower().startswith(heading):
            continue
        inner = []
        for f in entries[i + 1:]:
            if f.indent <= e.indent or f.section != e.section:
                break
            inner.append(f)
        blocks.append(inner)
    return blocks


def coordinates(entries):
    """(lon, lat) pairs of a coordinate block: the Latitude / Longitude
    lines, in order ('41.9 degrees' -> 41.9)."""
    points, lat = [], None
    for e in entries:
        key = e.key.lower()
        if key == "latitude":
            lat = number(e.value)
        elif key == "longitude" and lat is not None:
            points.append((number(e.value), lat))
            lat = None
    return points


NUMBER_RE = re.compile(r"[-+]?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?")


def number(text):
    """First number in a metadata value ('289.65 degrees' -> 289.65), or None."""
    match = NUMBER_RE.search(str(text or ""))
    return float(match.group()) if match else None


def order_number(entry):
    """Order number of the entry metadata file name, or None."""
    match = METADATA_RE.match(os.path.basename(str(entry)))
    return match.group("order") if match else None


def image_fields(path):
    """(order, band, component) of an image file name, lower-case band, or None."""
    match = IMAGE_RE.match(os.path.basename(str(path)))
    if not match:
        return None
    return match.group("order"), match.group("band").lower(), match.group("component")


def _walk(folder):
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for name in sorted(files):
            yield os.path.join(root, name)


def product_root(entry):
    """Folder the product files are searched under: the folder of the entry."""
    return os.path.dirname(os.path.abspath(str(entry)))


def product_files(entry, root=None):
    """Every file of the product the entry belongs to, sorted by relative
    path: the whole folder tree of the entry; when that tree holds the
    metadata of other orders too, only the files of this order
    (``po_<order>_*``)."""
    root = root or product_root(entry)
    found = list(_walk(root))
    orders = {order_number(p) for p in found if order_number(p)}
    if len(orders) > 1:
        prefix = "po_%s_" % order_number(entry)
        found = [p for p in found if os.path.basename(p).lower().startswith(prefix)]
    return sorted(found, key=lambda p: os.path.relpath(p, root).replace(os.sep, "/"))
