"""This class represents an IKONOS-2 native product (GeoEye "Geo" delivery).

The entry file is the product metadata ``po_<order>_metadata.txt``; the
images and the other files of the order sit next to it. Layout, naming and
the metadata keys read: see ikonos_files.py and
test/fixtures/SYNTHETIC_FIXTURE_NOTE.md.

Supported product type (EOPF-EOS specialization for IKONOS-2, Tables 1, 2):

L1_GEO_BDL: Standard Geometrically Corrected bundle, PAN 1 m + MS4B 4 m,
            processing level 1

The native format is not described by the specialization and no real product
has been converted yet: see test/fixtures/SYNTHETIC_FIXTURE_NOTE.md.
"""
import math
import os
import re
from datetime import datetime, timezone
from typing import Optional

import numpy as np

from eoSip_converter.base import processInfo as pinfo
from eoSip_converter.esaProducts import formatUtils, metadata, product_EOSIP
from eoSip_converter.esaProducts.product_directory import Product_Directory

from ikonos_json import ikonos_files as F

# custom metadata keys (mission-local)
PLATFORM_SHORT_NAME = 'platform_short_name'
INSTRUMENT_SHORT_NAME = 'instrument_short_name'
PROCESSED_LEVEL_CODE = 'processed_level_code'
CREATION_TIME = 'creation_time'

PLATFORM = "IKONOS-2"      # Table 8
INSTRUMENT = "OSA"         # Table 9
TYPECODE = "L1_GEO_BDL"    # Tables 1, 2
PROCESSING_LEVEL = "1"     # Table 17
PROCESSED_LEVEL = "L1"     # Table 18

# native "Processing Level" values of the Standard Geometrically Corrected
# product (the only one Table 2 lists), lower-case
GEO_LEVELS = ("standard geometrically corrected", "geo", "standard geo")

# Table 10: resolution in metres per operational mode
RESOLUTIONS = {"PAN": 1.0, "MS4B": 4.0}

# Table 15, in metres, grouped by spectralRange as the table groups them
WAVELENGTHS = {
    "PAN": [("VNIR", [(450e-9, 900e-9)])],
    "MS4B": [("VIS", [(450e-9, 530e-9)]),
             ("VNIR", [(520e-9, 610e-9), (640e-9, 720e-9)]),
             ("NIR", [(760e-9, 860e-9)])],
}

WGS84 = "http://www.opengis.net/def/crs/EPSG/0/4326"
EPSG_URI = "http://www.opengis.net/def/crs/EPSG/0/%d"

# IKONOS-2 orbit: sun-synchronous, 98.1 deg inclination, descending node
# at about 10:30 local solar time
INCLINATION_DEG = 98.1

IMAGE_EXTS = (".tif", ".tiff")
BROWSE_RE = re.compile(r"(_ovr|_browse|_br|_ql|_quicklook)\.(jpe?g|png)$", re.IGNORECASE)

# zero-based (red, green, blue) indices in a 4-band MS image: B, G, R, NIR
MS_RGB = (2, 1, 0)
# per-band MS images, in (red, green, blue) order
MS_BAND_RGB = ("red", "grn", "blu")

OVERVIEW_MAX_SIZE = 1000

MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}


# -- value parsing --------------------------------------------------------

