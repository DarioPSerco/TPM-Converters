"""Write the SYNTHETIC SPOT-1 to SPOT-7 deliveries used by the tests.

Re-runnable: python make_synthetic_spot.py [output folder] (needs Pillow,
numpy and tifffile). See SYNTHETIC_FIXTURE_NOTE.md for what each delivery
proves.

Each delivery is a ZIP named and laid out as the real deliveries of its
format (the converter entry is the delivery ZIP). The metadata documents
hold the elements the converter reads and their parents, at the element
paths of the real documents. Quicklooks are 16x12 JPEGs of one colour each;
the images the converter never reads are placeholder bytes; the images it
builds an overview from (Take5 tile without quicklook, European orthoimage)
are small real images. All values are synthetic test values. The archives
are written with fixed timestamps, so a re-run gives the same bytes.
"""
import gzip
import io
import sys
import tarfile
import zipfile
from pathlib import Path

import numpy as np
import tifffile
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE / "synthetic_spot"
ZIP_TIME = (2026, 1, 1, 0, 0, 0)
PLACEHOLDER = b"synthetic placeholder: never read by the converter\n"

# quicklook colours, one per document, so a test sees which one was used
RED, GREEN, BLUE, YELLOW, CYAN, MAGENTA = ((200, 30, 30), (30, 200, 30), (30, 30, 200),
                                           (200, 200, 30), (30, 200, 200), (200, 30, 200))


def jpeg(colour):
    out = io.BytesIO()
    Image.new("RGB", (16, 12), colour).save(out, "JPEG", quality=95)
    return out.getvalue()


def tiff_4_bands():
    """8 x 6 pixels, 4 bands (XS1, XS2, XS3, SWIR), planar, uint16."""
    data = (np.arange(4 * 6 * 8, dtype=np.uint16).reshape(4, 6, 8) + 1) * 50
    out = io.BytesIO()
    tifffile.imwrite(out, data, photometric="minisblack", planarconfig="separate")
    return out.getvalue()


def bil_4_bands(columns=8, rows=6):
    """8-bit band-interleaved-by-line image: row by row, each band's line."""
    return bytes((10 + 7 * r + 30 * b + c) % 250 + 1
                 for r in range(rows) for b in range(4) for c in range(columns))


def write_zip(path, files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, files[name])


def zip_bytes(files):
    out = io.BytesIO()
    write_zip(out, files)
    return out.getvalue()


def tgz_bytes(files):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.GNU_FORMAT) as tf:
        for name in sorted(files):
            info = tarfile.TarInfo(name)
            info.size, info.mtime = len(files[name]), 0
            tf.addfile(info, io.BytesIO(files[name]))
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb", mtime=0) as gz:
        gz.write(raw.getvalue())
    return out.getvalue()


def vertices(points, lon_tag, lat_tag, indent):
    pad = " " * indent
    return "".join("%s<Vertex>\n%s  <%s>%s</%s>\n%s  <%s>%s</%s>\n%s</Vertex>\n"
                   % (pad, pad, lon_tag, lon, lon_tag, pad, lat_tag, lat, lat_tag, pad)
                   for lon, lat in points)


# -- SPOT Scene (DIMAP 1.1, SPOT-1 to 5) ---------------------------------------

SCENE_DIM = """<?xml version="1.0" encoding="ISO-8859-1"?>
<Dimap_Document name="METADATA.DIM">
  <Metadata_Id>
    <METADATA_FORMAT version="1.1">DIMAP</METADATA_FORMAT>
    <METADATA_PROFILE>SPOTSCENE_{level}</METADATA_PROFILE>
  </Metadata_Id>
  <Dataset_Id>
    <DATASET_NAME>SCENE {mission} synthetic</DATASET_NAME>
    <DATASET_QL_PATH href="{quicklook}"/>
  </Dataset_Id>
  <Dataset_Frame>
{frame}  </Dataset_Frame>
{crs}{geoposition}  <Production>
    <DATASET_PRODUCTION_DATE>{produced}</DATASET_PRODUCTION_DATE>
  </Production>
  <Data_Processing>
    <PROCESSING_LEVEL>{level}</PROCESSING_LEVEL>
  </Data_Processing>
  <Data_Access>
    <Data_File>
      <DATA_FILE_PATH href="{image}"/>
    </Data_File>
  </Data_Access>
  <Dataset_Sources>
    <Source_Information>
      <Scene_Source>
        <MISSION>SPOT</MISSION>
        <MISSION_INDEX>{mission}</MISSION_INDEX>
        <SENSOR_CODE>{sensor}</SENSOR_CODE>
        <INCIDENCE_ANGLE>{incidence}</INCIDENCE_ANGLE>
        <SUN_AZIMUTH>{sun_azimuth}</SUN_AZIMUTH>
        <SUN_ELEVATION>{sun_elevation}</SUN_ELEVATION>
        <Imaging_Parameters>
          <REVOLUTION_NUMBER>{revolution}</REVOLUTION_NUMBER>
        </Imaging_Parameters>
      </Scene_Source>
    </Source_Information>
  </Dataset_Sources>
  <Data_Strip>
    <Sensor_Configuration>
      <Time_Stamp>
        <SCENE_CENTER_TIME>{center}</SCENE_CENTER_TIME>
      </Time_Stamp>
    </Sensor_Configuration>
  </Data_Strip>
</Dimap_Document>
"""

