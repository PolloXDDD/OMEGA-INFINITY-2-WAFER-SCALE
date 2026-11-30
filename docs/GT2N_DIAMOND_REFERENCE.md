# GT2N diamond routing reference

A bounded 2x2x2 primitive-cell graph (16 vertices, 15 gates, 20 edges). Actual GT2N standard-cell GDS, official layer numbers and default via rectangles parsed from the pinned technology LEF. M1 ports, M2 access pads, M3 vertical and M4 horizontal tracks. Separate backside BPR/BM1/BM2/BM3 supply routes with BV0/BV1/BV2. The gate chain is illustrative, not a programmable SAT solver. The AIN net is independent of VDD/VSS. The layout uses generous experimental spacing, a staggered 4x4 placement and distinct routing tracks, not the full-wafer 207 nm placement pitch.

The geometric audit uses union-find over touching same-layer rectangles and via contacts, with LEF pin rectangles; it rejects modeled opens and shorts and checks edge intent. This is not extraction from actual transistor-level GDS; neither DRC nor LVS nor PEX nor equal edge impedances have been verified. Because AIN is a connected net, conventional LVS alone cannot verify individual path topology or impedance.

The separate wafer workflow generates the billion-scale placement, not the routes. A physical full-wafer router and backside power grid at target pitch, reticle stitching, programmable circuit netlist and IC Validator verification are still missing. No fabricated processor is claimed. The new workflow must execute before results are claimed.
