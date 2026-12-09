"""Write the SYNTHETIC IKONOS native products used by the tests.

Re-runnable: python make_synthetic_ik.py (needs numpy + tifffile + pillow).
See SYNTHETIC_FIXTURE_NOTE.md for what each product proves.

Each product is the GeoEye product metadata po_<order>_metadata.txt and tiny
rasters instead of the real ones.
"""
import shutil
from pathlib import Path

import numpy as np
import tifffile
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE / "synthetic_ik"

SEP = "=" * 70

# footprint of the specialization's example manifest, (lon, lat), in the
# order a GeoEye component lists its corners: UL, UR, LR, LL
EXAMPLE_CORNERS = [(-66.44291264, -24.15261009), (-66.36551048, -24.15129263),
                   (-66.36391186, -24.22904374), (-66.44136086, -24.23036597)]


def coordinate_lines(points, indent):
    pad = " " * indent
    lines = ["%sNumber of Coordinates: %d" % (pad, len(points))]
    for i, (lon, lat) in enumerate(points, 1):
        lines += ["%sCoordinate: %d" % (pad, i),
                  "%sLatitude: %.10f degrees" % (pad, lat),
                  "%sLongitude: %.10f degrees" % (pad, lon)]
    return lines


def metadata_text(order, creation, projection, sources, components, mbr):
    """GeoEye 'Geo' product metadata file. sources: list of dicts (acquired,
    cloud, angles); components: list of (component id, files, corners, cloud)."""
    lines = ["Version Number: 2.0", SEP, "Company Information", "   Address",
             "      GeoEye (SYNTHETIC)", SEP,
             "Product Order Metadata",
             "   Creation Date: %s" % creation,
             "   Product Order Number: %s" % order,
             "   Customer Project Name: EOPF-EOS test",
             "   Ground Station ID: PGS",
             "   Product Order Area (Geographic Coordinates)"]
    lines += coordinate_lines(mbr, 6)
    lines += ["   Sensor Type: Satellite",
              "   Processing Level: Standard Geometrically Corrected",
              "   Image Type: PAN/MSI",
              "   Interpolation Method: Cubic Convolution",
              "   Stereo: Mono",
              "   Mosaic: No"]
    lines += projection
    lines += ["   Product Order Pixel Size: 1.0000000000 meters",
              "   Product Media Format: GeoTIFF",
              "   Bits per Pixel per Band: 11 bits per pixel", SEP,
              "Source Image Metadata",
              "   Number of Source Images: %d" % len(sources)]
    for i, src in enumerate(sources):
        lines += ["   Source Image ID: 20230101121314000000116061%02d" % i,
                  "   Product Image ID: %03d" % i,
                  "   Sensor: IKONOS-2",
                  "   Acquired Nominal GSD",
                  "      Cross Scan: 0.84 meters",
                  "      Along Scan: 0.86 meters",
                  "   Scan Azimuth: 179.98 degrees",
                  "   Scan Direction: Reverse",
                  "   Nominal Collection Azimuth: %s degrees" % src["coll_az"],
                  "   Nominal Collection Elevation: %s degrees" % src["coll_el"],
                  "   Sun Angle Azimuth: %s degrees" % src["sun_az"],
                  "   Sun Angle Elevation: %s degrees" % src["sun_el"],
                  "   Acquisition Date/Time: %s" % src["acquired"]]
        if src.get("cloud") is not None:
            lines.append("   Percent Cloud Cover: %s" % src["cloud"])
    lines += [SEP, "Product Space Metadata",
              "   Number of Image Components: %d" % len(components),
              "   Product MBR Geographic Coordinates"]
    lines += coordinate_lines(mbr, 6)
    lines += [SEP, "Product Component Metadata",
              "   Number of Components: %d" % len(components)]
    for comp_id, files, corners, cloud in components:
        lines += ["   Component ID: %s" % comp_id,
                  "   Product Image ID: 000",
                  "   Component File Name: %s" % " ".join(files),
                  "   Component Geographic Corner Coordinates"]
        lines += coordinate_lines(corners, 6)
        if cloud is not None:
            lines.append("   Percent Component Cloud Cover: %s" % cloud)
    lines.append(SEP)
    return "\n".join(lines) + "\n"