SCENE_CRS = """  <Coordinate_Reference_System>
    <Horizontal_CS>
      <HORIZONTAL_CS_CODE>{code}</HORIZONTAL_CS_CODE>
    </Horizontal_CS>
  </Coordinate_Reference_System>
"""

SCENE_GEOPOSITION = """  <Geoposition>
    <Geoposition_Insert>
      <XDIM>{xdim}</XDIM>
      <YDIM>{xdim}</YDIM>
    </Geoposition_Insert>
  </Geoposition>
"""


def scene_dim(level, mission, sensor, frame, center, quicklook="preview.jpg",
              image="imagery.tif", crs=None, xdim=None, incidence=-4.5, revolution=20,
              sun_azimuth=146.25, sun_elevation=55.5, produced="2008-07-18T18:36:42"):
    return SCENE_DIM.format(
        level=level, mission=mission, sensor=sensor, quicklook=quicklook, image=image,
        frame=vertices(frame, "FRAME_LON", "FRAME_LAT", 4),
        crs=SCENE_CRS.format(code=crs) if crs else "",
        geoposition=SCENE_GEOPOSITION.format(xdim=xdim) if xdim else "",
        produced=produced, incidence=incidence, sun_azimuth=sun_azimuth,
        sun_elevation=sun_elevation, revolution=revolution, center=center).encode("ISO-8859-1")


def scene_files(folder, dim, quicklook_colour, upper=False):
    names = ("METADATA.DIM", "IMAGERY.TIF", "PREVIEW.JPG", "ICON.JPG") if upper else \
            ("metadata.dim", "imagery.tif", "preview.jpg", "icon.jpg")
    files = {
        "%s/%s" % (folder, names[0]): dim,
        "%s/%s" % (folder, names[1]): PLACEHOLDER,
        "%s/%s" % (folder, names[2]): jpeg(quicklook_colour),
        "%s/%s" % (folder, names[3]): jpeg((255, 255, 255)),
    }
    return files


FRAME_SP1 = [(-66.44291264, -24.15261009), (-66.44136086, -24.23036597),
             (-66.36391186, -24.22904374), (-66.36551048, -24.15129263)]
# clockwise: the converter turns it counter-clockwise
FRAME_SP4_CW = [(36.0, -7.0), (36.6, -7.1), (36.5, -7.6), (35.9, -7.5)]
FRAME_SP5 = [(-91.6, 16.7), (-91.7, 16.2), (-91.1, 16.1), (-91.0, 16.6)]


def sp1_p_1a():
    """SPOT-1 HRV P 1A scene, flat in the delivery ZIP."""
    files = scene_files("scene01", scene_dim("1A", 1, "P", FRAME_SP1, "2005-04-11T11:11:25.000000"),
                        GREEN)
    files.update({"logo.jpg": PLACEHOLDER, "readme.htm": PLACEHOLDER,
                  "vol_list.dim": PLACEHOLDER, "vol_list.pdf": PLACEHOLDER})
    return {"SP1_OPER_HRV__P__1A_20050411T111120_20050411T111129_000020_0036_0260.ZIP": files}


