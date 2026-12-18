"""This class represents a Landsat 1-7 product, as kept in the ESA archive
package ``<P>.ZIP`` (see landsat_files.py for the layout).

The entry file is the archive metadata report ``<P>.MTR.XML``; the product
folder ``<P>.TIFF`` (USGS GeoTIFF bands and MTL file), the browses and the
quality report sit next to it.

Supported product types (EOPF-EOS Specialization for LANDSAT 1-7 Products
1.0, Table 3):

L0_____MS_ / L1_GEO_MS_ / L1_ORT_MS_: MSS (Landsat 1-5), TM (Landsat 4-5)
L1_OPT_PAN: RBV (Landsat 3)
L0_____MSP / L1_GEO_MSP / L1_ORT_MSP: ETM+ (Landsat 7)

Landsat 8-9 products are converted by landsat8_json.

GEO is the systematic (geometrically corrected) product, archive kind GEO,
USGS DATA_TYPE L1G / L1GS / L1GT; ORT the terrain corrected product,
archive kind GTC, USGS DATA_TYPE L1T / L1TP.
"""
import os
import shutil
from datetime import datetime, timezone
from typing import Optional

from eoSip_converter.base import processInfo as pinfo
from eoSip_converter.esaProducts import formatUtils, metadata, product_EOSIP
from eoSip_converter.esaProducts.product_directory import Product_Directory

from landsat_json import landsat_files as F

# custom metadata keys (mission-local)
PROCESSED_LEVEL_CODE = 'processed_level_code'
CREATION_TIME = 'creation_time'

# Acquisition mode wavelengths (Table 16), in nm: one
# group per spectral range, (start, end) of each band. The manifest gives a
# group as its first start, its last end and the band means (the examples).
WAVELENGTHS = {
    "MSS": [("VIS", [(500, 600), (600, 700)]),
            ("NIR", [(700, 800), (800, 1100)])],
    "TM": [("VIS", [(450, 520), (520, 600), (630, 690)]),
           ("NIR", [(760, 900)]),
           ("SWIR", [(1550, 1750), (2080, 2350)]),
           ("TIR", [(10400, 12500)])],
    "ETM+": [("VNIR", [(520, 900)]),
             ("VIS", [(450, 520), (530, 610), (630, 690)]),
             ("NIR", [(770, 900)]),
             ("SWIR", [(1550, 1750), (2080, 2350)]),
             ("TIR", [(10400, 12500)])],
    "RBV": [("VNIR", [(505, 750)])],
}

# instrument -> (operational mode, Landsat numbers carrying it, MTL grid
# cell size keys, nominal resolution in m when the MTL has none)
INSTRUMENTS = {
    # Tables 1, 3, 11
    "MSS": ("MS4B", (1, 2, 3, 4, 5), ("GRID_CELL_SIZE_REFLECTIVE",), 60.0),
    "TM": ("MS7B", (4, 5), ("GRID_CELL_SIZE_REFLECTIVE",), 30.0),
    "RBV": ("PAN", (3,), ("GRID_CELL_SIZE_PANCHROMATIC", "GRID_CELL_SIZE_REFLECTIVE"), 40.0),
    "ETM+": ("MS", (7,), ("GRID_CELL_SIZE_REFLECTIVE",), 30.0),
}

# archive / USGS instrument names -> spec instrument names
INSTRUMENT_NAMES = {
    "MSS": "MSS", "TM": "TM", "RBV": "RBV", "ETM": "ETM+", "ETM+": "ETM+",
}

# acquisition stations (Table 11)
STATIONS = ("MPS", "KSE", "TRS", "MTI", "MLD", "NSG", "FUI", "LBG", "BSK", "OHG")

ACQUISITION_TYPES = ("NOMINAL", "CALIBRATION", "OTHER")

# archive kind / USGS data type -> correction: GEO systematic, ORT terrain
KIND_CORRECTION = {"GEO": "GEO", "SYS": "GEO", "GTC": "ORT", "ORT": "ORT"}
DATA_TYPE_CORRECTION = {"L1G": "GEO", "L1GS": "GEO", "L1GT": "GEO", "L1T": "ORT", "L1TP": "ORT"}

