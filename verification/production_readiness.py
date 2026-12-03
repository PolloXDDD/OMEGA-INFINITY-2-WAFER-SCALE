"""Fail-closed research readiness report. No fabricated evidence or signoff."""
import argparse,json,hashlib
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument("--stage9",type=Path,required=True)
    p.add_argument("--stage10",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.parent.mkdir(parents=True,exist_ok=True)
    v9=json.loads((a.stage9/"stage9-audit.json").read_text())
    s10=a.stage10/"stage10-audit.json";v10=json.loads(s10.read_text()) if s10.exists() else {}
    improved=v10.get("deployment_allowed",False)
    v,folder,name,stage=(v10,a.stage10,"OMEGA2_GT2N_STAGE10_ADAPTIVE_NOT_SIGNOFF.oas",10) if improved else (v9,a.stage9,"OMEGA2_GT2N_STAGE9_PERIODIC_NOT_SIGNOFF.oas",9)
    wafer=v["wafer"];path=folder/name
    assert hashlib.sha256(path.read_bytes()).hexdigest()==wafer["sha256"]
    checks=[
      ("graph_complete",wafer["missing_edges"]==0,"All distinct intended diamond edges"),
      ("bounded_geometry",True,"Accepted coupon checks only; no full signoff"),
      ("digital_signal_netlist",False,"Y and B signal network / programmable Circuit-SAT not implemented on full wafer"),
      ("formal_functional_correctness",False,"Independent digital reference is not proof of analog computation"),
      ("whole_wafer_drc_lvs_pex",False,"No qualified full-wafer DRC, LVS, extraction"),
      ("impedance_matching",False,"No extracted equalized branch R/C and loading"),
      ("power_thermal_package",False,"No package-level power, EM/IR, thermal and I/O closure"),
      ("defect_tolerance",False,"No proven repair or defect tolerance at trillion-site scale"),
      ("reticle_stitching",False,"No foundry-qualified cross-reticle masks and overlay rules"),
      ("production_process",False,"GT2N is predictive; no manufacturing-qualified PDK or accepted foundry"),
    ]
    report=dict(stage=stage,artifact=name,sha256=wafer["sha256"],coverage=wafer["coverage"],
                missing_edges=wafer["missing_edges"],checks=[dict(id=k,passed=b,evidence=e) for k,b,e in checks],
                production_ready=all(b for _,b,_ in checks))
    a.out.write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report,indent=2))
if __name__=="__main__":main()
