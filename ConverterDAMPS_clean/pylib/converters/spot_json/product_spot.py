"""This class represents a SPOT-1 to SPOT-7 native product, per "EOPF-EOS
Specialization for SPOT products" 1.02.

The entry is the delivery ZIP; its content is read through spot_files.Delivery.
One delivery = one EOPF-EOS product. Delivery formats:

- SPOT Scene (DIMAP, METADATA_PROFILE SPOTSCENE_1A / 1B / 2A), SPOT-1 to 5:
  scene01/metadata.dim, imagery.tif, preview.jpg;
- SPOTView (DIMAP, METADATA_PROFILE SPOTView), SPOT-4 / 5 orthoimages: one
  METADATA.DIM per map tile;
- Take5 (XML with HEADER / GEOMETRY / RADIOMETRY / ANGLES), SPOT-4 / 5:
  level N1_TUILE (orthorectified TOA) and N2A (orthorectified surface
  reflectance);
- European orthoimage (metadata.xml + imagery.bil), SPOT-4 / 5: the tile
  of a source SPOT Scene 1A, whose metadata.dim comes with it;
- DIMAP v2 (DIM_SPOT6_* / DIM_SPOT7_*), SPOT-6 / 7: one document per
  component, P + MS for a bundle, P + MS or one pansharpened image of each
  strip for a stereo / tri-stereo product.

Product types: spec Table 2 (SPOT-1 to 5) and Table 3 (SPOT-6 / 7).
"""
import os
import posixpath
import re
from datetime import datetime, timezone
import xml.etree.ElementTree as ET

from eoSip_converter.esaProducts import metadata
from eoSip_converter.esaProducts.product_directory import Product_Directory

from spot_json import spot_files as F

# custom metadata keys (mission-local)
PROCESSED_LEVEL_CODE = 'processed_level_code'
CREATION_TIME = 'creation_time'

# spec Table 10 (platformShortName) and Table 11 (instrumentShortName), by
# mission index
PLATFORMS = {1: ("SPOT-1", "HRV"), 2: ("SPOT-2", "HRV"), 3: ("SPOT-3", "HRV"),
             4: ("SPOT-4", "HRVIR"), 5: ("SPOT-5", "HRG"),
             6: ("SPOT-6", "NAOMI"), 7: ("SPOT-7", "NAOMI")}

# spec Table 2, SPOT-1 to 5: (processing level, kind) -> product type
TYPES_SPOT1_5 = {
    ('1A', 'PAN'): 'L1APRI_PAN', ('1B', 'PAN'): 'L1BGEO_PAN',
    ('2A', 'PAN'): 'L2APRO_PAN', ('3', 'PAN'): 'L3_ORT_PAN',
    ('1A', 'MS'): 'L1APRI_MS_', ('1B', 'MS'): 'L1BGEO_MS_',
    ('2A', 'MS'): 'L2APRO_MS_', ('3', 'MS'): 'L3_ORT_MS_',
    ('1C', 'MS'): 'L1CORT_MS_',
    ('1A', 'PSH'): 'L1APRI_PSH', ('1B', 'PSH'): 'L1BGEO_PSH',
    ('2A', 'PSH'): 'L2APRO_PSH', ('3', 'PSH'): 'L3_ORT_PSH',
}
# spec Table 2: L1CORT_MS_ only for SPOT-4 / 5
L1C_MISSIONS = (4, 5)

# spec Table 3, SPOT-6 / 7: (processing level, kind) -> product type
TYPES_SPOT6_7 = {
    ('1A', 'MS'): 'L1APRI_MS_', ('3', 'MS'): 'L3_ORT_MS_',
    ('1A', 'PAN'): 'L1APRI_PAN', ('3', 'PAN'): 'L3_ORT_PAN',
    ('1A', 'PSH'): 'L1APRI_PSH', ('2', 'PSH'): 'L2_PRO_PSH', ('3', 'PSH'): 'L3_ORT_PSH',
    ('1A', 'BDL'): 'L1APRI_BDL', ('2', 'BDL'): 'L2_PRO_BDL', ('3', 'BDL'): 'L3_ORT_BDL',
    ('1A', 'STBDL'): 'L1ASTERBDL', ('2', 'STBDL'): 'L2_STERBDL', ('3', 'STBDL'): 'L3_STR_BDL',
}

# spec Table 18: processingLevel of a product type, from its level prefix
PROCESSING_LEVELS = (('L1APRI', '1A'), ('L1BGEO', '1B'), ('L1CORT', '1C'),
                     ('L2APRO', '2A'), ('L2_PRO', '2'), ('L3_ORT', '3'),
                     ('L1ASTE', '1A'), ('L2_STE', '2'), ('L3_STR', '3'))

# SPOT Scene SENSOR_CODE -> spectral mode, by mission index (spec Table 4
# operational modes: PAN, 3-band MS3B, 4-band MS4B)
SENSOR_MODES = {
    1: {'P': 'PAN', 'X': 'MS3B'},
    2: {'P': 'PAN', 'X': 'MS3B'},
    3: {'P': 'PAN', 'X': 'MS3B'},
    4: {'M': 'PAN', 'X': 'MS3B', 'I': 'MS4B'},
    5: {'A': 'PAN', 'B': 'PAN', 'J': 'MS4B'},
}

# nominal ground resolution (m) of the SPOT Scene 1A / 1B products, whose
# metadata carries no pixel size: (mission index, SENSOR_CODE) -> metres
NOMINAL_RESOLUTION = {
    (1, 'P'): 10.0, (1, 'X'): 20.0,
    (2, 'P'): 10.0, (2, 'X'): 20.0,
    (3, 'P'): 10.0, (3, 'X'): 20.0,
    (4, 'M'): 10.0, (4, 'I'): 20.0,
    (5, 'J'): 10.0,
}

# spec Table 4 rows (spectral range, start, end), in metres
_PAN_1_3 = (('VNIR', 510e-09, 730e-09),)
_MS3B = (('VNIR', 500e-09, 590e-09), ('VIS', 610e-09, 680e-09), ('NIR', 790e-09, 890e-09))
_PAN_4 = (('VIS', 610e-09, 680e-09),)
_MS4B_4 = _MS3B + (('SWIR', 1.53e-06, 1.75e-06),)
_MS4B_5 = _MS3B + (('SWIR', 1.58e-06, 1.75e-06),)
_PAN_5 = (('VNIR', 480e-09, 710e-09),)
_PSH_5 = (('VNIR', 480e-09, 710e-09), ('VIS', 610e-09, 680e-09), ('NIR', 780e-09, 890e-09))
_PAN_6_7 = (('VNIR', 450e-09, 745e-09),)
_MS_6_7 = (('VIS', 450e-09, 520e-09), ('VIS', 530e-09, 590e-09), ('VIS', 625e-09, 690e-09),
           ('NIR', 760e-09, 890e-09))
_PSH_6_7 = (('VNIR', 450e-09, 745e-09), ('VIS', 450e-09, 520e-09), ('VIS', 530e-09, 590e-09),
            ('VIS', 625e-09, 695e-09), ('NIR', 760e-09, 890e-09))

