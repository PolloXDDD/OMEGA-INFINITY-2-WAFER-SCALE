"""Weighted nominal resistance ledger for the accepted integrated wafer.

Models isolated centerline paths between local M2 vertex centers, using
GT2N ITF sheet and via resistance. Not PEX; shared access and spreading
resistance, coupling, temperature, transistor loads and AC are excluded.
"""
import argparse,json,re,itertools,math
from pathlib import Path
from collections import Counter
import gt2n_local_drc as local
import gt2n_periodic_router as s9
import gt2n_adaptive_router as s10
import gt2n_connected_wafer as prev
import gt2n_dense_wafer as dense
import gt2n_low_metal_expansion as low
from verification.wafer_field_audit import checked,family_layers

BX,BY=local.NX//20,local.NY//20
PX,PY=local.PX,local.PY

def tables(pdk):
    text=(pdk/"nxtgrd/GT2.itf").read_text()
    rs={m[1]:float(m[2]) for m in re.finditer(r"(?m)^CONDUCTOR\s+(M\d+)\s+\{[^}]*?RPSQ=([\d.]+)",text)}
    widths={m[1]:1000*float(m[2]) for m in re.finditer(r"(?m)^CONDUCTOR\s+(M\d+)\s+\{[^}]*?WMIN=([\d.]+)",text)}
    rv={m[1]:float(m[2]) for m in re.finditer(r"(?m)^VIA\s+(V\d+)\s+\{[^}]*?RPV=([\d.]+)",text)}
    assert all(f"M{i}" in rs and f"M{i}" in widths for i in range(2,10))
    assert all(f"V{i}" in rv for i in range(2,9))
    return rs,widths,rv

def ledger(old,chosen,rs,widths,rv):
    result=[];keys=set()
    def add(label,key,n,segments,cuts):
        if key is not None:
            assert key not in keys
            keys.add(key);s9.logical_check(key)
        wires=[dict(layer=f"M{l}",length_nm=d,width_nm=widths[f"M{l}"],
                    resistance_ohm=rs[f"M{l}"]*d/widths[f"M{l}"]) for l,d in segments if d]
        vias={f"V{k}":v for k,v in sorted(Counter(cuts).items())}
        r=sum(w["resistance_ohm"] for w in wires)+sum(rv[k]*v for k,v in vias.items())
        assert r>0 and n>0
        result.append(dict(label=label,key=key,multiplicity=n,wires=wires,vias=vias,nominal_ohm=r))
    add("local_horizontal",None,380*BX*BY,[(2,PX)],[])
    add("local_turn",None,19*BX*BY,[(3,PY)],[2,2])
    def horizontal(key,l,s,label):
        a,b=s9.endpoints(key);length=abs(a[0]-b[0])*PX
        cuts=[2,2,2,2] if l==2 else list(range(2,l))*2
        add(label,key,s9.count(key,BX,BY),[(l,length),(3,2*abs(s))],cuts)
    def vertical(key,l,s,label):
        add(label,key,s9.count(key,BX,BY),[(l,20*PY),(4,PX),(3,2*abs(s))],list(range(2,l))*2)
    for row in prev.H_ROWS:
        for x,y in itertools.product(range(2),repeat=2):horizontal(("H",row,0,x,y),4,0,"stage5_H")
    for y,cols in prev.V_COLUMNS.items():
        for col in cols:
            for x in range(2):vertical(("V",1,col//2,x,y),5,0,"stage5_V")
    for f in dense.families()+low.families(low.GROUPS):
        for x,y in itertools.product(range(2),repeat=2):
            if f["phase"] not in (None,x if f["axis"]=="H" else y):continue
            key=(f["axis"],f["row"],f["a"]//2,x,y)
            (horizontal if key[0]=="H" else vertical)(key,f["layer"],f["shift"],f["name"])
    for x,col,y,row in old:vertical(("V",row,col//2,x,y),5,0,"stage8_V")
    for key,l,s,h in chosen:
        if key[0]=="H":horizontal(key,l,s,"stage10_H")
        elif l==3:
            # Two M3 terminal displacements, two M2 jogs with total
            # length equal to one site pitch, six V2 cuts, M3 trunk.
            add("stage10_interstitial_V",key,s9.count(key,BX,BY),
                [(3,20*PY),(3,2*abs(s)),(2,PX)],[2]*6)
        else:vertical(key,l,s,"stage10_V")
    assert keys==set(family_layers(old,chosen))
    return result

def weighted_quantile(entries,q):
    target=q*sum(e["multiplicity"] for e in entries);n=0
    for e in sorted(entries,key=lambda e:e["nominal_ohm"]):
        n+=e["multiplicity"]
        if n>=target:return e["nominal_ohm"]
    raise AssertionError("quantile")

def main():
    p=argparse.ArgumentParser()
    for n in ("pdk","stage8","stage10","integrated","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    x,_=checked(a.stage8,"stage8-audit.json","OMEGA2_GT2N_STAGE8_NOT_SIGNOFF.oas")
    y,_=checked(a.stage10,"stage10-audit.json","OMEGA2_GT2N_STAGE10_ADAPTIVE_NOT_SIGNOFF.oas")
    z,layout=checked(a.integrated,"integration-audit.json","OMEGA2_GT2N_INTEGRATED_ROUTING_POWER_NOT_SIGNOFF.oas")
    rs,w,rv=tables(a.pdk);entries=ledger([tuple(f) for f in x["accepted"]],s10.unpack(y["accepted_families"]),rs,w,rv)
    n=sum(e["multiplicity"] for e in entries);assert n==z["materialized_edges"]==y["wafer"]["materialized_edges"]
    lo=min(e["nominal_ohm"] for e in entries);hi=max(e["nominal_ohm"] for e in entries)
    # Ideal added independent series resistance cannot be negative.
    # This is an arithmetic target, not a routable resistor design.
    for e in entries:
        e["ideal_extra_ohm"]=hi-e["nominal_ohm"]
        e["equivalent_extra_M2_nm"]=e["ideal_extra_ohm"]*w["M2"]/rs["M2"]
    total_nm=sum(e["multiplicity"]*e["equivalent_extra_M2_nm"] for e in entries)
    # Ideal single-layer straight-wire footprint, excluding spacing, bends,
    # taps, congestion and all existing wiring. Not a layout bound on
    # general resistor structures or multilayer optimization.
    area=total_nm*w["M2"]/1e12
    wafer_area=local.NX*PX*local.NY*PY/1e12
    result=dict(scope="Nominal centerline DC series estimates; no extraction or impedance closure",
                input_sha256=s9.sha(layout),represented_edges=n,missing_edges=z["missing_edges"],
                route_classes=len(entries),min_ohm=lo,max_ohm=hi,max_min_ratio=hi/lo,
                weighted_mean_ohm=sum(e["nominal_ohm"]*e["multiplicity"] for e in entries)/n,
                weighted_quantiles_ohm={str(q):weighted_quantile(entries,q) for q in (.1,.5,.9,.99)},
                ideal_series_target_ohm=hi,equivalent_extra_M2_length_m=total_nm/1e9,
                equivalent_extra_M2_conductor_area_mm2=area,active_wafer_area_mm2=wafer_area,
                equivalent_single_layer_area_ratio=area/wafer_area,
                pex=False,impedance_matched=False,production_ready=False,entries=entries)
    (a.out/"resistance-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="entries"},indent=2),flush=True)
if __name__=="__main__":main()
