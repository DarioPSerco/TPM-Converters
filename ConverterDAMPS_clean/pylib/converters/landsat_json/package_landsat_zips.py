import json
import os
import sys
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve()
sys.path.insert(0, str(BASE.parents[1]))
# landsat_files has no eoSip_converter import: the packager must not pull in
# eoSip_converter (and its xml_nodes PYTHONPATH requirement)
sys.path.insert(0, str(BASE.parent))
from common import json_template, spaces
import landsat_files as F

SPACES = spaces.read_spaces(BASE.parent / "ingest_landsat.cfg")
OUTSPACE = SPACES["OUTSPACE"]
PRODUCTS = SPACES["PRODUCTS"]


def find_product(citation):
    """Package folder of a citation: the folder holding <citation>.MTR.XML."""
    return spaces.find_native(citation + F.MTR_SUFFIX, SPACES)


def package_one(mf):
    d = json.loads(mf.read_text(encoding="utf-8"))
    product = d["id"]
    props = d["properties"]
    ptype = props["productInformation"]["productType"]
    # the citation is the native package folder name
    citation = json_template.lineage_citation(d)
    native = find_product(citation)
    if native.name != citation or not native.is_dir():
        raise Exception("lineage citation %s is not a Landsat 1-7 package folder (found %s)"
                        % (citation, native))

    # The whole package folder, layout kept below it, so the manifest's
    # measurements href resolves; the quality reports again in quality/.
    files = [Path(p) for p in F.product_files(str(native))]
    names = ["measurements/%s" % p.relative_to(native).as_posix() for p in files]
    href = props["links"]["measurements"][0]["href"].lstrip("/")
    if href not in names:
        raise Exception("measurements href %s is not among the package files" % href)
    size = sum(os.stat(p).st_size for p in files)
    if size != props["productInformation"]["size"]:
        raise Exception("manifest size %s differs from the measurements size %s"
                        % (props["productInformation"]["size"], size))

    quality = []
    for link in props["links"].get("quality", []):
        name = link["href"].lstrip("/")
        source = native / name.split("/", 1)[-1]
        if not name.startswith("quality/") or not source.is_file():
            raise Exception("quality href %s is not a file of %s" % (link["href"], native))
        quality.append((source, name))

    previews = []
    for link in props["links"]["previews"]:
        name = link["href"].lstrip("/")
        source = OUTSPACE / name.rsplit("/", 1)[-1]
        if not name.startswith("previews/overviews/") or not source.is_file():
            raise Exception("no preview %s in OUTSPACE for %s" % (source.name, product))
        previews.append((source, name))

    out = PRODUCTS / ("%s.ZIP" % product)
    print("=> %s  (native %s, %d file(s), %.1f GB, type %s, %d preview(s))" % (
        out.name, citation, len(files), size / 1e9, ptype, len(previews)))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
        zf.write(mf, "%s.JSON" % product)
        for source, name in previews + quality:
            zf.write(source, name)
        for p, name in zip(files, names):
            zf.write(p, name)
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