# (mission index, spectral mode) -> (operationalMode, spec Table 4 rows).
# Spectral mode: PAN, MS3B, MS4B, PSH for SPOT-1 to 5; PAN, MS, PSH for
# SPOT-6 / 7 (Table 3 operational mode "MS" for MS and PSH). SPOT-4 has no
# pansharpened row: its PSH bands are the MS4B ones.
SPECTRAL = {
    (1, 'PAN'): ('PAN', _PAN_1_3), (1, 'MS3B'): ('MS3B', _MS3B),
    (2, 'PAN'): ('PAN', _PAN_1_3), (2, 'MS3B'): ('MS3B', _MS3B),
    (3, 'PAN'): ('PAN', _PAN_1_3), (3, 'MS3B'): ('MS3B', _MS3B),
    (4, 'PAN'): ('PAN', _PAN_4), (4, 'MS3B'): ('MS3B', _MS3B),
    (4, 'MS4B'): ('MS4B', _MS4B_4), (4, 'PSH'): ('MS4B', _MS4B_4),
    (5, 'PAN'): ('PAN', _PAN_5), (5, 'MS3B'): ('MS3B', _MS3B),
    (5, 'MS4B'): ('MS4B', _MS4B_5), (5, 'PSH'): ('MS3B', _PSH_5),
    (6, 'PAN'): ('PAN', _PAN_6_7), (6, 'MS'): ('MS', _MS_6_7), (6, 'PSH'): ('MS', _PSH_6_7),
    (7, 'PAN'): ('PAN', _PAN_6_7), (7, 'MS'): ('MS', _MS_6_7), (7, 'PSH'): ('MS', _PSH_6_7),
}

# spectral mode -> product type kind
KINDS = {'PAN': 'PAN', 'MS3B': 'MS', 'MS4B': 'MS', 'MS': 'MS', 'PSH': 'PSH'}

# bundle components in the order of the spec Table 3 operational mode
# "Panchromatic (PAN), Multispectral (MS)", with their overview suffix
BUNDLE_ORDER = ('PAN', 'MS')
BUNDLE_PREVIEW_SUFFIX = {'MS': '_MS', 'PAN': '_PAN'}

# spec Table 3 stereo / tri-stereo types: number of strips; the overview
# suffix of a component is _<strip number by acquisition time><bundle suffix>,
# _<strip number> for a strip of one pansharpened image
STEREO_STRIPS = (2, 3)
STEREO_PREVIEW_SUFFIX = '_%d%s'
# spec Table 3 stereo / tri-stereo types (operational mode PAN + MS per
# strip), also applied to strips of one pansharpened image each
STEREO_SINGLE_KIND = 'PSH'

OVERVIEW_MAX_SIZE = 1000

# file extension -> measurements link type (spec Table 21), among the link
# types json_template accepts: no image/jp2 entry, octet-stream is used
MEDIA_TYPES = {'.tif': 'image/tiff', '.tiff': 'image/tiff',
               '.jp2': 'application/octet-stream', '.bil': 'application/octet-stream',
               '.dim': 'application/xml', '.xml': 'application/xml'}

# named projections without an EPSG code in the native metadata -> EPSG
# code: the European orthoimage PROJECTION "European" is ETRS89 / LAEA Europe
PROJECTION_EPSG = {'European': 3035}

CRS_URI = "http://www.opengis.net/def/crs/EPSG/0/%d"


def normalise_utc(value):
    """Native UTC datetime ('YYYY-MM-DD[T ]hh:mm:ss[.f][Z]') -> RFC 3339 UTC
    with milliseconds (YYYY-MM-DDThh:mm:ss.sssZ)."""
    if value is None:
        return None
    match = re.match(r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:\.(\d+))?Z?$", str(value).strip())
    if not match:
        raise Exception("unexpected SPOT datetime format: '%s'" % value)
    date, time, frac = match.groups()
    return "%sT%s.%sZ" % (date, time, (frac or "").ljust(3, "0")[:3])


def product_type(mission, level, kind):
    """spec Table 2 / Table 3 product type of (mission index, processing
    level, kind), or an exception when the specialization has none."""
    if mission in (6, 7):
        ptype = TYPES_SPOT6_7.get((level, kind))
    else:
        ptype = TYPES_SPOT1_5.get((level, kind))
        if ptype == 'L1CORT_MS_' and mission not in L1C_MISSIONS:
            ptype = None
    if ptype is None:
        raise Exception("no SPOT-%d product type for level %s, %s in the specialization"
                        % (mission, level, kind))
    return ptype


def processing_level(ptype):
    """spec Table 18 processingLevel of a product type."""
    for prefix, level in PROCESSING_LEVELS:
        if ptype.startswith(prefix):
            return level
    raise Exception("no processingLevel for product type %s" % ptype)


def spectral(mission, mode):
    """(operationalMode, wavelengths) of (mission index, spectral mode):
    spec Table 4, one wavelengths entry per spectral range, start / end the
    outer bounds of its rows, discreteWavelengths the row centres."""
    if (mission, mode) not in SPECTRAL:
        raise Exception("no spec Table 4 row for SPOT-%d %s" % (mission, mode))
    operational_mode, rows = SPECTRAL[(mission, mode)]
    ranges = []
    for name, start, end in rows:
        entry = next((r for r in ranges if r["spectralRange"] == name), None)
        if entry is None:
            entry = {"spectralRange": name, "startWavelength": start,
                     "endWavelength": end, "discreteWavelengths": []}
            ranges.append(entry)
        entry["startWavelength"] = min(entry["startWavelength"], start)
        entry["endWavelength"] = max(entry["endWavelength"], end)
        entry["discreteWavelengths"].append(round((start + end) / 2, 12))
    return operational_mode, ranges


def crs_uri(code):
    """EPSG code in a native form (epsg:32630, EPSG:32630,
    urn:ogc:def:crs:EPSG::32630, 32630) -> the OGC http URI of spec Table 17
    (http://www.opengis.net/def/crs/EPSG/0/32630); None for anything else."""
    text = str(code or "").strip()
    for pattern in (r"^urn:ogc:def:crs:EPSG:[^:]*:(\d+)$", r"^EPSG:+(\d+)$", r"^(\d+)$"):
        match = re.match(pattern, text, re.IGNORECASE)
        if match:
            return CRS_URI % int(match.group(1))
    return None


def projection_uri(name):
    """Named native projection -> spec Table 17 URI: UTM<zone><N|S> (WGS 84
    UTM, EPSG 326zz / 327zz) or a PROJECTION_EPSG name; None otherwise."""
    text = str(name or "").strip()
    match = re.match(r"^UTM\s*(\d{1,2})\s*([NS])$", text, re.IGNORECASE)
    if match:
        zone = int(match.group(1))
        if not 1 <= zone <= 60:
            raise Exception("invalid UTM zone in projection '%s'" % name)
        return CRS_URI % ((32600 if match.group(2).upper() == 'N' else 32700) + zone)
    if text in PROJECTION_EPSG:
        return CRS_URI % PROJECTION_EPSG[text]
    return None


def footprint_ring(points, name):
    """[(lon, lat), ...] -> closed GeoJSON ring [[lon, lat], ...],
    counterclockwise (RFC 7946 section 3.1.6)."""
    ring = [[float(lon), float(lat)] for lon, lat in points]
    if len(ring) < 3:
        raise Exception("can not find footprint vertices in %s" % name)
    if ring[0] != ring[-1]:
        ring.append(list(ring[0]))
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:]))
    if area < 0:
        ring.reverse()
    return ring


def convex_hull_ring(points, name):
    """[(lon, lat), ...] -> closed GeoJSON ring of their convex hull,
    counterclockwise (RFC 7946 section 3.1.6)."""
    points = sorted({(float(lon), float(lat)) for lon, lat in points})

    def half(sequence):
        chain = []
        for p in sequence:
            while len(chain) >= 2 and ((chain[-1][0] - chain[-2][0]) * (p[1] - chain[-2][1])
                                       - (chain[-1][1] - chain[-2][1]) * (p[0] - chain[-2][0])) <= 0:
                chain.pop()
            chain.append(p)
        return chain[:-1]
    return footprint_ring(half(points) + half(reversed(points)), name)


def media_type(path):
    """Measurements link type of a native file, by its extension."""
    ext = posixpath.splitext(path)[1].lower()
    if ext not in MEDIA_TYPES:
        raise Exception("no measurements link type for %s" % path)
    return MEDIA_TYPES[ext]


