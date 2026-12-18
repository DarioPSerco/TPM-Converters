"""Generate the SYNTHETIC Landsat fixture packages used by the tests (see
SYNTHETIC_FIXTURE_NOTE.md). Run from anywhere:

    python make_synthetic_ls.py

Landsat-2 MSS and Landsat-7 ETM+: the archive report <P>.MTR.XML and the
MTL (and GCP) files are kept as they are (copied from the reference
packages); this script writes the binary parts: one 16 x 16 GeoTIFF band
with the GeoKeys of the reference product, small browses and a stub quality
report.
"""
import io
from pathlib import Path

from PIL import Image
from PIL.TiffImagePlugin import ImageFileDirectory_v2

HERE = Path(__file__).resolve().parent / "synthetic_ls"

LS02 = "LS02_RFUI_MSS_GEO_1P_19780522T063948"
LS07 = "LS07_RFUI_ETM_GTC_1P_19990711T081637"


def geokeys(epsg):
    """GeoKeyDirectoryTag of the reference products (ProjectedCSTypeGeoKey)."""
    return (1, 1, 0, 6, 1024, 0, 1, 1, 1025, 0, 1, 1, 2048, 0, 1, 4326, 2054, 0, 1, 9102,
            3072, 0, 1, epsg, 3076, 0, 1, 9001)


def geotiff(epsg=None):
    tags = ImageFileDirectory_v2()
    tags[33550] = (30.0, 30.0, 0.0)
    tags.tagtype[33550] = 12
    tags[33922] = (0.0, 0.0, 0.0, 283650.65625, 5838249.5, 0.0)
    tags.tagtype[33922] = 12
    if epsg:
        tags[34735] = geokeys(epsg)
        tags.tagtype[34735] = 3
    buf = io.BytesIO()
    Image.new("L", (16, 16), 100).save(buf, "TIFF", tiffinfo=tags)
    return buf.getvalue()


def image(path, fmt, size=40, value=128):
    Image.new("L", (size, size), value).save(path, fmt)


QR = """<?xml version="1.0" encoding="UTF-8"?>
<report date="2020-01-11T08:30:00" xmlns="http://www.gael.fr/amalfi"><!-- SYNTHETIC stub --></report>
"""
PDF = b"%PDF-1.4\n% SYNTHETIC stub\n%%EOF\n"

def main():
    ls02 = HERE / LS02
    (ls02 / (LS02 + ".TIFF") / "LM21830271978142FUI00_B4.TIF").write_bytes(geotiff(32638))
    image(ls02 / (LS02 + ".BP.PNG"), "PNG")
    image(ls02 / (LS02 + ".JPG"), "JPEG")
    image(ls02 / (LS02 + ".QA.PNG"), "PNG", value=40)
    (ls02 / (LS02 + ".QR.XML")).write_text(QR, encoding="utf-8")
    (ls02 / (LS02 + ".QR.PDF")).write_bytes(PDF)

    ls07 = HERE / LS07
    for band in ("B1", "B8"):
        (ls07 / (LS07 + ".TIFF") / ("LE71770241999192FUI00_%s.TIF" % band)).write_bytes(geotiff(32637))
    image(ls07 / (LS07 + ".BP.PNG"), "PNG")
    image(ls07 / (LS07 + ".JPG"), "JPEG")
    image(ls07 / (LS07 + ".QA.PNG"), "PNG", value=40)
    (ls07 / (LS07 + ".QR.XML")).write_text(QR, encoding="utf-8")
    (ls07 / (LS07 + ".QR.PDF")).write_bytes(PDF)


if __name__ == "__main__":
    main()
