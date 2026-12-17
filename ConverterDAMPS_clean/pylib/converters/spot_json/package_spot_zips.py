"""Packager for SPOT-1 to SPOT-7 EOPF-EOS products.

One OUTSPACE manifest -> one PRODUCTS/<ID>.ZIP (all entries STORED), per
"EOPF-EOS Specialization for SPOT products" 1.02, sections 2.1, 3 and 4:

    <ID>.ZIP
    |-- <ID>.JSON                        manifest, byte-identical to OUTSPACE
    |-- measurements/<native tree>       the delivery files, unwrapped
    `-- previews/overviews/<ID>[_PAN|_MS|_<n>_PAN|_<n>_MS].PNG
                                         the overviews written by the
                                         converter next to the manifest

The manifest lineage cites <delivery ZIP name>/<metadata document>: the
delivery ZIP is found again from it. Its files go to measurements/ with
their paths kept; a delivery wrapping its product in one inner ZIP or TAR
gets the content of that archive (spec section 3: "uncompressed when
required"), see spot_files.
"""
import json
import shutil
import sys
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve()
sys.path.insert(0, str(BASE.parents[1]))
sys.path.insert(0, str(BASE.parent))
from common import json_template, spaces
# spot_files has no eoSip_converter import: the packager must not pull in
# eoSip_converter (and its xml_nodes PYTHONPATH requirement)
import spot_files as F

SPACES = spaces.read_spaces(BASE.parent / "ingest_spot.cfg")
OUTSPACE = SPACES["OUTSPACE"]
PRODUCTS = SPACES["PRODUCTS"]


def package_one(mf):
    d = json.loads(mf.read_text(encoding="utf-8"))
    product = d["id"]
    ptype = d["properties"]["productInformation"]["productType"]
    links = d["properties"]["links"]
    citation = json_template.lineage_citation(d)
    native = spaces.find_native_archive(citation, SPACES)

    with F.Delivery(native) as delivery:
        packed = {"measurements/%s" % name for name in delivery.names}
        for link in links["measurements"]:
            href = link["href"].lstrip("/")
            if href not in packed:
                raise Exception("measurements href %s is not in the delivery %s" % (href, native.name))

        # the converter writes the overview PNG(s) next to the manifest in
        # OUTSPACE, named as the previews hrefs
        browses = []
        for link in links["previews"]:
            href = link["href"].lstrip("/")
            browse = OUTSPACE / Path(href).name
            if not browse.is_file():
                raise Exception("no overview %s in OUTSPACE for %s" % (browse.name, product))
            browses.append((browse, href))

        out = PRODUCTS / ("%s.ZIP" % product)
        print("=> %s  (native %s, %s, %d file(s), type %s, %d browse(s))" % (
            out.name, native.name, delivery.kind, len(delivery.names), ptype, len(browses)))
        with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
            zf.write(mf, "%s.JSON" % product)
            for browse, href in browses:
                zf.write(browse, href)
            for name, fin in delivery.iter_files():
                # streamed: a SPOT image can be several GB
                with zf.open("measurements/%s" % name, "w", force_zip64=True) as fout:
                    shutil.copyfileobj(fin, fout, F.COPY_BUFFER)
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
