import json
import shutil
import sys
import tarfile
import time
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve()
sys.path.insert(0, str(BASE.parents[1]))
# seasat_files has no eoSip_converter import: the packager must not pull in
# eoSip_converter (and its xml_nodes PYTHONPATH requirement)
sys.path.insert(0, str(BASE.parent))
from common import json_template, spaces
import seasat_files as F

SPACES = spaces.read_spaces(BASE.parent / "ingest_seasat.cfg")
OUTSPACE = SPACES["OUTSPACE"]
PRODUCTS = SPACES["PRODUCTS"]

COPY_BUFFER = 16 * 1024 * 1024


def find_product(citation):
    """Package folder of a citation: the folder holding <citation>.MD.XML."""
    return spaces.find_native(citation + F.MD_SUFFIX, SPACES)


def _write_member(zf, tf, member, arcname):
    """Stream one TAR member into the ZIP (stored), without a temp file."""
    # ZIP dates start in 1980
    stamp = time.gmtime(max(member.mtime, 315532800))[:6]
    info = zipfile.ZipInfo(arcname, date_time=stamp)
    info.compress_type = zipfile.ZIP_STORED
    info.file_size = member.size
    with tf.extractfile(member) as src, zf.open(info, "w", force_zip64=member.size > 0x7FFFFFFF) as dst:
        shutil.copyfileobj(src, dst, COPY_BUFFER)


def package_one(mf):
    d = json.loads(mf.read_text(encoding="utf-8"))
    product = d["id"]
    props = d["properties"]
    ptype = props["productInformation"]["productType"]
    # the citation is the native package folder name
    citation = json_template.lineage_citation(d)
    native = find_product(citation)
    if native.name != citation or not native.is_dir():
        raise Exception("lineage citation %s is not a Seasat package folder (found %s)"
                        % (citation, native))

    # The whole package folder, layout kept below it, every TAR expanded in
    # place of itself (spec section 3: native product uncompressed), so the
    # manifest's measurements href resolves.
    entries = F.measurement_entries(str(native))
    names = [e[0] for e in entries]
    if len(set(n.upper() for n in names)) != len(names):
        raise Exception("duplicate file names once the TAR is expanded in %s" % native)
    href = props["links"]["measurements"][0]["href"].lstrip("/")
    if "measurements/%s" % F.measurement_href(entries) != href or \
            not any("measurements/%s" % n == href for n in names):
        raise Exception("measurements href %s is not the product data file" % href)
    size = sum(e[1] for e in entries)
    if size != props["productInformation"]["size"]:
        raise Exception("manifest size %s differs from the measurements size %s"
                        % (props["productInformation"]["size"], size))

    preview_href = props["links"]["previews"][0]["href"]
    browse = OUTSPACE / ("%s.PNG" % product)
    if not browse.is_file():
        raise Exception("no overview PNG in OUTSPACE for %s" % product)

    out = PRODUCTS / ("%s.ZIP" % product)
    print("=> %s  (native %s, %d file(s), %.1f GB, type %s, browse %s)" % (
        out.name, citation, len(entries), size / 1e9, ptype, browse.name))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
        zf.write(mf, "%s.JSON" % product)
        zf.write(browse, preview_href.lstrip("/"))
        tars = {}
        try:
            for rel, _, member in entries:
                arcname = "measurements/%s" % rel
                if member is None:
                    zf.write(native / rel, arcname)
                    continue
                tar_path, name = member
                if tar_path not in tars:
                    tars[tar_path] = tarfile.open(tar_path, "r:")
                tf = tars[tar_path]
                found = [m for m in tf.getmembers()
                         if (m.name[2:] if m.name.startswith("./") else m.name) == name]
                _write_member(zf, tf, found[0], arcname)
        finally:
            for tf in tars.values():
                tf.close()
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