def _text(node, path):
    found = node.find(path)
    if found is None or found.text is None:
        return None
    return found.text.strip()


def _float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _strip_namespaces(root):
    """Element tree with the XML namespaces removed from the tags."""
    for element in root.iter():
        if isinstance(element.tag, str) and '}' in element.tag:
            element.tag = element.tag.split('}', 1)[1]
    return root


# SPOT Scene METADATA_PROFILE -> processing level (spec Table 2 levels)
SCENE_PROFILES = {'SPOTSCENE_1A': '1A', 'SPOTSCENE_1B': '1B', 'SPOTSCENE_2A': '2A'}

# SPOTView SPECTRAL_PROCESSING -> spectral mode: panchromatic (M, HM),
# multispectral (I), merge of a panchromatic and a multispectral source
# (M+I, T+X: pansharpened)
SPOTVIEW_MODES = {'M': 'PAN', 'HM': 'PAN', 'I': 'MS4B', 'M+I': 'PSH', 'T+X': 'PSH'}


def resolve_member(names, folder, href, label):
    """Delivery file named by a DIMAP href relative to folder; the delivery
    may spell it in another case (IMAGERY.TIF / imagery.tif)."""
    if not href:
        raise Exception("no %s reference in %s" % (label, folder or "the delivery root"))
    wanted = posixpath.normpath(posixpath.join(folder, href)) if folder else posixpath.normpath(href)
    if wanted in names:
        return wanted
    found = [n for n in names if n.lower() == wanted.lower()]
    if len(found) != 1:
        raise Exception("%s %s not in the delivery" % (label, wanted))
    return found[0]


def _href(root, path):
    node = root.find(path)
    return node.get('href') if node is not None else None


def _production_date(root, name):
    """DATASET_PRODUCTION_DATE (date and time, or a day only) -> RFC 3339."""
    value = _text(root, 'Production/DATASET_PRODUCTION_DATE')
    if value is None:
        raise Exception("no DATASET_PRODUCTION_DATE in %s" % name)
    if re.match(r"^\d{4}-\d{2}-\d{2}$", value):
        value += "T00:00:00"
    return normalise_utc(value)


def _frame_ring(node, name):
    """Footprint ring from the Vertex FRAME_LON / FRAME_LAT of a DIMAP
    Dataset_Frame or Source_Frame."""
    points = []
    for vertex in node.findall('Vertex'):
        lon, lat = _float(_text(vertex, 'FRAME_LON')), _float(_text(vertex, 'FRAME_LAT'))
        if lon is None or lat is None:
            raise Exception("invalid footprint vertex in %s" % name)
        points.append((lon, lat))
    return footprint_ring(points, name)


def _scene_angles(source):
    """spec Table 14 angles of a DIMAP Scene_Source, each written only when
    present: sun azimuth / elevation, and INCIDENCE_ANGLE, the viewing angle
    left (-) or right (+) of the ground track, as across-track incidence."""
    angles = {}
    for key, tag in (('illuminationAzimuthAngle', 'SUN_AZIMUTH'),
                     ('illuminationElevationAngle', 'SUN_ELEVATION'),
                     ('acrossTrackIncidenceAngle', 'INCIDENCE_ANGLE')):
        value = _float(_text(source, tag))
        if value is not None:
            angles[key] = value
    return angles


def _mission_index(source, name):
    value = _text(source, 'MISSION_INDEX')
    if _text(source, 'MISSION') != 'SPOT' or value not in ('1', '2', '3', '4', '5'):
        raise Exception("not a SPOT-1 to 5 scene source in %s (MISSION %s, MISSION_INDEX %s)"
                        % (name, _text(source, 'MISSION'), value))
    return int(value)


def read_scene(name, data, names, with_files=True):
    """SPOT Scene metadata.dim (SPOTSCENE_1A / 1B / 2A) -> component.

    Sensing time: SCENE_CENTER_TIME, the only time of the scene, beginning
    and end (spec Table 13). Resolution: XDIM of a 2A scene; a 1A / 1B scene
    carries no pixel size, its nominal resolution is used. Orbit number:
    REVOLUTION_NUMBER as delivered; no orbit direction in the metadata.
    with_files=False reads the metadata only (no image, no quicklook)."""
    root = ET.fromstring(data)
    folder = posixpath.dirname(name)
    profile = _text(root, 'Metadata_Id/METADATA_PROFILE')
    if profile not in SCENE_PROFILES:
        raise Exception("unsupported SPOT Scene METADATA_PROFILE '%s' in %s" % (profile, name))
    level = SCENE_PROFILES[profile]
    native_level = _text(root, 'Data_Processing/PROCESSING_LEVEL')
    if native_level != level:
        raise Exception("PROCESSING_LEVEL %s does not match %s in %s" % (native_level, profile, name))

    source = root.find('Dataset_Sources/Source_Information/Scene_Source')
    if source is None:
        raise Exception("no Scene_Source in %s" % name)
    mission = _mission_index(source, name)
    sensor = _text(source, 'SENSOR_CODE')
    mode = SENSOR_MODES[mission].get(sensor)
    if mode is None:
        raise Exception("unsupported SPOT-%d SENSOR_CODE '%s' in %s" % (mission, sensor, name))

    center = normalise_utc(_text(root, 'Data_Strip/Sensor_Configuration/Time_Stamp/SCENE_CENTER_TIME'))
    if center is None:
        raise Exception("no SCENE_CENTER_TIME in %s" % name)

    if level == '2A':
        resolution = _float(_text(root, 'Geoposition/Geoposition_Insert/XDIM'))
        if resolution is None:
            raise Exception("no XDIM in %s" % name)
        crs = crs_uri(_text(root, 'Coordinate_Reference_System/Horizontal_CS/HORIZONTAL_CS_CODE'))
        if crs is None:
            raise Exception("geo-referenced scene without an EPSG HORIZONTAL_CS_CODE: %s" % name)
    else:
        if (mission, sensor) not in NOMINAL_RESOLUTION:
            raise Exception("no nominal resolution for SPOT-%d SENSOR_CODE %s (%s)" % (mission, sensor, name))
        resolution = NOMINAL_RESOLUTION[(mission, sensor)]
        crs = None  # raw satellite frame (spec Table 17)

    revolution = _text(source, 'Imaging_Parameters/REVOLUTION_NUMBER')

    component = {
        'name': name,
        'mission': mission,
        'mode': mode,
        'kind': KINDS[mode],
        'level': level,
        'processedLevel': native_level,
        'begin': center,
        'end': center,
        'angles': _scene_angles(source),
        'resolution': resolution,
        'productionDate': _production_date(root, name),
        'orbitNumber': int(revolution) if revolution else None,
        'orbitDirection': None,
        'crs': crs,
        'cloudCover': None,
        'ring': _frame_ring(root.find('Dataset_Frame'), name),
        'measurement': None,
        'previews': [],
        'previewSuffix': '',
    }
    if with_files:
        image = resolve_member(names, folder, _href(root, 'Data_Access/Data_File/DATA_FILE_PATH'), "image")
        component['measurement'] = {"href": image, "type": media_type(image)}
        component['previews'] = [resolve_member(names, folder, _href(root, 'Dataset_Id/DATASET_QL_PATH'),
                                                "quicklook")]
    return component


