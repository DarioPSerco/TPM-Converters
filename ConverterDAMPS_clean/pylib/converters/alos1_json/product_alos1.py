"""This class represents an ALOS-1 PRISM Level 0 native product (ESA ADEN
archive of one JAXA downlink segment, Stripline).

The entry file is the scene inventory ``IVPSM<...>.CSV``; the PRISM channel
data, the status files, the telemetry and the browse images sit next to it.
Layout and the inventory columns read: see alos1_files.py and
test/fixtures/SYNTHETIC_FIXTURE_NOTE.md.

Supported product types (EOPF-EOS specialization for ALOS-1 Optical
products 1.0, Table 2):

L0_MD1_PAN: PRISM Level 0 Stripline, observation mode 1 (native OB1)
L0_MD2_PAN: PRISM Level 0 Stripline, observation mode 2 (native OB2)

AVNIR-2 Level 0 (L0_OPT_MS_) and the Level 1B / 1C scene products are not
supported yet: no native sample.
"""
import os
from datetime import datetime, timezone
from typing import Optional

from eoSip_converter.base import processInfo as pinfo
from eoSip_converter.esaProducts import formatUtils, metadata, product_EOSIP
from eoSip_converter.esaProducts.product_directory import Product_Directory

from alos1_json import alos1_files as F

# custom metadata keys (mission-local)
PLATFORM_SHORT_NAME = 'platform_short_name'
INSTRUMENT_SHORT_NAME = 'instrument_short_name'
PROCESSED_LEVEL_CODE = 'processed_level_code'
CREATION_TIME = 'creation_time'

PLATFORM = "ALOS-1"        # Table 9
INSTRUMENT = "PRISM"       # Table 10
OPERATIONAL_MODE = "PAN"   # Tables 2, 11
PROCESSING_LEVEL = "0"     # Table 19 and the L0_MD1_PAN example
PROCESSED_LEVEL = "L0"     # Table 20

# Table 2: native PRISM observation mode -> product type
TYPECODES = {"OB1": "L0_MD1_PAN", "OB2": "L0_MD2_PAN"}

# PRISM ground resolution, metres
RESOLUTION = 2.5

# Table 3, metres: PRISM PAN
WAVELENGTH = ("VNIR", 520e-9, 770e-9)

# Table 11 examples: native station / centre code -> acquisitionStation
STATIONS = {"ASF_": "ASF", "ASF": "ASF", "HEOC": "HAJ", "KRNS": "KSS", "MATE": "MTI",
            "MSPS": "MPS", "TKSC": "TSJ", "TRMS": "TRS"}

DIRECTIONS = {"A": "ASCENDING", "D": "DESCENDING"}

# view letter of the scene id (index 5 of ALPSM<v>...): nadir, forward,
# backward. The overview is built from the nadir thumbnails when present.
OVERVIEW_VIEWS = ("N", "W", "F", "B")

OVERVIEW_JPEG_QUALITY = 90


# -- value parsing --------------------------------------------------------

def rfc3339(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (moment.microsecond // 1000)


def parse_inventory_time(text):
    """'YYYYMMDD hh:mm:ss[.fff]' (inventory, UTC) -> RFC 3339 with ms."""
    clean = (text or "").strip()
    for fmt in ("%Y%m%d %H:%M:%S.%f", "%Y%m%d %H:%M:%S"):
        try:
            return rfc3339(datetime.strptime(clean, fmt).replace(tzinfo=timezone.utc))
        except ValueError:
            continue
    raise Exception("unexpected ALOS inventory date/time: '%s'" % text)


def parse_generation_date(text):
    """STRP GENERATION_DATE 'YYYY-MM-DDThh:mm:ss[.f]Z' -> RFC 3339 with ms."""
    clean = (text or "").strip().rstrip("Z")
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            return rfc3339(datetime.strptime(clean, fmt).replace(tzinfo=timezone.utc))
        except ValueError:
            continue
    raise Exception("unexpected ALOS GENERATION_DATE: '%s'" % text)


def number(text, what, path):
    try:
        return float(str(text).strip())
    except (TypeError, ValueError):
        raise Exception("inventory %s is not a number: '%s' (%s)" % (what, text, path))


def scene_ring(row, path):
    """Closed counter-clockwise [lon, lat] ring of an inventory row: corners
    upper left, upper right, lower right, lower left."""
    ul, ur, ll, lr = [(number(row[lon], "corner longitude", path),
                       number(row[lat], "corner latitude", path))
                      for lat, lon in F.COL_CORNERS]
    ring = [list(ul), list(ur), list(lr), list(ll)]
    for lon, lat in ring:
        if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
            raise Exception("scene corner out of range: lon=%s lat=%s (%s)" % (lon, lat, path))
    ring.append(list(ring[0]))
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:]))
    if area < 0:
        ring.reverse()
    return ring


