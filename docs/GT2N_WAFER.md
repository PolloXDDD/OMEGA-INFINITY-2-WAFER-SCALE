# GT2N wafer placement

Primary advanced-node placement experiment. GT2N is a predictive research PDK, not an authorized commercial 2 nm process. Source: https://github.com/azadnaeemi/GT2N at 5bc689fd70e4f2d7abf3952e17f308072bc2b0f6. Original BSD license is included in artifacts.

The generator imports the actual SVT W13 INV/NAND2/NOR2 standard-cell GDS from the pinned library and uses one million columns by one million rows at 207 nm pitch, preserving the existing 207 mm square and the original projected AIN site. Three block phase variants preserve the repeating column assignment. It checks actual cell bounding boxes (including supply overhangs) before placement and stops if they do not fit. It reloads the OASIS and verifies all instance counts and the sole AIN location recursively without flattening. One trillion minus one is the intended count; success depends on the new CI result.

The chosen pitch is provisional and is not a routing-track or DRC qualification. No diamond BEOL connections, digital netlist, power distribution or reticle stitching are generated. No IC Validator license or sign-off is available. The existing IHP verification and abstract architecture workflows remain unchanged. The GT2N preview shows 36 real PDK cells and schematic vertical layer order; it does not visualize every polygon of the entire wafer. Use wafer-explorer.html for the architectural navigation and KLayout with shallow hierarchy depth for the actual OASIS. Never flatten the wafer. The official Tiny Tapeout viewer does not have a verified GT2N layer stack.

Run the GT2N full wafer CMOS placement workflow. The workflow publishes actual GDS preview, OASIS, audit, license and viewer. No claim of fabrication, functioning SAT solver, or successful sign-off.
