# Automated physical reference verification

This workflow verifies the **16-vertex / 15-cell IHP SG13G2 reference**, not the trillion-vertex target. It does not certify a commercial tape-out.

- Builds GDS and OASIS from the actual PDK standard-cell library and generates a reference CDL based on the graph's intended digital connections. This is an independent connectivity reference, not a netlist extracted from the layout.
- Runs the official IHP KLayout DRC deck and checks actual report databases for markers.
- Runs the official IHP KLayout LVS deck against the CDL and requires positive evidence of matching netlists.
- Attempts Magic parasitic RC extraction using the IIC-OSIC-TOOLS SAK wrapper.
- Uploads logs, databases, layouts and netlists even when verification fails. No step is configured to silently ignore a failure.
- Uses the documented IIC-OSIC-TOOLS container with its included PDK; records available version information. The latest tag is mutable, so record the image/PDK revision before relying on reproducibility.

Start at the repository Actions tab, select Physical reference verification, and choose Run workflow. Pushes to main also trigger it. The project is still experimental: pin purposes, routing geometry, well contacts, antenna/density rules and the suitability of the sample's analog connectivity must be assessed by actual reports. A clean sample, if achieved, does not validate the wafer-scale target or SAT solving hypothesis.

Official references: https://github.com/IHP-GmbH/IHP-Open-PDK ; https://github.com/iic-jku/ihp-sg13g2-ams-chip-template .