class Scene:
    """One inventory row: one scene of one PRISM view."""

    def __init__(self, row, path):
        self.scene_id = row[F.COL_SCENE_ID].strip()
        self.view = self.scene_id[5:6].upper()
        self.begin = parse_inventory_time(row[F.COL_START])
        self.end = parse_inventory_time(row[F.COL_STOP]) if row[F.COL_STOP].strip() else self.begin
        self.ring = scene_ring(row, path)
        self.sun_elevation = number(row[F.COL_SUN_ELEVATION], "sun elevation", path)
        self.sun_azimuth = number(row[F.COL_SUN_AZIMUTH], "sun azimuth", path)
        self.thumbnail = row[F.COL_THUMBNAIL].strip()


def read_inventory(path):
    """Inventory CSV -> list of rows (lists of 70 strings)."""
    import csv
    with open(path, "r", encoding="latin-1", newline="") as fd:
        rows = [r for r in csv.reader(fd) if any(c.strip() for c in r)]
    for i, row in enumerate(rows, 1):
        if len(row) != F.INVENTORY_COLUMNS:
            raise Exception("inventory row %d has %d columns, %d expected (%s)"
                            % (i, len(row), F.INVENTORY_COLUMNS, path))
    return rows


def single(rows, column, what, path):
    """The one value a column holds in every inventory row."""
    values = sorted({r[column].strip() for r in rows})
    if len(values) != 1 or not values[0]:
        raise Exception("inventory %s is not one value: %s (%s)" % (what, values, path))
    return values[0]


