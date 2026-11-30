# Run 1 corrective changes

The original artifact reports 10 M2.b markers and 9 global density markers. This change narrows the reference analog M2 columns and uses the asymmetric V1 M2 landing enclosure. The local rectangle regression measures a minimum 240 nm distinct-net spacing versus 210 nm required by M2.b. This is not a full DRC measurement.

The original extracted top-level netlist includes all 50 expected transistors, but has extra named ports from standard-cell metadata. The IHP LVS rule deck reads Metal text from datatype 25, not 2. The generator now suppresses imported internal metal pin/text annotations and emits explicit top-level pin polygons (2) and labels (25), retaining drawing geometries. Strict LVS is still required; this is an attempted correction rather than a verified pass.

The workflow also attempts the official IHP sealring and filler scripts on a 300 x 220 µm reference outline. The outline and offset are provisional engineering choices for the small test layout. Raw files and filled outputs are retained. If fill succeeds, full DRC, strict LVS and RC extraction run on the filled GDS. If it fails, raw verification still runs and the fill failure remains visible. No density checks are disabled, and no direct connection of AIN to GND is introduced.

The viewer continues to show the raw reference layout because it supports only simple GDS references. The filled file can be inspected in KLayout. No wafer-scale or fabrication qualification is claimed.

Six local Python tests passed; official DRC/LVS/PEX on the changed files remains pending CI.
