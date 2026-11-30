# OMEGA INFINITY 2 — Architecture specification

## Agreed design
- Single continuous wafer-scale device, not separate modules.
- Physical BEOL network intended to use a diamond lattice, with four neighbors at interior vertices. The original cubic six-neighbor lattice was replaced by diamond in the compact architecture discussion.
- FEOL CMOS circuit separate from BEOL graph. Every vertex except one is assigned exactly one CMOS gate, with its connection to a gate input.
- One near-central analog input AIN; no direct grid-to-ground connection. CMOS retains VDD and VSS, shared reference with the stimulus.
- No additional processor, open-drain return network, or time multiplexing.
- Gate types and assignments are not fixed by the architecture. The example uses a deterministic mix of NOT, NAND2, NOR2 with an illustrative wiring chain, not a universal programmable SAT circuit.

## Graph
Two sublattices A and B in a finite primitive-cell box. Each A(x,y,z) connects to B(x,y,z), B(x-1,y,z), B(x,y-1,z), B(x,y,z-1) when present. Target box is 5000 x 10000 x 10000 primitive cells, giving 1,000,000,000,000 vertices, 999,999,999,999 CMOS attachment positions and 1,999,800,000,000 undirected edges. This is a symbolic count, not fabricated or routed hardware.

## Run
python omega_architecture.py
python -m unittest -v

The generator outputs target.json, sample.json and sample.svg in runs/architecture. The default sample has 16 vertices and 15 gate attachments; explicit graph export is capped to avoid allocating a trillion records. SVG is a conceptual projection only; line crossings do not imply connections.

## Remaining manufacturing blockers
The PDK, transistor cell layout, pin assignment for a real Circuit-SAT instance, physical mapping to BEOL layers/vias, cross-reticle routing, analog stimulus specification and parasitic extraction have not been provided. Neither this graph nor the floorplan is GDS/OASIS mask data. No foundry qualification or SAT correctness claim is made. The grid's electrical dynamics are a research hypothesis.
