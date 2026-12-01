# Research framework integration

Based on "Investigación avanzada: el stack open source exacto para OMEGA INFINITY 2" (1 Dec 2026). All existing wafer files remain unchanged. Stage 8 run 46511498023 verified 1,252,494,140,000 of 1,997,479,500,000 intended graph branches (62.703729%). This is hierarchy count and bounded extraction, not whole-wafer signoff.

## Executable adapters

- SiliconCompiler 0.39.1 + LambdaPDK 0.2.24, targets GT2N and ICsprout55, actual existing bounded SAT RTL, Docker scheduler. This replaces the attempted Nix environment for these experiments (Nix failed at a yosys-slang fixed-output hash mismatch). The two targets do not share layout data, and neither is the trillion-gate netlist.
- OpenILT and K-Litho: read back the stage 8 OASIS hash, extract one bounded M4 window at the first nominal field seam, export GDS, 1024x1024 PNG, float binary. Run independent benchmark optical engines. Pixel mapping is only a numerical adapter; the upstream optical models are not calibrated to GT2N. Do not treat outputs as fabrication masks or compare nominal optical results as process signoff.
- iEDA: generate a two-cell GT2N LEF/DEF interchange coupon and request readback with the official release container. This does not yet route a macro or compare detailed routing. Container tag is mutable; record the resolved image digest. Upstream source commit is pinned separately, not proof the container was built from that commit.
- PKP3, 2D-customized-PDK and ICS55: inventory exact repository trees and file views. PKP3 needs commercial tools for parts of its reference flow and its Calibre decks require separate access; MoS2 reference flow needs Cadence, Calibre and Quantus. No automatic PDK conversion or technology merging.

## Run locally
With Python 3.12 and Docker on Linux: `python -m pip install siliconcompiler==0.39.1 lambdapdk==0.2.24`, then `python frameworks/sc_flow.py --pdk gt2n --out runs/sc-gt2n` or `--pdk icsprout55`. Configure-only is available. The workflow attempts all adapters independently and uploads outputs or failure evidence.

No full-wafer routing completion, foundry-qualified stitching or order is claimed. Neither GT2N nor PKP3 is a production foundry PDK. Physical prototype submission requires the normal foundry review. All optical tests are uncalibrated software experiments.