def sp4_i_2a():
    """SPOT-4 HRVIR I 2A scene wrapped in an inner ZIP without extension."""
    inner = scene_files("scene01", scene_dim(
        "2A", 4, "I", FRAME_SP4_CW, "2011-09-05T07:32:45.123456", crs="epsg:32737",
        xdim="20.0", incidence=12.75, revolution=339, produced="2011-09-20"), RED)
    inner.update({"logo.jpg": PLACEHOLDER, "readme.htm": PLACEHOLDER, "vol_list.dim": PLACEHOLDER})
    wrapper = "07,32,40,974,2011,09,05,07,32,49,998,339,41423661109050732451I,0,2A,NETWORK,ZIP,DIMA"
    return {"SP4_OPER_HRI__I__2A_20110905T073240_20110905T073249_000339_0142_0366.ZIP":
            {wrapper: zip_bytes(inner)}}


def sp5_j_1a():
    """One SPOT-5 HRG J 1A scene in two deliveries: the scene folder flat in
    the delivery ZIP, and the same scene at its Take5 path inside a
    .tar.gz. Both build the same package name."""
    dim = scene_dim("1A", 5, "J", FRAME_SP5, "2015-09-15T15:21:31.500000", incidence=8.25,
                    revolution=330, produced="2015-09-16T10:00:00")
    flat = scene_files("SCENE01", dim, BLUE, upper=True)
    flat.update({"LOGO.JPG": PLACEHOLDER, "README.HTM": PLACEHOLDER})
    take5 = scene_files("diskA/SPOT5_TAKE5/N1A/S5T5_Synthetic_20150915/SCENE01", dim, BLUE, upper=True)
    return {
        "SP5_OPER_HRG__J__1A_20150915T152127_20150915T152136_000330_0605_0317.ZIP": flat,
        "SP5_OPER_HRG_XS__1A_20150915T152132_N16-467_W091-382_7071.ZIP":
            {"S5T5_Synthetic_20150915.tar.gz": tgz_bytes(take5)},
    }


# -- SPOTView (DIMAP 1.1 per map tile, SPOT-4 / 5 orthoimages) -------------------

SPOTVIEW_DIM = """<?xml version="1.0" encoding="ISO-8859-1"?>
<Dimap_Document name="METADATA.DIM">
  <Metadata_Id>
    <METADATA_FORMAT version="1.1">DIMAP</METADATA_FORMAT>
    <METADATA_PROFILE>SPOTView</METADATA_PROFILE>
  </Metadata_Id>
  <Dataset_Id>
    <DATASET_NAME>SPOTView synthetic tile</DATASET_NAME>
    <DATASET_QL_PATH href="PREVIEW.JPG"/>
  </Dataset_Id>
  <Dataset_Frame>
{frame}  </Dataset_Frame>
  <Coordinate_Reference_System>
    <Horizontal_CS>
      <HORIZONTAL_CS_CODE>epsg:32650</HORIZONTAL_CS_CODE>
    </Horizontal_CS>
  </Coordinate_Reference_System>
  <Geoposition>
    <Geoposition_Insert>
      <ULXMAP>{ulx}</ULXMAP>
      <ULYMAP>1600000.0</ULYMAP>
      <XDIM>2.5</XDIM>
      <YDIM>2.5</YDIM>
    </Geoposition_Insert>
  </Geoposition>
  <Production>
    <DATASET_PRODUCTION_DATE>2015-03-02</DATASET_PRODUCTION_DATE>
  </Production>
  <Data_Processing>
    <GEOMETRIC_PROCESSING>ORTHO</GEOMETRIC_PROCESSING>
    <SPECTRAL_PROCESSING>M+I</SPECTRAL_PROCESSING>
  </Data_Processing>
  <Data_Access>
    <Data_File>
      <DATA_FILE_PATH href="IMAGERY.TIF"/>
    </Data_File>
  </Data_Access>
  <Dataset_Sources>
    <Source_Information>
      <SOURCE_ID>52391140714034245</SOURCE_ID>
      <Scene_Source>
        <MISSION>SPOT</MISSION>
        <MISSION_INDEX>5</MISSION_INDEX>
        <IMAGING_DATE>2014-07-23</IMAGING_DATE>
        <IMAGING_TIME>03:42:49.750</IMAGING_TIME>
        <INCIDENCE_ANGLE>-3.5</INCIDENCE_ANGLE>
        <SUN_AZIMUTH>80.5</SUN_AZIMUTH>
        <SUN_ELEVATION>62.25</SUN_ELEVATION>
      </Scene_Source>
      <Source_Frame>
{source_frame}      </Source_Frame>
    </Source_Information>
    <Source_Information>
      <SOURCE_ID>52391140714034246</SOURCE_ID>
      <Scene_Source>
        <MISSION>SPOT</MISSION>
        <MISSION_INDEX>5</MISSION_INDEX>
        <IMAGING_DATE>2014-07-23</IMAGING_DATE>
        <IMAGING_TIME>03:42:49.750</IMAGING_TIME>
      </Scene_Source>
    </Source_Information>
  </Dataset_Sources>
</Dimap_Document>
"""

