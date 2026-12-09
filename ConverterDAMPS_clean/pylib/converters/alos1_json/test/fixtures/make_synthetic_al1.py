"""Generate the SYNTHETIC ALOS-1 PRISM Level 0 fixture product used by the
tests (see SYNTHETIC_FIXTURE_NOTE.md). Run from anywhere:

    python make_synthetic_al1.py

It rewrites synthetic_al1/<product folder>/ next to this script. Values are
modelled on the reference product layout (OB2, orbit 8682, HEOC); the data
files are a few bytes of filler, the thumbnails flat grey JPEGs.
"""
import shutil
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
PRODUCT = "AL1_OESR_PSM_OB2_0P_20070911T063033_20070911T063045_008682_0212_0001"
OUT = HERE / "synthetic_al1" / PRODUCT

SEGMENT = "W0596212001-06"
INVENTORY = "IVPSMHEOC20071114001.CSV"

# (frame, start, stop, sun elevation, sun azimuth, corners UL UR LL LR as (lat, lon))
FRAMES = [
    (1970, "20070911 06:30:33.996", "20070911 06:30:36.552", 16, 204,
     ((78.664, 102.754), (78.191, 105.085), (78.438, 101.669), (77.974, 103.997))),
    (1975, "20070911 06:30:38.100", "20070911 06:30:40.656", 16, 203,
     ((78.483, 101.879), (78.017, 104.209), (78.254, 100.827), (77.796, 103.151))),
    (1980, "20070911 06:30:42.204", "20070911 06:30:44.760", 16, 202,
     ((78.299, 101.031), (77.840, 103.357), (78.067, 100.010), (77.616, 102.329))),
]
# backward view: same frames, footprint shifted (it looks behind)
B_SHIFT = (1.7, 12.0)


def inventory_row(view, frame, start, stop, sun_el, sun_az, corners, thumbnail):
    lat = sum(c[0] for c in corners) / 4
    lon = sum(c[1] for c in corners) / 4
    row = [""] * 70
    row[0:17] = [SEGMENT, "W0596212001", "NPSM0596005", "20070911 06:30:30", "20070911 06:46:02",
                 "HSSR", "AL", "PSM", "3", "212", "HEOC", "20070911 07:01:55",
                 "20070911 07:17:27", "OB2", "240", "L0RN" + SEGMENT, "1"]
    row[17] = "ALPSM%s08682%d" % (view, frame)
    row[18:27] = ["0", "0", "212", str(frame), "0", "1", "G", "10300", "7825"]
    row[27:33] = ["8682", "D", str(sun_el), str(sun_az), start, stop]
    row[33:35] = ["%.3f" % lat, "%.3f" % lon]
    for i, (clat, clon) in enumerate(corners):
        row[35 + 2 * i] = "%.3f" % clat
        row[36 + 2 * i] = "%.3f" % clon
    row[43:49] = ["-333.451828", "1400.277889", "6916.052324", "3.978225", "6.362828", "-1.094097"]
    row[59] = "G" if thumbnail else "N"
    row[62] = ("BN" + thumbnail[2:]) if thumbnail else ""
    row[63] = thumbnail
    row[67] = "438"
    return row


def strp(descriptor, files):
    lines = ['SPACECRAFT_NAME="ALOS>Advanced Land Observing Satellite";',
             "TRANSMISSION_LINE=HEOC-DRTS-W-DRC-KA2;", "ACQUISITION_MODE=HSSR;",
             "SENSOR_NAME=PRISM;", "COMPRESSION_RATIO=1;",
             "DOWNLINK_SEGMENT_NUMBER=%s;" % SEGMENT, "OPERATION_MODE=OB2;",
             'DATA_TYPE="LZ>Level-zero";', "DESCRIPTOR=%d;" % descriptor, "DATA_VERSION=1;",
             "GENERATING_LOCATION=JAPAN-JAXA-HEOC-ALOS_HREC;",
             "GENERATION_DATE=2007-09-11T07:17:42Z;", "PROCESSING_RESULT=NORMAL;",
             "NUMBER_OF_FILES=%d;" % len(files)]
    for i, (name, size) in enumerate(files):
        lines += ["FILE%03d_FILE_NAME=%s;" % (i, name), "FILE%03d_FILE_SIZE=%d;" % (i, size),
                  "FILE%03d_FIRST_VCDU_TIME=2007-09-11T06:30:%02d.000Z;" % (i, 29 + 12 * i),
                  "FILE%03d_GAP_FLAG=continuation;" % i]
    return "\n".join(lines) + "\n"