def read_spotview(documents, names):
    """SPOTView METADATA.DIM documents [(name, data)], one per map tile of
    the same scene -> one component (level 3, orthoimage).

    Sensing time: IMAGING_DATE / IMAGING_TIME of the first scene source,
    beginning and end. Footprint: the tile frame; for several tiles, the
    frame of their common scene source. Measurements: the tile image; for
    several tiles, the metadata document of the westernmost tile. Previews:
    the tile quicklooks, west to east, joined into one overview."""
    tiles = []
    for name, data in documents:
        root = ET.fromstring(data)
        if _text(root, 'Metadata_Id/METADATA_PROFILE') != 'SPOTView':
            raise Exception("not a SPOTView document: %s" % name)
        if _text(root, 'Data_Processing/GEOMETRIC_PROCESSING') != 'ORTHO':
            raise Exception("unsupported SPOTView GEOMETRIC_PROCESSING '%s' in %s"
                            % (_text(root, 'Data_Processing/GEOMETRIC_PROCESSING'), name))
        tiles.append((name, root))

    sources = [[s for s in root.findall('Dataset_Sources/Source_Information')] for _, root in tiles]
    keys = {tuple(_text(s, 'SOURCE_ID') for s in tile_sources) for tile_sources in sources}
    if len(keys) != 1:
        raise Exception("SPOTView tiles of different scene sources: %s"
                        % ", ".join(name for name, _ in tiles))
    for key in ('Data_Processing/SPECTRAL_PROCESSING', 'Geoposition/Geoposition_Insert/XDIM',
                'Coordinate_Reference_System/Horizontal_CS/HORIZONTAL_CS_CODE'):
        if len({_text(root, key) for _, root in tiles}) != 1:
            raise Exception("SPOTView tiles with different %s" % key.rsplit('/', 1)[-1])

    name, root = tiles[0]
    first = sources[0][0]
    scene = first.find('Scene_Source')
    if scene is None:
        raise Exception("no Scene_Source in %s" % name)
    mission = _mission_index(scene, name)
    spectral_processing = _text(root, 'Data_Processing/SPECTRAL_PROCESSING')
    mode = SPOTVIEW_MODES.get(spectral_processing)
    if mode is None:
        raise Exception("unsupported SPOTView SPECTRAL_PROCESSING '%s' in %s" % (spectral_processing, name))

    imaging_date, imaging_time = _text(scene, 'IMAGING_DATE'), _text(scene, 'IMAGING_TIME')
    if imaging_date is None or imaging_time is None:
        raise Exception("no IMAGING_DATE / IMAGING_TIME in %s" % name)
    begin = normalise_utc("%sT%s" % (imaging_date, imaging_time))

    resolution = _float(_text(root, 'Geoposition/Geoposition_Insert/XDIM'))
    if resolution is None:
        raise Exception("no XDIM in %s" % name)
    crs = crs_uri(_text(root, 'Coordinate_Reference_System/Horizontal_CS/HORIZONTAL_CS_CODE'))
    if crs is None:
        raise Exception("SPOTView without an EPSG HORIZONTAL_CS_CODE: %s" % name)

    # tiles west to east, by their upper-left map coordinate
    def ulx(tile):
        value = _float(_text(tile[1], 'Geoposition/Geoposition_Insert/ULXMAP'))
        if value is None:
            raise Exception("no ULXMAP in %s" % tile[0])
        return value
    tiles.sort(key=ulx)

    previews = []
    for tile_name, tile_root in tiles:
        folder = posixpath.dirname(tile_name)
        previews.append(resolve_member(names, folder, _href(tile_root, 'Dataset_Id/DATASET_QL_PATH'),
                                       "quicklook"))
    if len(tiles) == 1:
        ring = _frame_ring(root.find('Dataset_Frame'), name)
        image = resolve_member(names, posixpath.dirname(name),
                               _href(root, 'Data_Access/Data_File/DATA_FILE_PATH'), "image")
        measurement = {"href": image, "type": media_type(image)}
    else:
        frame = first.find('Source_Frame')
        if frame is None:
            raise Exception("no Source_Frame in %s" % name)
        ring = _frame_ring(frame, name)
        west = tiles[0][0]
        measurement = {"href": west, "type": media_type(west)}

    return {
        'name': tiles[0][0],
        'mission': mission,
        'mode': mode,
        'kind': KINDS[mode],
        'level': '3',
        'processedLevel': _text(root, 'Data_Processing/GEOMETRIC_PROCESSING'),
        'begin': begin,
        'end': begin,
        'angles': _scene_angles(scene),
        'resolution': resolution,
        'productionDate': _production_date(root, name),
        'orbitNumber': None,
        'orbitDirection': None,
        'crs': crs,
        'cloudCover': None,
        'ring': ring,
        'measurement': measurement,
        'previews': previews,
        'previewSuffix': '',
    }


# Take5 HEADER/PLATEFORM -> mission index
TAKE5_PLATFORMS = {'SPOT4': 4, 'SPOT5': 5}

# Take5 HEADER/LEVEL -> processing level (spec Table 2: L1CORT_MS_ for the
# orthorectified TOA tile, L2APRO_MS_ for the level 2A tile)
TAKE5_LEVELS = {'N1_TUILE': '1C', 'N2A': '2A'}

# Take5 RADIOMETRY/BANDS -> spectral mode
TAKE5_BANDS = {('XS1', 'XS2', 'XS3'): 'MS3B', ('XS1', 'XS2', 'XS3', 'SWIR'): 'MS4B'}

# Take5 FILES entries naming the product images
TAKE5_IMAGES = ('GEOTIFF', 'ORTHO_SURF_CORR_ENV', 'ORTHO_SURF_CORR_PENTE')

# Take5 N2A quicklook, among the QUICKLOOKS files: the one of the
# ORTHO_SURF_CORR_PENTE image
TAKE5_N2A_QUICKLOOK = re.compile(r'^ORTHO_SURF_CORR_PENTE_\d{8}\.jpg$', re.IGNORECASE)

# European orthoimage metadata.xml DATASET_SENSOR -> mission index
ORTHO_SENSORS = {'SPOT 4': 4, 'SPOT 5': 5}