# the scene source frame, and the two tiles that split it west / east
SPOTVIEW_SOURCE = [(117.8, 14.6), (117.7, 14.0), (118.3, 13.9), (118.4, 14.5)]
SPOTVIEW_WEST = [(117.7, 14.6), (117.7, 13.9), (118.05, 13.9), (118.05, 14.6)]
SPOTVIEW_EAST = [(118.05, 14.6), (118.05, 13.9), (118.4, 13.9), (118.4, 14.6)]


def sp5_spotview_2_tiles():
    """SPOT-5 SPOTView pansharpened (M+I) scene cut in two map tiles."""
    files = {}
    for folder, frame, ulx, colour in (("DATA_N1427.80_E117.85", SPOTVIEW_WEST, 800000.0, YELLOW),
                                       ("DATA_N1427.80_E118.05", SPOTVIEW_EAST, 838000.0, CYAN)):
        dim = SPOTVIEW_DIM.format(frame=vertices(frame, "FRAME_LON", "FRAME_LAT", 4), ulx=ulx,
                                  source_frame=vertices(SPOTVIEW_SOURCE, "FRAME_LON", "FRAME_LAT", 8))
        files.update({
            "%s/SPVIEW__2015_0/METADATA.DIM" % folder: dim.encode("ISO-8859-1"),
            "%s/SPVIEW__2015_0/IMAGERY.TIF" % folder: PLACEHOLDER,
            "%s/SPVIEW__2015_0/PREVIEW.JPG" % folder: jpeg(colour),
            "%s/SPVIEW__2015_0/ICON.JPG" % folder: jpeg((255, 255, 255)),
            "%s/VOL_LIST.DIM" % folder: PLACEHOLDER,
        })
    return {"SP5_OPER_HRG__PS_1A_20140723T034245_20140723T034254_000000_0239_0925.ZIP": files}


# -- Take5 (SPOT-4 / 5, XML, delivered as a .tgz / .tar.gz) ------------------------

TAKE5_XML = """<?xml version="1.0" encoding="UTF-8"?>
<METADATA>
  <HEADER>
    <IDENT>{ident}</IDENT>
    <DATE_PDV>{pdv}</DATE_PDV>
    <DATE_PROD>{prod}</DATE_PROD>
    <PLATEFORM>{platform}</PLATEFORM>
    <LEVEL>{level}</LEVEL>
  </HEADER>
  <FILES>
{files}  </FILES>
  <GEOMETRY>
    <PROJECTION>{projection}</PROJECTION>
    <RESOLUTION>{resolution}</RESOLUTION>
  </GEOMETRY>
  <WGS84>
{corners}  </WGS84>
  <RADIOMETRY>
    <BANDS>XS1;XS2;XS3;SWIR</BANDS>
    <ANGLES>
      <THETA_S>{theta_s}</THETA_S>
      <PHI_S>{phi_s}</PHI_S>
      <THETA_V>3.5</THETA_V>
      <PHI_V>100.0</PHI_V>
    </ANGLES>
  </RADIOMETRY>
</METADATA>
"""


def take5_xml(ident, pdv, prod, platform, level, files, projection, corners, theta_s, phi_s):
    return TAKE5_XML.format(
        ident=ident, pdv=pdv, prod=prod, platform=platform, level=level,
        files="".join("    <%s>%s</%s>\n" % (k, v, k) for k, v in files),
        projection=projection, resolution="20",
        corners="".join("    <%sX>%s</%sX>\n    <%sY>%s</%sY>\n" % (c, x, c, c, y, c)
                        for c, (x, y) in zip(("HG", "HD", "BD", "BG"), corners)),
        theta_s=theta_s, phi_s=phi_s).encode("utf-8")


