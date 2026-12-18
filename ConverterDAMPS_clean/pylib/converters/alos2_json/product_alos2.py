"""This class represents an ALOS-2 PALSAR-2 product: the JAXA delivery folder
(see alos2_files.py for the layout).

The entry file is the product summary ``summary.txt``; the images, the
browses, the calibration tables and the KML sit next to it.

Supported product types (EOPF-EOS Specialization for ALOS-2 Radar products
1.0, scope and Table 2), from the JAXA product id <mode><pol><look><level>...:

- mode SB -> ``SL`` (Spotlight), UB -> ``SMF`` (Ultrafine), HB -> ``SM``
  (High sensitive), FB -> ``SMW`` (Fine), WB / VB -> ``SC`` (ScanSAR
  nominal, 14 / 28 MHz), WW -> ``SCW`` (ScanSAR wide)
- level 1.1 -> ``L1_<mode>_SLC``; 1.5 -> ``L1_<mode>_GRD``; 2.1 ->
  ``L2_SC__GTC``; 3.1 -> ``L3_<mode>____``, only the combinations the
  specialization lists.
"""
import math
import os
import re
from datetime import datetime, timezone
from typing import Optional

from eoSip_converter.base import processInfo as pinfo
from eoSip_converter.esaProducts import formatUtils, metadata, product_EOSIP
from eoSip_converter.esaProducts.product_directory import Product_Directory

from alos2_json import alos2_files as F

# custom metadata keys (mission-local)
PLATFORM_SHORT_NAME = 'platform_short_name'
INSTRUMENT_SHORT_NAME = 'instrument_short_name'
PROCESSED_LEVEL_CODE = 'processed_level_code'
CREATION_TIME = 'creation_time'

PLATFORM = "ALOS-2"        # Table 9
INSTRUMENT = "PALSAR-2"    # Table 10
SENSOR_TYPE = "RADAR"      # Table 10

# JAXA observation mode (2 letters of the product id) -> operationalMode
MODES = {"SB": "SL", "UB": "SMF", "HB": "SM", "FB": "SMW", "WB": "SC", "VB": "SC", "WW": "SCW"}

# JAXA processing level -> product type suffix
LEVEL_SUFFIX = {"1.1": "SLC", "1.5": "GRD", "2.1": "GTC", "3.1": "___"}

# the product types of the specialization (scope and Table 2)
PRODUCT_TYPES = ("L1_SM__SLC", "L1_SM__GRD", "L3_SM_____", "L1_SMF_SLC", "L1_SMW_SLC",
                 "L1_SMW_GRD", "L3_SMW____", "L1_SL__SLC", "L1_SC__SLC", "L1_SC__GRD",
                 "L2_SC__GTC", "L1_SCW_GRD")

# Table 3: (operational mode, polarisation mode) -> (resolution, range
# resolution, azimuth resolution) in metres. The resolution of the Quad rows
# is blank in the table (merged cell): the mode's one. ScanSAR nominal: 100 m
# for the 14 MHz mode (WB), 60 m for the 28 MHz mode (VB).
RESOLUTIONS = {
    ("SL", "S"): (3.0, 3.0, 1.0),
    ("SMF", "S"): (3.0, 3.0, 3.0), ("SMF", "D"): (3.0, 3.0, 3.0),
    ("SM", "S"): (6.0, 6.0, 4.3), ("SM", "D"): (6.0, 6.0, 4.3), ("SM", "Q"): (6.0, 5.1, 4.3),
    ("SMW", "S"): (10.0, 9.1, 5.3), ("SMW", "D"): (10.0, 9.1, 5.3), ("SMW", "Q"): (10.0, 8.7, 5.3),
    ("WB", "S"): (100.0, 95.1, 77.7), ("WB", "D"): (100.0, 95.1, 77.7),
    ("VB", "S"): (60.0, 47.5, 77.7), ("VB", "D"): (60.0, 47.5, 77.7),
    ("SCW", "S"): (60.0, 44.2, 56.7), ("SCW", "D"): (60.0, 44.2, 56.7),
}

