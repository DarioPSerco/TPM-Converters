"""This class represents a Seasat SAR product, as kept in the ESA archive
package ``<P>.ZIP`` (see seasat_files.py for the layout).

The entry file is the archive metadata ``<P>.MD.XML``; the product TAR, the
quality report, the browse and the package information sit next to it.

Supported product types (EOPF-EOS specialization for Seasat products 1.01,
Table 2), from the archive product type SEA_<kind>_<level>P:

L0_IM_____: SEA_RAW_0P, 'cleaned' Level 0 SAR data
L1_IM__PRI: SEA_PRI_1P, Level 1 precision image
L1_IM__SLC: SEA_SLC_1P, Level 1 single look complex
L1_IM__GEC: SEA_GEC_1P, Level 1 geocoded ellipsoid corrected image
"""
import os
import shutil
from datetime import datetime, timezone
from typing import Optional

from eoSip_converter.base import processInfo as pinfo
from eoSip_converter.esaProducts import formatUtils, metadata, product_EOSIP
from eoSip_converter.esaProducts.product_directory import Product_Directory

from seasat_json import seasat_files as F

# custom metadata keys (mission-local)
PLATFORM_SHORT_NAME = 'platform_short_name'
INSTRUMENT_SHORT_NAME = 'instrument_short_name'
PROCESSED_LEVEL_CODE = 'processed_level_code'
CREATION_TIME = 'creation_time'

PLATFORM = "Seasat"        # Table 8
INSTRUMENT = "SAR"         # Table 9
SENSOR_TYPE = "RADAR"      # Table 9
OPERATIONAL_MODE = "IM"    # Tables 2, 10
POLARISATION_MODE = "S"    # Tables 2, 10
POLARISATION_CHANNELS = "HH"
ANTENNA_LOOK_DIRECTION = "RIGHT"

# Table 2: archive kind -> (product type, processing level)
TYPECODES = {
    ("RAW", "0"): "L0_IM_____",
    ("PRI", "1"): "L1_IM__PRI",
    ("SLC", "1"): "L1_IM__SLC",
    ("GEC", "1"): "L1_IM__GEC",
}
# Table 15: product types that must carry referenceSystemIdentifier
CRS_MANDATORY = ("L1_IM__GEC",)

# Table 10: resolution fixed to 25 m. Range and azimuth resolution are
# mandatory but the archive package carries neither: the nominal Seasat SAR
# resolution (25 m, 4 looks) is written for both.
RESOLUTION = 25.0
RANGE_RESOLUTION = 25.0
AZIMUTH_RESOLUTION = 25.0

# Table 14: L band, discrete wavelength 233E-03 m
SPECTRAL_RANGE = "L"
DISCRETE_WAVELENGTH = 0.233

# GeoTIFF GeoKeyDirectory keys: ProjectedCSTypeGeoKey, GeographicTypeGeoKey
GEOKEY_PROJECTED = 3072
GEOKEY_GEOGRAPHIC = 2048
GEOKEY_DIRECTORY_TAG = 34735