def raster(bands, rows=12, cols=16, dtype=np.uint16):
    """(rows, cols[, bands]) ramp with an all-zero (no-data) first column."""
    ramp = np.fromfunction(lambda r, c, b: 100 + r * 3 + c * 2 + b * 5,
                           (rows, cols, bands), dtype=float)
    ramp[:, 0, :] = 0
    data = ramp.astype(dtype)
    return data[:, :, 0] if bands == 1 else data


def write_tif(path, data):
    extra = None if data.ndim == 2 else ["unspecified"] * (data.shape[-1] - 1)
    tifffile.imwrite(path, data, photometric="minisblack", planarconfig="contig",
                     extrasamples=extra)


UTM_19S = ["   Map Projection: Universal Transverse Mercator",
           "      UTM Specific Parameters",
           "         Hemisphere: S",
           "         Zone Number: 19",
           "   Datum: WGS84"]

GEOGRAPHIC = ["   Map Projection: Geographic (Lat/Long)", "   Datum: WGS84"]


def ik_bundle(folder):
    """L1_GEO_BDL, untiled: PAN + one 4-band bgrn image, UTM 19S, seconds in
    the acquisition time, source image cloud cover, licence file."""
    order = "2023010112"
    pan = "po_%s_pan_0000000.tif" % order
    ms = "po_%s_bgrn_0000000.tif" % order
    source = {"acquired": "2023-01-01 12:13:14.8 GMT", "cloud": 22,
              "coll_az": "289.6532", "coll_el": "72.24323",
              "sun_az": "25.0", "sun_el": "23.0"}
    (folder / ("po_%s_metadata.txt" % order)).write_text(metadata_text(
        order, "01/02/23", UTM_19S, [source],
        [("0000000", [pan, ms], EXAMPLE_CORNERS, 22)], EXAMPLE_CORNERS), encoding="utf-8")
    write_tif(folder / pan, raster(1, rows=48, cols=64))
    write_tif(folder / ms, raster(4))
    (folder / ("po_%s_pan_0000000.tfw" % order)).write_text("1.0\n0\n0\n-1.0\n500000\n7300000\n",
                                                             encoding="utf-8")
    (folder / "license.txt").write_text("SYNTHETIC licence\n", encoding="utf-8")


def ik_tiled(folder):
    """L1_GEO_BDL, two tiles, one MS image per band, geographic projection,
    minutes-only acquisition time, component cloud cover only, native browse."""
    order = "1999123"
    files = []
    corners = {"0000000": EXAMPLE_CORNERS[:2] + [(-66.36471117, -24.19016818),
                                                  (-66.44213675, -24.19148803)],
               "0010000": [(-66.44213675, -24.19148803), (-66.36471117, -24.19016818)]
               + EXAMPLE_CORNERS[2:]}
    components = []
    for comp, cloud in (("0000000", 10), ("0010000", 30)):
        names = ["po_%s_%s_%s.tif" % (order, band, comp) for band in ("pan", "blu", "grn", "red", "nir")]
        for name in names:
            write_tif(folder / name, raster(1))
        files += names
        components.append((comp, names, corners[comp], cloud))
    source = {"acquired": "2003-03-01 10:51 GMT", "cloud": None,
              "coll_az": "120.5", "coll_el": "65.0", "sun_az": "140.25", "sun_el": "48.5"}
    (folder / ("po_%s_metadata.txt" % order)).write_text(metadata_text(
        order, "2003-03-05", GEOGRAPHIC, [source], components, EXAMPLE_CORNERS), encoding="utf-8")
    Image.fromarray(np.full((12, 16, 3), 128, dtype=np.uint8)).save(
        folder / ("po_%s_rgb_0000000_ovr.jpg" % order))


if __name__ == "__main__":
    if ROOT.exists():
        shutil.rmtree(ROOT)
    for name, writer in (("ik_bundle", ik_bundle), ("ik_tiled", ik_tiled)):
        folder = ROOT / name
        folder.mkdir(parents=True)
        writer(folder)
    print("written:", ROOT)
