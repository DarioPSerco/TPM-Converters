"""This class represents an ALOS-1 PRISM Level 1B scene product, as kept in
the ESA archive package ``<P>.ZIP`` (see alos1_files.py for the layout).

The entry file is the archive metadata ``<P>.MD.XML``; the CEOS product of
each view, the quality reports and the browses sit next to it.

Supported product types (EOPF-EOS specialization for ALOS-1 Optical
products 1.0, Table 2), from the archive product type:

L1BMD1_PAN: PSM_OB1_11, PRISM Level 1B1 scene, observation mode 1
L1BMD2_PAN: PSM_OB2_11, PRISM Level 1B1 scene, observation mode 2

L1CMD1_PAN and the AVNIR-2 scene products are not supported yet: no
native sample.
"""
import os
from datetime import datetime, timezone
from typing import Optional

from eoSip_converter.base import processInfo as pinfo
from eoSip_converter.esaProducts import formatUtils, metadata, product_EOSIP
from eoSip_converter.esaProducts.product_directory import Product_Directory

from alos1_json import alos1_files as F
from alos1_json import product_alos1 as L0

PROCESSING_LEVEL = "1B"   # Table 19
PROCESSED_LEVEL = "L1B"   # Table 20

# Table 2: archive product type -> product type
TYPECODES = {"PSM_OB1_11": "L1BMD1_PAN", "PSM_OB2_11": "L1BMD2_PAN"}

# Table 11 allowed station codes (the archive metadata already uses them)
STATION_CODES = set(L0.STATIONS.values())

# browse view preferred for the overview: nadir first
OVERVIEW_VIEWS = ("N", "W", "F", "B")


def parse_md_time(text, what, path):
    """Archive metadata dateTime 'YYYY-MM-DDThh:mm:ss[.f]Z' -> RFC 3339 ms."""
    clean = (text or "").strip().rstrip("Z")
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            return L0.rfc3339(datetime.strptime(clean, fmt).replace(tzinfo=timezone.utc))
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