def rfc3339(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (moment.microsecond // 1000)


def parse_md_time(text, what, path):
    """Archive metadata dateTime 'YYYY-MM-DDThh:mm:ss[.f]Z' -> RFC 3339 ms."""
    clean = (text or "").strip().rstrip("Z")
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            return rfc3339(datetime.strptime(clean, fmt).replace(tzinfo=timezone.utc))
        except ValueError:
            continue
    raise Exception("unexpected %s '%s' in %s" % (what, text, path))


def md_number(text, what, path, mandatory=True):
    if text in (None, ""):
        if mandatory:
            raise Exception("no %s in %s" % (what, path))
        return None
    try:
        return float(text)
    except ValueError:
        raise Exception("%s is not a number: '%s' (%s)" % (what, text, path))


def product_type(archive_type, path):
    """Archive product type (SEA_GEC_1P, ...) -> (product type, processing
    level), Table 2."""
    match = F.PRODUCT_TYPE_RE.match((archive_type or "").strip())
    key = (match.group("kind").upper(), match.group("level")) if match else None
    if key not in TYPECODES:
        raise Exception("unsupported Seasat product type '%s': %s only (%s)"
                        % (archive_type, " / ".join("SEA_%s_%sP" % k for k in TYPECODES), path))
    return TYPECODES[key], key[1]


def crs_uri(code):
    return "http://www.opengis.net/def/crs/EPSG/0/%d" % int(code)


def geotiff_epsg(fileobj):
    """EPSG code of a GeoTIFF (projected CRS first, else geographic), None
    when the GeoKeyDirectory has none or is user defined."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(fileobj) as im:
        keys = im.tag_v2.get(GEOKEY_DIRECTORY_TAG)
    if not keys or len(keys) < 4:
        return None
    entries = {keys[i]: (keys[i + 1], keys[i + 3]) for i in range(4, 4 + 4 * keys[3], 4)
               if i + 3 < len(keys)}
    for key in (GEOKEY_PROJECTED, GEOKEY_GEOGRAPHIC):
        location, value = entries.get(key, (None, None))
        # location 0: the value is the key value itself; 32767 = user defined
        if location == 0 and value and value != 32767:
            return int(value)
    return None


class Product_Seasat(Product_Directory):

    def __init__(self, path=None):
        super().__init__(path)
        name = os.path.basename(self.path)
        self.product = F.scene_product_name(name)
        if self.product is None:
            raise Exception("not a Seasat archive metadata file "
                            "(SE1_<class>_SEA_<kind>_<level>P_<...>.MD.XML): %s" % path)
        self.md = F.parse_md(self.path)

        self.EO_FOLDER = F.product_root(self.path)
        self.productFolderName = os.path.basename(self.EO_FOLDER)
        qr = os.path.join(self.EO_FOLDER, self.product + F.QR_SUFFIX)
        self.qr = F.parse_qr(qr) if os.path.isfile(qr) else {}
        self.entries = F.measurement_entries(self.EO_FOLDER)
        self.preview_path = None
        self.tmpSize = 0
        self.typecode = None
        self._check()

        if self.debug != 0:
            print(" init class Product_Seasat (%s)" % name)

    # -- checks -----------------------------------------------------------

    def _check(self):
        md = self.md
        if (md["platform"] or "").upper() != "SEASAT":
            raise Exception("unsupported platform '%s': Seasat only (%s)" % (md["platform"], self.path))
        if (md["instrument"] or "").upper() != "SAR":
            raise Exception("unsupported instrument '%s': SAR only (%s)" % (md["instrument"], self.path))
        product_type(md["productType"], self.path)
        if not any(e[2] is not None for e in self.entries):
            raise Exception("no product TAR (%s.TAR) next to %s" % (self.product, self.path))
        if len(md["footprint"]) < 4:
            raise Exception("no footprint (gml:posList) in %s" % self.path)

    # -- product lifecycle ------------------------------------------------

    def afterProductDone(self):
        pass

    def getMetadataInfo(self):
        pass

    def makeBrowses(self, processInfo):
        pass

    def extractToPath(self, folder=None, dont_extract=False):
        """No extraction to disk is needed. Sum the size of what lands in
        measurements/ (the package files, each TAR replaced by its members)."""
        if not os.path.exists(folder):
            raise Exception("destination folder does not exist: %s" % folder)
        self.EXTRACTED_PATH = folder
        self.contentList = [e[0] for e in self.entries]
        self.tmpSize = sum(e[1] for e in self.entries)
        print((" #### native product %s: %d file(s), %d bytes"
               % (self.productFolderName, len(self.entries), self.tmpSize)))

    def measurement_href(self):
        return F.measurement_href(self.entries)

    def measurement_media_type(self):
        href = self.measurement_href() or ""
        return "image/tiff" if href.upper().endswith(F.TIFF_SUFFIXES) else "application/octet-stream"

    def measurement_epsg(self):
        """EPSG code of the GeoTIFF measurement file, None when not a GeoTIFF
        or without a CRS code."""
        import tarfile
        href = self.measurement_href()
        entry = next((e for e in self.entries if e[0] == href), None)
        if entry is None or not href.upper().endswith(F.TIFF_SUFFIXES):
            return None
        if entry[2] is None:
            with open(os.path.join(self.EO_FOLDER, href), "rb") as fd:
                return geotiff_epsg(fd)
        tar_path, member = entry[2]
        with tarfile.open(tar_path, "r:") as tf:
            names = {(m.name[2:] if m.name.startswith("./") else m.name): m for m in tf.getmembers()}
            with tf.extractfile(names[member]) as fd:
                return geotiff_epsg(fd)

    def writeQuicklook(self, destPath):
        """Write the overview PNG at destPath: the package browse, as
        delivered (re-encoded when it is not a PNG)."""
        source = F.browse_file(self.EO_FOLDER, self.product)
        if source is None:
            raise Exception("no browse (%s.BI.PNG) next to %s: no overview" % (self.product, self.path))
        with open(source, "rb") as fd:
            is_png = fd.read(8) == b"\x89PNG\r\n\x1a\n"
        if is_png:
            shutil.copyfile(source, destPath)
        else:
            from PIL import Image
            with Image.open(source) as im:
                im.save(destPath, "PNG")
        self.preview_path = destPath
        print((" #### overview written: %s (from %s)" % (destPath, os.path.basename(source))))
        return destPath

    # -- metadata ---------------------------------------------------------

    def buildTypeCode(self, processInfo):
        self.typecode, level = product_type(self.md["productType"], self.path)
        self.metadata.setMetadataPair(metadata.METADATA_TYPECODE, self.typecode)
        # Table 16: processingLevel "0" / "1" (schema processing-level-types)
        self.metadata.setMetadataPair(metadata.METADATA_PROCESSING_LEVEL, level)
        # Table 17: lineage processedLevel code "L0" / "L1"
        self.metadata.setMetadataPair(PROCESSED_LEVEL_CODE, "L%s" % level)
        self.metadata.setMetadataPair(metadata.METADATA_SENSOR_OPERATIONAL_MODE, OPERATIONAL_MODE)
        print(("TYPECODE SET TO: %s" % self.typecode))

    def extractMetadata(self, met: Optional[metadata.Metadata] = None,
                        processInfo: Optional[pinfo.processInfo] = None):
        if met is None:
            raise Exception("metadata is None")
        self.metadata = met
        md = self.md

        met.setMetadataPair(PLATFORM_SHORT_NAME, PLATFORM)
        met.setMetadataPair(INSTRUMENT_SHORT_NAME, INSTRUMENT)
        met.setMetadataPair(metadata.METADATA_PLATFORM, PLATFORM)
        met.setMetadataPair(metadata.METADATA_PLATFORM_2DIGITS_ALIAS, "SE")
        met.setMetadataPair(metadata.METADATA_PLATFORM_ID, "1")
        met.setMetadataPair(metadata.METADATA_INSTRUMENT, INSTRUMENT)

        # sensing times (Table 11)
        start = parse_md_time(md["begin"], "gml:beginPosition", self.path)
        stop = parse_md_time(md["end"], "gml:endPosition", self.path) if md["end"] else start
        met.setMetadataPair(metadata.METADATA_START_DATE_TIME, start)
        met.setMetadataPair(metadata.METADATA_STOP_DATE_TIME, stop)
        met.setMetadataPair(metadata.METADATA_START_DATE, start.split('T')[0])
        met.setMetadataPair(metadata.METADATA_START_TIME, start.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_STOP_DATE, stop.split('T')[0])
        met.setMetadataPair(metadata.METADATA_STOP_TIME, stop.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_TIME_POSITION, stop)

        # processing date (Table 16): the processing of the archive product
        processed = parse_md_time(md["processingDate"], "eop:processingDate", self.path)
        met.setMetadataPair(metadata.METADATA_PROCESSING_TIME, processed)

        created = rfc3339(datetime.now(timezone.utc))
        met.setMetadataPair(CREATION_TIME, created)
        met.setMetadataPair(metadata.METADATA_DATASET_PRODUCTION_DATE, created)

        # orbit (Table 13): both mandatory
        orbit = int(md_number(md["orbitNumber"], "eop:orbitNumber", self.path))
        direction = (md["orbitDirection"] or "").upper()
        if direction not in ("ASCENDING", "DESCENDING"):
            raise Exception("unexpected eop:orbitDirection '%s' in %s" % (md["orbitDirection"], self.path))
        met.setMetadataPair(metadata.METADATA_ORBIT, orbit)
        met.setMetadataPair(metadata.METADATA_ORBIT_DIRECTION, direction)

        self.extractFootprint(processInfo)
        self.buildTypeCode(processInfo)
        self.refineMetadata(processInfo, start, stop, orbit, direction)

    def incidence_angle(self):
        """Table 12: mid range incidence of the quality report, else the mean
        of the archive minimum / maximum incidence angles."""
        mid = md_number(self.qr.get("midIncidence"), "QR incidenceAngle/midRange", self.path,
                        mandatory=False)
        if mid is not None:
            return mid
        low = md_number(self.md["minimumIncidence"], "sar:minimumIncidenceAngle", self.path)
        high = md_number(self.md["maximumIncidence"], "sar:maximumIncidenceAngle", self.path)
        return round((low + high) / 2, 3)

    def _check_fixed(self, key, expected):
        value = (self.md[key] or expected).strip().upper()
        if value != expected.upper():
            raise Exception("unexpected %s '%s' in %s: Table 10 fixes '%s'" % (key, self.md[key], self.path, expected))

    def refineMetadata(self, processInfo, start, stop, orbit, direction):
        met = self.metadata
        md = self.md
        met.setMetadataPair(metadata.METADATA_PRODUCT_SIZE, product_EOSIP.PRODUCT_SIZE_NOT_SET)
        met.setMetadataPair(metadata.METADATA_RESOLUTION, RESOLUTION)

        # Table 10 fixed values, checked against the archive metadata
        self._check_fixed("mode", OPERATIONAL_MODE)
        self._check_fixed("polarisationMode", POLARISATION_MODE)
        self._check_fixed("polarisationChannels", POLARISATION_CHANNELS)
        self._check_fixed("antennaLookDirection", ANTENNA_LOOK_DIRECTION)
        self._check_fixed("acquisitionType", "NOMINAL")

        scene = {
            "begin": start,
            "end": stop,
            "incidenceAngle": self.incidence_angle(),
            "orbitNumber": orbit,
            "orbitDirection": direction,
        }
        met.addLocalAttribute("scene", scene)

        # Table 15: referenceSystemIdentifier, mandatory for L1_IM__GEC
        epsg = self.measurement_epsg()
        if epsg is None and self.typecode in CRS_MANDATORY:
            raise Exception("referenceSystemIdentifier is mandatory for %s but %s has no EPSG code "
                            "in its GeoTIFF keys (%s)" % (self.typecode, self.measurement_href(), self.path))
        met.addLocalAttribute("referenceSystemIdentifier", crs_uri(epsg) if epsg else None)
        met.addLocalAttribute("nativeDataFile", self.measurement_href())
        met.addLocalAttribute("measurementsMediaType", self.measurement_media_type())

    def extractQuality(self, helper, met):
        pass

    def extractFootprint(self, processInfo):
        """Polygon (Table 4): the archive footprint, closed and
        counter-clockwise."""
        ring = [[lon, lat] for lat, lon in self.md["footprint"]]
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