def rfc3339(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (moment.microsecond // 1000)


def parse_acquisition(text):
    """'Acquisition Date/Time' value -> RFC 3339 UTC with milliseconds.
    Accepts 'YYYY-MM-DD hh:mm[:ss[.f]] [GMT|UTC|Z]' (also with '/' or 'T')."""
    if not text:
        return None
    clean = re.sub(r"\s*(GMT|UTC|Z)\s*$", "", str(text).strip(), flags=re.IGNORECASE)
    match = re.match(r"^(\d{4})[-/](\d{2})[-/](\d{2})[T ]+(\d{1,2}):(\d{2})(?::(\d{2})(?:\.(\d+))?)?$",
                     clean)
    if not match:
        raise Exception("unexpected IKONOS acquisition date/time: '%s'" % text)
    year, month, day, hh, mm, ss, frac = match.groups()
    micro = int((frac or "")[:6].ljust(6, "0"))
    return rfc3339(datetime(int(year), int(month), int(day), int(hh), int(mm), int(ss or 0),
                            micro, tzinfo=timezone.utc))


def parse_creation(text):
    """'Creation Date' value -> RFC 3339 UTC (midnight), or None.
    Accepts MM/DD/YY, MM/DD/YYYY, YYYY-MM-DD and DD-Mon-YYYY."""
    clean = str(text or "").strip()
    match = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})$", clean)
    if match:
        month, day, year = (int(g) for g in match.groups())
        if year < 100:
            year += 1900 if year >= 90 else 2000  # IKONOS-2: launched 1999
        return rfc3339(datetime(year, month, day, tzinfo=timezone.utc))
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", clean)
    if match:
        return rfc3339(datetime(*(int(g) for g in match.groups()), tzinfo=timezone.utc))
    match = re.match(r"^(\d{1,2})[- ]([A-Za-z]{3})[a-z]*[- ](\d{4})$", clean)
    if match and match.group(2).lower() in MONTHS:
        return rfc3339(datetime(int(match.group(3)), MONTHS[match.group(2).lower()],
                                int(match.group(1)), tzinfo=timezone.utc))
    return None


def daylight_direction(start, lon):
    """Orbit direction of an IKONOS-2 pass from its local solar time:
    IKONOS-2 flies a sun-synchronous orbit with the descending node at about
    10:30, so a daylight pass (06:00-18:00 local) is DESCENDING, a night one
    ASCENDING. The metadata file has no direction key."""
    moment = datetime.strptime(start[:19], "%Y-%m-%dT%H:%M:%S")
    local_hours = (moment.hour + moment.minute / 60.0 + lon / 15.0) % 24.0
    return "DESCENDING" if 6.0 <= local_hours < 18.0 else "ASCENDING"


def track_heading(lat, direction):
    """Ground track azimuth (degrees from north, clockwise) of the IKONOS-2
    orbit at latitude lat, Earth rotation neglected."""
    ratio = math.cos(math.radians(INCLINATION_DEG)) / max(math.cos(math.radians(lat)), 1e-6)
    ascending = math.degrees(math.asin(max(-1.0, min(1.0, ratio))))
    return ascending % 360.0 if direction == "ASCENDING" else 180.0 - ascending


def incidence_components(collection_azimuth, collection_elevation, heading):
    """(along-track, across-track) incidence angles in degrees from the
    nominal collection azimuth / elevation (direction of the satellite seen
    from the scene) and the ground track heading. The incidence angle
    (90 - elevation) is split along and across the track: along-track
    positive with the satellite ahead of the scene, across-track positive
    with the satellite right of the track."""
    incidence = math.radians(90.0 - collection_elevation)
    relative = math.radians(collection_azimuth - heading)
    along = math.degrees(math.atan(math.tan(incidence) * math.cos(relative)))
    across = math.degrees(math.atan(math.tan(incidence) * math.sin(relative)))
    return round(along, 4), round(across, 4)


def utm_epsg(entries):
    """EPSG URI of the product map projection (UTM on WGS84), else WGS84."""
    projection = (F.value(entries, "Map Projection") or "").lower()
    datum = (F.value(entries, "Datum") or "WGS84").upper().replace("-", "").replace(" ", "")
    zone = F.number(F.value(entries, "Zone Number") or F.value(entries, "Zone"))
    if "utm" in projection.replace(" ", "") or "universal transverse mercator" in projection:
        if zone is None or not 1 <= int(zone) <= 60 or datum != "WGS84":
            return WGS84
        hemisphere = (F.value(entries, "Hemisphere") or "N").strip().upper()
        return EPSG_URI % ((32700 if hemisphere.startswith("S") else 32600) + int(zone))
    return WGS84


# -- image helpers ----------------------------------------------------------

