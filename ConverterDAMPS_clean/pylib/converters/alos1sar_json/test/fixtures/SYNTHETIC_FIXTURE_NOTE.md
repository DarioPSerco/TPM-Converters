# ALOS-1 PALSAR synthetic fixture

`synthetic_al1sar/AL1_OESA_FBD_RAW_0P_20060502T155150/` is a SYNTHETIC copy of
the ESA archive package
`AL1_OESA_FBD_RAW_0P_20060502T155150_20060502T155206_001438_0475_1970_0002`
(PALSAR FBD Level 0 scene, orbit 1438, path 475, frame 1970, HH + HV, 0.35 GB).

- `<P>.MD.XML` and `<P>.SI.XML`: copied from the reference package as they
  are (the identifier inside still names the full product).
- `<P>.BI.PNG` and `<P>.CEOS/` (VOL, LED, IMG-HH, IMG-HV, TRL): rewritten by
  `make_synthetic_al1sar.py`, a small grey PNG and a few bytes of filler.
- <P> is shortened to keep the fixture paths under 260 characters.

The reference package was converted end to end with
`run_mission.py alos1sar`; its manifest is `TDS/template/AL1SAR-template.json`.
