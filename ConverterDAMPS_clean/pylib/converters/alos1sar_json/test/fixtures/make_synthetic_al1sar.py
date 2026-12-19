"""Generate the binary parts of the SYNTHETIC ALOS-1 PALSAR fixture package
used by the tests (see SYNTHETIC_FIXTURE_NOTE.md). Run from anywhere:

    python make_synthetic_al1sar.py

The archive metadata <P>.MD.XML and <P>.SI.XML are kept as they are (copied
from the reference package); this script rewrites the browse (a small grey
PNG) and the CEOS product (a few bytes of filler per file).
"""
import shutil
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
PRODUCT = "AL1_OESA_FBD_RAW_0P_20060502T155150"
OUT = HERE / "synthetic_al1sar" / PRODUCT
SCENE = "ALPSRP014381975-H1.0__D"
CEOS = ["VOL-%s" % SCENE, "LED-%s" % SCENE, "IMG-HH-%s" % SCENE, "IMG-HV-%s" % SCENE, "TRL-%s" % SCENE]


def main():
    ceos = OUT / (PRODUCT + ".CEOS")
    shutil.rmtree(ceos, ignore_errors=True)
    ceos.mkdir(parents=True)
    for i, name in enumerate(CEOS):
        (ceos / name).write_bytes(bytes([i + 1]) * (100 + 10 * i))
    Image.new("L", (30, 50), 128).save(OUT / (PRODUCT + ".BI.PNG"), "PNG")


if __name__ == "__main__":
    main()
