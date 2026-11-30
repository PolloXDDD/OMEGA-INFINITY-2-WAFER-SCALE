#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="${1:-$root/runs/hybrid-digital}"
mkdir -p "$out"
out="$(realpath "$out")"
kit="$out/all_free_pdks"
if [ ! -d "$kit/.git" ]; then
  git init "$kit"
fi
git -C "$kit" fetch --depth=1 https://github.com/BekiryY/all_free_pdks.git 23fda32cd909100b6684f6d2c246873ea10bfa06
git -C "$kit" checkout --detach FETCH_HEAD
cd "$kit"
python3 install_pdks.py --only gt2n
# Deliberately use the installer's own compatible ORFS and GT2N versions.
# This is the bounded RTL reference, NOT the trillion-gate analog layout.
for t in openroad yosys klayout; do command -v "$t"; done
bash scripts/rtl2gds.sh --pdk gt2n --top tt_um_polloxddd_omega_infinity_2 --clock clk --period 100 --util 5 --set 'DIE_AREA=0 0 60 60' --set 'CORE_AREA=5.04 5.04 54.96 54.96' --set 'CORE_UTILIZATION=' --set 'MAX_ROUTING_LAYER=M6' --out "$out/config" "$root/src/project.v" "$root/src/omega_sat_reference.v"
source env.sh
gds="$ORFS_FLOW/results/gt2n/tt_um_polloxddd_omega_infinity_2/base/6_final.gds"
test -s "$gds"
cp "$gds" "$out/GT2N_DIGITAL_REFERENCE_ONLY.gds"
# Run the supplied ORFS DRC target separately. Failure is not waived.
cd "$ORFS_FLOW"
make DESIGN_CONFIG="$out/config/config.mk" drc