class Product_Alos1(Product_Directory):

    def __init__(self, path=None):
        super().__init__(path)
        name = os.path.basename(self.path)
        if not F.INVENTORY_RE.match(name):
            raise Exception("not an ALOS-1 scene inventory (IVPSM<...>.CSV): %s" % path)
        self.rows = read_inventory(self.path)
        if not self.rows:
            raise Exception("empty ALOS-1 scene inventory: %s" % path)

        self.EO_FOLDER = F.product_root(self.path)
        self.productFolderName = os.path.basename(self.EO_FOLDER)
        self.files = F.product_files(self.path, self.EO_FOLDER)
        self.preview_path = None
        self.tmpSize = 0
        self.typecode = None
        self._check_sensor()
        self.strps = self._read_strps()
        self._check_files()
        self.scenes = [Scene(r, self.path) for r in self.rows]

        if self.debug != 0:
            print(" init class Product_Alos1 (%s)" % name)

    # -- checks -----------------------------------------------------------

    def _check_sensor(self):
        sensor = single(self.rows, F.COL_SENSOR, "sensor", self.path)
        if sensor.upper() != "PSM":
            raise Exception("unsupported ALOS-1 sensor '%s': PRISM (PSM) Level 0 only (%s)"
                            % (sensor, self.path))

    def _read_strps(self):
        """{descriptor: STRP values} of the PRISM channels, all mandatory
        Level 0 PRISM status files."""
        strps = {}
        for f in self.files:
            match = F.STRP_RE.match(os.path.basename(f))
            if match:
                values = F.parse_keyvalues(f)
                if values.get("SENSOR_NAME", "").upper() != "PRISM":
                    raise Exception("%s is not a PRISM status file (SENSOR_NAME=%s)"
                                    % (f, values.get("SENSOR_NAME")))
                if not values.get("DATA_TYPE", "").upper().startswith("LZ"):
                    raise Exception("%s is not Level 0 data (DATA_TYPE=%s)"
                                    % (f, values.get("DATA_TYPE")))
                strps[int(match.group("descriptor"))] = values
        if not strps:
            raise Exception("no PRISM channel status file (AL_PSM_<n>_..._STRP) next to %s" % self.path)
        return strps

    def _check_files(self):
        """Every data file the STRP status files list must be there, at its
        size; every file of the delivery file list (FRFTP) must be there."""
        present = {os.path.basename(f): f for f in self.files}
        for descriptor, values in sorted(self.strps.items()):
            for name, size in F.strp_files(values):
                if name not in present:
                    raise Exception("PRISM data file %s (channel %d) missing next to %s"
                                    % (name, descriptor, self.path))
                if size is not None and os.stat(present[name]).st_size != size:
                    raise Exception("PRISM data file %s is %d bytes, %d in its status file"
                                    % (name, os.stat(present[name]).st_size, size))
        for f in self.files:
            if F.FILE_LIST_RE.match(os.path.basename(f)):
                missing = [n for n in F.parse_file_list(f) if n not in present]
                if missing:
                    raise Exception("%d file(s) of the delivery list %s missing, first: %s"
                                    % (len(missing), os.path.basename(f), missing[0]))

    # -- product lifecycle ------------------------------------------------

    def afterProductDone(self):
        pass

    def getMetadataInfo(self):
        pass

    # JSON-only mode: the base ingester browse stage is disabled; the
    # overview JPEG is written next to the manifest by writeQuicklook().
    def makeBrowses(self, processInfo):
        pass

    def extractToPath(self, folder=None, dont_extract=False):
        """No extraction to disk is needed. Sum the size of the product files,
        which is what lands in measurements/."""
        if not os.path.exists(folder):
            raise Exception("destination folder does not exist: %s" % folder)
        self.EXTRACTED_PATH = folder
        self.contentList = list(self.files)
        self.tmpSize = sum(os.stat(f).st_size for f in self.files)
        print((" #### native product %s: %d file(s), %d bytes"
               % (self.productFolderName, len(self.files), self.tmpSize)))

    def measurement_file(self):
        """First data file of the lowest PRISM channel."""
        descriptor = min(self.strps)
        files = F.strp_files(self.strps[descriptor])
        if not files:
            raise Exception("PRISM channel %d lists no data file (%s)" % (descriptor, self.path))
        return files[0][0]

    def measurement_href(self):
        """Path of the measurement file inside measurements/, as packaged."""
        target = self.measurement_file()
        path = next(f for f in self.files if os.path.basename(f) == target)
        return os.path.relpath(path, self.EO_FOLDER).replace(os.sep, "/")

    def quality_href(self):
        """Path of the inventory inside quality/, as packaged."""
        return os.path.basename(self.path)

    def overview_thumbnails(self):
        """Thumbnail paths of one view, in inventory (time) order, None where
        a scene has none: the nadir view when it has thumbnails, else the
        first view that has. Leading / trailing scenes without one are
        dropped."""
        present = {os.path.basename(f).lower(): f for f in self.files}
        by_view = {}
        for scene in self.scenes:
            by_view.setdefault(scene.view, []).append(present.get(scene.thumbnail.lower())
                                                       if scene.thumbnail else None)
        views = [v for v in OVERVIEW_VIEWS if v in by_view] + sorted(set(by_view) - set(OVERVIEW_VIEWS))
        for view in views:
            paths = by_view[view]
            found = [i for i, p in enumerate(paths) if p]
            if found:
                return paths[found[0]:found[-1] + 1]
        return []

    def writeQuicklook(self, destPath):
        """Write the overview JPEG at destPath: the scene thumbnails of one
        view stacked top to bottom in acquisition order (the strip as flown);
        a scene without a thumbnail is a black band of the same height."""
        from PIL import Image

        paths = self.overview_thumbnails()
        if not paths:
            raise Exception("no scene thumbnail (TN*.jpg) in %s: no overview" % self.EO_FOLDER)
        images = []
        for p in paths:
            if p:
                with Image.open(p) as im:
                    images.append(im.convert("L"))
            else:
                images.append(None)
        width = max(im.width for im in images if im)
        height = max(im.height for im in images if im)
        strip = Image.new("L", (width, height * len(images)), 0)
        for i, im in enumerate(images):
            if im:
                strip.paste(im, ((width - im.width) // 2, i * height))
        strip.save(destPath, "JPEG", quality=OVERVIEW_JPEG_QUALITY)
        self.preview_path = destPath
        print((" #### overview written: %s (%d thumbnail(s))"
               % (destPath, sum(1 for p in paths if p))))
        return destPath

    # -- metadata ---------------------------------------------------------

    def buildTypeCode(self, processInfo):
        mode = single(self.rows, F.COL_MODE, "observation mode", self.path).upper()
        for values in self.strps.values():
            native = values.get("OPERATION_MODE", "").upper()
            if native and native != mode:
                raise Exception("observation mode %s in the inventory, %s in the status files (%s)"
                                % (mode, native, self.path))
        if mode not in TYPECODES:
            raise Exception("unsupported PRISM observation mode '%s': OB1 / OB2 only (%s)"
                            % (mode, self.path))
        self.typecode = TYPECODES[mode]
        self.metadata.setMetadataPair(metadata.METADATA_TYPECODE, self.typecode)
        self.metadata.setMetadataPair(metadata.METADATA_PROCESSING_LEVEL, PROCESSING_LEVEL)
        self.metadata.setMetadataPair(PROCESSED_LEVEL_CODE, PROCESSED_LEVEL)
        self.metadata.setMetadataPair(metadata.METADATA_SENSOR_OPERATIONAL_MODE, OPERATIONAL_MODE)
        print(("TYPECODE SET TO: %s" % self.typecode))

    def generation_date(self):
        """Level 0 generation date of the PRISM channels (STRP
        GENERATION_DATE, the latest one)."""
        dates = [parse_generation_date(v["GENERATION_DATE"]) for v in self.strps.values()
                 if v.get("GENERATION_DATE")]
        if not dates:
            raise Exception("no GENERATION_DATE in the PRISM status files next to %s" % self.path)
        return max(dates)

    def extractMetadata(self, met: Optional[metadata.Metadata] = None,
                        processInfo: Optional[pinfo.processInfo] = None):
        if met is None:
            raise Exception("metadata is None")
        self.metadata = met

        # platform (Tables 1, 9, 10): <MMM> = AL + 1
        met.setMetadataPair(PLATFORM_SHORT_NAME, PLATFORM)
        met.setMetadataPair(INSTRUMENT_SHORT_NAME, INSTRUMENT)
        met.setMetadataPair(metadata.METADATA_PLATFORM, PLATFORM)
        met.setMetadataPair(metadata.METADATA_PLATFORM_2DIGITS_ALIAS, "AL")
        met.setMetadataPair(metadata.METADATA_PLATFORM_ID, "1")
        met.setMetadataPair(metadata.METADATA_INSTRUMENT, INSTRUMENT)

        # sensing times of the Stripline (Table 14): first scene start, last
        # scene stop
        start = min(s.begin for s in self.scenes)
        stop = max(s.end for s in self.scenes)
        met.setMetadataPair(metadata.METADATA_START_DATE_TIME, start)
        met.setMetadataPair(metadata.METADATA_STOP_DATE_TIME, stop)
        met.setMetadataPair(metadata.METADATA_START_DATE, start.split('T')[0])
        met.setMetadataPair(metadata.METADATA_START_TIME, start.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_STOP_DATE, stop.split('T')[0])
        met.setMetadataPair(metadata.METADATA_STOP_TIME, stop.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_TIME_POSITION, stop)

        # processing date (Table 19): Level 0 generation date
        met.setMetadataPair(metadata.METADATA_PROCESSING_TIME, self.generation_date())

        # package creation date (Table 7): now, the conversion time
        created = rfc3339(datetime.now(timezone.utc))
        met.setMetadataPair(CREATION_TIME, created)
        met.setMetadataPair(metadata.METADATA_DATASET_PRODUCTION_DATE, created)

        # orbit (Table 16)
        orbit = int(number(single(self.rows, F.COL_ORBIT, "orbit number", self.path),
                           "orbit number", self.path))
        direction_code = single(self.rows, F.COL_DIRECTION, "orbit direction", self.path).upper()
        if direction_code not in DIRECTIONS:
            raise Exception("unexpected inventory orbit direction '%s' (%s)" % (direction_code, self.path))
        direction = DIRECTIONS[direction_code]
        met.setMetadataPair(metadata.METADATA_ORBIT, orbit)
        met.setMetadataPair(metadata.METADATA_ORBIT_DIRECTION, direction)

        self.extractFootprint(processInfo)
        self.buildTypeCode(processInfo)
        self.refineMetadata(processInfo, start, stop, orbit, direction)

    def station(self):
        """acquisitionStation (Table 11) from the inventory centre code, None
        (with a WARNING) for a code the table does not map."""
        code = single(self.rows, F.COL_STATION, "station", self.path).upper()
        if code not in STATIONS:
            print(("WARNING: inventory station '%s' has no acquisitionStation mapping: left out (%s)"
                   % (code, self.path)))
            return None
        return STATIONS[code]

    def refineMetadata(self, processInfo, start, stop, orbit, direction):
        met = self.metadata

        # the manifest reports the native product size; the base pipeline would
        # fill the eoSIP size here, so mark it as the other converters do
        met.setMetadataPair(metadata.METADATA_PRODUCT_SIZE, product_EOSIP.PRODUCT_SIZE_NOT_SET)
        met.setMetadataPair(metadata.METADATA_RESOLUTION, RESOLUTION)

        # Stripline: entry 0 for the whole strip (Table 11), one reduced entry
        # per scene after it (Table 12). The strip has no sun angles of its
        # own: those of its middle scene (in time) are used.
        by_time = sorted(self.scenes, key=lambda s: (s.begin, s.view))
        middle = by_time[len(by_time) // 2]
        strip = {
            "begin": start,
            "end": stop,
            "mode": OPERATIONAL_MODE,
            "station": self.station(),
            "resolution": RESOLUTION,
            "orbitNumber": orbit,
            "orbitDirection": direction,
            "angles": sun_angles(middle),
            "wavelengths": wavelengths(),
        }
        scenes = [{
            "begin": s.begin,
            "end": s.end,
            "orbitNumber": orbit,
            "orbitDirection": direction,
            "angles": sun_angles(s),
        } for s in self.scenes]
        met.addLocalAttribute("kind", "strip")
        met.addLocalAttribute("strip", strip)
        met.addLocalAttribute("scenes", scenes)

        met.addLocalAttribute("nativeDataFile", self.measurement_href())
        met.addLocalAttribute("measurementsMediaType", "application/octet-stream")
        met.addLocalAttribute("qualityFile", self.quality_href())

    def extractQuality(self, helper, met):
        pass

    def extractFootprint(self, processInfo):
        """MultiPolygon (Table 5, Stripline): one polygon per scene, in
        inventory order, the same order as the scene acquisitionParameters."""
        rings = [s.ring for s in self.scenes]
        self.metadata.addLocalAttribute("footprintRings", rings)

        points = [p for ring in rings for p in ring[:-1]]
        lat = sum(p[1] for p in points) / len(points)
        lon = sum(p[0] for p in points) / len(points)
        self.metadata.setMetadataPair(metadata.METADATA_SCENE_CENTER, "%s %s" % (lat, lon))
        if lat < 0:
            lat_token = "S%s" % formatUtils.leftPadString("%s" % abs(int(lat)), 2, '0')
        else:
            lat_token = "N%s" % formatUtils.leftPadString("%s" % int(lat), 2, '0')
        if lon < 0:
            lon_token = "W%s" % formatUtils.leftPadString("%s" % abs(int(lon)), 3, '0')
        else:
            lon_token = "E%s" % formatUtils.leftPadString("%s" % int(lon), 3, '0')
        self.metadata.setMetadataPair(metadata.METADATA_WRS_LATITUDE_DEG_NORMALISED, lat_token)
        self.metadata.setMetadataPair(metadata.METADATA_WRS_LONGITUDE_DEG_NORMALISED, lon_token)

    def toString(self):
        return "path:%s" % self.path

    def dump(self):
        print(self.toString())


def sun_angles(scene):
    return {"illuminationAzimuthAngle": scene.sun_azimuth,
            "illuminationElevationAngle": scene.sun_elevation}


def wavelengths():
    """Table 3 row for PRISM PAN, its mean as discreteWavelengths (Table 17)."""
    spectral_range, start, end = WAVELENGTH
    return [{
        "spectralRange": spectral_range,
        "startWavelength": start,
        "endWavelength": end,
        "discreteWavelengths": [round((start + end) / 2, 12)],
    }]
