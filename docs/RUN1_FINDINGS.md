# Run 1 findings

[Run 46476387295](https://github.com/PolloXDDD/OMEGA-INFINITY-2-WAFER-SCALE/actions/runs/46476387295) generated GDS, OASIS, CDL and a Magic RC SPICE file. DRC and LVS failed.

The DRC report contains 19 items: 10 M2.b spacing/notch violations (0.21 µm minimum) and nine global density violations (AFil.g, GFil.g, M1.j through M5.j, TM1.c, TM2.c). The extracted LVS top-level ports include A, B|Y and Y variants, rather than the intended AIN and Y_OUT names. The actual connectivity must be reconciled; matching labels alone would not prove correct LVS.

The new viewer reads the generated GDS boundaries and translation-only references. It provides a standalone HTML layer viewer; no text labels or DRC marker overlays. It is limited to supported GDS elements and fails on unsupported ones. It is generated even when DRC or LVS fails. This change does not remove violations or waive checks.

Open layout-viewer.html from the workflow artifact. No claim of manufacturing qualification.
