# SPOT test fixtures

`synthetic_spot/` holds eleven SYNTHETIC delivery ZIPs (SPOT-1, -4, -5, -6
and -7), written by `make_synthetic_spot.py` (re-runnable, needs Pillow,
numpy and tifffile; fixed archive timestamps, so a re-run gives the same
bytes). The converter entry is the delivery ZIP, so the fixtures are ZIPs
named and laid out as real deliveries; this also keeps the long DIMAP v2
paths out of the Windows 260-character path limit.

Each metadata document holds the elements the converter reads and their
parents, at the element paths of the real documents. Quicklooks are 16x12
JPEGs of one colour each, so a test sees which one was used. Images the
converter never reads are placeholder bytes; the images it builds an
overview from are small real images (8x6 pixels, 4 bands).

| delivery ZIP | format, layout | proves |
|---|---|---|
| `SP1_OPER_HRV__P__1A_20050411T111120_…_0260.ZIP` | SPOT Scene 1A, `scene01/` flat in the ZIP | `L1APRI_PAN`; nominal resolution 10 m; INCIDENCE_ANGLE as across-track incidence; REVOLUTION_NUMBER as orbit number; no orbit direction, CRS or cloud cover (left out); green quicklook |
| `SP4_OPER_HRI__I__2A_20110905T073240_…_0366.ZIP` | SPOT Scene 2A in an inner ZIP without extension | inner ZIP unwrapped; `L2APRO_MS_` (MS4B); XDIM resolution; `epsg:32737` as the EPSG URI; clockwise frame turned counter-clockwise |
| `SP5_OPER_HRG__J__1A_20150915T152127_…_0317.ZIP` | SPOT Scene 1A, `SCENE01/` upper case, flat | `L1APRI_MS_`; the same scene as the next delivery: same package name, the registry counter keeps them apart |
| `SP5_OPER_HRG_XS__1A_20150915T152132_N16-467_W091-382_7071.ZIP` | the same SPOT Scene at its Take5 path in a `.tar.gz` | inner TAR unwrapped; same package name as the previous delivery, other counter |
| `SP5_OPER_HRG__PS_1A_20140723T034245_…_0925.ZIP` | SPOTView, two map tiles of one scene | `L3_ORT_PSH` (M+I); footprint from the scene Source_Frame; measurements link the westernmost tile METADATA.DIM; quicklooks joined west to east (yellow, cyan) |
| `SP4_OPER_HRI_XS__1C_20130619T171741_N33-006_W112-097_2001.ZIP` | Take5 N1_TUILE in a `.tgz` | `L1CORT_MS_`; UTM12N as EPSG:32612; sun elevation 90 - THETA_S; no quicklook: overview from the 4-band TIFF |
| `SP5_OPER_HRG_XS__2A_20150915T120624_S10-895_W045-544_2001.ZIP` | Take5 N2A in a `.tar.gz` | `L2APRO_MS_`; two images (ENV, PENTE): measurements link the XML; two quicklooks: the PENTE one (magenta) is used, not the Mosaic one (red) |
| `SP5_OPER_HRG__X__2O_20071007T111702_N61-395_E011-287_7021.ZIP` | European orthoimage: `metadata.xml`, `metadata.dim`, `imagery.bil` | `L3_ORT_MS_`; PROJECTION European as EPSG:3035; time, angles, orbit from the source scene; XCELLRES resolution; overview from the BIL image |
| `SP6_OPER_NAO_P___1A_20170823T094500_N54-555_E009-952_0001.ZIP` | DIMAP v2, one P image | `L1APRI_PAN`; times from the located TIME values; center angles incl. along / across-track incidence; orbit number and direction from STRIP_DS; JP2 as application/octet-stream |
| `SP7_OPER_NAO_P_S_3__20220725T030000_N08-726_E104-910_0001.ZIP` | DIMAP v2 bundle, P + MS of one strip, ORTHO | `L3_ORT_BDL`; PAN first; previews `_PAN` / `_MS`; MS image in two tiles: measurements link its DIM; PROJECTED_CRS_CODE URN as EPSG URI; cloud cover of the PAN component |
| `SP6_OPER_NAO_P_S_1A_20211218T041900_N27-908_E090-134_0001.ZIP` | DIMAP v2 tri-stereo bundle, volumes A / B / C, SENSOR | `L1ASTERBDL`; strips by acquisition time, PAN first in each; previews `_1_PAN` … `_3_MS`; footprint the convex hull of the strips; cloud cover the largest MS value (2.0; the PAN values are larger); lineage the volume A P document |

The tests also derive variants by editing copies: a stereo delivery of two
PROJECTED strips (`L2_STERBDL`), the tri-stereo and the two PROJECTED strips
as pansharpened images (`L1ASTERBDL` / `L2_STERBDL`, previews `_<n>`), and
failing deliveries (stereo mixing pansharpened and P + MS strips, stereo of
single PAN images, strips of different areas, four strips, strips of different
levels or CRS, unknown METADATA_PROFILE or SENSOR_CODE, no recognised
format, SPOTView and SPOT Scene documents together).

Real-product provenance: the delivery names, file layouts, wrappers and
element paths are those of the real deliveries of each format (SPOT-1 to 3
Scene 1A / 1B / 2A, SPOT-4 Scene in an inner ZIP, SPOT-5 Scene and its
Take5 copy in a `.tar.gz`, SPOT-4 / 5 SPOTView, SPOT-4 / 5 Take5 N1_TUILE
and N2A, SPOT-4 / 5 European orthoimage, SPOT-6 / 7 DIMAP v2 single,
bundle and tri-stereo), reduced to the elements the converter reads and
their parents. All values are synthetic; no real data is committed.