# Table 11 polarisationChannels allowed values
CHANNELS = ("HH", "HV", "VH", "VV", "HH, VV", "HH, VH", "HH, HV", "VH, VV", "VH, HV",
            "VV, HV", "VV, VH", "HV, VH", "HH, HV, VH, VV")

# Table 15: L band, fixed discrete wavelength (metres)
SPECTRAL_RANGE = "L"
DISCRETE_WAVELENGTH = 0.2384035

# incidence angle from the off-nadir angle: spherical Earth (mean radius)
# and the ALOS-2 reference orbit altitude
EARTH_RADIUS_KM = 6371.0088
ALOS2_ALTITUDE_KM = 628.0

# referenceSystemIdentifier when the image has no EPSG projected CRS (level
# 1.1 slant range, JAXA user defined polar stereographic): the CRS of the
# footprint
CRS_WGS84 = "http://www.opengis.net/def/crs/EPSG/0/4326"

SPEC_TITLE = "EOPF-EOS Specialization for ALOS-2 Radar products"
SPEC_EDITION = "1.0"


def rfc3339(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (moment.microsecond // 1000)


def parse_time(text, what, path):
    """'YYYYMMDD hh:mm:ss[.f]' -> RFC 3339 with milliseconds."""
    clean = (text or "").strip()
    for fmt in ("%Y%m%d %H:%M:%S.%f", "%Y%m%d %H:%M:%S", "%Y%m%d %H%M%S"):
        try:
            return rfc3339(datetime.strptime(clean, fmt).replace(tzinfo=timezone.utc))
        except ValueError:
            continue
    raise Exception("unexpected %s '%s' in %s" % (what, text, path))


def number(text, what, path, mandatory=True):
    if text in (None, ""):
        if mandatory:
            raise Exception("no %s in %s" % (what, path))
        return None
    try:
        return float(text)
    except ValueError:
        raise Exception("%s is not a number: '%s' (%s)" % (what, text, path))


def product_type(product_id, path):
    """JAXA product id (FBDR1.5GPD, ...) -> (product type, operational mode,
    resolution key, processing level, JAXA level, polarisation mode)."""
    match = F.PRODUCT_ID_RE.match((product_id or "").strip().upper())
    if not match or match.group("mode") not in MODES:
        raise Exception("unsupported ALOS-2 product id '%s' (%s)" % (product_id, path))
    jaxa_mode = match.group("mode")
    mode = MODES[jaxa_mode]
    level = match.group("level")
    suffix = LEVEL_SUFFIX.get(level)
    typecode = "L%s_%s_%s" % (level[0], mode.ljust(3, "_"), suffix) if suffix else None
    if typecode not in PRODUCT_TYPES:
        raise Exception("ALOS-2 product id '%s' (mode %s, level %s) is not a product type of the "
                        "specialization (%s)" % (product_id, mode, level, path))
    pol = match.group("pol")
    key = jaxa_mode if mode == "SC" else mode
    if (key, pol) not in RESOLUTIONS:
        raise Exception("polarisation mode '%s' is not allowed for operational mode %s (Table 3, %s)"
                        % (pol, mode, path))
    return typecode, mode, key, level[0], level, pol


def incidence_from_off_nadir(off_nadir):
    """Incidence angle (degrees) at the scene centre from the off-nadir angle
    (degrees): sin(i) = (R + h) / R * sin(off-nadir), spherical Earth."""
    ratio = (EARTH_RADIUS_KM + ALOS2_ALTITUDE_KM) / EARTH_RADIUS_KM
    return round(math.degrees(math.asin(ratio * math.sin(math.radians(off_nadir)))), 2)


def wavelengths():
    return [{"spectralRange": SPECTRAL_RANGE, "discreteWavelengths": [DISCRETE_WAVELENGTH]}]


class Product_Alos2(Product_Directory):

    def __init__(self, path=None):
        super().__init__(path)
        name = os.path.basename(self.path)
        if name.lower() != F.SUMMARY_NAME:
            raise Exception("not an ALOS-2 product summary (summary.txt): %s" % path)
        self.summary = F.parse_summary(self.path)
        self.EO_FOLDER = F.product_root(self.path)
        self.productFolderName = os.path.basename(self.EO_FOLDER)
        self.files = F.product_files(self.EO_FOLDER)
        self.images = F.image_files(self.files)
        self.preview_path = None
        self.tmpSize = 0
        self._check()

        if self.debug != 0:
            print(" init class Product_Alos2 (%s)" % self.productFolderName)

    # -- checks -----------------------------------------------------------

    def _check(self):
        s = self.summary
        if (s.get("Lbi_Satellite") or "").upper() != "ALOS2":
            raise Exception("Lbi_Satellite '%s' is not ALOS2 (%s)" % (s.get("Lbi_Satellite"), self.path))
        self.scene = F.SCENE_ID_RE.match((s.get("Scs_SceneID") or "").strip())
        if self.scene is None:
            raise Exception("unexpected Scs_SceneID '%s' (ALOS2<orbit><frame>-<yymmdd>) in %s"
                            % (s.get("Scs_SceneID"), self.path))
        self.product_id = (s.get("Pds_ProductID") or "").strip().upper()
        (self.typecode, self.mode, self.resolution_key, self.level, self.jaxa_level,
         self.pol_mode) = product_type(self.product_id, self.path)
        if not self.images:
            raise Exception("no image file (IMG-<pol>-*) next to %s" % self.path)
        self.footprint()

    def footprint(self):
        """[(lon, lat)] of the image scene corners: left top, left bottom,
        right bottom, right top."""
        out = []
        for corner in ("LeftTop", "LeftBottom", "RightBottom", "RightTop"):
            lat = number(self.summary.get("Img_ImageScene%sLatitude" % corner),
                         "Img_ImageScene%sLatitude" % corner, self.path)
            lon = number(self.summary.get("Img_ImageScene%sLongitude" % corner),
                         "Img_ImageScene%sLongitude" % corner, self.path)
            out.append((lon, lat))
        return out

    # -- product lifecycle ------------------------------------------------

    def afterProductDone(self):
        pass

    def getMetadataInfo(self):
        pass

    def makeBrowses(self, processInfo):
        pass

    def extractToPath(self, folder=None, dont_extract=False):
        """No extraction to disk is needed. Sum the size of the product files,
        which is what lands in measurements/."""
        if not os.path.exists(folder):
            raise Exception("destination folder does not exist: %s" % folder)
        self.EXTRACTED_PATH = folder
        self.contentList = [F.relative(self.EO_FOLDER, f) for f in self.files]
        self.tmpSize = sum(os.stat(f).st_size for f in self.files)
        print((" #### native product %s: %d file(s), %d bytes"
               % (self.productFolderName, len(self.files), self.tmpSize)))

    def measurement_file(self):
        """The first GeoTIFF image (IMG-<pol>-*.tif, HH first); for a CEOS
        product the volume directory file (VOL-*), else the first image."""
        tiffs = [f for f in self.images if f.lower().endswith((".tif", ".tiff"))]
        if tiffs:
            return tiffs[0]
        vols = [f for f in self.files if os.path.basename(f).upper().startswith("VOL-")]
        return vols[0] if vols else self.images[0]

    def measurement_href(self):
        return F.relative(self.EO_FOLDER, self.measurement_file())

    def measurement_type(self):
        return "image/tiff" if self.measurement_file().lower().endswith((".tif", ".tiff")) \
            else "application/octet-stream"

    def writeQuicklook(self, destPath):
        """Write the overview PNG at destPath: the browse of the first
        polarisation (BRS-HH-* first), re-encoded as PNG."""
        browses = F.browse_files(self.files)
        if not browses:
            raise Exception("no browse (BRS-<pol>-*.jpg) next to %s: no overview" % self.path)
        from PIL import Image
        with Image.open(browses[0]) as im:
            im.save(destPath, "PNG")
        self.preview_path = destPath
        print((" #### overview written: %s (from %s)" % (destPath, os.path.basename(browses[0]))))
        return destPath

    # -- metadata ---------------------------------------------------------

    def buildTypeCode(self, processInfo):
        self.metadata.setMetadataPair(metadata.METADATA_TYPECODE, self.typecode)
        self.metadata.setMetadataPair(metadata.METADATA_PROCESSING_LEVEL, self.level)
        self.metadata.setMetadataPair(PROCESSED_LEVEL_CODE, "L%s" % self.jaxa_level)
        self.metadata.setMetadataPair(metadata.METADATA_SENSOR_OPERATIONAL_MODE, self.mode)
        print(("TYPECODE SET TO: %s" % self.typecode))

    def extractMetadata(self, met: Optional[metadata.Metadata] = None,
                        processInfo: Optional[pinfo.processInfo] = None):
        if met is None:
            raise Exception("metadata is None")
        self.metadata = met
        s = self.summary

        met.setMetadataPair(PLATFORM_SHORT_NAME, PLATFORM)
        met.setMetadataPair(INSTRUMENT_SHORT_NAME, INSTRUMENT)
        met.setMetadataPair(metadata.METADATA_PLATFORM, PLATFORM)
        met.setMetadataPair(metadata.METADATA_PLATFORM_2DIGITS_ALIAS, "AL")
        met.setMetadataPair(metadata.METADATA_PLATFORM_ID, "2")
        met.setMetadataPair(metadata.METADATA_INSTRUMENT, INSTRUMENT)

        # sensing times (Table 12)
        start = parse_time(s.get("Img_SceneStartDateTime"), "Img_SceneStartDateTime", self.path)
        stop = (parse_time(s["Img_SceneEndDateTime"], "Img_SceneEndDateTime", self.path)
                if s.get("Img_SceneEndDateTime") else start)
        met.setMetadataPair(metadata.METADATA_START_DATE_TIME, start)
        met.setMetadataPair(metadata.METADATA_STOP_DATE_TIME, stop)
        met.setMetadataPair(metadata.METADATA_START_DATE, start.split('T')[0])
        met.setMetadataPair(metadata.METADATA_START_TIME, start.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_STOP_DATE, stop.split('T')[0])
        met.setMetadataPair(metadata.METADATA_STOP_TIME, stop.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_TIME_POSITION, stop)

        # processing date (Table 17): the JAXA processing, Odi_SiteDateTime
        # "PROCESS:<site>  YYYYMMDD hhmmss"
        site = re.search(r"(\d{8})\s+(\d{6})\s*$", s.get("Odi_SiteDateTime") or "")
        if site is None:
            raise Exception("no processing date (Odi_SiteDateTime '... YYYYMMDD hhmmss') in %s" % self.path)
        processed = parse_time("%s %s" % site.groups(), "Odi_SiteDateTime", self.path)
        met.setMetadataPair(metadata.METADATA_PROCESSING_TIME, processed)

        created = rfc3339(datetime.now(timezone.utc))
        met.setMetadataPair(CREATION_TIME, created)
        met.setMetadataPair(metadata.METADATA_DATASET_PRODUCTION_DATE, created)

        # orbit (Table 14): number from the scene id (optional), direction
        # from the product id (mandatory)
        orbit = int(self.scene.group("orbit"))
        direction = {"A": "ASCENDING", "D": "DESCENDING"}[self.product_id[-1]]
        met.setMetadataPair(metadata.METADATA_ORBIT, orbit)
        met.setMetadataPair(metadata.METADATA_ORBIT_DIRECTION, direction)

        self.extractFootprint(processInfo)
        self.buildTypeCode(processInfo)
        self.refineMetadata(processInfo, start, stop, orbit, direction)

    def polarisation(self):
        """(polarisationMode, polarisationChannels), Table 11: the channels of
        the image files, checked against the product id polarisation."""
        channels = ", ".join(F.image_channels(self.files))
        if channels not in CHANNELS:
            raise Exception("polarisationChannels '%s' is not a Table 11 value (%s)" % (channels, self.path))
        count = len(channels.split(", "))
        if {"S": 1, "D": 2, "Q": 4}.get(self.pol_mode) != count:
            raise Exception("product id %s (polarisation %s) does not match the image channels '%s' (%s)"
                            % (self.product_id, self.pol_mode, channels, self.path))
        return self.pol_mode, channels

    def crs(self):
        """EPSG URI of the projected CRS of the measurement GeoTIFF, else
        EPSG:4326 (the footprint CRS)."""
        epsg = F.geotiff_projected_epsg(self.measurement_file())
        return "http://www.opengis.net/def/crs/EPSG/0/%d" % epsg if epsg else CRS_WGS84

    def refineMetadata(self, processInfo, start, stop, orbit, direction):
        met = self.metadata
        met.setMetadataPair(metadata.METADATA_PRODUCT_SIZE, product_EOSIP.PRODUCT_SIZE_NOT_SET)

        pol_mode, channels = self.polarisation()
        resolution, range_resolution, azimuth_resolution = RESOLUTIONS[(self.resolution_key, pol_mode)]
        off_nadir = number(self.summary.get("Img_OffNadirAngle"), "Img_OffNadirAngle", self.path)
        scene = {
            "begin": start,
            "end": stop,
            "acquisitionType": "NOMINAL",
            "mode": self.mode,
            "antennaLookDirection": {"L": "LEFT", "R": "RIGHT"}[self.product_id[3]],
            "polarisationMode": pol_mode,
            "polarisationChannels": channels,
            "resolution": resolution,
            "rangeResolution": range_resolution,
            "azimuthResolution": azimuth_resolution,
            "incidenceAngle": incidence_from_off_nadir(off_nadir),
            "orbitNumber": orbit,
            "orbitDirection": direction,
            "wavelengths": wavelengths(),
        }
        met.addLocalAttribute("scene", scene)
        met.setMetadataPair(metadata.METADATA_RESOLUTION, resolution)

        met.addLocalAttribute("referenceSystemIdentifier", self.crs())
        met.addLocalAttribute("nativeDataFile", self.measurement_href())
        met.addLocalAttribute("measurementsMediaType", self.measurement_type())
        if not F.browse_files(self.files):
            raise Exception("no browse (BRS-<pol>-*.jpg) next to %s: no overview" % self.path)

    def extractQuality(self, helper, met):
        pass

    def extractFootprint(self, processInfo):
        """Polygon (Table 5): the image scene corners, closed and
        counter-clockwise."""
        ring = [[lon, lat] for lon, lat in self.footprint()]
        for lon, lat in ring:
            if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
                raise Exception("footprint point out of range: lon=%s lat=%s (%s)" % (lon, lat, self.path))
        if ring[0] != ring[-1]:
            ring.append(list(ring[0]))
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:]))
        if area < 0:
            ring.reverse()
        self.metadata.addLocalAttribute("footprintRing", ring)

        lat = sum(p[1] for p in ring[:-1]) / (len(ring) - 1)
        lon = sum(p[0] for p in ring[:-1]) / (len(ring) - 1)
        self.metadata.setMetadataPair(metadata.METADATA_SCENE_CENTER, "%s %s" % (lat, lon))
        lat_token = ("S" if lat < 0 else "N") + formatUtils.leftPadString("%s" % abs(int(lat)), 2, '0')
        lon_token = ("W" if lon < 0 else "E") + formatUtils.leftPadString("%s" % abs(int(lon)), 3, '0')
        self.metadata.setMetadataPair(metadata.METADATA_WRS_LATITUDE_DEG_NORMALISED, lat_token)
        self.metadata.setMetadataPair(metadata.METADATA_WRS_LONGITUDE_DEG_NORMALISED, lon_token)

    def toString(self):
        return "path:%s" % self.path

    def dump(self):
        print(self.toString())
