"""Generate the binary parts of the SYNTHETIC Landsat 8 fixture product used
by the tests (see SYNTHETIC_FIXTURE_NOTE.md). Run from anywhere:

    python make_synthetic_ls8.py

The metadata files (<ID>_MTL.txt, <ID>_SR_stac.json and the first 71 lines
of <ID>_ANG.txt: header, projection, ephemeris) are kept as they are (copied
from the reference product); this script writes one 16 x 16 GeoTIFF band
with the GeoKeys of the reference product (UTM 28N, EPSG:32628) and a small
reduced resolution browse.
"""
import io
from pathlib import Path

from PIL import Image
from PIL.TiffImagePlugin import ImageFileDirectory_v2

PRODUCT = "LC08_L2SR_208039_20190329_20201016_02_T2"
OUT = Path(__file__).resolve().parent / "synthetic_ls8" / PRODUCT


def geokeys(epsg):
    """GeoKeyDirectoryTag with a ProjectedCSTypeGeoKey."""
    return (1, 1, 0, 6, 1024, 0, 1, 1, 1025, 0, 1, 1, 2048, 0, 1, 4326, 2054, 0, 1, 9102,
            3072, 0, 1, epsg, 3076, 0, 1, 9001)


def geotiff(epsg=32628):
    tags = ImageFileDirectory_v2()
    tags[33550] = (30.0, 30.0, 0.0)
    tags.tagtype[33550] = 12
    tags[33922] = (0.0, 0.0, 0.0, 142785.0, 3473415.0, 0.0)
    tags.tagtype[33922] = 12
    if epsg:
        tags[34735] = geokeys(epsg)
        tags.tagtype[34735] = 3
    buf = io.BytesIO()
    Image.new("I;16", (16, 16), 100).save(buf, "TIFF", tiffinfo=tags)
    return buf.getvalue()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / (PRODUCT + "_SR_B1.TIF")).write_bytes(geotiff())
    Image.new("RGB", (40, 40), (90, 110, 130)).save(OUT / (PRODUCT + "_thumb_large.jpeg"), "JPEG")


if __name__ == "__main__":
    main()
