"""This class represents an ALOS-1 PALSAR scene product, as kept in the ESA
archive package ``<P>.ZIP`` (see alos1sar_files.py for the layout).

The entry file is the archive metadata ``<P>.MD.XML``; the CEOS product, the
browse and the package information sit next to it.

Supported product types (EOPF-EOS specialization for ALOS-1 PALSAR products
1.0, Table 2), from the archive product type <mode>_<kind>_<level>:

- mode FBS / FBD -> ``BXF``, PLR -> ``PLR``, WB1 / WB2 -> ``SC``
- kind RAW, level 0 -> Level 0 scene (``L0_BXF____``, ``L0_PLR____``,
  ``L0_SC_____``)
- kind SLC / GEC / GRD, level 1 -> Level 1 scene (``L1_BXF_SLC``, ...);
  the ESA archive names the ground range detected product GDH (Level 1.5
  Ground range Detected), mapped to GRD;
  ScanSAR has no SLC (Table 2)

Stripline products (``L0_<mode>_STL``, MultiPolygon geometry) are not
supported: the ESA archive delivers PALSAR products scene by scene, and no
Stripline sample exists.
"""
import os
import shutil
from datetime import datetime, timezone
from typing import Optional

from eoSip_converter.base import processInfo as pinfo
from eoSip_converter.esaProducts import formatUtils, metadata, product_EOSIP
from eoSip_converter.esaProducts.product_directory import Product_Directory

from alos1sar_json import alos1sar_files as F

# custom metadata keys (mission-local)
PLATFORM_SHORT_NAME = 'platform_short_name'
INSTRUMENT_SHORT_NAME = 'instrument_short_name'
PROCESSED_LEVEL_CODE = 'processed_level_code'
CREATION_TIME = 'creation_time'

PLATFORM = "ALOS-1"        # Table 8
INSTRUMENT = "PALSAR"      # Table 9
SENSOR_TYPE = "RADAR"      # Table 9

# Table 2: archive mode -> operationalMode, allowed polarisation modes
MODES = {"FBS": "BXF", "FBD": "BXF", "PLR": "PLR", "WB1": "SC", "WB2": "SC"}
POLARISATION_MODES = {"BXF": ("S", "D"), "PLR": ("Q",), "SC": ("S",)}

# Table 2: archive kind of a Level 1 product -> product type suffix; the ESA
# archive delivers the ground range detected product as GDH
LEVEL1_KINDS = {"SLC": "SLC", "GEC": "GEC", "GRD": "GRD", "GDH": "GRD"}

# Table 12 polarisationChannels allowed values
CHANNELS = ("HH", "HV", "VH", "VV", "HH, VV", "HH, VH", "HH, HV", "VH, VV", "VH, HV",
            "VV, HV", "VV, VH", "HV, VH", "HH, HV, VH, VV")
# order used when the channels are rebuilt from the CEOS image files
CHANNEL_ORDER = ("HH", "HV", "VH", "VV")

# Table 16: L band, fixed discrete wavelength (metres)
SPECTRAL_RANGE = "L"
DISCRETE_WAVELENGTH = 0.236057

# PALSAR is a right-looking SAR (Table 12, optional)
ANTENNA_LOOK_DIRECTION = "RIGHT"

# Table 12 example stations; the archive metadata gives their first two
# letters (e.g. HA for the Hatoyama station HAJ)
STATIONS = {"AS": "ASF", "HA": "HAJ", "KS": "KSS", "MT": "MTI", "MP": "MPS", "TR": "TRS",
            "TS": "TSJ", "HEOC": "HAJ", "TKSC": "TSJ", "KRNS": "KSS", "MATE": "MTI",
            "MSPS": "MPS", "TRMS": "TRS"}
STATION_CODES = set(STATIONS.values())

# EPSG:4326 CRS URI: the footprint CRS (Table 17 referenceSystemIdentifier)
CRS_WGS84 = "http://www.opengis.net/def/crs/EPSG/0/4326"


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
    """Archive product type (FBD_RAW_0P, ...) -> (product type, operational
    mode, processing level), Table 2."""
    match = F.PRODUCT_TYPE_RE.match((archive_type or "").strip())
    if not match:
        raise Exception("unsupported ALOS-1 PALSAR product type '%s' (%s)" % (archive_type, path))
    mode = MODES[match.group("mode").upper()]
    kind = match.group("kind").upper()
    level = match.group("level")
    if level == "0":
        if kind != "RAW":
            raise Exception("unsupported ALOS-1 PALSAR Level 0 product type '%s' (%s)" % (archive_type, path))
        suffix = "___"
    else:
        suffix = LEVEL1_KINDS.get(kind)
        if suffix is None or (mode == "SC" and suffix == "SLC"):
            raise Exception("unsupported ALOS-1 PALSAR Level 1 product type '%s' (%s)" % (archive_type, path))
    return "L%s_%s_%s" % (level, mode.ljust(3, "_"), suffix), mode, level


