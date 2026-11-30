# OMEGA open hybrid kit

This combines the original research wafer generator with an independently pinned all_free_pdks/ORFS/LibreLane tool stack and the verified Tiny Tapeout IHP reference. No mixing of process geometries: the custom wafer uses GT2N 5bc689f, the digital PnR integration uses the all_free_pdks GT2N fe179cb revision, and the IHP reference is a separate design. Do not insert the digital GDS into the wafer until a common process revision, interfaces and physical constraints have been validated.

- `hybrid/lock.json` records exact upstream pins and the stage 7 artifact.
- `hybrid/field_plan.py` verifies the actual stage 7 OASIS checksum, counts hierarchy and nominally partitions 201.6 x 180 mm into exposure-sized blocks aligned to macro boundaries. It counts intended and present cross-field branches exactly. Output field plan is NOT mask data, does not implement overlay, alignment marks, exposure overlaps, scribe removal or actual stitching.
- `hybrid/run_digital.sh` uses the upstream installer and Nix LibreLane tool environment to implement the bounded SAT reference in GT2N with ORFS. It runs the provided DRC target; results are not known before execution. Existing upstream DRC coverage is incomplete. Independent checks are not foundry signoff.
- Run the official Tiny Tapeout workflow for the independent IHP 2x2 prototype; GDS, precheck and gate-level test succeeded on run 46497266865, viewer failed because Pages is disabled.
- No production foundry kit exists in this repository. The nominal field envelope 26x33 mm is an engineering assumption, not a foundry authorization. No manufacturing submission or reservation.

Local digital use (Linux/WSL2 with Nix): `nix develop github:librelane/librelane/3.0.6 --command bash hybrid/run_digital.sh`.

Sources: https://github.com/BekiryY/all_free_pdks/tree/23fda32cd909100b6684f6d2c246873ea10bfa06 ; https://github.com/azadnaeemi/GT2N ; https://github.com/wafer-space/reticle-stitcher (MPW reticle assembly, not wafer stitching).