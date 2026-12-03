"""Nominal DC matching optimization with fixed cuts and bounded wire widening.

Optimize independent isolated-path models, NOT geometry. Width options
are hypothetical; cannot imply that a wider conductor fits the layout.
All lengths, sheet resistance, and via counts come from accepted ledger.
"""
import argparse,json,math
from pathlib import Path
from verification.branch_resistance import tables
from verification.wafer_field_audit import checked
import gt2n_periodic_router as s9

def model(entry,rs,rv):
    wires=entry["wires"]
    fixed=sum(rv[k]*n for k,n in entry["vias"].items())
    nominal=fixed+sum(rs[w["layer"]]*w["length_nm"]/w["width_nm"] for w in wires)
    assert math.isclose(nominal,entry["nominal_ohm"],rel_tol=1e-10)
    return fixed,wires

def solve(fixed,wires,target,factor,rs,base_m2):
    # For R>T, choose minimum sum L*w with width bounds, by KKT:
    # w_i = clamp(sqrt(lambda * Rs_i), min_i, max_i).
    # For R<T, leave wires at min and add ideal independent M2 series R.
    def widths(t):
        return [min(w["width_nm"]*factor,max(w["width_nm"],t*math.sqrt(rs[w["layer"]]))) for w in wires]
    def resistance(ws):
        return fixed+sum(rs[w["layer"]]*w["length_nm"]/v for w,v in zip(wires,ws))
    nominal=resistance(widths(0));floor=resistance([w["width_nm"]*factor for w in wires])
    if target<floor-1e-8:return None
    lo=0;hi=max((w["width_nm"]*factor/math.sqrt(rs[w["layer"]]) for w in wires),default=1)
    if nominal>target+1e-9:
        for _ in range(45):
            mid=(lo+hi)/2
            if resistance(widths(mid))>target:lo=mid
            else:hi=mid
        ws=widths(hi)
    else:ws=widths(0)
    reached=resistance(ws)
    extra=max(0,target-reached)
    extension=extra*base_m2/rs["M2"]
    added=sum(w["length_nm"]*(v-w["width_nm"]) for w,v in zip(wires,ws))+extension*base_m2
    assert abs(reached+extra-target)<1e-6
    return dict(widths_nm=ws,series_extra_ohm=extra,extra_M2_length_nm=extension,
                added_nominal_conductor_area_nm2=added,matched_nominal_ohm=reached+extra)

def evaluate(models,target,factor,rs,m2,details=False):
    area=length=0;rows=[]
    for e,fixed,wires in models:
        sol=solve(fixed,wires,target,factor,rs,m2)
        if sol is None:return None
        area+=e["multiplicity"]*sol["added_nominal_conductor_area_nm2"]
        length+=e["multiplicity"]*sol["extra_M2_length_nm"]
        if details:rows.append(dict(label=e["label"],key=e["key"],multiplicity=e["multiplicity"],**sol))
    return dict(target_ohm=target,max_width_multiplier=factor,added_conductor_area_mm2=area/1e12,
                added_series_M2_length_m=length/1e9,**({"entries":rows} if details else {}))

def main():
    p=argparse.ArgumentParser()
    for n in ("pdk","integrated","resistance","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    v,layout=checked(a.integrated,"integration-audit.json","OMEGA2_GT2N_INTEGRATED_ROUTING_POWER_NOT_SIGNOFF.oas")
    audit=json.loads((a.resistance/"resistance-audit.json").read_text())
    assert audit["input_sha256"]==s9.sha(layout)
    rs,w,rv=tables(a.pdk)
    entries=audit["entries"]
    assert sum(e["multiplicity"] for e in entries)==v["materialized_edges"]
    models=[(e,*model(e,rs,rv)) for e in entries]
    upper=max(e["nominal_ohm"] for e in entries)
    lower_via=max(fixed for _,fixed,_ in models)
    baseline=audit["equivalent_extra_M2_conductor_area_mm2"]
    results=[]
    # Sweep feasible targets, including each model's nominal resistance
    # kink, then refine near the best sample. No global optimality claim.
    for factor in (1,1.5,2,3,4,8):
        floor=max(fixed+sum(rs[w0["layer"]]*w0["length_nm"]/(factor*w0["width_nm"]) for w0 in wires)
                  for _,fixed,wires in models)
        targets=sorted({floor,upper,*[floor+(upper-floor)*i/64 for i in range(65)],
                        *[e["nominal_ohm"] for e in entries if e["nominal_ohm"]>=floor]})
        vals=[evaluate(models,t,factor,rs,w["M2"]) for t in targets]
        vals=[x for x in vals if x is not None];assert vals
        best=min(vals,key=lambda x:x["added_conductor_area_mm2"])
        k=targets.index(best["target_ohm"])
        left,right=targets[max(0,k-1)],targets[min(len(targets)-1,k+1)]
        for i in range(1,17):
            v0=evaluate(models,left+(right-left)*i/17,factor,rs,w["M2"])
            if v0 and v0["added_conductor_area_mm2"]<best["added_conductor_area_mm2"]:best=v0
        best=evaluate(models,best["target_ohm"],factor,rs,w["M2"],True)
        best["minimum_possible_target_fixed_cuts_ohm"]=floor
        best["area_relative_to_series_only"]=best["added_conductor_area_mm2"]/baseline
        best["area_relative_to_active_wafer"]=best["added_conductor_area_mm2"]/audit["active_wafer_area_mm2"]
        results.append(best)
    assert math.isclose(results[0]["added_conductor_area_mm2"],baseline,rel_tol=1e-9)
    report=dict(scope="Independent nominal DC optimization, continuous hypothetical widths, fixed via counts",
        input_sha256=s9.sha(layout),materialized_edges=v["materialized_edges"],
        route_classes=len(entries),fixed_via_only_floor_ohm=lower_via,
        series_only_added_area_mm2=baseline,scenarios=results,
        layout_modified=False,drc=False,pex=False,impedance_matched=False,production_ready=False)
    (a.out/"matching-options.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({**report,"scenarios":[{k:v for k,v in x.items() if k!="entries"} for x in results]},indent=2),flush=True)
if __name__=="__main__":main()
