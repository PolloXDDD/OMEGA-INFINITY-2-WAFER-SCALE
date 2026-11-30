# Physical reference: IHP SG13G2

This is a small process-referenced routing experiment, not a wafer-scale mask or sign-off. The trillion-vertex architecture remains a mathematical target.

The default 2×2×2 primitive-cell sample contains 16 vertices, 15 CMOS cell instances and 20 grid edges. Each edge is assigned a separate Metal3 lane, joined to endpoint Metal2 columns by Via2. Via1 connects each non-source column to its assigned standard-cell A pin. Standard-cell VDD/VSS rails and the example digital chain are separate from AIN. The source has no direct grid ground connection.

The reference uses actual IHP SG13G2 standard cell names and pin-access coordinates from the public LEF. For the imported transistor layouts, supply the standard-cell GDS library from [IHP Open PDK](https://github.com/IHP-GmbH/IHP-Open-PDK). Layer mappings are based on the public sg13g2.map.

Run from the project root:

```sh
python physical_reference.py
python -m unittest -v
```

This produces runs/physical_reference/routing.json with integer-nanometer rectangles, cell placements and vias. With KLayout Python bindings and an installed PDK, the optional --cell-gds argument imports the actual library cells and requests an OASIS export.

## Limitations

The Python geometry tests passed locally (five tests including three architecture tests). The optional KLayout export was not executed because KLayout and the PDK GDS were unavailable in the runtime. No OASIS is claimed to have been produced. The check for distinct-net rectangle overlaps covers generated rectangles only, not internal standard-cell shapes, spacing, density, antenna or enclosure rules. Full DRC/LVS/PEX and electrical testing remain pending.

The reference uses a planar multilayer embedding of the diamond graph, not a literal three-dimensional equal-length diamond geometry. Edge lengths and impedances are not matched. The fixed demonstration circuit is not a reconfigurable SAT solver. There are no package pads, ESD, verified power distribution, defect tolerance or wafer-scale reticle stitches. The geometry is capped at 128 vertices; its area and routing cannot be extrapolated as a foundry-approved design. No proprietary 2 nm PDK is included.