def sp4_take5_n1():
    """SPOT-4 Take5 N1_TUILE tile in a .tgz: no quicklook, the overview is
    made from the tile image."""
    ident = "SPOT4_HRVIR_XS_20130619_N1_TUILE_Synthetic"
    xml = take5_xml(ident, "2013-06-19 17:17:41", "2013-07-02 09:00:00", "SPOT4", "N1_TUILE",
                    [("GEOTIFF", ident + ".TIF")], "UTM12N",
                    [(-112.4, 33.3), (-111.8, 33.3), (-111.8, 32.7), (-112.4, 32.7)], 22.5, 120.25)
    inner = {"%s/%s.xml" % (ident, ident): xml,
             "%s/%s.TIF" % (ident, ident): tiff_4_bands(),
             "%s/MASK/%s_SAT.TIF" % (ident, ident): PLACEHOLDER}
    return {"SP4_OPER_HRI_XS__1C_20130619T171741_N33-006_W112-097_2001.ZIP":
            {ident + ".tgz": tgz_bytes(inner)}}


def sp5_take5_n2a():
    """SPOT-5 Take5 N2A tile in a .tar.gz: two images (ENV, PENTE) and two
    quicklooks, the PENTE one is the overview."""
    ident = "SPOT5_HRG2_XS_20150915_N2A_Synthetic"
    folder = "diskE/SPOT5_TAKE5/N2A_TUILE/%s" % ident
    env = "SPOT5_HRG2_XS_20150915_N2A_ORTHO_SURF_CORR_ENV_Synthetic.TIF"
    pente = "SPOT5_HRG2_XS_20150915_N2A_ORTHO_SURF_CORR_PENTE_Synthetic.TIF"
    xml = take5_xml(ident, "2015-09-15 12:06:24", "2015-10-01 08:30:00", "SPOT5", "N2A",
                    [("ORTHO_SURF_CORR_ENV", env), ("ORTHO_SURF_CORR_PENTE", pente)], "UTM23S",
                    [(-45.8, -10.6), (-45.2, -10.6), (-45.2, -11.2), (-45.8, -11.2)], 30.0, 70.5)
    inner = {"%s/%s.xml" % (folder, ident): xml,
             "%s/%s" % (folder, env): PLACEHOLDER,
             "%s/%s" % (folder, pente): PLACEHOLDER,
             "%s/QUICKLOOKS/MosaicProduit_20150915.jpg" % folder: jpeg(RED),
             "%s/QUICKLOOKS/ORTHO_SURF_CORR_PENTE_20150915.jpg" % folder: jpeg(MAGENTA)}
    return {"SP5_OPER_HRG_XS__2A_20150915T120624_S10-895_W045-544_2001.ZIP":
            {ident + ".tar.gz": tgz_bytes(inner)}}


# -- European orthoimage (metadata.xml + its source scene metadata.dim) -----------

ORTHO_XML = """<?xml version="1.0" encoding="ISO-8859-1"?>
<Document xml:lang="en" lang="en">
  <Production>
    <DATASET_NAME>SP05_HRG2_X__1O_synthetic.BIL.ZIP</DATASET_NAME>
    <DATASET_PRODUCTION_DATE>2007-12-20</DATASET_PRODUCTION_DATE>
    <DATASET_PRODUCTION_TYPE>Orthoimage</DATASET_PRODUCTION_TYPE>
    <DATASET_SENSOR>SPOT 5</DATASET_SENSOR>
  </Production>
  <Image>
    <BITS_PER_PIXEL>8</BITS_PER_PIXEL>
    <CHANNELS>4</CHANNELS>
    <COLUMNS>8</COLUMNS>
    <ROWS>6</ROWS>
    <FORMAT>BIL</FORMAT>
  </Image>
  <GeoInformation>
    <PROJECTION>European</PROJECTION>
    <XCELLRES>25.0</XCELLRES>
    <YCELLRES>25.0</YCELLRES>
  </GeoInformation>
</Document>
"""


def sp5_ortho_2o():
    """SPOT-5 European orthoimage: the BIL tile of a source SPOT-5 J 1A
    scene, whose metadata.dim comes with it; no quicklook."""
    dim = scene_dim("1A", 5, "J", [(11.0, 61.6), (10.9, 61.1), (11.6, 61.0), (11.7, 61.5)],
                    "2007-10-07T11:17:06.250000", quicklook="PREVIEW.JPG", image="IMAGERY.TIF",
                    incidence=-21.5, revolution=42, produced="2007-10-08")
    return {"SP5_OPER_HRG__X__2O_20071007T111702_N61-395_E011-287_7021.ZIP": {
        "metadata.xml": ORTHO_XML.encode("ISO-8859-1"),
        "metadata.dim": dim,
        "imagery.bil": bil_4_bands(),
        "geolayer.bil": PLACEHOLDER,
    }}


