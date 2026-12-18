import json
import os
import sys
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve()
sys.path.insert(0, str(BASE.parents[1]))
# alos2_files has no eoSip_converter import: the packager must not pull in
# eoSip_converter (and its xml_nodes PYTHONPATH requirement)
sys.path.insert(0, str(BASE.parent))
from common import json_template, spaces
import alos2_files as F

SPACES = spaces.read_spaces(BASE.parent / "ingest_alos2.cfg")
OUTSPACE = SPACES["OUTSPACE"]
PRODUCTS = SPACES["PRODUCTS"]


def find_product(citation):
    """Delivery folder of a citation: the folder named <citation> (it holds
    summary.txt)."""
    native = spaces.find_native(citation, SPACES)
    if not (native / F.SUMMARY_NAME).is_file():
        raise Exception("%s has no %s" % (native, F.SUMMARY_NAME))
    return native


def package_one(mf):
    d = json.loads(mf.read_text(encoding="utf-8"))
    product = d["id"]
    props = d["properties"]
    ptype = props["productInformation"]["productType"]
    # the citation is the JAXA delivery folder name
    citation = json_template.lineage_citation(d)
    native = find_product(citation)
    if native.name != citation or not native.is_dir():
        raise Exception("lineage citation %s is not an ALOS-2 delivery folder (found %s)"
                        % (citation, native))

    # The whole delivery folder, layout kept below it, so the manifest's
    # measurements href resolves.
    files = [Path(p) for p in F.product_files(str(native))]
    href = props["links"]["measurements"][0]["href"].lstrip("/")
    if not any("measurements/%s" % p.relative_to(native).as_posix() == href for p in files):
        raise Exception("measurements href %s is not among the product files" % href)

    preview_href = props["links"]["previews"][0]["href"]
    browse = OUTSPACE / ("%s.PNG" % product)
    if not browse.is_file():
        raise Exception("no overview PNG in OUTSPACE for %s" % product)

    out = PRODUCTS / ("%s.ZIP" % product)
    size = sum(os.stat(p).st_size for p in files)
    print("=> %s  (native %s, %d file(s), %.1f GB, type %s, browse %s)" % (
        out.name, citation, len(files), size / 1e9, ptype, browse.name))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
        zf.write(mf, "%s.JSON" % product)
        zf.write(browse, preview_href.lstrip("/"))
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
