"""Generate the binary parts of the SYNTHETIC ALOS-2 fixture product used by
the tests (see SYNTHETIC_FIXTURE_NOTE.md). Run from anywhere:

    python make_synthetic_al2.py

summary.txt and the KML are kept as they are (copied from the reference
product), the LUT files are cut to 3 lines; this script writes 16 x 16
GeoTIFF images with the GeoKeys of the reference product (JAXA user defined
polar stereographic: no EPSG projected CRS) and small browses.
"""
import io
from pathlib import Path

from PIL import Image
from PIL.TiffImagePlugin import ImageFileDirectory_v2

FOLDER = "0000324259_001001_ALOS2269782120-190522"
STEM = "ALOS2269782120-190522-FBDR1.5GPD"
OUT = Path(__file__).resolve().parent / "synthetic_al2" / FOLDER

# GeoKeyDirectory of the reference product (ProjectedCSTypeGeoKey 32767)
JAXA_PS_GEOKEYS = (1, 1, 0, 17, 1024, 0, 1, 1, 1025, 0, 1, 1, 1026, 34737, 10, 0, 2048, 0, 1, 4338,
                   2049, 34737, 43, 10, 2050, 0, 1, 6655, 2051, 0, 1, 8901, 2052, 0, 1, 9001,
                   2054, 0, 1, 9102, 2056, 0, 1, 7019, 3072, 0, 1, 32767, 3074, 0, 1, 32767,
                   3075, 0, 1, 15, 3076, 0, 1, 9001, 3080, 34736, 1, 0, 3081, 34736, 1, 1,
                   3092, 34736, 1, 2)


def geotiff(geokeys=JAXA_PS_GEOKEYS):
    tags = ImageFileDirectory_v2()
    tags[33550] = (6.25, 6.25, 0.0)
    tags.tagtype[33550] = 12
    tags[33922] = (0.5, 0.5, 0.0, -38172.89, -1756210.90, 0.0)
    tags.tagtype[33922] = 12
    tags[34735] = geokeys
    tags.tagtype[34735] = 3
    tags[34736] = (-74.50193254577874, 90.0, 1.0)
    tags.tagtype[34736] = 12
    tags[34737] = "Geo-coded|Datum=ITRF97 Ellipsoid=GRS80 Projection=PS|"
    tags.tagtype[34737] = 2
    buf = io.BytesIO()
    Image.new("I;16", (16, 16), 100).save(buf, "TIFF", tiffinfo=tags)
    return buf.getvalue()


def utm_geokeys(epsg):
    """GeoKeyDirectory with an EPSG ProjectedCSTypeGeoKey."""
    return (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, epsg)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for pol, grey in (("HH", 120), ("HV", 60)):
        (OUT / ("IMG-%s-%s.tif" % (pol, STEM))).write_bytes(geotiff())
        Image.new("L", (32, 34), grey).save(OUT / ("BRS-%s-%s.jpg" % (pol, STEM)), "JPEG")


if __name__ == "__main__":
    main()
