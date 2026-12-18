"""Generate the binary parts of the SYNTHETIC Seasat fixture package used by
the tests (see SYNTHETIC_FIXTURE_NOTE.md). Run from anywhere:

    python make_synthetic_se1.py

The archive XML files (<P>.MD.XML, .QR.XML, .BI.XML, .SI.XML) are kept as
they are (copied from the reference package); this script rewrites the
browse (a small grey PNG) and the product TAR, holding a 16 x 16 GeoTIFF
<P>.GTIF with the GeoKeys of the reference product (UTM 30N, EPSG:32630).
"""
import io
import tarfile
from pathlib import Path

from PIL import Image
from PIL.TiffImagePlugin import ImageFileDirectory_v2

HERE = Path(__file__).resolve().parent
PRODUCT = "SE1_OPER_SEA_GEC_1P_19780902T075937"
OUT = HERE / "synthetic_se1" / PRODUCT

# GeoKeyDirectoryTag of the reference GeoTIFF (ProjectedCSTypeGeoKey 32630)
GEOKEYS = (1, 1, 2, 5, 1024, 0, 1, 1, 1025, 0, 1, 2, 2048, 0, 1, 4326, 3072, 0, 1, 32630,
           3076, 0, 1, 9001)


def geotiff(geokeys=GEOKEYS):
    tags = ImageFileDirectory_v2()
    tags[33550] = (12.5, 12.5, 0.0)
    tags.tagtype[33550] = 12
    tags[33922] = (0.0, 0.0, 0.0, 590162.5, 5686163.0, 0.0)
    tags.tagtype[33922] = 12
    if geokeys:
        tags[34735] = geokeys
        tags.tagtype[34735] = 3
    buf = io.BytesIO()
    Image.new("I;16", (16, 16), 100).save(buf, "TIFF", tiffinfo=tags)
    return buf.getvalue()


def write_tar(path, members):
    with tarfile.open(path, "w", format=tarfile.USTAR_FORMAT) as tf:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = 1412484664
            tf.addfile(info, io.BytesIO(data))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    write_tar(OUT / (PRODUCT + ".TAR"), [(PRODUCT + ".GTIF", geotiff())])
    Image.new("L", (40, 40), 128).save(OUT / (PRODUCT + ".BI.PNG"), "PNG")


if __name__ == "__main__":
    main()