# shortened <P>: the full archive name twice in a path passes 260 characters
SCENE = "AL1_OESR_PSM_OB2_11_20090619T071437"
SCENE_OUT = HERE / "synthetic_al1" / SCENE

SCENE_MD = """<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<opt:EarthObservation xmlns:opt="http://www.opengis.net/opt/2.1" xmlns:eop="http://www.opengis.net/eop/2.1" xmlns:gml="http://www.opengis.net/gml/3.2" xmlns:om="http://www.opengis.net/om/2.0" xmlns:ows="http://www.opengis.net/ows/2.0" xmlns:xlink="http://www.w3.org/1999/xlink" gml:id="{p}_1">
  <om:phenomenonTime><gml:TimePeriod gml:id="{p}_2">
    <gml:beginPosition>2009-06-19T07:14:37.470Z</gml:beginPosition>
    <gml:endPosition>2009-06-19T07:14:42.650Z</gml:endPosition>
  </gml:TimePeriod></om:phenomenonTime>
  <om:procedure><eop:EarthObservationEquipment gml:id="{p}_4">
    <eop:platform><eop:Platform><eop:shortName>ALOS</eop:shortName></eop:Platform></eop:platform>
    <eop:instrument><eop:Instrument><eop:shortName>PRISM</eop:shortName></eop:Instrument></eop:instrument>
    <eop:sensor><eop:Sensor><eop:sensorType>OPTICAL</eop:sensorType><eop:operationalMode>OB2</eop:operationalMode></eop:Sensor></eop:sensor>
    <eop:acquisitionParameters><eop:Acquisition>
      <eop:orbitNumber>018120</eop:orbitNumber>
      <eop:orbitDirection>DESCENDING</eop:orbitDirection>
      <eop:wrsLongitudeGrid codeSpace="ALOS RSP">223</eop:wrsLongitudeGrid>
      <eop:wrsLatitudeGrid codeSpace="ALOS RSP">3365</eop:wrsLatitudeGrid>
      <eop:illuminationAzimuthAngle uom="deg">56.000</eop:illuminationAzimuthAngle>
      <eop:illuminationElevationAngle uom="deg">68</eop:illuminationElevationAngle>
      <eop:acrossTrackIncidenceAngle uom="deg">0.00</eop:acrossTrackIncidenceAngle>
    </eop:Acquisition></eop:acquisitionParameters>
  </eop:EarthObservationEquipment></om:procedure>
  <om:featureOfInterest><eop:Footprint gml:id="{p}_5"><eop:multiExtentOf><gml:MultiSurface gml:id="{p}_6"><gml:surfaceMember><gml:Polygon gml:id="{p}_7"><gml:exterior><gml:LinearRing>
    <gml:posList>11.934 50.491 11.625 50.424 11.486 51.080 11.795 51.147 11.934 50.491</gml:posList>
  </gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember></gml:MultiSurface></eop:multiExtentOf></eop:Footprint></om:featureOfInterest>
  <eop:metaDataProperty><eop:EarthObservationMetaData>
    <eop:identifier>{p}</eop:identifier>
    <eop:acquisitionType>NOMINAL</eop:acquisitionType>
    <eop:productType>PSM_OB2_11</eop:productType>
    <eop:status>ARCHIVED</eop:status>
    <eop:downlinkedTo><eop:DownlinkInformation><eop:acquisitionStation codeSpace="urn:esa:eop:ALOS:facility">HAJ</eop:acquisitionStation></eop:DownlinkInformation></eop:downlinkedTo>
    <eop:productQualityDegradation uom="%">0</eop:productQualityDegradation>
    <eop:processing><eop:ProcessingInformation>
      <eop:processingCenter codeSpace="urn:esa:eop:ALOS:facility">ESR</eop:processingCenter>
      <eop:processingDate>2015-09-21T18:26:08.809Z</eop:processingDate>
      <eop:processorName>ALOS Converter</eop:processorName>
      <eop:processorVersion>1.4.4</eop:processorVersion>
      <eop:auxiliaryDataSetFileName>AL1_OESR_PSM_OB2_0P_20090619T071437_20090619T071442_018120_0223_0002.ZIP</eop:auxiliaryDataSetFileName>
      <eop:auxiliaryDataSetFileName>AL1_OPER_AUX_POI_AX_20090619T000000_20090619T235959_0000.AUX</eop:auxiliaryDataSetFileName>
    </eop:ProcessingInformation></eop:processing>
  </eop:EarthObservationMetaData></eop:metaDataProperty>
</opt:EarthObservation>
"""