def is_take5(data):
    """True for a Take5 metadata XML (root METADATA with a HEADER/LEVEL)."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return False
    return root.tag == 'METADATA' and root.find('HEADER/LEVEL') is not None


def read_take5(name, data, names):
    """Take5 metadata XML -> component (orthorectified tile).

    Sensing time: DATE_PDV, beginning and end. Footprint: the WGS84 corners
    of the tile. Sun angles: PHI_S (azimuth) and 90 - THETA_S (elevation,
    THETA_S being the sun zenith angle); the viewing angles are a zenith /
    azimuth pair, not the across / along-track incidence of spec Table 14,
    and are not written. Measurements: the tile image, or this metadata
    document when the tile has several images. Previews: the QUICKLOOKS
    image; none in the delivery: the overview is made from the image."""
    root = ET.fromstring(data)
    folder = posixpath.dirname(name)
    platform = _text(root, 'HEADER/PLATEFORM')
    if platform not in TAKE5_PLATFORMS:
        raise Exception("unsupported Take5 PLATEFORM '%s' in %s" % (platform, name))
    mission = TAKE5_PLATFORMS[platform]
    native_level = _text(root, 'HEADER/LEVEL')
    if native_level not in TAKE5_LEVELS:
        raise Exception("unsupported Take5 LEVEL '%s' in %s" % (native_level, name))
    bands = tuple((_text(root, 'RADIOMETRY/BANDS') or '').split(';'))
    if bands not in TAKE5_BANDS:
        raise Exception("unsupported Take5 BANDS '%s' in %s" % (';'.join(bands), name))
    mode = TAKE5_BANDS[bands]

    begin = normalise_utc(_text(root, 'HEADER/DATE_PDV'))
    if begin is None:
        raise Exception("no DATE_PDV in %s" % name)
    production = normalise_utc(_text(root, 'HEADER/DATE_PROD'))
    if production is None:
        raise Exception("no DATE_PROD in %s" % name)

    resolution = _float(_text(root, 'GEOMETRY/RESOLUTION'))
    if resolution is None:
        raise Exception("no RESOLUTION in %s" % name)
    projection = _text(root, 'GEOMETRY/PROJECTION')
    crs = projection_uri(projection)
    if crs is None:
        raise Exception("unsupported Take5 PROJECTION '%s' in %s" % (projection, name))

    corners = []
    for corner in ('HG', 'HD', 'BD', 'BG'):
        lon, lat = _float(_text(root, 'WGS84/%sX' % corner)), _float(_text(root, 'WGS84/%sY' % corner))
        if lon is None or lat is None:
            raise Exception("no WGS84 %s corner in %s" % (corner, name))
        corners.append((lon, lat))

    angles = {}
    sun_azimuth = _float(_text(root, 'RADIOMETRY/ANGLES/PHI_S'))
    sun_zenith = _float(_text(root, 'RADIOMETRY/ANGLES/THETA_S'))
    if sun_azimuth is not None:
        angles['illuminationAzimuthAngle'] = sun_azimuth
    if sun_zenith is not None:
        angles['illuminationElevationAngle'] = 90.0 - sun_zenith

    images = [resolve_member(names, folder, _text(root, 'FILES/%s' % key), "image")
              for key in TAKE5_IMAGES if _text(root, 'FILES/%s' % key)]
    if not images:
        raise Exception("no product image in the FILES of %s" % name)
    if len(images) == 1:
        measurement = {"href": images[0], "type": media_type(images[0])}
    else:
        measurement = {"href": name, "type": media_type(name)}

    previews, overview_image = [], None
    quicklooks = [n for n in names
                  if posixpath.dirname(n) == posixpath.join(folder, 'QUICKLOOKS')
                  and n.lower().endswith('.jpg')]
    if native_level == 'N2A':
        quicklooks = [n for n in quicklooks if TAKE5_N2A_QUICKLOOK.match(posixpath.basename(n))]
    if len(quicklooks) == 1:
        previews = quicklooks
    elif not quicklooks and len(images) == 1:
        overview_image = images[0]
    else:
        raise Exception("can not find the quicklook of %s (%d candidates)" % (name, len(quicklooks)))

    return {
        'name': name,
        'mission': mission,
        'mode': mode,
        'kind': KINDS[mode],
        'level': TAKE5_LEVELS[native_level],
        'processedLevel': native_level,
        'begin': begin,
        'end': begin,
        'angles': angles,
        'resolution': resolution,
        'productionDate': production,
        'orbitNumber': None,
        'orbitDirection': None,
        'crs': crs,
        'cloudCover': None,
        'ring': footprint_ring(corners, name),
        'measurement': measurement,
        'previews': previews,
        'overviewImage': overview_image,
        'previewSuffix': '',
    }


def read_european_ortho(name, data, scene_name, scene_data, names):
    """European orthoimage metadata.xml + the metadata.dim of its source
    SPOT Scene 1A -> component (level 3, orthoimage). names: {file: size}.

    The tile is the source scene orthorectified: sensing time, footprint,
    angles, orbit number and spectral mode are the source scene's; level,
    resolution (XCELLRES), CRS (PROJECTION) and production date are the
    tile's. Measurements: the BIL image. Previews: none in the delivery,
    the overview is made from the image, laid out as metadata.xml Image
    describes it."""
    root = ET.fromstring(data)
    production_type = _text(root, 'Production/DATASET_PRODUCTION_TYPE')
    if production_type != 'Orthoimage':
        raise Exception("unsupported DATASET_PRODUCTION_TYPE '%s' in %s" % (production_type, name))
    sensor = _text(root, 'Production/DATASET_SENSOR')
    if sensor not in ORTHO_SENSORS:
        raise Exception("unsupported DATASET_SENSOR '%s' in %s" % (sensor, name))

    component = read_scene(scene_name, scene_data, names, with_files=False)
    if component['mission'] != ORTHO_SENSORS[sensor]:
        raise Exception("DATASET_SENSOR %s of %s is not the SPOT-%d source scene %s"
                        % (sensor, name, component['mission'], scene_name))
    channels = _text(root, 'Image/CHANNELS')
    if (channels == '1') != (component['kind'] == 'PAN'):
        raise Exception("%s channels in %s for a %s source scene" % (channels, name, component['mode']))

    resolution = _float(_text(root, 'GeoInformation/XCELLRES'))
    if resolution is None:
        raise Exception("no XCELLRES in %s" % name)
    projection = _text(root, 'GeoInformation/PROJECTION')
    crs = projection_uri(projection)
    if crs is None:
        raise Exception("unsupported PROJECTION '%s' in %s" % (projection, name))
    production = _text(root, 'Production/DATASET_PRODUCTION_DATE')
    if production is None:
        raise Exception("no DATASET_PRODUCTION_DATE in %s" % name)
    if re.match(r"^\d{4}-\d{2}-\d{2}$", production):
        production += "T00:00:00"

    # image layout, for the overview: band-interleaved-by-line, 8 bits
    layout = {key: _text(root, 'Image/%s' % key)
              for key in ('COLUMNS', 'ROWS', 'CHANNELS', 'BITS_PER_PIXEL', 'FORMAT')}
    if layout['FORMAT'] != 'BIL' or layout['BITS_PER_PIXEL'] != '8':
        raise Exception("unsupported image FORMAT %s / BITS_PER_PIXEL %s in %s"
                        % (layout['FORMAT'], layout['BITS_PER_PIXEL'], name))
    columns, rows, bands = (int(layout[k]) for k in ('COLUMNS', 'ROWS', 'CHANNELS'))
    folder = posixpath.dirname(name)
    image = resolve_member(names, folder, 'imagery.bil', "image")
    if names[image] != columns * rows * bands:
        raise Exception("%s is %d bytes, not %d x %d x %d as %s describes"
                        % (image, names[image], columns, rows, bands, name))

    component.update({
        'name': name,
        'level': '3',
        'processedLevel': production_type,
        'resolution': resolution,
        'productionDate': normalise_utc(production),
        'crs': crs,
        'measurement': {"href": image, "type": media_type(image)},
        'previews': [],
        'overviewImage': image,
        'overviewLayout': {'columns': columns, 'rows': rows, 'bands': bands},
    })
    return component


# DIMAP v2 product document and lineage strip document names
DIMAP_V2_DOCUMENT = re.compile(r'^DIM_SPOT[67]_.*\.XML$', re.IGNORECASE)
DIMAP_V2_STRIP = re.compile(r'^STRIP_DS_SPOT[67]_.*\.XML$', re.IGNORECASE)

# DIMAP v2 DATASET_TYPE -> processing level (spec Table 3 levels)
DIMAP_V2_LEVELS = {'RASTER_SENSOR': '1A', 'RASTER_PROJECTED': '2', 'RASTER_ORTHO': '3'}

# DIMAP v2 SPECTRAL_PROCESSING (before any -N / -X colour variant) ->
# spectral mode
DIMAP_V2_MODES = {'P': 'PAN', 'MS': 'MS', 'PMS': 'PSH'}


def _bbox(ring):
    lons, lats = [p[0] for p in ring], [p[1] for p in ring]
    return min(lons), min(lats), max(lons), max(lats)


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def read_dimap_v2(documents, strips, names):
    """SPOT-6 / 7 DIMAP v2 documents [(name, data)] of one delivery, and its
    lineage strip documents {name: data} -> components.

    One strip: one component (P, MS or PMS) or a P + MS bundle of the same
    level, PAN first (spec Table 3 operational mode order). 2 or 3 strips
    of the same area: a stereo / tri-stereo product (spec Table 3), the
    strips all P + MS bundles or all one pansharpened image, of the same
    level and CRS; strips by acquisition time, PAN first within a strip.
    Any other set of strips is not one product of spec Table 3."""
    components = [_read_dimap_v2_component(name, data, strips, names) for name, data in documents]
    by_strip = {}
    for c in components:
        by_strip.setdefault(c['strip'], []).append(c)
    groups = sorted(by_strip.values(), key=lambda group: min(c['begin'] for c in group))
    for group in groups:
        if len(group) == 1:
            continue
        kinds = sorted(c['kind'] for c in group)
        if kinds != sorted(BUNDLE_ORDER):
            raise Exception("unsupported SPOT-6 / 7 component set: %s (only P + MS bundles)"
                            % ", ".join(c['kind'] for c in group))
        if len({c['level'] for c in group}) != 1:
            raise Exception("bundle components with different DATASET_TYPE")
        group.sort(key=lambda c: BUNDLE_ORDER.index(c['kind']))

    if len(groups) == 1:
        if len(components) > 1:
            for c in groups[0]:
                c['previewSuffix'] = BUNDLE_PREVIEW_SUFFIX[c['kind']]
        return groups[0]

    boxes = [_bbox(group[0]['ring']) for group in groups]
    if not all(_overlap(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1:]):
        raise Exception("multi-strip delivery: %d strips (%s); not covered by the SPOT specialization"
                        % (len(groups), ", ".join(sorted(by_strip))))
    if len(groups) not in STEREO_STRIPS:
        raise Exception("stereo delivery: %d strips of the same area (%s); spec Table 3 stereo"
                        " types cover 2 or 3 strips" % (len(groups), ", ".join(sorted(by_strip))))
    bundles = all(len(group) == len(BUNDLE_ORDER) for group in groups)
    pansharpened = all(len(group) == 1 and group[0]['kind'] == STEREO_SINGLE_KIND
                       for group in groups)
    if not (bundles or pansharpened):
        raise Exception("stereo delivery: %d strips of the same area of %s components (%s); spec"
                        " Table 3 stereo types are strips of P + MS bundles or of one"
                        " pansharpened image each"
                        % (len(groups), "/".join(sorted({c['kind'] for c in components})),
                           ", ".join(sorted(by_strip))))
    if len({(c['level'], c['crs']) for c in components}) != 1:
        raise Exception("stereo strips with different DATASET_TYPE or CRS")
    components = []
    for number, group in enumerate(groups, 1):
        for c in group:
            c['previewSuffix'] = STEREO_PREVIEW_SUFFIX % (
                number, BUNDLE_PREVIEW_SUFFIX[c['kind']] if bundles else '')
            components.append(c)
    return components


def _read_dimap_v2_component(name, data, strips, names):
    """One DIMAP v2 document -> one component.

    Sensing time: the earliest and latest TIME of the located geometric
    values (top, center, bottom of the scene). Angles: the scene center
    values, each written only when present. Resolution: RESAMPLING_SPACING
    (metres). Orbit number and direction: the lineage strip document.
    Measurements: the image, or this document when the image is tiled."""
    root = ET.fromstring(data)
    folder = posixpath.dirname(name)

    dataset_type = _text(root, 'Dataset_Identification/DATASET_TYPE')
    if dataset_type not in DIMAP_V2_LEVELS:
        raise Exception("unsupported DATASET_TYPE '%s' in %s" % (dataset_type, name))
    spectral_processing = _text(root, 'Processing_Information/Product_Settings/SPECTRAL_PROCESSING')
    mode = DIMAP_V2_MODES.get((spectral_processing or '').split('-')[0])
    if mode is None:
        raise Exception("unsupported SPECTRAL_PROCESSING '%s' in %s" % (spectral_processing, name))

    strip_source = root.find('Dataset_Sources/Source_Identification/Strip_Source')
    if strip_source is None:
        raise Exception("no Strip_Source in %s" % name)
    mission = _text(strip_source, 'MISSION_INDEX')
    if _text(strip_source, 'MISSION') != 'SPOT' or mission not in ('6', '7'):
        raise Exception("not a SPOT-6 / 7 strip source in %s (MISSION %s, MISSION_INDEX %s)"
                        % (name, _text(strip_source, 'MISSION'), mission))

    located = root.findall('Geometric_Data/Use_Area/Located_Geometric_Values')
    times = sorted(normalise_utc(_text(l, 'TIME')) for l in located if _text(l, 'TIME'))
    if not times:
        raise Exception("no located TIME in %s" % name)
    center = next((l for l in located if _text(l, 'LOCATION_TYPE') == 'Center'), None)
    if center is None:
        raise Exception("no Center located geometric values in %s" % name)
    angles = {}
    for key, path in (('illuminationAzimuthAngle', 'Solar_Incidences/SUN_AZIMUTH'),
                      ('illuminationElevationAngle', 'Solar_Incidences/SUN_ELEVATION'),
                      ('acrossTrackIncidenceAngle', 'Acquisition_Angles/INCIDENCE_ANGLE_ACROSS_TRACK'),
                      ('alongTrackIncidenceAngle', 'Acquisition_Angles/INCIDENCE_ANGLE_ALONG_TRACK')):
        value = _float(_text(center, path))
        if value is not None:
            angles[key] = value

    spacing = root.find('Processing_Information/Product_Settings/Sampling_Settings/RESAMPLING_SPACING')
    resolution = _float(spacing.text) if spacing is not None else None
    if resolution is None or spacing.get('unit', 'm') != 'm':
        raise Exception("no RESAMPLING_SPACING in metres in %s" % name)

    production = normalise_utc(_text(root, 'Product_Information/Delivery_Identification/PRODUCTION_DATE'))
    if production is None:
        raise Exception("no PRODUCTION_DATE in %s" % name)

    level = DIMAP_V2_LEVELS[dataset_type]
    crs = None  # raw satellite frame (spec Table 17)
    if level != '1A':
        code = (_text(root, 'Coordinate_Reference_System/Projected_CRS/PROJECTED_CRS_CODE')
                or _text(root, 'Coordinate_Reference_System/Geodetic_CRS/GEODETIC_CRS_CODE'))
        crs = crs_uri(code)
        if crs is None:
            raise Exception("geo-referenced product without an EPSG CRS code: %s" % name)

    strip_name = None
    for component in root.findall('Dataset_Sources/Source_Identification/Component/COMPONENT_PATH'):
        href = component.get('href', '')
        if DIMAP_V2_STRIP.match(posixpath.basename(href)):
            strip_name = resolve_member(names, folder, href, "lineage strip")
    if strip_name is None or strip_name not in strips:
        raise Exception("can not find the lineage strip document of %s" % name)
    strip = ET.fromstring(strips[strip_name])
    ephemeris = 'Acquisition_Configuration/Platform_Configuration/Ephemeris_Configuration/'
    orbit_number = _text(strip, ephemeris + 'ACQUISITION_ORBIT_NUMBER')
    orbit_direction = (_text(strip, ephemeris + 'ACQUISITION_ORBIT_DIRECTION') or '').upper()
    if orbit_number is None or orbit_direction not in ('ASCENDING', 'DESCENDING'):
        raise Exception("invalid or missing orbit in %s" % strip_name)

    files = [resolve_member(names, folder, f.get('href'), "image")
             for f in root.findall('Raster_Data/Data_Access/Data_Files/Data_File/DATA_FILE_PATH')]
    if not files:
        raise Exception("no image file listed in %s" % name)
    measurement = ({"href": files[0], "type": media_type(files[0])} if len(files) == 1
                   else {"href": name, "type": media_type(name)})

    cloud = _float(_text(root, 'Dataset_Content/CLOUD_COVERAGE'))

    vertices = [(_float(_text(v, 'LON')), _float(_text(v, 'LAT')))
                for v in root.findall('Dataset_Content/Dataset_Extent/Vertex')]
    if any(lon is None or lat is None for lon, lat in vertices):
        raise Exception("invalid footprint vertex in %s" % name)

    return {
        'name': name,
        'strip': posixpath.basename(strip_name),
        'mission': int(mission),
        'mode': mode,
        'kind': KINDS[mode],
        'level': level,
        'processedLevel': _text(root, 'Processing_Information/Product_Settings/PROCESSING_LEVEL'),
        'begin': times[0],
        'end': times[-1],
        'angles': angles,
        'resolution': resolution,
        'productionDate': production,
        'orbitNumber': int(orbit_number),
        'orbitDirection': orbit_direction,
        'crs': crs,
        'cloudCover': cloud,
        'ring': footprint_ring(vertices, name),
        'measurement': measurement,
        'previews': [resolve_member(names, folder, _href(root, 'Dataset_Identification/DATASET_QL_PATH'),
                                    "quicklook")],
        'previewSuffix': '',
    }


# <MMM> of the package name: 2-digit alias + mission index (SP1 .. SP7)
PLATFORM_ALIAS = 'SP'

# overview made from an image: SPOT multispectral bands XS3, XS2, XS1
# (indexes in the image band order XS1, XS2, XS3[, SWIR]) as red, green, blue
OVERVIEW_RGB_BANDS = (2, 1, 0)


def _read_reduced(path, max_size=OVERVIEW_MAX_SIZE * 2):
    """GeoTIFF image as (rows, cols, bands), decimated so its long side is
    at most about max_size (the overview needs no more)."""
    import numpy as np
    import tifffile
    data = tifffile.imread(path)
    if data.ndim == 2:
        data = data[:, :, np.newaxis]
    elif data.ndim == 3 and data.shape[0] < data.shape[-1] and data.shape[0] <= 8:
        data = np.moveaxis(data, 0, -1)  # planar (bands, rows, cols)
    step = max(1, int(np.ceil(max(data.shape[:2]) / float(max_size))))
    return data[::step, ::step, :]


def _read_reduced_bil(path, layout, max_size=OVERVIEW_MAX_SIZE * 2):
    """8-bit band-interleaved-by-line image as (rows, cols, bands),
    decimated as _read_reduced."""
    import numpy as np
    rows, cols, bands = layout['rows'], layout['columns'], layout['bands']
    data = np.memmap(path, dtype=np.uint8, mode='r', shape=(rows, bands, cols))
    step = max(1, int(np.ceil(max(rows, cols) / float(max_size))))
    reduced = np.array(data[::step, :, ::step])  # a copy: the file is released
    del data
    return np.moveaxis(reduced, 1, -1)


def _stretch(band, valid):
    import numpy as np
    values = band[valid]
    out = np.zeros(band.shape, dtype=np.uint8)
    if values.size == 0:
        return out
    low, high = np.percentile(values, (2.0, 98.0))
    if high <= low:
        high = low + 1.0
    return (np.clip((band - low) / (high - low), 0, 1) * 255).astype(np.uint8)


def _overview_from_image(data):
    """Overview image of (rows, cols, bands) data: bands XS3, XS2, XS1 as
    red, green, blue (grey for a single band), 2-98 percentile stretch;
    no-data (zero) pixels are transparent."""
    import numpy as np
    from PIL import Image
    if data.shape[-1] == 1:
        planes = [data[:, :, 0].astype('float64')] * 3
    elif data.shape[-1] > max(OVERVIEW_RGB_BANDS):
        planes = [data[:, :, b].astype('float64') for b in OVERVIEW_RGB_BANDS]
    else:
        raise Exception("can not build an RGB overview from %d bands" % data.shape[-1])
    valid = np.any(np.dstack(planes) > 0, axis=-1)
    rgb = np.dstack([_stretch(p, valid) for p in planes])
    alpha = np.where(valid, 255, 0).astype(np.uint8)
    return Image.fromarray(np.dstack([rgb, alpha]))


def _joined(images):
    """Quicklooks of adjacent map tiles, west to east, side by side at the
    height of the first one."""
    from PIL import Image
    height = images[0].height
    scaled = [im if im.height == height else
              im.resize((max(1, round(im.width * height / im.height)), height))
              for im in images]
    joined = Image.new('RGB', (sum(im.width for im in scaled), height))
    x = 0
    for im in scaled:
        joined.paste(im.convert('RGB'), (x, 0))
        x += im.width
    return joined


class Product_Spot(Product_Directory):

    def __init__(self, path=None):
        Product_Directory.__init__(self, path)
        self.deliveryName = os.path.basename(self.path)
        self.components = []
        self.previewContent = {}
        # lineage source citation: <delivery ZIP name>/<metadata document>
        self.nativeFileName = None
        self.tmpSize = 0
        if self.debug != 0:
            print(" init class Product_Spot")

    def getMetadataInfo(self, index=0):
        pass

    # JSON-only mode: no eoSIP browse; writeQuicklooks writes the overviews
    def makeBrowses(self, processInfo):
        pass

    #
    # read the metadata documents of the delivery and keep its quicklooks
    # in memory; nothing is extracted to disk
    #
    def extractToPath(self, folder=None, dont_extract=False):
        if not os.path.exists(folder):
            raise Exception("destination folder does not exist: %s" % folder)
        self.EXTRACTED_PATH = folder
        with F.Delivery(self.path) as delivery:
            self.contentList = list(delivery.names)
            # measurements/ holds the delivery files (spec section 3)
            self.tmpSize = sum(delivery.sizes.values())
            self.components = self.readComponents(delivery)
            wanted = [p for c in self.components for p in c['previews']]
            self.previewContent = delivery.read(wanted) if wanted else {}
        print(" #### native delivery %s (%s): %d file(s), %d bytes, %d component(s)"
              % (self.deliveryName, delivery.kind, len(self.contentList), self.tmpSize,
                 len(self.components)))

    #
    # delivery format -> components: exactly one format must be recognised
    #
    def readComponents(self, delivery):
        names = delivery.sizes
        base = {n: posixpath.basename(n) for n in names}
        v2 = [n for n in names if DIMAP_V2_DOCUMENT.match(base[n])]
        strips = [n for n in names if DIMAP_V2_STRIP.match(base[n])]
        dims = [n for n in names if base[n].lower() == 'metadata.dim']
        xmls = [n for n in names if base[n].lower().endswith('.xml')
                and not base[n].lower().endswith('.aux.xml') and n not in v2 and n not in strips]
        docs = delivery.read(v2 + strips + dims + xmls)

        found = []
        if v2:
            found.append(lambda: read_dimap_v2(sorted((n, docs[n]) for n in v2),
                                               {n: docs[n] for n in strips}, names))
        take5 = [n for n in xmls if is_take5(docs[n])]
        if take5:
            if len(take5) != 1:
                raise Exception("%d Take5 metadata documents in %s" % (len(take5), self.deliveryName))
            found.append(lambda: [read_take5(take5[0], docs[take5[0]], names)])
        ortho = [n for n in xmls if base[n].lower() == 'metadata.xml'
                 and posixpath.join(posixpath.dirname(n), 'metadata.dim') in dims]
        if ortho:
            if len(ortho) != 1:
                raise Exception("%d orthoimage metadata.xml in %s" % (len(ortho), self.deliveryName))
            scene = posixpath.join(posixpath.dirname(ortho[0]), 'metadata.dim')
            found.append(lambda: [read_european_ortho(ortho[0], docs[ortho[0]], scene, docs[scene], names)])
        elif dims:
            profiles = {n: _text(ET.fromstring(docs[n]), 'Metadata_Id/METADATA_PROFILE') for n in dims}
            spotview = sorted(n for n in dims if profiles[n] == 'SPOTView')
            scenes = [n for n in dims if profiles[n] in SCENE_PROFILES]
            if spotview and scenes:
                raise Exception("SPOTView and SPOT Scene documents in %s" % self.deliveryName)
            if spotview:
                found.append(lambda: [read_spotview([(n, docs[n]) for n in spotview], names)])
            elif scenes:
                if len(scenes) != 1:
                    raise Exception("%d SPOT Scene documents in %s" % (len(scenes), self.deliveryName))
                found.append(lambda: [read_scene(scenes[0], docs[scenes[0]], names)])
        if len(found) != 1:
            raise Exception("%s is not a SPOT delivery of a supported format (%d formats recognised)"
                            % (self.deliveryName, len(found)))
        return found[0]()

    #
    #
    #
    def extractMetadata(self, met=None):
        if met is None:
            raise Exception("metadata is None")
        if not self.components:
            raise Exception("no metadata to be parsed")
        self.metadata = met
        first = self.components[0]
        self.nativeFileName = "%s/%s" % (self.deliveryName, first['name'])

        met.setMetadataPair(metadata.METADATA_PRODUCT_SIZE, self.tmpSize)
        met.addLocalAttribute("originalName", self.origName)

        # sensing times: the outer bounds of the components
        start = min(c['begin'] for c in self.components)
        stop = max(c['end'] for c in self.components)
        met.setMetadataPair(metadata.METADATA_START_DATE_TIME, start)
        met.setMetadataPair(metadata.METADATA_STOP_DATE_TIME, stop)
        met.setMetadataPair(metadata.METADATA_START_DATE, start.split('T')[0])
        met.setMetadataPair(metadata.METADATA_START_TIME, start.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_STOP_DATE, stop.split('T')[0])
        met.setMetadataPair(metadata.METADATA_STOP_TIME, stop.split('T')[1].rstrip('Z'))
        met.setMetadataPair(metadata.METADATA_TIME_POSITION, stop)

        # native processing date, and package creation date (spec Table 6): now
        met.setMetadataPair(metadata.METADATA_PROCESSING_TIME, first['productionDate'])
        created = normalise_utc(datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f'))
        met.setMetadataPair(CREATION_TIME, created)
        met.setMetadataPair(metadata.METADATA_DATASET_PRODUCTION_DATE, created)

        # platform (spec Tables 10, 11) and <MMM> of the package name
        mission = first['mission']
        platform, instrument = PLATFORMS[mission]
        met.setMetadataPair(metadata.METADATA_PLATFORM_2DIGITS_ALIAS, PLATFORM_ALIAS)
        met.setMetadataPair(metadata.METADATA_PLATFORM_ID, str(mission))
        met.setMetadataPair(metadata.METADATA_PLATFORM, platform)
        met.setMetadataPair(metadata.METADATA_INSTRUMENT, instrument)
        met.addLocalAttribute("platformShortName", platform)
        met.addLocalAttribute("instrumentShortName", instrument)

        self.buildTypeCode()

        if first['crs'] is not None:
            met.addLocalAttribute("referenceSystemIdentifier", first['crs'])
        # cloudCover: the first component's; for a stereo / tri-stereo
        # product the largest of its MS or pansharpened components
        cloud = first['cloudCover']
        if self.isStereo():
            clouds = [c['cloudCover'] for c in self.components
                      if c['kind'] in ('MS', STEREO_SINGLE_KIND) and c['cloudCover'] is not None]
            cloud = max(clouds) if clouds else None
        if cloud is not None:
            met.addLocalAttribute("cloudCover", cloud)

        components = []
        for c in self.components:
            operational_mode, wavelengths = spectral(c['mission'], c['mode'])
            components.append({
                "operationalMode": operational_mode,
                "wavelengths": wavelengths,
                "kind": c['kind'],
                "begin": c['begin'],
                "end": c['end'],
                "resolution": c['resolution'],
                "angles": c['angles'],
                "orbitNumber": c['orbitNumber'],
                "orbitDirection": c['orbitDirection'],
                "previewSuffix": c['previewSuffix'],
            })
        met.addLocalAttribute("components", components)
        met.addLocalAttribute("measurements", [c['measurement'] for c in self.components])

        # footprint: the first component's (the PAN one in a bundle); for a
        # stereo / tri-stereo product the convex hull of all strip footprints
        # (one Polygon, spec Table 6)
        ring = first['ring']
        if self.isStereo():
            ring = convex_hull_ring([p for c in self.components for p in c['ring']], self.deliveryName)
        met.addLocalAttribute("footprintRing", ring)
        met.setMetadataPair(metadata.METADATA_FOOTPRINT,
                            " ".join("%s %s" % (lat, lon) for lon, lat in ring))

    #
    # several strips: a stereo / tri-stereo product (spec Table 3)
    #
    def isStereo(self):
        return len({c.get('strip') for c in self.components}) > 1

    #
    # spec Tables 2 / 3: product type from mission, processing level and
    # kind (BDL for a P + MS bundle, STBDL for a stereo / tri-stereo
    # product); spec Table 18: processingLevel
    #
    def buildTypeCode(self):
        first = self.components[0]
        if self.isStereo():
            kind = 'STBDL'
        else:
            kind = 'BDL' if len(self.components) > 1 else first['kind']
        typecode = product_type(first['mission'], first['level'], kind)
        level = processing_level(typecode)
        if level != first['level']:
            raise Exception("product type %s is level %s, the native product level %s"
                            % (typecode, level, first['level']))
        self.metadata.setMetadataPair(metadata.METADATA_TYPECODE, typecode)
        self.metadata.setMetadataPair(metadata.METADATA_PROCESSING_LEVEL, level)
        self.metadata.setMetadataPair(PROCESSED_LEVEL_CODE, first['processedLevel'])
        self.metadata.setMetadataPair(metadata.METADATA_SENSOR_OPERATIONAL_MODE,
                                      ",".join(spectral(c['mission'], c['mode'])[0] for c in self.components))
        print("TYPECODE SET TO: %s (level %s)" % (typecode, level))

    #
    # write one overview PNG per component next to the manifest, named
    # <EO name><suffix>.PNG as the manifest previews hrefs (section 4): from
    # the quicklook (map tile quicklooks joined west to east), else from the
    # image
    #
    def writeQuicklooks(self, out_dir, eo_product_name):
        import io
        from PIL import Image
        written = []
        for c in self.components:
            dest = os.path.join(out_dir, "%s%s.PNG" % (eo_product_name, c['previewSuffix']))
            if c['previews']:
                images = [Image.open(io.BytesIO(self.previewContent[p])) for p in c['previews']]
                image = images[0] if len(images) == 1 else _joined(images)
            elif c.get('overviewImage'):
                image = _overview_from_image(self.readImage(c))
            else:
                raise Exception("no quicklook and no image for the overview of %s" % c['name'])
            image.thumbnail((OVERVIEW_MAX_SIZE, OVERVIEW_MAX_SIZE), Image.Resampling.LANCZOS)
            if image.mode not in ('1', 'L', 'LA', 'P', 'RGB', 'RGBA'):
                image = image.convert('RGB')
            image.save(dest, format="PNG")
            written.append(dest)
        return written

    def readImage(self, c):
        """Image of a component as reduced (rows, cols, bands) data, from a
        copy in the work folder."""
        with F.Delivery(self.path) as delivery:
            path = str(delivery.extract(c['overviewImage'], self.EXTRACTED_PATH))
        try:
            if c.get('overviewLayout'):
                return _read_reduced_bil(path, c['overviewLayout'])
            return _read_reduced(path)
        finally:
            os.remove(path)

    #
    #
    #
    def toString(self):
        res = "path:%s" % self.path
        return res

    #
    #
    #
    def dump(self):
        res = "path:%s" % self.path
        print(res)
