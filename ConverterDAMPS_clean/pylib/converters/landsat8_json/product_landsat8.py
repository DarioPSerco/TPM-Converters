"""This class represents a Landsat 8-9 product: the USGS Collection 2 Level 1
or Level 2 product, delivered as ``<ID>.tar`` (see landsat8_files.py for the
layout).

The entry file is the product metadata ``<ID>_MTL.txt``; the bands, the
angle file, the STAC item and the browses sit next to it.

Supported product types (EOPF-EOS Specialization for LANDSAT 8 Products
1.0, Table 2), OLI and TIRS (Landsat 8, Landsat 9), from the USGS
processing level:

L1_GEO_MSP: L1GT / L1GS, Level 1 Systematic Terrain (Corrected)
L1_ORT_MSP: L1TP, Level 1 Precision Terrain (Corrected)
L2_SP__MSP: L2SP / L2SR, Level 2 Science Product / Surface Reflectance

Landsat 1-7 products are converted by landsat_json.
"""
import os
import shutil
from datetime import datetime, timezone
from typing import Optional

from eoSip_converter.base import processInfo as pinfo
from eoSip_converter.esaProducts import formatUtils, metadata, product_EOSIP
from eoSip_converter.esaProducts.product_directory import Product_Directory

from landsat8_json import landsat8_files as F

# custom metadata keys (mission-local)
PROCESSED_LEVEL_CODE = 'processed_level_code'
CREATION_TIME = 'creation_time'

# Acquisition mode wavelengths (Table 15), in nm: one group per spectral
# range, (start, end) of each band. The manifest gives a group as its first
# start, its last end and the band means (the example).
WAVELENGTHS = {
    "OLI": [("VNIR", [(500, 680)]),
            ("VIS", [(430, 450), (450, 510), (530, 590), (640, 670)]),
            ("NIR", [(850, 880)]),
            ("SWIR", [(1360, 1380), (1570, 1650), (2110, 2290)])],
    "TIRS": [("TIR", [(10600, 11200), (11500, 12500)])],
}

# instrument -> (operational mode, MTL grid cell size keys, nominal
# resolution in m when the MTL has none). Operational mode MS for OLI:
# Table 10 and the example (Table 2 lists MS8B / PAN, not in the Table 10
# allowed values).
INSTRUMENTS = {
    "OLI": ("MS", ("GRID_CELL_SIZE_REFLECTIVE",), 30.0),
    "TIRS": ("MS2B", ("GRID_CELL_SIZE_THERMAL",), 100.0),
}

# product id sensor letter -> instruments; USGS SENSOR_ID -> instruments
SENSOR_LETTERS = {"C": ["OLI", "TIRS"], "O": ["OLI"], "T": ["TIRS"]}
SENSOR_IDS = {"OLI_TIRS": ["OLI", "TIRS"], "OLI": ["OLI"], "TIRS": ["TIRS"]}

# USGS processing level -> (product type, processing level), Table 2
TYPECODES = {
    "L1GT": ("L1_GEO_MSP", "1"),
    "L1GS": ("L1_GEO_MSP", "1"),
    "L1TP": ("L1_ORT_MSP", "1"),
    "L2SP": ("L2_SP__MSP", "2"),
    "L2SR": ("L2_SP__MSP", "2"),
}

# acquisition stations (Table 10)
STATIONS = ("MPS", "KSE", "TRS", "MTI", "MLD", "NSG", "FUI", "LBG", "BSK", "OHG")

ACQUISITION_TYPES = ("NOMINAL", "CALIBRATION", "OTHER")

SPEC_TITLE = "EOPF-EOS Specialization for LANDSAT 8 Products"
SPEC_EDITION = "1.0"

# WRS-2: rows 1-122 are on the descending (day) pass, 123-248 ascending
WRS2_LAST_DESCENDING_ROW = 122


