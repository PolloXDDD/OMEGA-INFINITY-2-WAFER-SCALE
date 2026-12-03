# OMEGA INFINITY 2 — Wafer-scale

Experimental floorplanning scaffold for a single wafer-scale device, not a foundry-qualified chip or a demonstrated SAT solver.

## Run

```sh
python wafer_floorplan.py
python -m unittest -v
```

Outputs: `runs/wafer/floorplan.json` and `floorplan.svg`. Default: 300 mm wafer, 3 mm illustrative edge exclusion, 207 mm square, 56 rectangular exposure-field placeholders (8 × 7). Fields are geometric only; no electrical stitching or manufacturing layers are generated.

## Upstream

Source files from [wafer-space/reticle-stitcher](https://github.com/wafer-space/reticle-stitcher/tree/80cd068ccd97175210394070fefeb0d94a15f1dc), Apache-2.0, are preserved under `upstream/`. Large binary examples and document files are available from the upstream archive; they are not required to run the new floorplanner. Original GF180 scripts are unchanged and not applicable to advanced foundry processes. Upstream workflows are archived inside the subdirectory and are not active.

## Status

The geometry is parametrizable. Actual CMOS and BEOL layouts, foundry-specific stitching rules, PDK, DRC/LVS/PEX, and sign-off are not included. Do not submit these outputs as mask data. The intended architecture is an experimental analog/digital research concept; its computational claims remain unverified.

## CMOS / BEOL architecture

See [architecture specification](docs/ARCHITECTURE.md). Run `python omega_architecture.py` to generate the symbolic target and a small explicit graph with CMOS input attachments and a conceptual SVG. This adds connectivity intent, not process-qualified physical routing.

## Physical reference (IHP SG13G2)

See [physical reference](docs/PHYSICAL_REFERENCE.md). `python physical_reference.py` generates sample placement, metal rectangles and vias. The optional OASIS exporter requires KLayout and the actual PDK standard-cell GDS; it is not validated for fabrication.

## Full wafer architectural explorer

Open [wafer-explorer.html](wafer-explorer.html) locally; see [limitations](docs/WAFER_EXPLORER.md). This is a symbolic position map, not mask data.

## Abstract full wafer OASIS

Run the **Full wafer OASIS architecture** workflow. See [scope and layer definitions](docs/WAFER_OASIS.md). This is an architectural marker database, not production mask data.

## Real IHP full-wafer placement experiment

See [scope and instructions](docs/IHP_WAFER_PLACEMENT.md). The **IHP full wafer CMOS placement** workflow generates an unrouted hierarchical OASIS of real PDK standard cells. It does not implement the complete electrical network.

## GT2N 2 nm full-wafer placement

The advanced-node experiment uses the pinned GT2N predictive PDK. Run **GT2N full wafer CMOS placement** in Actions; see [scope and instructions](docs/GT2N_WAFER.md). Actual standard-cell placement only; no routed circuit or fabrication sign-off.

## GT2N diamond routing reference

See [bounded routed reference](docs/GT2N_DIAMOND_REFERENCE.md); run **GT2N routed diamond reference** in Actions.

## Alternative low-congestion diamond slab

See [experimental slab projection](docs/DIAMOND_SLAB.md). The original graph remains unchanged; this separate option changes the graph aspect ratio while retaining a trillion vertices. No full physical routing claim.

## Physical global metal stage 1

See [physical track hierarchy and limitations](docs/GT2N_GLOBAL_METAL_STAGE1.md). Runs the real GT2N metal geometry experiment for the slab, with open interblock terminals.

## Stage 2 power / terminal access experiment

See [scope and verification](docs/GT2N_STAGE2.md). Alternate mirrored placement, hierarchical backside supply, and bounded frontside access search. Not sign-off.

## Stage 3 multilayer maze routing

See [bounded A-star routing experiment](docs/GT2N_STAGE3.md). No full-wafer routing or signoff claim.

## Stage 4 local routing DRC gate

See [low-metal alternative and rule subset](docs/GT2N_STAGE4.md). The original architecture remains available; local wafer deployment is conditional, full routing/signoff is not claimed.

## Stage 5 connected wafer subgraph

See [scope](docs/GT2N_STAGE5.md). Conditional physical replication of a connected subset of intermacro edges, not the complete diamond.

## Stage 6 dense seam routing

See [dense seam routing scope](docs/GT2N_STAGE6.md). Conditional deployment of additional distinct diamond edges on the unchanged stage-5 slab.

## Completion reference and exact branch ledger

See [scope](docs/COMPLETION_REFERENCE.md). Nominal resistance budget and independent bounded Boolean SAT RTL; not a finished wafer netlist or signoff.

## Stage 7 adaptive low-metal expansion

See [stage 7](docs/GT2N_STAGE7.md). Candidate groups are tested jointly, with greedy fallback and a final independent DRC subset gate. The production design remains incomplete.

## Tiny Tapeout IHP fabrication reference

Root-level official [TT IHP template](https://github.com/TinyTapeout/ttihp-verilog-template/tree/1b6c4c79c9f29510ba8bfe4a61c7dfcc9f202063), configured for `ihp-sg13g2`, 2x2 tiles and an independently testable four-variable SAT demonstrator. See [pin protocol](docs/info.md). The wafer-scale GT2N research design remains separate; neither is claimed fabrication ready until the respective verification and acceptance criteria are met.

## OMEGA open hybrid kit

[Reproducible open EDA integration and nominal exposure field audit](docs/HYBRID_OPEN_KIT.md). Distinct technology revisions remain isolated; no fabrication claim.

## Stage 8 reticle-interface research

[Research overlap model, vertical expansion and fabrication requirements](docs/STITCH_RESEARCH.md). No production mask claim.

## Open framework integration

[SiliconCompiler/LambdaPDK, iEDA and optical research adapters](docs/OPEN_FRAMEWORKS.md). Independent technology targets and bounded experiments; no fabrication signoff.

## Stage 9 automatic periodic routing

[Periodic missing-edge search, multi-metal access and verification](docs/GT2N_STAGE9.md). Conditional deployment only.

## Stage 10 adaptive reroute

[Interstitial M3 routes, multi-start rip-up and production readiness report](docs/GT2N_STAGE10.md). No production release.

## Stage 11 backside mesh and electrical audit

[Backside power alternative and ideal-network boundary-condition tests](docs/GT2N_STAGE11.md). Separate conditional research artifact, not production-ready.

## Stage 12 digital access and transient characterization

[Bounded Y/B physical access and normalized RC experiment](docs/GT2N_STAGE12.md). Full functional netlist remains undefined.

## Stage 13 multilayer signal access

[Extend the verified bounded digital coupon](docs/GT2N_STAGE13.md). Not a full wafer netlist or signoff.

## Stage 14 wafer hierarchy and nominal field audit

[Independent hierarchy count and field cross-section verification](docs/GT2N_STAGE14.md). No production mask release.

## Integrated routing and power research baseline

[Stage 10 + Stage 11 integration](docs/INTEGRATED_WAFER.md). Conditional research OASIS only.

## Seam geometry reconciliation

[Compare actual field strips with phase-matched templates](docs/SEAM_GEOMETRY.md), independently of logical edge counting. No fabrication release.

## Stage 15 asymmetric terminal routing

[Independent terminal offsets on the integrated wafer](docs/GT2N_STAGE15.md). Conditional improvement, not manufacturing signoff.

## Electrical closure feasibility

[Weighted nominal resistance ledger and common-A functional audit](docs/ELECTRICAL_CLOSURE.md). Not extracted impedance or manufacturing signoff.

## DC matching options

[Nominal bounded wire-width optimization](docs/DC_MATCHING_OPTIONS.md). No physical changes or signoff.

## Stage 16 upper interstitial routing

[Two independent M4 terminal jogs and upper vertical trunks](docs/GT2N_STAGE16.md). Conditional research geometry only.

## Stage-15 capacity and resistance update

[Physical seam capacity diagnostic and refreshed nominal resistance](docs/STAGE15_CAPACITY.md). Not a complete router or signoff.

## Stage 17 horizontal M10 access

[Displaced terminal via stacks on stage 15](docs/GT2N_STAGE17.md). Independent research candidate.

## Original diamond closure results, 3 December 2026

* [Exact original-placement cut certificate and assumptions](docs/ORIGINAL_DIAMOND_FEASIBILITY.md). The explorer placement requires 9,950,000,000 distinct crossings at the central cut; the pinned M0–RDL full-wafer width budget is at most 165,575,964 under the stated wire model. The graph-preserving 100 × 100 macro alternative requires 51,999,900 horizontal and 50,010,000 vertical crossings at its respective worst cuts, versus 29,826,348 and 27,297,374 preferred-direction tracks over the 207 mm placement. [CI results](https://github.com/PolloXDDD/OMEGA-INFINITY-2-WAFER-SCALE/actions/runs/47156268583).
* [Two-clause functional discriminator](docs/ORIGINAL_SAT_DISCRIMINATOR.md). For two independent sign pins, the required SAT table is 1001; none of the six reachable single-output Boolean functions under the exogenous-A model has that table. Analog instance encoding and feedback remain open.
* [IHP SG13G2 bounded physical verification](https://github.com/PolloXDDD/OMEGA-INFINITY-2-WAFER-SCALE/actions/runs/47155890750). Enlarging the separate 15-cell reference coupon seal to 1 mm square brought all nine previously failing density checks within limits. DRC marker count zero; LVS netlists match; Magic RC extraction produced a SPICE artifact. Full wafer routing, impedance, power, thermal, defects and foundry signoff are open.