# -- DIMAP v2 (SPOT-6 / 7) -----------------------------------------------------

DIMAP_V2 = """<?xml version="1.0" encoding="UTF-8"?>
<Dimap_Document>
  <Metadata_Identification>
    <METADATA_FORMAT version="2.12">DIMAP</METADATA_FORMAT>
    <METADATA_PROFILE>S{mission}_{profile}</METADATA_PROFILE>
  </Metadata_Identification>
  <Dataset_Identification>
    <DATASET_NAME>{dataset}</DATASET_NAME>
    <DATASET_TYPE>RASTER_{level}</DATASET_TYPE>
    <DATASET_QL_PATH href="{quicklook}"/>
  </Dataset_Identification>
  <Dataset_Content>
    <CLOUD_COVERAGE unit="percent">{cloud}</CLOUD_COVERAGE>
    <Dataset_Extent>
{extent}    </Dataset_Extent>
  </Dataset_Content>
  <Product_Information>
    <Delivery_Identification>
      <PRODUCTION_DATE>{produced}</PRODUCTION_DATE>
    </Delivery_Identification>
  </Product_Information>
{crs}  <Processing_Information>
    <Product_Settings>
      <PROCESSING_LEVEL>{level}</PROCESSING_LEVEL>
      <SPECTRAL_PROCESSING>{spectral}</SPECTRAL_PROCESSING>
      <Sampling_Settings>
        <RESAMPLING_SPACING unit="m">{spacing}</RESAMPLING_SPACING>
      </Sampling_Settings>
    </Product_Settings>
  </Processing_Information>
  <Raster_Data>
    <Data_Access>
      <Data_Files>
{data_files}      </Data_Files>
    </Data_Access>
  </Raster_Data>
  <Geometric_Data>
    <Use_Area>
{located}    </Use_Area>
  </Geometric_Data>
  <Dataset_Sources>
    <Source_Identification>
      <Strip_Source>
        <MISSION>SPOT</MISSION>
        <MISSION_INDEX>{mission}</MISSION_INDEX>
      </Strip_Source>
      <Component>
        <COMPONENT_TITLE>Strip Lineage Information</COMPONENT_TITLE>
        <COMPONENT_PATH href="LINEAGE/{strip}"/>
      </Component>
    </Source_Identification>
  </Dataset_Sources>
</Dimap_Document>
"""

DIMAP_V2_CRS = """  <Coordinate_Reference_System>
    <Projected_CRS>
      <PROJECTED_CRS_CODE>{code}</PROJECTED_CRS_CODE>
    </Projected_CRS>
  </Coordinate_Reference_System>
"""

LOCATED = """      <Located_Geometric_Values>
        <TIME>{time}</TIME>
        <LOCATION_TYPE>{location}</LOCATION_TYPE>
        <Acquisition_Angles>
          <INCIDENCE_ANGLE_ALONG_TRACK>{along}</INCIDENCE_ANGLE_ALONG_TRACK>
          <INCIDENCE_ANGLE_ACROSS_TRACK>{across}</INCIDENCE_ANGLE_ACROSS_TRACK>
        </Acquisition_Angles>
        <Solar_Incidences>
          <SUN_AZIMUTH>{sun_azimuth}</SUN_AZIMUTH>
          <SUN_ELEVATION>{sun_elevation}</SUN_ELEVATION>
        </Solar_Incidences>
      </Located_Geometric_Values>
"""

STRIP_DS = """<?xml version="1.0" encoding="UTF-8"?>
<Dimap_Document>
  <Metadata_Identification>
    <METADATA_PROFILE>S{mission}_STRIP</METADATA_PROFILE>
  </Metadata_Identification>
  <Acquisition_Configuration>
    <Platform_Configuration>
      <Ephemeris_Configuration>
        <ACQUISITION_ORBIT_NUMBER>{orbit}</ACQUISITION_ORBIT_NUMBER>
        <ACQUISITION_ORBIT_DIRECTION>{direction}</ACQUISITION_ORBIT_DIRECTION>
      </Ephemeris_Configuration>
    </Platform_Configuration>
  </Acquisition_Configuration>
</Dimap_Document>
"""

