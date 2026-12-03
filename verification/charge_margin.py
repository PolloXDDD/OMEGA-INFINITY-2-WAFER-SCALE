"""Calibrate a differential threshold at TT only and test held-out PVT/skew."""
import json
import sys
from pathlib import Path

report=json.loads(Path(sys.argv[1]).read_text())
fine=[r for r in report["cases"] if r["step_ps"]==0.5]
cal=[r for r in fine if r["corner"]=="tt" and r["skew"]==0]
hold=[r for r in fine if r not in cal]
assert len(cal)==4 and len(hold)==20
low=max(r["diff_V"] for r in cal if r["SAT"])
high=min(r["diff_V"] for r in cal if not r["SAT"])
threshold=(low+high)/2
errors=[]
for row in fine:
    v=row["diff_V"]
    predicted=v<=threshold
    item=dict(corner=row["corner"],skew=row["skew"],signs=row["signs"],
              v=v,truth=row["SAT"],fixed_pass=row["predicted_SAT"]==row["SAT"],
              calibrated_pass=predicted==row["SAT"])
    if row in hold and not item["calibrated_pass"]:
        errors.append(item)
    print("MEASURE",json.dumps(item))
print("CALIBRATION",json.dumps(dict(threshold_V=threshold,nominal_gap_V=high-low,
    held_out=len(hold),held_out_errors=len(errors),raw_fixed_errors=len(report["counterexamples"]),
    max_sat_V=report["max_sat_V"],min_unsat_V=report["min_unsat_V"],
    max_refinement_error_V=report["max_refinement_error_V"])))