def rfc3339(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (moment.microsecond // 1000)


def parse_time(text, what, path):
    """'YYYY-MM-DDThh:mm:ss[.f]Z' (or a space separated date and time) ->
    RFC 3339 with milliseconds."""
    clean = (text or "").strip().rstrip("Z").replace(" ", "T")
    if "." in clean:
        head, frac = clean.split(".", 1)
        clean = "%s.%s" % (head, frac[:6])
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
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


def nm(value):
    """nm value -> m, exact decimal (590 -> 5.9e-07, 655 -> 6.55e-07)."""
    return float("%se-09" % ("%g" % value))


def wavelengths(instrument):
    out = []
    for spectral_range, bands in WAVELENGTHS[instrument]:
        out.append({
            "spectralRange": spectral_range,
            "startWavelength": nm(bands[0][0]),
            "endWavelength": nm(bands[-1][1]),
            "discreteWavelengths": [nm((a + b) / 2.0) for a, b in bands],
        })
    return out


def crs_uri(code):
    return "http://www.opengis.net/def/crs/EPSG/0/%d" % int(code)


class Product_Landsat8(Product_Directory):

    def __init__(self, path=None):
        super().__init__(path)
        name = os.path.basename(self.path)
        match = F.product_id(name)
        if match is None:
            raise Exception("not a Landsat 8-9 Collection 2 metadata file "
                            "(L<C|O|T>0<8|9>_<level>_<pathrow>_<date>_<date>_<nn>_<cat>_MTL.txt): %s" % path)
        self.product = match.group("id")
        self.mission = int(match.group("mission"))
        self.id_level = match.group("level").upper()
        self.mtl = F.parse_mtl(self.path)
        self.EO_FOLDER = F.product_root(self.path)
        self.productFolderName = os.path.basename(self.EO_FOLDER)
        self.files = F.product_files(self.EO_FOLDER)
        self.instruments = SENSOR_LETTERS[match.group("sensor").upper()]
        self.preview_paths = []
        self.tmpSize = 0
        self._identify()

        if self.debug != 0:
            print(" init class Product_Landsat8 (%s)" % name)

    # -- identification ---------------------------------------------------

    def _identify(self):
        mtl = self.mtl
        spacecraft = (mtl.get("SPACECRAFT_ID") or "").strip().upper()
        if spacecraft != "LANDSAT_%d" % self.mission:
            raise Exception("SPACECRAFT_ID '%s' differs from the product id %s (%s)"
                            % (mtl.get("SPACECRAFT_ID"), self.product, self.path))
        sensor = (mtl.get("SENSOR_ID") or "").strip().upper()
        if SENSOR_IDS.get(sensor) != self.instruments:
            raise Exception("SENSOR_ID '%s' differs from the product id %s (%s)"
                            % (mtl.get("SENSOR_ID"), self.product, self.path))
        level = (mtl.get("PROCESSING_LEVEL") or self.id_level).strip().upper()
        if level not in TYPECODES:
            raise Exception("unsupported Landsat processing level '%s' (%s)" % (level, self.path))
        if level != self.id_level:
            raise Exception("PROCESSING_LEVEL '%s' differs from the product id %s (%s)"
                            % (level, self.product, self.path))
        self.typecode, self.level = TYPECODES[level]
        if not self.footprint():
            raise Exception("no footprint (STAC geometry or MTL corners) in %s" % self.path)

    def footprint(self):
        """[(lon, lat)]: the STAC item data footprint, else the MTL product
        corners."""
        stac = F.stac_footprint(self.EO_FOLDER, self.product)
        if stac and len(stac) >= 4:
            return stac
        try:
            return [(float(self.mtl["CORNER_%s_LON_PRODUCT" % k]), float(self.mtl["CORNER_%s_LAT_PRODUCT" % k]))
                    for k in ("UL", "LL", "LR", "UR")]
        except (KeyError, ValueError):
            return None

    # -- product lifecycle ------------------------------------------------

    def afterProductDone(self):
        pass

    def getMetadataInfo(self):
        pass

    def makeBrowses(self, processInfo):
        pass

    def extractToPath(self, folder=None, dont_extract=False):
        """No extraction to disk is needed. Sum the size of the product
        files (all of them land in measurements/)."""
        if not os.path.exists(folder):
            raise Exception("destination folder does not exist: %s" % folder)
        self.EXTRACTED_PATH = folder
        self.contentList = [F.relative(self.EO_FOLDER, f) for f in self.files]
        self.tmpSize = sum(os.stat(f).st_size for f in self.files)
        print((" #### native product %s: %d file(s), %d bytes"
               % (self.productFolderName, len(self.files), self.tmpSize)))

    def measurement_href(self):
        """The native data file, relative to the product folder: the first
        band GeoTIFF the MTL lists, else the largest GeoTIFF."""
        for _, name in F.band_files(self.mtl):
            rel = F.find_file(self.EO_FOLDER, name)
            if rel:
                return rel
        tiffs = [f for f in self.files if f.upper().endswith(F.TIFF_SUFFIXES)]
        if not tiffs:
            return None
        return F.relative(self.EO_FOLDER, max(tiffs, key=lambda f: os.stat(f).st_size))

    def measurement_epsg(self):
        """EPSG code of the product: the GeoKeys of the measurement GeoTIFF,
        else the MTL UTM projection."""
        href = self.measurement_href()
        if href:
            epsg = F.geotiff_epsg(os.path.join(self.EO_FOLDER, href))
            if epsg:
                return epsg
        return F.mtl_epsg(self.mtl)

    def previews(self):
        """[(tag, title, source path)]: the default browse (BID) only, the
        product has no thermal (BIT) or quality map (BIQ) browse."""
        source = F.browse_file(self.EO_FOLDER, self.product)
        return [("BID", "Product browse Default Quicklook", source)] if source else []

    def preview_name(self, eo_name, tag, source):
        ext = "PNG" if source.upper().endswith(".PNG") else "JPG"
        return "%s_%s.%s" % (eo_name, tag, ext)

    def writePreviews(self, out_dir, eo_name):
        """Copy the product browse to out_dir as <eo_name>_BID.JPG."""
        written = []
        for tag, _, source in self.previews():
            dest = os.path.join(out_dir, self.preview_name(eo_name, tag, source))
            shutil.copyfile(source, dest)
            written.append(dest)
            print((" #### preview written: %s (from %s)" % (dest, os.path.basename(source))))
        if not written:
            raise Exception("no browse (%s_thumb_large.jpeg) next to %s: no preview" % (self.product, self.path))
        self.preview_paths = written
        return written

    # -- metadata ---------------------------------------------------------

    def buildTypeCode(self, processInfo):
        self.metadata.setMetadataPair(metadata.METADATA_TYPECODE, self.typecode)
        self.metadata.setMetadataPair(metadata.METADATA_PROCESSING_LEVEL, self.level)
        self.metadata.setMetadataPair(PROCESSED_LEVEL_CODE, "L%s" % self.level)
        self.metadata.setMetadataPair(metadata.METADATA_SENSOR_OPERATIONAL_MODE,
                                      INSTRUMENTS[self.instruments[0]][0])
        print(("TYPECODE SET TO: %s" % self.typecode))

    def extractMetadata(self, met: Optional[metadata.Metadata] = None,
                        processInfo: Optional[pinfo.processInfo] = None):
        if met is None:
            raise Exception("metadata is None")
        self.metadata = met
        mtl = self.mtl

        met.setMetadataPair(metadata.METADATA_PLATFORM, "Landsat-%d" % self.mission)
        met.setMetadataPair(metadata.METADATA_PLATFORM_2DIGITS_ALIAS, "L0")
        met.setMetadataPair(metadata.METADATA_PLATFORM_ID, str(self.mission))
        met.setMetadataPair(metadata.METADATA_INSTRUMENT, "/".join(self.instruments))

        # sensing time: the MTL has the scene centre time only; begin = end
        # (Table 11: endingDateTime set to beginningDateTime when absent)
        if not (mtl.get("DATE_ACQUIRED") and mtl.get("SCENE_CENTER_TIME")):
            raise Exception("no DATE_ACQUIRED / SCENE_CENTER_TIME in %s" % self.path)
        start = stop = parse_time("%sT%s" % (mtl["DATE_ACQUIRED"], mtl["SCENE_CENTER_TIME"]),
                                  "DATE_ACQUIRED / SCENE_CENTER_TIME", self.path)
        met.setMetadataPair(metadata.METADATA_START_DATE_TIME, start)
        met.setMetadataPair(metadata.METADATA_STOP_DATE_TIME, stop)
        met.setMetadataPair(metadata.METADATA_START_DATE, start.split('T')[0])
        met.setMetadataPair(metadata.METADATA_START_TIME, start.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_STOP_DATE, stop.split('T')[0])
        met.setMetadataPair(metadata.METADATA_STOP_TIME, stop.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_TIME_POSITION, stop)

        # processing date: the product generation (Level 2 record first:
        # the first DATE_PRODUCT_GENERATED of the MTL)
        processed = parse_time(mtl.get("DATE_PRODUCT_GENERATED"), "DATE_PRODUCT_GENERATED", self.path)
        met.setMetadataPair(metadata.METADATA_PROCESSING_TIME, processed)

        created = rfc3339(datetime.now(timezone.utc))
        met.setMetadataPair(CREATION_TIME, created)
        met.setMetadataPair(metadata.METADATA_DATASET_PRODUCTION_DATE, created)

        self.extractFootprint(processInfo)
        self.buildTypeCode(processInfo)
        self.refineMetadata(processInfo, start, stop)

    def orbit(self):
        """(orbit number, direction), Table 13, both mandatory. The product
        has no absolute orbit number: the WRS-2 path (relative orbit) is
        written. Direction: the ANG ephemeris (spacecraft moving south =
        DESCENDING), else the WRS-2 row (1-122 descending)."""
        path = number(self.mtl.get("WRS_PATH"), "WRS_PATH", self.path)
        ang = os.path.join(self.EO_FOLDER, self.product + "_ANG.txt")
        direction = F.ephemeris_direction(ang) if os.path.isfile(ang) else None
        if direction is None:
            row = number(self.mtl.get("WRS_ROW"), "WRS_ROW", self.path)
            direction = "DESCENDING" if row <= WRS2_LAST_DESCENDING_ROW else "ASCENDING"
        return int(path), direction

    def angles(self):
        """Illumination angles (optional, Table 12): the MTL sun angles."""
        azimuth = number(self.mtl.get("SUN_AZIMUTH"), "SUN_AZIMUTH", self.path, False)
        elevation = number(self.mtl.get("SUN_ELEVATION"), "SUN_ELEVATION", self.path, False)
        angles = {}
        if azimuth is not None:
            angles["illuminationAzimuthAngle"] = azimuth
        if elevation is not None:
            angles["illuminationElevationAngle"] = elevation
        return angles

    def station(self):
        """Acquisition station code (optional): the MTL STATION_ID, left out
        when not in the allowed list (USGS stations: LGN, ...)."""
        code = (self.mtl.get("STATION_ID") or "").strip().upper()
        return code if code in STATIONS else None

    def cloud_cover(self):
        """MTL CLOUD_COVER; a negative value (not assessed) is left out."""
        value = number(self.mtl.get("CLOUD_COVER"), "CLOUD_COVER", self.path, mandatory=False)
        return value if value is not None and value >= 0 else None

    def resolution(self, instrument):
        _, keys, nominal = INSTRUMENTS[instrument]
        for key in keys:
            value = number(self.mtl.get(key), key, self.path, mandatory=False)
            if value:
                return value
        return nominal

    def refineMetadata(self, processInfo, start, stop):
        met = self.metadata
        met.setMetadataPair(metadata.METADATA_PRODUCT_SIZE, product_EOSIP.PRODUCT_SIZE_NOT_SET)

        orbit = self.orbit()
        met.setMetadataPair(metadata.METADATA_ORBIT, orbit[0])
        met.setMetadataPair(metadata.METADATA_ORBIT_DIRECTION, orbit[1])
        angles = self.angles()
        station = self.station()
        entries = []
        for instrument in self.instruments:
            entry = {
                "instrument": instrument,
                "begin": start,
                "end": stop,
                "acquisitionType": "NOMINAL",
                "operationalMode": INSTRUMENTS[instrument][0],
                "resolution": self.resolution(instrument),
                "wavelengths": wavelengths(instrument),
                "orbitNumber": orbit[0],
                "orbitDirection": orbit[1],
            }
            if station:
                entry["acquisitionStation"] = station
            if angles:
                entry["acquisitionAngles"] = dict(angles)
            entries.append(entry)
        met.addLocalAttribute("acquisitions", entries)
        met.setMetadataPair(metadata.METADATA_RESOLUTION, entries[0]["resolution"])
        met.addLocalAttribute("cloudCover", self.cloud_cover())

        epsg = self.measurement_epsg()
        if epsg is None:
            raise Exception("referenceSystemIdentifier is mandatory but %s has no EPSG code "
                            "(GeoTIFF keys or MTL UTM projection) (%s)" % (self.measurement_href(), self.path))
        href = self.measurement_href()
        if href is None:
            raise Exception("no band GeoTIFF in %s" % self.EO_FOLDER)
        met.addLocalAttribute("referenceSystemIdentifier", crs_uri(epsg))
        met.addLocalAttribute("nativeDataFile", href)
        met.addLocalAttribute("measurementsMediaType", "image/tiff")
        # quality link: not in Table 21; the product has no quality report
        met.addLocalAttribute("qualityFiles", [])
        if not self.previews():
            raise Exception("no browse (%s_thumb_large.jpeg) next to %s: no preview" % (self.product, self.path))

    def extractQuality(self, helper, met):
        pass

    def extractFootprint(self, processInfo):
        """Polygon (Table 4), closed and counter-clockwise."""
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