class Product_Alos1Scene(Product_Directory):

    def __init__(self, path=None):
        super().__init__(path)
        name = os.path.basename(self.path)
        self.product = F.scene_product_name(name)
        if self.product is None:
            raise Exception("not an ALOS-1 PRISM Level 1 archive metadata file "
                            "(AL1_<class>_PSM_OB<n>_1<x>_<...>.MD.XML): %s" % path)
        self.md = F.parse_scene_md(self.path)

        self.EO_FOLDER = F.product_root(self.path)
        self.productFolderName = os.path.basename(self.EO_FOLDER)
        self.files = F.product_files(self.path, self.EO_FOLDER)
        self.quality_files = F.scene_quality_files(self.EO_FOLDER, self.product)
        self.preview_path = None
        self.tmpSize = 0
        self.typecode = None
        self._check()

        if self.debug != 0:
            print(" init class Product_Alos1Scene (%s)" % name)

    # -- checks -----------------------------------------------------------

    def _check(self):
        md = self.md
        if (md["instrument"] or "").upper() != "PRISM":
            raise Exception("unsupported instrument '%s': PRISM only (%s)" % (md["instrument"], self.path))
        if (md["platform"] or "").upper() not in ("ALOS", "ALOS-1"):
            raise Exception("unsupported platform '%s': ALOS-1 only (%s)" % (md["platform"], self.path))
        if (md["productType"] or "").upper() not in TYPECODES:
            raise Exception("unsupported ALOS-1 product type '%s': %s only (%s)"
                            % (md["productType"], " / ".join(sorted(TYPECODES)), self.path))
        if not self.ceos_volumes():
            raise Exception("no CEOS product (%s/<scene id>/VOL-*) next to %s" % (self.product, self.path))
        if not self.quality_files:
            raise Exception("no quality report (%s.QR.PDF / .QR.XML) next to %s "
                            "(quality links are mandatory for scene products, Table 23)"
                            % (self.product, self.path))
        if len(md["footprint"]) < 4:
            raise Exception("no footprint (gml:posList) in %s" % self.path)

    def ceos_volumes(self):
        """VOL files of the CEOS products (one per view), sorted, nadir view
        first."""
        vols = [f for f in self.files if os.path.basename(f).upper().startswith("VOL-")]

        def view_rank(f):
            view = os.path.basename(f).rstrip("_")[-1:].upper()
            return (OVERVIEW_VIEWS.index(view) if view in OVERVIEW_VIEWS else len(OVERVIEW_VIEWS), f)
        return sorted(vols, key=view_rank)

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

    def measurement_href(self):
        """VOL file of the nadir view CEOS product, inside measurements/."""
        return os.path.relpath(self.ceos_volumes()[0], self.EO_FOLDER).replace(os.sep, "/")

    def quality_hrefs(self):
        return [os.path.basename(f) for f in self.quality_files]

    def browse_file(self):
        """Browse PNG of the nadir view, else of the first view found."""
        browses = {}
        for f in self.files:
            match = F.BROWSE_RE.search(os.path.basename(f))
            if match and os.path.dirname(f) == self.EO_FOLDER:
                browses.setdefault(match.group("view").upper(), f)
        for view in OVERVIEW_VIEWS + tuple(sorted(browses)):
            if view in browses:
                return browses[view]
        return None

    def writeQuicklook(self, destPath):
        """Write the overview PNG at destPath: the browse of the nadir view,
        as delivered (re-encoded as PNG)."""
        from PIL import Image

        source = self.browse_file()
        if source is None:
            raise Exception("no browse (%s_BI[D]_<path>_<frame>_<view>.PNG) next to %s: no overview"
                            % (self.product, self.path))
        with Image.open(source) as im:
            im.save(destPath, "PNG")
        self.preview_path = destPath
        print((" #### overview written: %s (from %s)" % (destPath, os.path.basename(source))))
        return destPath

    # -- metadata ---------------------------------------------------------

    def buildTypeCode(self, processInfo):
        self.typecode = TYPECODES[self.md["productType"].upper()]
        self.metadata.setMetadataPair(metadata.METADATA_TYPECODE, self.typecode)
        self.metadata.setMetadataPair(metadata.METADATA_PROCESSING_LEVEL, PROCESSING_LEVEL)
        self.metadata.setMetadataPair(L0.PROCESSED_LEVEL_CODE, PROCESSED_LEVEL)
        self.metadata.setMetadataPair(metadata.METADATA_SENSOR_OPERATIONAL_MODE, L0.OPERATIONAL_MODE)
        print(("TYPECODE SET TO: %s" % self.typecode))

    def extractMetadata(self, met: Optional[metadata.Metadata] = None,
                        processInfo: Optional[pinfo.processInfo] = None):
        if met is None:
            raise Exception("metadata is None")
        self.metadata = met
        md = self.md

        met.setMetadataPair(L0.PLATFORM_SHORT_NAME, L0.PLATFORM)
        met.setMetadataPair(L0.INSTRUMENT_SHORT_NAME, L0.INSTRUMENT)
        met.setMetadataPair(metadata.METADATA_PLATFORM, L0.PLATFORM)
        met.setMetadataPair(metadata.METADATA_PLATFORM_2DIGITS_ALIAS, "AL")
        met.setMetadataPair(metadata.METADATA_PLATFORM_ID, "1")
        met.setMetadataPair(metadata.METADATA_INSTRUMENT, L0.INSTRUMENT)

        # sensing times (Table 14)
        start = parse_md_time(md["begin"], "gml:beginPosition", self.path)
        stop = parse_md_time(md["end"], "gml:endPosition", self.path) if md["end"] else start
        met.setMetadataPair(metadata.METADATA_START_DATE_TIME, start)
        met.setMetadataPair(metadata.METADATA_STOP_DATE_TIME, stop)
        met.setMetadataPair(metadata.METADATA_START_DATE, start.split('T')[0])
        met.setMetadataPair(metadata.METADATA_START_TIME, start.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_STOP_DATE, stop.split('T')[0])
        met.setMetadataPair(metadata.METADATA_STOP_TIME, stop.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_TIME_POSITION, stop)

        # processing date (Table 19): the Level 1B processing of the archive
        processed = parse_md_time(md["processingDate"], "eop:processingDate", self.path)
        met.setMetadataPair(metadata.METADATA_PROCESSING_TIME, processed)

        created = L0.rfc3339(datetime.now(timezone.utc))
        met.setMetadataPair(L0.CREATION_TIME, created)
        met.setMetadataPair(metadata.METADATA_DATASET_PRODUCTION_DATE, created)

        # orbit (Table 16): number 0 when absent (WARNING)
        orbit_value = md_number(md["orbitNumber"], "eop:orbitNumber", self.path, mandatory=False)
        if orbit_value is None:
            print(("WARNING: no orbit number in %s: 0 used" % self.path))
        orbit = int(orbit_value or 0)
        direction = (md["orbitDirection"] or "").upper()
        if direction not in ("ASCENDING", "DESCENDING"):
            raise Exception("unexpected eop:orbitDirection '%s' in %s" % (md["orbitDirection"], self.path))
        met.setMetadataPair(metadata.METADATA_ORBIT, orbit)
        met.setMetadataPair(metadata.METADATA_ORBIT_DIRECTION, direction)

        self.extractFootprint(processInfo)
        self.buildTypeCode(processInfo)
        self.refineMetadata(processInfo, start, stop, orbit, direction, processed)

    def angles(self):
        """Table 15: the angles the archive metadata carries (all optional)."""
        md = self.md
        angles = {}
        for key, name in (("illuminationAzimuthAngle", "sunAzimuth"),
                          ("illuminationElevationAngle", "sunElevation"),
                          ("acrossTrackIncidenceAngle", "acrossTrackIncidence"),
                          ("alongTrackIncidenceAngle", "alongTrackIncidence")):
            value = md_number(md[name], name, self.path, mandatory=False)
            if value is not None:
                angles[key] = value
        return angles

    def station(self):
        code = (self.md["station"] or "").upper()
        if code in STATION_CODES:
            return code
        mapped = L0.STATIONS.get(code)
        if mapped is None:
            raise Exception("eop:acquisitionStation '%s' is not a Table 13 station (%s): "
                            "acquisitionStation is mandatory for scene products"
                            % (self.md["station"], self.path))
        return mapped

    def refineMetadata(self, processInfo, start, stop, orbit, direction, processed):
        met = self.metadata
        md = self.md
        met.setMetadataPair(metadata.METADATA_PRODUCT_SIZE, product_EOSIP.PRODUCT_SIZE_NOT_SET)
        met.setMetadataPair(metadata.METADATA_RESOLUTION, L0.RESOLUTION)

        acquisition_type = (md["acquisitionType"] or "NOMINAL").upper()
        if acquisition_type not in ("NOMINAL", "CALIBRATION"):
            raise Exception("unexpected eop:acquisitionType '%s' in %s" % (md["acquisitionType"], self.path))
        scene = {
            "begin": start,
            "end": stop,
            "acquisitionType": acquisition_type,
            "mode": L0.OPERATIONAL_MODE,
            "station": self.station(),
            "resolution": L0.RESOLUTION,
            "orbitNumber": orbit,
            "orbitDirection": direction,
            "angles": self.angles(),
            "wavelengths": L0.wavelengths(),
        }
        met.addLocalAttribute("kind", "scene")
        met.addLocalAttribute("scene", scene)

        degradation = md_number(md["qualityDegradation"], "eop:productQualityDegradation",
                                self.path, mandatory=False)
        met.addLocalAttribute("qualityDegradation", degradation)

        # the Level 1B processing before the ESA repackaging (Table 21,
        # process step 1): source = the Level 0 product it was made from
        level0 = next((n for n in md["auxiliaryFiles"] if "_0P_" in n.upper()), None)
        met.addLocalAttribute("alosProcessing", {
            "processor": md["processorName"],
            "version": md["processorVersion"],
            "center": md["processingCenter"],
            "date": processed,
            "source": level0,
        })

        met.addLocalAttribute("nativeDataFile", self.measurement_href())
        met.addLocalAttribute("measurementsMediaType", "application/octet-stream")
        met.addLocalAttribute("qualityFiles", self.quality_hrefs())

    def extractQuality(self, helper, met):
        pass

    def extractFootprint(self, processInfo):
        """Polygon (Table 5, scene products): the archive footprint, closed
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