def wavelengths():
    return [{"spectralRange": SPECTRAL_RANGE, "discreteWavelengths": [DISCRETE_WAVELENGTH]}]


class Product_Alos1Sar(Product_Directory):

    def __init__(self, path=None):
        super().__init__(path)
        name = os.path.basename(self.path)
        self.product = F.scene_product_name(name)
        if self.product is None:
            raise Exception("not an ALOS-1 PALSAR archive metadata file "
                            "(AL1_<class>_<mode>_<kind>_<level>P_<...>.MD.XML): %s" % path)
        self.md = F.parse_md(self.path)

        self.EO_FOLDER = F.product_root(self.path)
        self.productFolderName = os.path.basename(self.EO_FOLDER)
        self.files = F.product_files(self.EO_FOLDER)
        self.ceos = F.ceos_files(self.files, self.EO_FOLDER, self.product)
        self.preview_path = None
        self.tmpSize = 0
        self.typecode = None
        self._check()

        if self.debug != 0:
            print(" init class Product_Alos1Sar (%s)" % name)

    # -- checks -----------------------------------------------------------

    def _check(self):
        md = self.md
        if (md["instrument"] or "").upper() != "PALSAR":
            raise Exception("unsupported instrument '%s': PALSAR only (%s)" % (md["instrument"], self.path))
        if (md["platform"] or "").upper() not in ("ALOS", "ALOS-1"):
            raise Exception("unsupported platform '%s': ALOS-1 only (%s)" % (md["platform"], self.path))
        product_type(md["productType"], self.path)
        if not self.ceos:
            raise Exception("no CEOS product (%s%s/VOL-*, IMG-*) next to %s"
                            % (self.product, F.CEOS_SUFFIX, self.path))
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
        """The CEOS volume directory file (VOL-*), else the first image file."""
        for prefix in ("VOL-", "IMG-"):
            hits = [f for f in self.ceos if os.path.basename(f).upper().startswith(prefix)]
            if hits:
                return hits[0]
        return self.ceos[0]

    def measurement_href(self):
        """Measurement file, relative to the product folder (= measurements/)."""
        return os.path.relpath(self.measurement_file(), self.EO_FOLDER).replace(os.sep, "/")

    def image_channels(self):
        """Polarisations of the CEOS image files, in CHANNEL_ORDER."""
        found = set()
        for f in self.ceos:
            match = F.IMG_RE.match(os.path.basename(f))
            if match:
                found.add(match.group("pol").upper())
        return [c for c in CHANNEL_ORDER if c in found]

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
        self.typecode, self.mode, level = product_type(self.md["productType"], self.path)
        self.metadata.setMetadataPair(metadata.METADATA_TYPECODE, self.typecode)
        self.metadata.setMetadataPair(metadata.METADATA_PROCESSING_LEVEL, level)
        self.metadata.setMetadataPair(PROCESSED_LEVEL_CODE, "L%s" % level)
        self.metadata.setMetadataPair(metadata.METADATA_SENSOR_OPERATIONAL_MODE, self.mode)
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
        met.setMetadataPair(metadata.METADATA_PLATFORM_2DIGITS_ALIAS, "AL")
        met.setMetadataPair(metadata.METADATA_PLATFORM_ID, "1")
        met.setMetadataPair(metadata.METADATA_INSTRUMENT, INSTRUMENT)

        # sensing times (Table 13)
        start = parse_md_time(md["begin"], "gml:beginPosition", self.path)
        stop = parse_md_time(md["end"], "gml:endPosition", self.path) if md["end"] else start
        met.setMetadataPair(metadata.METADATA_START_DATE_TIME, start)
        met.setMetadataPair(metadata.METADATA_STOP_DATE_TIME, stop)
        met.setMetadataPair(metadata.METADATA_START_DATE, start.split('T')[0])
        met.setMetadataPair(metadata.METADATA_START_TIME, start.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_STOP_DATE, stop.split('T')[0])
        met.setMetadataPair(metadata.METADATA_STOP_TIME, stop.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_TIME_POSITION, stop)

        # processing date (Table 18): the processing of the archive product
        processed = parse_md_time(md["processingDate"], "eop:processingDate", self.path)
        met.setMetadataPair(metadata.METADATA_PROCESSING_TIME, processed)

        created = rfc3339(datetime.now(timezone.utc))
        met.setMetadataPair(CREATION_TIME, created)
        met.setMetadataPair(metadata.METADATA_DATASET_PRODUCTION_DATE, created)

        # orbit (Table 15): number optional, direction mandatory
        orbit_value = md_number(md["orbitNumber"], "eop:orbitNumber", self.path, mandatory=False)
        orbit = int(orbit_value) if orbit_value is not None else None
        direction = (md["orbitDirection"] or "").upper()
        if direction not in ("ASCENDING", "DESCENDING"):
            raise Exception("unexpected eop:orbitDirection '%s' in %s" % (md["orbitDirection"], self.path))
        met.setMetadataPair(metadata.METADATA_ORBIT, orbit or 0)
        met.setMetadataPair(metadata.METADATA_ORBIT_DIRECTION, direction)

        self.extractFootprint(processInfo)
        self.buildTypeCode(processInfo)
        self.refineMetadata(processInfo, start, stop, orbit, direction, processed)

    def polarisation(self):
        """(polarisationMode, polarisationChannels), Table 12: from the
        archive metadata, else from the CEOS image files; checked against
        Table 2 for the operational mode."""
        md = self.md
        channels = md["polarisationChannels"]
        if channels:
            channels = ", ".join(c.strip().upper() for c in channels.replace("+", ",").split(",") if c.strip())
        else:
            found = self.image_channels()
            if not found:
                raise Exception("no sar:polarisationChannels in %s and no IMG-<pol>-* file" % self.path)
            channels = ", ".join(found)
        if channels not in CHANNELS:
            raise Exception("polarisationChannels '%s' is not a Table 12 value (%s)" % (channels, self.path))
        count = len(channels.split(", "))
        mode = (md["polarisationMode"] or {1: "S", 2: "D", 4: "Q"}.get(count, "")).upper()
        if {"S": 1, "D": 2, "Q": 4}.get(mode) != count:
            raise Exception("polarisationMode '%s' does not match polarisationChannels '%s' (%s)"
                            % (mode, channels, self.path))
        if mode not in POLARISATION_MODES[self.mode]:
            raise Exception("polarisationMode '%s' is not allowed for operational mode %s (Table 2, %s)"
                            % (mode, self.mode, self.path))
        return mode, channels

    def station(self):
        """acquisitionStation (Table 12): the Table 12 code of the archive
        downlink station; the archive code as is when it maps to none."""
        code = (self.md["station"] or "").strip().upper()
        if not code:
            return None
        if code in STATION_CODES:
            return code
        mapped = STATIONS.get(code)
        if mapped is None:
            print("WARNING: station '%s' maps to no Table 12 code: written as is (%s)" % (code, self.path))
            return code
        return mapped

    def refineMetadata(self, processInfo, start, stop, orbit, direction, processed):
        met = self.metadata
        md = self.md
        met.setMetadataPair(metadata.METADATA_PRODUCT_SIZE, product_EOSIP.PRODUCT_SIZE_NOT_SET)

        acquisition_type = (md["acquisitionType"] or "NOMINAL").upper()
        if acquisition_type not in ("NOMINAL", "CALIBRATION"):
            raise Exception("unexpected eop:acquisitionType '%s' in %s" % (md["acquisitionType"], self.path))
        look = (md["antennaLookDirection"] or ANTENNA_LOOK_DIRECTION).upper()
        if look not in ("LEFT", "RIGHT"):
            raise Exception("unexpected sar:antennaLookDirection '%s' in %s" % (look, self.path))
        pol_mode, channels = self.polarisation()
        scene = {
            "begin": start,
            "end": stop,
            "acquisitionType": acquisition_type,
            "station": self.station(),
            "mode": self.mode,
            "antennaLookDirection": look,
            "polarisationMode": pol_mode,
            "polarisationChannels": channels,
            "incidenceAngle": md_number(md["incidence"], "eop:acrossTrackIncidenceAngle", self.path),
            "orbitNumber": orbit,
            "orbitDirection": direction,
            "wavelengths": wavelengths(),
        }
        met.addLocalAttribute("scene", scene)

        # the processing of the archive product (Table 20, process step 1)
        met.addLocalAttribute("alosProcessing", {
            "processor": md["processorName"],
            "version": md["processorVersion"],
            "center": md["processingCenter"],
            "date": processed,
        })

        met.addLocalAttribute("referenceSystemIdentifier", CRS_WGS84)
        met.addLocalAttribute("nativeDataFile", self.measurement_href())
        met.addLocalAttribute("measurementsMediaType", "application/octet-stream")

    def extractQuality(self, helper, met):
        pass

    def extractFootprint(self, processInfo):
        """Polygon (Table 4, scene products): the archive footprint, closed
        and counter-clockwise."""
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