V2_PROFILES = {"SENSOR": ("SENSOR", "SEN"), "PROJECTED": ("PROJECTED", "PRJ"), "ORTHO": ("ORTHO", "ORT")}
V2_SPACING = {"P": "1.5", "MS": "6.0", "PMS": "1.5"}


def dimap_v2_component(mission, volume, spectral, level, stamp, job, times, angles, extent, cloud,
                       strip, colour, crs=None, tiles=1, produced="2023-03-02T12:54:33.0Z"):
    """Files of one DIMAP v2 image folder IMG_SPOT<m>_<spectral>_001_<volume>.

    times: (top, center, bottom) TIME; angles: (along, across, sun
    azimuth, sun elevation) at the center, top / bottom slightly off."""
    profile, code = V2_PROFILES[level]
    folder = "PROD_SPOT%d_001/VOL_SPOT%d_001_%s/IMG_SPOT%d_%s_001_%s" % (
        mission, mission, volume, mission, spectral, volume)
    stem = "SPOT%d_%s_%s_%s_%s" % (mission, spectral, stamp, code, job)
    ext = "JP2" if level == "SENSOR" else "TIF"
    images = ["IMG_%s_R1C%d.%s" % (stem, c, ext) for c in range(1, tiles + 1)]
    along, across, sun_azimuth, sun_elevation = angles
    located = "".join(LOCATED.format(time=t, location=loc, along=along + d, across=across + d,
                                     sun_azimuth=sun_azimuth + d, sun_elevation=sun_elevation + d)
                      for t, loc, d in zip(times, ("Top", "Center", "Bottom"), (-0.5, 0.0, 0.5)))
    dim = DIMAP_V2.format(
        mission=mission, profile=profile, dataset="%s_SPOT%d_synthetic" % (code, mission),
        level=level, quicklook="PREVIEW_%s.JPG" % stem, cloud=cloud,
        extent=vertices(extent, "LON", "LAT", 6), produced=produced,
        crs=DIMAP_V2_CRS.format(code=crs) if crs else "", spectral=spectral,
        spacing=V2_SPACING[spectral],
        data_files="".join('        <Data_File tile_R="1" tile_C="%d">\n'
                           '          <DATA_FILE_PATH href="%s"/>\n        </Data_File>\n'
                           % (c, name) for c, name in enumerate(images, 1)),
        located=located, strip=strip)
    files = {"%s/DIM_%s.XML" % (folder, stem): dim.encode("utf-8"),
             "%s/PREVIEW_%s.JPG" % (folder, stem): jpeg(colour),
             "%s/ICON_%s.JPG" % (folder, stem): jpeg((255, 255, 255)),
             "%s/LINEAGE/%s" % (folder, strip): STRIP_DS.format(
                 mission=mission, orbit=232, direction="DESCENDING").encode("utf-8")}
    files.update({"%s/%s" % (folder, name): PLACEHOLDER for name in images})
    return files


def dimap_v2_delivery(mission, volumes):
    files = {"PROD_SPOT%d_001/SPOT_PROD.XML" % mission: PLACEHOLDER,
             "DELIVERY.PDF": PLACEHOLDER, "INDEX.HTM": PLACEHOLDER}
    for volume, components in volumes:
        files["PROD_SPOT%d_001/VOL_SPOT%d_001_%s/SPOT_VOL.XML" % (mission, mission, volume)] = PLACEHOLDER
        for component in components:
            files.update(component)
    return files


def strip_name(mission, stamp, place):
    return "STRIP_DS_SPOT%d_%s_FR1_FR1_SE1_SE1_%s_01546_DIM.XML" % (mission, stamp, place)


def sp6_p_1a():
    """SPOT-6 one panchromatic image, SENSOR."""
    stamp = "201708230945181"
    strip = strip_name(6, stamp, "E010N55")
    p = dimap_v2_component(
        6, "A", "P", "SENSOR", stamp, "5483446101",
        ("2017-08-23T09:45:18.125Z", "2017-08-23T09:45:21.500Z", "2017-08-23T09:45:24.875Z"),
        (5.25, -2.75, 160.5, 45.25),
        [(9.8, 54.7), (9.8, 54.4), (10.1, 54.4), (10.1, 54.7)], "1.50", strip, GREEN)
    return {"SP6_OPER_NAO_P___1A_20170823T094500_N54-555_E009-952_0001.ZIP":
            dimap_v2_delivery(6, [("A", [p])])}