def _read_reduced(path, max_size=OVERVIEW_MAX_SIZE * 2):
    """Image as (rows, cols, bands), decimated so its long side is at most
    about max_size (the overview needs no more)."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    try:
        import tifffile
        data = tifffile.imread(path)
    except ImportError:
        with Image.open(path) as im:
            data = np.array(im)
    if data.ndim == 2:
        data = data[:, :, np.newaxis]
    elif data.ndim == 3 and data.shape[0] < data.shape[-1] and data.shape[0] <= 8:
        data = np.moveaxis(data, 0, -1)  # planar (bands, rows, cols)
    step = max(1, int(np.ceil(max(data.shape[:2]) / float(max_size))))
    return data[::step, ::step, :]


def _stretch(band, valid):
    values = band[valid]
    out = np.zeros(band.shape, dtype=np.uint8)
    if values.size == 0:
        return out
    low, high = np.percentile(values, (2.0, 98.0))
    if high <= low:
        high = low + 1.0
    return (np.clip((band - low) / (high - low), 0, 1) * 255).astype(np.uint8)


class Component:
    """One part of the bundle: PAN, or MS4B."""

    def __init__(self, mode, images):
        self.mode = mode      # 'PAN' or 'MS4B'
        self.images = images  # absolute paths, sorted


class Product_Ikonos(Product_Directory):

    def __init__(self, path=None):
        super().__init__(path)
        name = os.path.basename(self.path)
        if not F.METADATA_RE.match(name):
            raise Exception("not an IKONOS product metadata file (po_<order>_metadata.txt): %s" % path)
        self.entries = F.parse_metadata(self.path)
        if not self.entries:
            raise Exception("empty IKONOS metadata file: %s" % path)

        self.EO_FOLDER = F.product_root(self.path)
        self.productFolderName = os.path.basename(self.EO_FOLDER)
        self.files = F.product_files(self.path, self.EO_FOLDER)
        self.order = F.order_number(name)
        self.preview_path = None
        self.tmpSize = 0
        self.typecode = None
        self.components = []
        self.browse_file = next((f for f in self.files if BROWSE_RE.search(f)), None)
        self._check_sensor()
        self._select_components()

        if self.debug != 0:
            print(" init class Product_Ikonos (%s)" % name)

    # -- checks and components --------------------------------------------

    def _check_sensor(self):
        sensors = [v for key in ("Sensor", "Sensor Name") for v in F.values(self.entries, key)]
        if not sensors:
            raise Exception("no Sensor in %s: not an IKONOS product metadata file" % self.path)
        for sensor in sensors:
            if "IKONOS" not in sensor.upper():
                raise Exception("unsupported sensor '%s': IKONOS-2 only (%s)" % (sensor, self.path))

    def _select_components(self):
        pan, ms = [], []
        for f in self.files:
            fields = F.image_fields(f)
            if (fields is None or fields[0] != self.order
                    or os.path.splitext(f)[1].lower() not in IMAGE_EXTS):
                continue
            if fields[1] in F.PAN_BANDS:
                pan.append(f)
            elif fields[1] in F.MS_BANDS:
                ms.append(f)
        if not pan:
            raise Exception("IKONOS bundle without PAN image (po_%s_pan_<component>.tif) next to %s"
                            % (self.order, self.path))
        if not ms:
            raise Exception("IKONOS bundle without MS component (po_%s_bgrn|msi|blu|grn|red|nir_"
                            "<component>.tif) next to %s" % (self.order, self.path))
        self.components = [Component("PAN", sorted(pan)), Component("MS4B", sorted(ms))]

    # -- product lifecycle ------------------------------------------------

    def afterProductDone(self):
        pass

    def getMetadataInfo(self):
        pass

    # JSON-only mode: the base ingester browse stage is disabled; the preview
    # PNG is written next to the manifest by writeQuicklook().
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
               % (os.path.basename(self.path), len(self.files), self.tmpSize)))

    def measurement_href(self):
        """Path of the PAN image inside measurements/, as packaged."""
        image = self.components[0].images[0]
        return os.path.relpath(image, self.EO_FOLDER).replace(os.sep, "/")

    def writeQuicklook(self, destPath):
        """Write the overview PNG at destPath: the native browse when the
        product carries one; else rendered from the MS component (red, green,
        blue bands, 2-98 percentile stretch). No-data (zero) pixels become
        transparent."""
        from PIL import Image

        if self.browse_file:
            with Image.open(self.browse_file) as im:
                image = im.convert("RGBA")
            source = self.browse_file
        else:
            ms = next(c for c in self.components if c.mode == "MS4B")
            rgb_planes, source = self._ms_planes(ms)
            valid = np.any(np.dstack(rgb_planes) > 0, axis=-1)
            rgb = np.dstack([_stretch(p, valid) for p in rgb_planes])
            alpha = np.where(valid, 255, 0).astype(np.uint8)
            image = Image.fromarray(np.dstack([rgb, alpha]))
        image.thumbnail((OVERVIEW_MAX_SIZE, OVERVIEW_MAX_SIZE), Image.Resampling.LANCZOS)
        image.save(destPath, "PNG")
        self.preview_path = destPath
        print((" #### overview written: %s (from %s)" % (destPath, os.path.basename(source))))
        return destPath

    def _ms_planes(self, ms):
        """(red, green, blue) float planes of the MS component (first tile)
        and the source file: one 4-band image (B, G, R, NIR), or one image
        per band (blu, grn, red, nir)."""
        first_tile = F.image_fields(ms.images[0])[2]
        per_band = {F.image_fields(f)[1]: f for f in ms.images if F.image_fields(f)[2] == first_tile}
        if all(b in per_band for b in MS_BAND_RGB):
            planes = [_read_reduced(per_band[b])[:, :, 0].astype("float64") for b in MS_BAND_RGB]
            rows = min(p.shape[0] for p in planes)
            cols = min(p.shape[1] for p in planes)
            return [p[:rows, :cols] for p in planes], per_band[MS_BAND_RGB[0]]
        source = next((per_band[b] for b in F.MS_BUNDLE_BANDS if b in per_band), ms.images[0])
        data = _read_reduced(source)
        if data.shape[-1] < 3:
            raise Exception("cannot build an RGB overview from %d band(s): %s"
                            % (data.shape[-1], source))
        return [data[:, :, i].astype("float64") for i in MS_RGB], source

    # -- metadata ---------------------------------------------------------

    def buildTypeCode(self, processInfo):
        level = (F.value(self.entries, "Processing Level") or "").strip()
        if level.lower() not in GEO_LEVELS:
            raise Exception("unsupported IKONOS processing level '%s': only the Standard "
                            "Geometrically Corrected product (L1_GEO_BDL) is supported (%s)"
                            % (level, self.path))
        image_type = (F.value(self.entries, "Image Type") or "").upper().replace(" ", "")
        if image_type and not ("PAN" in image_type and ("MSI" in image_type or "MS" in image_type)):
            raise Exception("IKONOS Image Type '%s' is not a PAN/MSI bundle (%s)"
                            % (image_type, self.path))
        self.typecode = TYPECODE
        self.metadata.setMetadataPair(metadata.METADATA_TYPECODE, self.typecode)
        self.metadata.setMetadataPair(metadata.METADATA_PROCESSING_LEVEL, PROCESSING_LEVEL)
        self.metadata.setMetadataPair(PROCESSED_LEVEL_CODE, PROCESSED_LEVEL)
        self.metadata.setMetadataPair(metadata.METADATA_SENSOR_OPERATIONAL_MODE, "PAN")
        print(("TYPECODE SET TO: %s" % self.typecode))

    def _times(self):
        """(start, stop) of sensing: earliest and latest source image
        acquisition time (equal for a single source image)."""
        stamps = [parse_acquisition(v) for v in F.values(self.entries, "Acquisition Date/Time")
                  if v]
        if not stamps:
            raise Exception("no Acquisition Date/Time in %s" % self.path)
        return min(stamps), max(stamps)

    def extractMetadata(self, met: Optional[metadata.Metadata] = None,
                        processInfo: Optional[pinfo.processInfo] = None):
        if met is None:
            raise Exception("metadata is None")
        self.metadata = met
        entries = self.entries

        # platform (Tables 1, 8, 9): <MMM> = IK + 2
        met.setMetadataPair(PLATFORM_SHORT_NAME, PLATFORM)
        met.setMetadataPair(INSTRUMENT_SHORT_NAME, INSTRUMENT)
        met.setMetadataPair(metadata.METADATA_PLATFORM, PLATFORM)
        met.setMetadataPair(metadata.METADATA_PLATFORM_2DIGITS_ALIAS, "IK")
        met.setMetadataPair(metadata.METADATA_PLATFORM_ID, "2")
        met.setMetadataPair(metadata.METADATA_INSTRUMENT, INSTRUMENT)

        # sensing times (Table 11): one acquisition time per source image
        start, stop = self._times()
        met.setMetadataPair(metadata.METADATA_START_DATE_TIME, start)
        met.setMetadataPair(metadata.METADATA_STOP_DATE_TIME, stop)
        met.setMetadataPair(metadata.METADATA_START_DATE, start.split('T')[0])
        met.setMetadataPair(metadata.METADATA_START_TIME, start.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_STOP_DATE, stop.split('T')[0])
        met.setMetadataPair(metadata.METADATA_STOP_TIME, stop.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_TIME_POSITION, stop)

        # native processing date (product order Creation Date), else the
        # beginning of sensing (Table 17)
        processed = parse_creation(F.value(entries, "Creation Date"))
        met.setMetadataPair(metadata.METADATA_PROCESSING_TIME, processed or start)

        # package creation date (Table 6): now, the conversion time
        created = rfc3339(datetime.now(timezone.utc))
        met.setMetadataPair(CREATION_TIME, created)
        met.setMetadataPair(metadata.METADATA_DATASET_PRODUCTION_DATE, created)

        self.extractFootprint(processInfo)
        ring = self.metadata.getLocalAttributeValue("footprintRing")
        center_lon = sum(p[0] for p in ring[:-1]) / (len(ring) - 1)
        center_lat = sum(p[1] for p in ring[:-1]) / (len(ring) - 1)

        # orbit (Table 13, mandatory): the metadata file has no orbit number
        # (cfg METADATA_ORBIT kept, with a warning) and no direction (local
        # solar time of the pass)
        orbit = F.number(F.value(entries, "Orbit Number") or F.value(entries, "Revolution Number"))
        if orbit is not None:
            met.setMetadataPair(metadata.METADATA_ORBIT, int(orbit))
        else:
            print(("WARNING: no orbit number in %s: cfg METADATA_ORBIT used" % self.path))
        orbit_number = int(F.number(met.getMetadataValue(metadata.METADATA_ORBIT)) or 0)
        direction = daylight_direction(start, center_lon)
        met.setMetadataPair(metadata.METADATA_ORBIT_DIRECTION, direction)

        self.buildTypeCode(processInfo)
        self.refineMetadata(processInfo, start, stop, orbit_number, direction, center_lat)

    def _angles(self, center_lat, direction):
        """Table 12 angles: sun azimuth / elevation, and the along / across
        track incidence angles from the nominal collection azimuth /
        elevation (first source image). All four are mandatory."""
        sun_az = F.number(F.value(self.entries, "Sun Angle Azimuth"))
        sun_el = F.number(F.value(self.entries, "Sun Angle Elevation"))
        coll_az = F.number(F.value(self.entries, "Nominal Collection Azimuth"))
        coll_el = F.number(F.value(self.entries, "Nominal Collection Elevation"))
        missing = [name for name, v in (("Sun Angle Azimuth", sun_az), ("Sun Angle Elevation", sun_el),
                                        ("Nominal Collection Azimuth", coll_az),
                                        ("Nominal Collection Elevation", coll_el)) if v is None]
        if missing:
            raise Exception("missing %s in %s (acquisition angles are mandatory, Table 12)"
                            % (", ".join(missing), self.path))
        if not 0.0 < coll_el <= 90.0:
            raise Exception("Nominal Collection Elevation out of range: %s in %s" % (coll_el, self.path))
        along, across = incidence_components(coll_az, coll_el, track_heading(center_lat, direction))
        return {"illuminationAzimuthAngle": sun_az,
                "illuminationElevationAngle": sun_el,
                "acrossTrackIncidenceAngle": across,
                "alongTrackIncidenceAngle": along}

    def refineMetadata(self, processInfo, start, stop, orbit_number, direction, center_lat):
        met = self.metadata

        # the manifest reports the native product size; the base pipeline would
        # fill the eoSIP size here, so mark it as the other converters do
        met.setMetadataPair(metadata.METADATA_PRODUCT_SIZE, product_EOSIP.PRODUCT_SIZE_NOT_SET)

        angles = self._angles(center_lat, direction)
        components = [{
            "mode": comp.mode,
            "begin": start,
            "end": stop,
            "resolution": RESOLUTIONS[comp.mode],
            "orbitNumber": orbit_number,
            "orbitDirection": direction,
            "angles": dict(angles),
            "wavelengths": wavelengths(comp.mode),
        } for comp in self.components]
        met.addLocalAttribute("components", components)
        met.setMetadataPair(metadata.METADATA_RESOLUTION, components[0]["resolution"])

        # cloud cover, percent (Table 19, mandatory): the source image value,
        # else the mean of the component values
        cloud = F.number(F.value(self.entries, "Percent Cloud Cover"))
        if cloud is None:
            parts = [F.number(v) for v in F.values(self.entries, "Percent Component Cloud Cover")]
            parts = [p for p in parts if p is not None]
            cloud = sum(parts) / len(parts) if parts else None
        if cloud is None or not 0.0 <= cloud <= 100.0:
            raise Exception("no valid cloud cover (Percent Cloud Cover / Percent Component Cloud "
                            "Cover) in %s (mandatory, Table 19)" % self.path)
        met.setMetadataPair(metadata.METADATA_CLOUD_COVERAGE, round(cloud, 2))

        met.addLocalAttribute("referenceSystemIdentifier", utm_epsg(self.entries))
        met.addLocalAttribute("nativeDataFile", self.measurement_href())
        met.addLocalAttribute("measurementsMediaType", "image/tiff")

    def extractQuality(self, helper, met):
        pass

    def _corner_points(self):
        """Footprint corners: the geographic corners of the single image
        component, else the product MBR (several tiles), else the product
        order area."""
        components = [F.coordinates(b) for b in F.block(self.entries, "Component Geographic Corner Coordinates")]
        components = [c for c in components if len(c) >= 4]
        if len(components) == 1:
            return components[0]
        for heading in ("Product MBR Geographic Coordinates", "Product Order Area (Geographic Coordinates)"):
            for points in (F.coordinates(b) for b in F.block(self.entries, heading)):
                if len(points) >= 4:
                    return points
        return None

    def extractFootprint(self, processInfo):
        """Footprint closed and counter-clockwise as RFC 7946 wants."""
        points = self._corner_points()
        if points is None:
            raise Exception("no footprint corners (Component Geographic Corner Coordinates / Product "
                            "MBR Geographic Coordinates) in %s" % self.path)
        ring = [[lon, lat] for lon, lat in points]
        for lon, lat in ring:
            if lon is None or lat is None or not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
                raise Exception("footprint corner out of range: lon=%s lat=%s" % (lon, lat))
        if ring[0] != ring[-1]:
            ring.append(list(ring[0]))
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:]))
        if area < 0:
            ring.reverse()
        self.metadata.addLocalAttribute("footprintRing", ring)
        self.metadata.setMetadataPair(metadata.METADATA_FOOTPRINT,
                                      " ".join("%s %s" % (p[1], p[0]) for p in ring))

        flat = sum(p[1] for p in ring[:-1]) / (len(ring) - 1)
        flon = sum(p[0] for p in ring[:-1]) / (len(ring) - 1)
        self.metadata.setMetadataPair(metadata.METADATA_SCENE_CENTER, "%s %s" % (flat, flon))
        if flat < 0:
            flat_token = "S%s" % formatUtils.leftPadString("%s" % abs(int(flat)), 2, '0')
        else:
            flat_token = "N%s" % formatUtils.leftPadString("%s" % int(flat), 2, '0')
        if flon < 0:
            flon_token = "W%s" % formatUtils.leftPadString("%s" % abs(int(flon)), 3, '0')
        else:
            flon_token = "E%s" % formatUtils.leftPadString("%s" % int(flon), 3, '0')
        self.metadata.setMetadataPair(metadata.METADATA_WRS_LATITUDE_DEG_NORMALISED, flat_token)
        self.metadata.setMetadataPair(metadata.METADATA_WRS_LONGITUDE_DEG_NORMALISED, flon_token)

    def toString(self):
        return "path:%s" % self.path

    def dump(self):
        print(self.toString())


def wavelengths(mode):
    """Table 15 rows: outer bounds per spectral range, band means as
    discreteWavelengths."""
    return [{
        "spectralRange": spectral_range,
        "startWavelength": min(b[0] for b in bands),
        "endWavelength": max(b[1] for b in bands),
        "discreteWavelengths": [round((b[0] + b[1]) / 2, 12) for b in bands],
    } for spectral_range, bands in WAVELENGTHS[mode]]