def make_scene():
    """Level 1B1 scene package, as unpacked from <P>.ZIP."""
    if SCENE_OUT.exists():
        shutil.rmtree(SCENE_OUT)
    SCENE_OUT.mkdir(parents=True)
    (SCENE_OUT / (SCENE + ".MD.XML")).write_text(SCENE_MD.format(p=SCENE), encoding="utf-8")
    (SCENE_OUT / (SCENE + ".SI.XML")).write_text("<SIPInfo/>\n", encoding="utf-8")
    (SCENE_OUT / (SCENE + ".QR.XML")).write_text("<report/>\n", encoding="utf-8")
    (SCENE_OUT / (SCENE + ".QR.PDF")).write_bytes(b"%PDF-1.4\n%%EOF\n")
    Image.new("L", (40, 60), 120).save(SCENE_OUT / (SCENE + "_BID_0223_3365_W.PNG"), "PNG")
    Image.new("L", (30, 30), 60).save(SCENE_OUT / (SCENE + "_BI_0223_3420_B.PNG"), "PNG")
    for scene_id, view, images in (("ALPSMW181203365", "W", 2), ("ALPSMB181203420", "B", 1)):
        folder = SCENE_OUT / SCENE / scene_id
        folder.mkdir(parents=True)
        for kind in ("VOL", "LED", "TRL", "SUP"):
            (folder / ("%s-%s-O1B1___%s" % (kind, scene_id, view))).write_bytes(b"\x00" * 16)
        for n in range(1, images + 1):
            (folder / ("IMG-%02d-%s-O1B1___%s" % (n, scene_id, view))).write_bytes(b"\x01" * 64)
        (folder / "workreport").write_text('Scs_SceneID="%s"\n' % scene_id, encoding="latin-1")
    print("written:", SCENE_OUT)


def main():
    make_scene()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    listed = []
    for descriptor in (33, 34):
        files = []
        for i in range(2):
            name = "AL_PSM_%d_N_H_%s_%04d.%03d" % (descriptor, SEGMENT, i, i)
            data = bytes([descriptor]) * (64 + 16 * i)
            (OUT / name).write_bytes(data)
            files.append((name, len(data)))
            listed.append(name)
        status = "AL_PSM_%d_N_H_%s_STRP" % (descriptor, SEGMENT)
        (OUT / status).write_text(strp(descriptor, files), encoding="latin-1", newline="\r\n")
        listed.append(status)

    tl = "AL_TL1_32_1281_N_H_%s" % SEGMENT
    (OUT / (tl + "_000")).write_bytes(b"\x00" * 32)
    (OUT / (tl + "_STR")).write_text(
        'SPACECRAFT_NAME="ALOS>Advanced Land Observing Satellite";\nSENSOR_NAME=TL1;\n'
        'DATA_TYPE="LZ>Level-zero";\nGENERATION_DATE=2007-09-11T07:17:42Z;\nNUMBER_OF_FILES=1;\n'
        "FILE000_FILE_NAME=%s_000;\nFILE000_FILE_SIZE=32;\n" % tl, encoding="latin-1")
    listed += [tl + "_000", tl + "_STR"]

    (OUT / ("L0RN%s_HEOC_PSM_HEOC" % SEGMENT)).write_text(
        "L0RN       ALOS   HREC **** 20070911 07:18:45 ****\n", encoding="latin-1")
    listed.append("L0RN%s_HEOC_PSM_HEOC" % SEGMENT)

    rows = []
    for view in ("W", "B"):
        for k, (frame, start, stop, sun_el, sun_az, corners) in enumerate(FRAMES):
            if view == "B":
                corners = tuple((lat + B_SHIFT[0], lon + B_SHIFT[1]) for lat, lon in corners)
                sun_el, sun_az = sun_el - 3, sun_az + 11
            # the last nadir scene has no thumbnail (inventory flag N)
            thumbnail = "" if (view == "W" and k == 2) else "TNALPSM%s08682%d.jpg" % (view, frame)
            if thumbnail:
                shade = 80 + 40 * k
                size = (80, 34) if view == "W" else (80, 68)
                Image.new("L", size, shade).save(OUT / thumbnail, "JPEG")
            rows.append(inventory_row(view, frame, start, stop, sun_el, sun_az, corners, thumbnail))
    (OUT / INVENTORY).write_text("\n".join(",".join(r) for r in rows) + "\n",
                                 encoding="latin-1", newline="\r\n")
    listed.append(INVENTORY)

    file_list = "FRFTP000000%sPSM.001" % SEGMENT
    (OUT / file_list).write_text(
        "FRFTP000000 %s PSM 001 %04d\n" % (SEGMENT, len(listed))
        + "".join("%s %09d 00\n" % (n, 0) for n in listed), encoding="latin-1")
    print("written:", OUT)


if __name__ == "__main__":
    main()