def sp7_ps_3():
    """SPOT-7 bundle, P + MS of one strip, ORTHO; the MS image in two tiles."""
    stamp = "202207250300202"
    strip = strip_name(7, stamp, "E105N09")
    times = ("2022-07-25T03:00:20.250Z", "2022-07-25T03:00:23.000Z", "2022-07-25T03:00:25.750Z")
    extent = [(104.8, 8.9), (104.8, 8.6), (105.1, 8.6), (105.1, 8.9)]
    common = dict(mission=7, volume="A", level="ORTHO", stamp=stamp, job="6619228101", times=times,
                  angles=(-8.5, 3.25, 55.75, 62.5), extent=extent, strip=strip,
                  crs="urn:ogc:def:crs:EPSG::32648", produced="2023-01-19T21:11:58.0Z")
    p = dimap_v2_component(spectral="P", cloud="4.81", colour=YELLOW, **common)
    ms = dimap_v2_component(spectral="MS", cloud="4.80", colour=CYAN, tiles=2, **common)
    return {"SP7_OPER_NAO_P_S_3__20220725T030000_N08-726_E104-910_0001.ZIP":
            dimap_v2_delivery(7, [("A", [p, ms])])}


# tri-stereo: three strips of the same area, backward / near nadir / forward
TRI_STEREO = (
    ("A", "202112180418336", ("2021-12-18T04:18:36.324Z", "2021-12-18T04:18:39.250Z", "2021-12-18T04:18:42.176Z"),
     (-17.625, 2.125, 160.25, 38.5), [(89.9, 28.1), (89.9, 27.7), (90.4, 27.7), (90.4, 28.1)], "0.25", "0.75"),
    ("B", "202112180419061", ("2021-12-18T04:19:06.125Z", "2021-12-18T04:19:09.000Z", "2021-12-18T04:19:11.875Z"),
     (1.875, -3.0, 160.5, 38.75), [(89.95, 28.15), (89.95, 27.75), (90.45, 27.75), (90.45, 28.15)], "2.50", "2.00"),
    ("C", "202112180419229", ("2021-12-18T04:19:22.900Z", "2021-12-18T04:19:25.750Z", "2021-12-18T04:19:28.600Z"),
     (11.875, -4.875, 160.75, 39.0), [(90.0, 28.2), (90.0, 27.8), (90.5, 27.8), (90.5, 28.2)], "1.25", "1.00"),
)


def sp6_ps_1a_tri_stereo():
    """SPOT-6 tri-stereo bundle, SENSOR: volumes A / B / C, each the P + MS
    of its own strip."""
    volumes = []
    colours = iter((RED, GREEN, BLUE, YELLOW, CYAN, MAGENTA))
    for volume, stamp, times, angles, extent, cloud_p, cloud_ms in TRI_STEREO:
        strip = strip_name(6, stamp, "E090N28")
        common = dict(mission=6, volume=volume, level="SENSOR", stamp=stamp, job="6654385101",
                      times=times, angles=angles, extent=extent, strip=strip)
        volumes.append((volume, [
            dimap_v2_component(spectral="P", cloud=cloud_p, colour=next(colours), **common),
            dimap_v2_component(spectral="MS", cloud=cloud_ms, colour=next(colours), **common)]))
    return {"SP6_OPER_NAO_P_S_1A_20211218T041900_N27-908_E090-134_0001.ZIP":
            dimap_v2_delivery(6, volumes)}


DELIVERIES = (sp1_p_1a, sp4_i_2a, sp5_j_1a, sp5_spotview_2_tiles, sp4_take5_n1, sp5_take5_n2a,
              sp5_ortho_2o, sp6_p_1a, sp7_ps_3, sp6_ps_1a_tri_stereo)


def main(root=ROOT):
    root = Path(root)
    if root.exists():
        for old in root.glob("*.ZIP"):
            old.unlink()
    root.mkdir(parents=True, exist_ok=True)
    for make in DELIVERIES:
        for name, files in make().items():
            write_zip(root / name, files)
            print("wrote", name)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ROOT)