SPEC_TITLE = "EOPF-EOS Specialization for LANDSAT 1-7 Products"
SPEC_EDITION = "1.0"

# previews (section 3): (tag, title)
PREVIEWS = [("BID", "Product browse Lower Resolution"),
            ("BIF", "Product browse Full Resolution"),
            ("BIQ", "Product browse Quality Assessment Band")]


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
    """nm value -> m, exact decimal (550 -> 5.5e-07, 627.5 -> 6.275e-07)."""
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


def instrument_of(name, path):
    key = (name or "").strip().upper().replace(" ", "")
    if key not in INSTRUMENT_NAMES:
        raise Exception("unsupported Landsat instrument '%s' (%s)" % (name, path))
    return INSTRUMENT_NAMES[key]


def product_type(instrument, kind, level, data_type, path):
    """(product type, processing level) of Table 3."""
    correction = KIND_CORRECTION.get((kind or "").upper()) or \
        DATA_TYPE_CORRECTION.get((data_type or "").upper())
    if instrument == "RBV":
        if level == "1":
            return "L1_OPT_PAN", "1"
        raise Exception("unsupported Landsat-3 RBV level %s product: L1_OPT_PAN only (%s)" % (level, path))
    suffix = "MSP" if instrument == "ETM+" else "MS_"
    if level == "0":
        return "L0_____%s" % suffix, "0"
    if level == "1" and correction:
        return "L1_%s_%s" % (correction, suffix), "1"
    raise Exception("unsupported Landsat product: archive kind '%s', level '%s', data type '%s' (%s)"
                    % (kind, level, data_type, path))


