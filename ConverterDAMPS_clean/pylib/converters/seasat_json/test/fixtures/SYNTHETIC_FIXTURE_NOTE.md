# Seasat synthetic fixture

`synthetic_se1/SE1_OPER_SEA_GEC_1P_19780902T075937/` is a SYNTHETIC copy of
the ESA archive package
`SE1_OPER_SEA_GEC_1P_19780902T075937_19780902T075951_000963_0234_1056_B40A`
(Seasat GEC Level 1, orbit 963, ascending, UTM 30N GeoTIFF, 0.23 GB).

- `<P>.MD.XML`, `.QR.XML`, `.BI.XML`, `.SI.XML`: copied from the reference
  package as they are.
- `<P>.BI.PNG` and `<P>.TAR`: rewritten by `make_synthetic_se1.py`, a small
  grey PNG and a TAR holding a 16 x 16 GeoTIFF `<P>.GTIF` with the GeoKeys of
  the reference product (ProjectedCSTypeGeoKey 32630).
- <P> is shortened to keep the fixture paths under 260 characters.

The reference package was converted end to end with `run_mission.py seasat`;
its manifest is `TDS/template/SE1-template.json`.
