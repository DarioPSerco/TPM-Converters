import json
import os
import sys
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve()
sys.path.insert(0, str(BASE.parents[1]))
# alos1_files has no eoSip_converter import: the packager must not pull in
# eoSip_converter (and its xml_nodes PYTHONPATH requirement)
sys.path.insert(0, str(BASE.parent))
from common import json_template, spaces
import alos1_files as F

SPACES = spaces.read_spaces(BASE.parent / "ingest_alos1.cfg")
OUTSPACE = SPACES["OUTSPACE"]
PRODUCTS = SPACES["PRODUCTS"]


def inventory_of(native):
    """The scene inventory of a Level 0 product folder (exactly one)."""
    found = [p for p in sorted(native.iterdir()) if p.is_file() and F.INVENTORY_RE.match(p.name)]
    if len(found) != 1:
        raise Exception("%d scene inventories (IVPSM<...>.CSV) in %s, one expected"
                        % (len(found), native))
    return found[0]


def entry_of(native, citation):
    """Entry file of a product folder: the archive metadata <P>.MD.XML of a
    Level 1 scene package, else the Level 0 scene inventory."""
    md = native / (citation + F.MD_SUFFIX)
    if md.is_file() and F.scene_product_name(md.name):
        return md
    return inventory_of(native)


def find_product(citation, ptype):
    """Product folder of a citation: for a Level 1 scene the folder holding
    <citation>.MD.XML (the archive package; its inner CEOS folder, or a copy
    of it alone, has the same name), for Level 0 the folder named after it."""
    if not ptype.startswith("L0"):
        return spaces.find_native(citation + F.MD_SUFFIX, SPACES)
    return spaces.find_native(citation, SPACES)


def package_one(mf):
    d = json.loads(mf.read_text(encoding="utf-8"))
    product = d["id"]
    props = d["properties"]
    ptype = props["productInformation"]["productType"]
    # the citation is the native product folder name
    citation = json_template.lineage_citation(d)
    native = find_product(citation, ptype)
    if native.name != citation or not native.is_dir():
        raise Exception("lineage citation %s is not an ALOS-1 product folder (found %s)"
                        % (citation, native))
    entry = entry_of(native, citation)

    # The whole product folder, layout kept below it, so the manifest's
    # measurements href resolves; the quality reports again in quality/.
    files = [Path(p) for p in F.product_files(entry, str(native))]
    href = props["links"]["measurements"][0]["href"].lstrip("/")
    if not any("measurements/%s" % p.relative_to(native).as_posix() == href for p in files):
        raise Exception("measurements href %s is not among the product files" % href)
    quality = []
    for link in props["links"].get("quality", []):
        name = link["href"].lstrip("/")
        source = native / name.split("/", 1)[-1]
        if not name.startswith("quality/") or not source.is_file():
            raise Exception("quality href %s is not a file of %s" % (link["href"], native))
        quality.append((source, name))

    preview_href = props["links"]["previews"][0]["href"]
    ext = preview_href.rsplit(".", 1)[-1]
    browse = OUTSPACE / ("%s.%s" % (product, ext))
    if not browse.is_file():
        raise Exception("no overview %s in OUTSPACE for %s" % (ext, product))

    out = PRODUCTS / ("%s.ZIP" % product)
    size = sum(os.stat(p).st_size for p in files)
    print("=> %s  (native %s, %d file(s), %.1f GB, type %s, browse %s)" % (
        out.name, citation, len(files), size / 1e9, ptype, browse.name))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
        zf.write(mf, "%s.JSON" % product)
        zf.write(browse, preview_href.lstrip("/"))
        for source, name in quality:
            zf.write(source, name)
        for p in files:
            zf.write(p, "measurements/%s" % p.relative_to(native).as_posix())
    print("   done  %.1f MB" % (out.stat().st_size / 1e6))
    return native


if __name__ == "__main__":
    PRODUCTS.mkdir(parents=True, exist_ok=True)
    failed = 0
    for mf in sorted(OUTSPACE.glob("*.JSON")):
        try:
            native = package_one(mf)
            print("PKG-OK\t%s\t%s" % (mf.name, native))
        except Exception as e:
            failed += 1
            print("PKG-FAIL\t%s\t%s" % (mf.name, e))
    print("ALL DONE ->", PRODUCTS)
    sys.exit(1 if failed else 0)