class Product_Landsat(Product_Directory):

    def __init__(self, path=None):
        super().__init__(path)
        name = os.path.basename(self.path)
        self.product = F.scene_product_name(name)
        if self.product is None:
            raise Exception("not a Landsat 1-7 archive metadata report "
                            "(LS0<1-5,7>_<class>_<...>.MTR.XML): %s" % path)
        self.mtr = F.parse_mtr(self.path)
        self.EO_FOLDER = F.product_root(self.path)
        self.productFolderName = os.path.basename(self.EO_FOLDER)
        mtl = F.find_mtl(self.EO_FOLDER)
        self.mtl_path = mtl
        self.mtl = F.parse_mtl(mtl) if mtl else {}
        self.files = F.product_files(self.EO_FOLDER)
        self.preview_paths = []
        self.tmpSize = 0
        self.typecode = None
        self._identify()

        if self.debug != 0:
            print(" init class Product_Landsat (%s)" % name)

    # -- identification ---------------------------------------------------

    def _identify(self):
        mtr, mtl = self.mtr, self.mtl
        self.mission = F.mission_number(self.product)
        serial = mtr["serial"] or (mtl.get("SPACECRAFT_ID") or "").upper().replace("LANDSAT_", "")
        if (mtr["platform"] or "Landsat").strip().upper() != "LANDSAT":
            raise Exception("unsupported platform '%s': Landsat only (%s)" % (mtr["platform"], self.path))
        if serial and serial.strip() != str(self.mission):
            raise Exception("platform Landsat-%s differs from the package name %s (%s)"
                            % (serial, self.product, self.path))

        archive_type = (mtr["productType"] or "").strip()
        match = F.PRODUCT_TYPE_RE.match(archive_type)
        if not match:
            raise Exception("unexpected archive product type '%s' in %s" % (archive_type, self.path))
        self.kind = match.group("kind").upper()
        level = match.group("level")
        self.instrument = instrument_of(mtr["instrument"] or mtl.get("SENSOR_ID")
                                        or match.group("instrument"), self.path)
        if self.mission not in INSTRUMENTS[self.instrument][1]:
            raise Exception("instrument %s is not on Landsat-%d (Table 1) (%s)"
                            % (self.instrument, self.mission, self.path))
        self.typecode, self.level = product_type(self.instrument, self.kind, level,
                                                 mtl.get("DATA_TYPE"), self.path)
        if len(self.mtr["footprint"]) < 4 and not self._mtl_corners():
            raise Exception("no footprint (gml:posList or MTL corners) in %s" % self.path)

    def _mtl_corners(self):
        keys = ("UL", "UR", "LR", "LL")
        try:
            return [(float(self.mtl["CORNER_%s_LAT_PRODUCT" % k]), float(self.mtl["CORNER_%s_LON_PRODUCT" % k]))
                    for k in keys]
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
        """No extraction to disk is needed. Sum the size of the package
        files (all of them land in measurements/)."""
        if not os.path.exists(folder):
            raise Exception("destination folder does not exist: %s" % folder)
        self.EXTRACTED_PATH = folder
        self.contentList = [F.relative(self.EO_FOLDER, f) for f in self.files]
        self.tmpSize = sum(os.stat(f).st_size for f in self.files)
        print((" #### native product %s: %d file(s), %d bytes"
               % (self.productFolderName, len(self.files), self.tmpSize)))

    def measurement_href(self):
        """The native data file, relative to the package folder: the first
        band GeoTIFF the MTL lists, else the largest GeoTIFF, else the
        largest file."""
        for _, name in F.band_files(self.mtl):
            rel = F.find_file(self.EO_FOLDER, name)
            if rel:
                return rel
        tiffs = [f for f in self.files if f.upper().endswith(F.TIFF_SUFFIXES)]
        pool = tiffs or self.files
        if not pool:
            return None
        return F.relative(self.EO_FOLDER, max(pool, key=lambda f: os.stat(f).st_size))

    def measurement_media_type(self):
        href = self.measurement_href() or ""
        return "image/tiff" if href.upper().endswith(F.TIFF_SUFFIXES) else "application/octet-stream"

    def measurement_epsg(self):
        """EPSG code of the product: the GeoKeys of the measurement GeoTIFF,
        else the MTL UTM projection."""
        href = self.measurement_href()
        if href and href.upper().endswith(F.TIFF_SUFFIXES):
            epsg = F.geotiff_epsg(os.path.join(self.EO_FOLDER, href))
            if epsg:
                return epsg
        return F.mtl_epsg(self.mtl)

    def previews(self):
        """[(tag, title, source path)] of the package previews, spec
        order."""
        wanted = PREVIEWS
        found = F.preview_files(self.EO_FOLDER, self.product, [tag for tag, _ in wanted])
        return [(tag, title, found[tag]) for tag, title in wanted if tag in found]

    def preview_name(self, eo_name, tag, source):
        return "%s_%s.%s" % (eo_name, tag, "JPG" if source.upper().endswith(".JPG") else "PNG")

    def writePreviews(self, out_dir, eo_name):
        """Copy the package previews to out_dir as <eo_name>_<tag>.<ext>."""
        written = []
        for tag, _, source in self.previews():
            dest = os.path.join(out_dir, self.preview_name(eo_name, tag, source))
            shutil.copyfile(source, dest)
            written.append(dest)
            print((" #### preview written: %s (from %s)" % (dest, os.path.basename(source))))
        if not written:
            raise Exception("no browse (%s.BP.PNG / .JPG) next to %s: no preview" % (self.product, self.path))
        self.preview_paths = written
        return written

    # -- metadata ---------------------------------------------------------

    def buildTypeCode(self, processInfo):
        self.metadata.setMetadataPair(metadata.METADATA_TYPECODE, self.typecode)
        self.metadata.setMetadataPair(metadata.METADATA_PROCESSING_LEVEL, self.level)
        self.metadata.setMetadataPair(PROCESSED_LEVEL_CODE, "L%s" % self.level)
        self.metadata.setMetadataPair(metadata.METADATA_SENSOR_OPERATIONAL_MODE,
                                      INSTRUMENTS[self.instrument][0])
        print(("TYPECODE SET TO: %s" % self.typecode))

    def extractMetadata(self, met: Optional[metadata.Metadata] = None,
                        processInfo: Optional[pinfo.processInfo] = None):
        if met is None:
            raise Exception("metadata is None")
        self.metadata = met
        mtr, mtl = self.mtr, self.mtl

        platform = "Landsat-%d" % self.mission
        met.setMetadataPair(metadata.METADATA_PLATFORM, platform)
        met.setMetadataPair(metadata.METADATA_PLATFORM_2DIGITS_ALIAS, "L0")
        met.setMetadataPair(metadata.METADATA_PLATFORM_ID, str(self.mission))
        met.setMetadataPair(metadata.METADATA_INSTRUMENT, self.instrument)

        # sensing times (Temporal Information): the archive report, else the
        # MTL scene centre time
        if mtr["begin"]:
            start = parse_time(mtr["begin"], "gml:beginPosition", self.path)
            stop = parse_time(mtr["end"], "gml:endPosition", self.path) if mtr["end"] else start
        elif mtl.get("DATE_ACQUIRED") and mtl.get("SCENE_CENTER_TIME"):
            start = stop = parse_time("%sT%s" % (mtl["DATE_ACQUIRED"], mtl["SCENE_CENTER_TIME"]),
                                      "MTL DATE_ACQUIRED / SCENE_CENTER_TIME", self.path)
        else:
            raise Exception("no sensing time (gml:beginPosition) in %s" % self.path)
        met.setMetadataPair(metadata.METADATA_START_DATE_TIME, start)
        met.setMetadataPair(metadata.METADATA_STOP_DATE_TIME, stop)
        met.setMetadataPair(metadata.METADATA_START_DATE, start.split('T')[0])
        met.setMetadataPair(metadata.METADATA_START_TIME, start.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_STOP_DATE, stop.split('T')[0])
        met.setMetadataPair(metadata.METADATA_STOP_TIME, stop.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_TIME_POSITION, stop)

        # processing date: the USGS product generation (MTL), else the
        # archive report date
        generated = mtl.get("FILE_DATE") or mtl.get("DATE_PRODUCT_GENERATED")
        if generated:
            processed = parse_time(generated, "MTL FILE_DATE", self.mtl_path)
        else:
            processed = parse_time(mtr["reportDate"], "rep:dateTime", self.path)
        met.setMetadataPair(metadata.METADATA_PROCESSING_TIME, processed)

        created = rfc3339(datetime.now(timezone.utc))
        met.setMetadataPair(CREATION_TIME, created)
        met.setMetadataPair(metadata.METADATA_DATASET_PRODUCTION_DATE, created)

        self.extractFootprint(processInfo)
        self.buildTypeCode(processInfo)
        self.refineMetadata(processInfo, start, stop)

    def orbit(self):
        """(orbit number, direction) of the archive report, None when absent."""
        mtr = self.mtr
        if not mtr["orbitNumber"] and not mtr["orbitDirection"]:
            return None
        orbit = int(number(mtr["orbitNumber"], "eop:orbitNumber", self.path))
        direction = (mtr["orbitDirection"] or "").strip().upper()
        if direction not in ("ASCENDING", "DESCENDING"):
            raise Exception("unexpected eop:orbitDirection '%s' in %s" % (mtr["orbitDirection"], self.path))
        return orbit, direction

    def angles(self):
        """Illumination angles: the archive report, else the MTL sun angles."""
        mtr, mtl = self.mtr, self.mtl
        azimuth = number(mtr["sunAzimuth"] or mtl.get("SUN_AZIMUTH"), "sun azimuth", self.path, False)
        elevation = number(mtr["sunElevation"] or mtl.get("SUN_ELEVATION"), "sun elevation", self.path, False)
        angles = {}
        if azimuth is not None:
            angles["illuminationAzimuthAngle"] = azimuth
        if elevation is not None:
            angles["illuminationElevationAngle"] = elevation
        return angles

    def station(self):
        """Acquisition station code (optional): the MTL STATION_ID, else the
        package class R<station>; left out when not in the allowed list."""
        code = (self.mtl.get("STATION_ID") or "").strip().upper()
        if not code:
            klass = F.product_class(self.product) or ""
            code = klass[1:] if klass.startswith("R") else ""
        return code if code in STATIONS else None

    def cloud_cover(self):
        """MTL CLOUD_COVER, else the archive report cloud cover; a negative
        value (not assessed) is left out."""
        for text in (self.mtl.get("CLOUD_COVER"), self.mtr["cloudCover"]):
            value = number(text, "cloud cover", self.path, mandatory=False)
            if value is not None and value >= 0:
                return value
        return None

    def resolution(self, instrument):
        _, _, keys, nominal = INSTRUMENTS[instrument]
        for key in keys:
            value = number(self.mtl.get(key), key, self.mtl_path, mandatory=False)
            if value:
                return value
        return nominal

    def acquisition_type(self):
        value = (self.mtr["acquisitionType"] or self.mtl.get("DATA_CATEGORY") or "NOMINAL").strip().upper()
        if value not in ACQUISITION_TYPES:
            raise Exception("unexpected acquisitionType '%s' in %s" % (value, self.path))
        return value

    def refineMetadata(self, processInfo, start, stop):
        met = self.metadata
        met.setMetadataPair(metadata.METADATA_PRODUCT_SIZE, product_EOSIP.PRODUCT_SIZE_NOT_SET)
        pan = self.typecode == "L1_OPT_PAN"

        orbit = self.orbit()
        if orbit is None and not pan:
            raise Exception("no orbit (eop:orbitNumber / eop:orbitDirection) in %s: "
                            "mandatory for %s" % (self.path, self.typecode))
        angles = self.angles()
        if not angles and not pan:
            raise Exception("no illumination angles in %s: acquisitionAngles is mandatory for %s"
                            % (self.path, self.typecode))
        if orbit:
            met.setMetadataPair(metadata.METADATA_ORBIT, orbit[0])
            met.setMetadataPair(metadata.METADATA_ORBIT_DIRECTION, orbit[1])

        station = self.station()
        acquisition_type = self.acquisition_type()
        entry = {
            "instrument": self.instrument,
            "begin": start,
            "end": stop,
            "acquisitionType": acquisition_type,
            "operationalMode": INSTRUMENTS[self.instrument][0],
            "resolution": self.resolution(self.instrument),
            "wavelengths": wavelengths(self.instrument),
        }
        if station:
            entry["acquisitionStation"] = station
        if angles:
            entry["acquisitionAngles"] = dict(angles)
        if orbit:
            entry["orbitNumber"], entry["orbitDirection"] = orbit
        met.addLocalAttribute("acquisitions", [entry])
        met.setMetadataPair(metadata.METADATA_RESOLUTION, entry["resolution"])

        cloud = self.cloud_cover()
        met.addLocalAttribute("cloudCover", cloud)

        epsg = self.measurement_epsg()
        if epsg is None and self.level != "0":
            raise Exception("referenceSystemIdentifier is mandatory but %s has no EPSG code "
                            "(GeoTIFF keys or MTL UTM projection) (%s)" % (self.measurement_href(), self.path))
        met.addLocalAttribute("referenceSystemIdentifier", crs_uri(epsg) if epsg else None)
        met.addLocalAttribute("nativeDataFile", self.measurement_href())
        met.addLocalAttribute("measurementsMediaType", self.measurement_media_type())

        quality = F.quality_files(self.EO_FOLDER, self.product)
        if not quality:
            raise Exception("no quality report (%s.QR.XML / .QR.PDF) next to %s: the quality "
                            "link is mandatory (Table 21)" % (self.product, self.path))
        met.addLocalAttribute("qualityFiles", quality)
        if not self.previews():
            raise Exception("no browse (%s.BP.PNG / .JPG) next to %s: no preview" % (self.product, self.path))

    def extractQuality(self, helper, met):
        pass

    def extractFootprint(self, processInfo):
        """Polygon: the archive footprint (else the MTL product corners),
        closed and counter-clockwise."""
        points = self.mtr["footprint"] if len(self.mtr["footprint"]) >= 4 else self._mtl_corners()
        ring = [[lon, lat] for lat, lon in points]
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
