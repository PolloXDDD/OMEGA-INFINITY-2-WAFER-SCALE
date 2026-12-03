"""Integrate independently accepted stage-10 routing and stage-11 power.

No production release; full functional netlist and qualified process absent.
"""
import argparse,json
from pathlib import Path
from collections import Counter
import klayout.db as db
import gt2n_adaptive_router as s10
import gt2n_periodic_router as s9
import gt2n_vertical_expansion as s8
import gt2n_backside_mesh as pdn
import gt2n_local_drc as local
import gt2n_dense_wafer as dense
import gt2n_low_metal_expansion as low
import gt2n_connected_wafer as prev
from gt2n_diamond_reference import read_technology
from wafer_gt2n_placement import NAMES
from verification.wafer_field_audit import checked,frontside_compare,multiplicities,family_layers,seam_geometry,parity_count,partition

def coupon(pdk,out,side,old,chosen):
    source=(20,30)
    l,b=s8.build(pdk,side,side,source,old)
    base=s10.deploy(pdk,l,b,side,side,chosen)
    pdn.build(pdk,l,base,side,side)
    path=out/f"integrated-coupon-{side}.gds";l.write(str(path))
    dense.METALS=s9.METALS;dense.CUTS=s9.CUTS;dense.NAMES=s9.LAYERS
    local.RULES.update(s9.RULES)
    report=dense.geometry(pdk,path)
    if report["total"]==0:
        report["standard_trunks"]=s9.verify_new(pdk,path,side,side,[e for e in chosen if e[1]!=3])
        report["interstitial_trunks"]=s10.verify_interstitial(pdk,path,side,[e for e in chosen if e[1]==3])
        report["old8"]=s8.verify(pdk,path,side,side,old)
        report["old7"]=low.verify_new(pdk,path,side,side,low.families(low.GROUPS))
        report["old6"]=dense.verify_extra(pdk,path,side,side)
        report["connectivity"]=prev.extract(pdk,path,side,side,source)
        report["power"]=pdn.extract(pdk,path,side,side,source)
    report["passed"]=report["total"]==0 and report.get("power",{}).get("passed",False)
    print(json.dumps(report,indent=2),flush=True)
    return report

def main():
    p=argparse.ArgumentParser()
    for n in ("pdk","stage8","stage10","stage11","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    v8,_=checked(a.stage8,"stage8-audit.json","OMEGA2_GT2N_STAGE8_NOT_SIGNOFF.oas")
    v10,path=checked(a.stage10,"stage10-audit.json","OMEGA2_GT2N_STAGE10_ADAPTIVE_NOT_SIGNOFF.oas")
    v11,_=checked(a.stage11,"pdn-audit.json","OMEGA2_GT2N_STAGE11_PDN_RESEARCH.oas")
    old=[tuple(f) for f in v8["accepted"]];chosen=s10.unpack(v10["accepted_families"])
    keys=family_layers(old,chosen);bx,by=local.NX//20,local.NY//20
    total=399*bx*by+sum(s9.count(k,bx,by) for k in keys)
    assert total==v10["wafer"]["materialized_edges"]
    reports=[coupon(a.pdk,a.out,side,old,chosen) for side in (60,80)]
    result=dict(input_stage10_sha256=s9.sha(path),reports=reports,
                deployment_allowed=all(r["passed"] for r in reports),
                production_ready=False,full_wafer_extraction=False,
                materialized_edges=total,missing_edges=v10["wafer"]["missing_edges"],
                coverage=v10["wafer"]["coverage"])
    if result["deployment_allowed"]:
        before=db.Layout();before.read(str(path))
        l=db.Layout();l.read(str(path));base=l.top_cell();assert base.name==s10.TOP
        top,expected=pdn.build(a.pdk,l,base,local.NX,local.NY)
        assert expected==v11["wafer"]["added_stripes_and_vias"]
        output=a.out/"OMEGA2_GT2N_INTEGRATED_ROUTING_POWER_NOT_SIGNOFF.oas"
        l.write(str(output));re=db.Layout();re.read(str(output));t=re.top_cell()
        mp,_=read_technology(a.pdk)
        preservation=frontside_compare(before,re,s10.TOP,mp)
        counts=multiplicities(re,t)
        for n,num in expected.items():assert counts[n]==num
        for e in chosen:assert counts[s10.cname(e)]==s9.count(e[0],bx,by)
        gates={n:counts[n] for n in NAMES};assert sum(gates.values())==local.NX*local.NY-1
        assert sum(counts[n] for n in counts if n.startswith("LOCAL_MACRO_PHASE_") and n.endswith("_AIN"))==1
        result["wafer"]=dict(sha256=s9.sha(output),file_bytes=output.stat().st_size,
            gate_counts=gates,frontside_preservation=preservation,
            added_stripes_and_vias=expected)
    (a.out/"integration-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="reports"},indent=2),flush=True)
    if not result["deployment_allowed"]:raise SystemExit(1)
if __name__=="__main__":main()
