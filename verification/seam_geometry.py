"""Audit physical seam strips against phase- and boundary-matched templates.

A count of polygons crossing a strip is not a count of logical diamond
branches. Compare complete drawn regions, including clipped fragments,
via pads, unrelated pin/access shapes and all approved route families.
Both the original stage 14 input and the integrated stage 10/11 input
are checked. This is a periodic geometry consistency test, not LVS,
lithography qualification or a manufacturing mask release.
"""
import argparse,json
from pathlib import Path
from collections import Counter
import klayout.db as db
import gt2n_local_drc as local
import gt2n_periodic_router as s9
import gt2n_adaptive_router as s10
import gt2n_vertical_expansion as s8
import gt2n_backside_mesh as pdn
from gt2n_stage2 import unit
from gt2n_diamond_reference import read_technology
from verification.wafer_field_audit import checked,family_layers,partition,parity_count,multiplicities
from wafer_gt2n_placement import NAMES

# Column macro phase has period 3 (cell sequence), seam parity has
# period 2. A 16 x 12 macro reference reproduces right and top edge
# residues of the actual 40000 x 62500 macro array.
RX,RY=16,12
BX,BY=local.NX//20,local.NY//20
DX,DY=20*local.PX,20*local.PY
assert RX%6==BX%6 and RY%2==BY%2

def reference_indices(axis,boundary,z):
    if axis=="H":
        b=6+boundary%6
        t=0 if z==0 else RY-2 if z==BY-2 else 4+z%2
        assert b%6==boundary%6 and t%2==z%2
    else:
        b=4+boundary%2
        t=0 if z==0 else RX-2 if z==BX-2 else 6+z%6
        assert b%2==boundary%2 and t%6==z%6
    return b,t

def strip(l,axis,b,z):
    q=lambda n:unit(l,n)
    if axis=="H":
        x,y=b*DX,z*DY
        return db.Box(q(x-1),q(y),q(x+1),q(y+2*DY))
    x,y=z*DX,b*DY
    return db.Box(q(x),q(y-1),q(x+2*DX),q(y+1))

def clipped(l,t,pair,box):
    idx=l.find_layer(*pair)
    if idx is None:return db.Region()
    r=(db.Region(t.begin_shapes_rec_overlapping(idx,box))&db.Region(box)).merged()
    r.transform(db.Trans(-box.left,-box.bottom))
    return r

def crosses(r,axis,w,h):
    # Physical shapes crossing the entire 2 nm strip, NOT net count.
    return sum((p.bbox().left==0 and p.bbox().right==w) if axis=="H" else
               (p.bbox().bottom==0 and p.bbox().top==h) for p in r.each())

def logical_counts(keys,axis,boundary,z):
    # Both transverse parities occur in each two-macro window.
    p=boundary-1
    return dict(Counter(n for k,n in keys.items() if k[0]==axis and
                 (k[3] if axis=="H" else k[4])==p%2))

def probe(l,t,ref,rt,mp,keys,axis,boundary,z):
    b,tz=reference_indices(axis,boundary,z)
    box=strip(l,axis,boundary,z);rb=strip(ref,axis,b,tz)
    assert l.dbu==ref.dbu and box.width()==rb.width() and box.height()==rb.height()
    # The unique AIN vacancy is not in a nominal seam strip. Assert
    # geometric distance, rather than omit its local exception silently.
    sx,sy=local.SOURCE
    src=db.Box(unit(l,sx*local.PX+42),unit(l,sy*local.PY+16),
               unit(l,sx*local.PX+168),unit(l,sy*local.PY+160))
    assert not src.overlaps(box),"Source-specific reference needed"
    actual={};expected={};diff={}
    for n in s9.LAYERS:
        ar=clipped(l,t,mp[n],box);er=clipped(ref,rt,mp[n],rb)
        x=ar^er
        if not x.is_empty():
            diff[n]=dict(xor_area_nm2=x.area()*(1000*l.dbu)**2,
                         xor_boxes=[[p.bbox().left,p.bbox().bottom,p.bbox().right,p.bbox().top] for p in x.each()])
        if n in s9.METALS:
            ac=crosses(ar,axis,box.width(),box.height());ec=crosses(er,axis,rb.width(),rb.height())
            if ac:actual[n]=ac
            if ec:expected[n]=ec
    return dict(axis=axis,boundary=boundary,transverse_macro=z,
                reference_boundary=b,reference_transverse_macro=tz,
                logical_branch_counts=logical_counts(keys,axis,boundary,z),
                actual_physical_crossings=actual,expected_physical_crossings=expected,
                polygon_differences=diff,matched=not diff)

def audit(pdk,path,old,chosen,integrated):
    l=db.Layout();l.read(str(path));t=l.top_cell()
    assert t.name==pdn.TOP
    mp,_=read_technology(pdk)
    # Rebuild frontside templates from the original pinned PDK.
    # No source in the reference because each tested strip excludes it.
    ref,base=s8.build(pdk,RX*20,RY*20,None,old)
    rt=(s10.deploy if integrated else s9.deploy)(pdk,ref,base,RX*20,RY*20,chosen)
    keys=family_layers(old,chosen)
    counts=multiplicities(l,t)
    gates={n:counts[n] for n in NAMES}
    assert sum(gates.values())==local.NX*local.NY-1
    assert sum(counts[n] for n in counts if n.startswith("LOCAL_MACRO_PHASE_") and n.endswith("_AIN"))==1
    probes=[];seams=[]
    for axis,parts,nother in (("H",partition(BX,5000),BY),("V",partition(BY,10500),BX)):
        for _,b in parts[:-1]:
            layers=Counter()
            for k,n in keys.items():
                if k[0]==axis and (k[3] if axis=="H" else k[4])==(b-1)%2:
                    layers[n]+=parity_count(nother,k[4] if axis=="H" else k[3])
            seams.append(dict(axis=axis,boundary=b,logical_by_layer=dict(layers),
                              materialized=sum(layers.values()),intended=200*nother))
            for z in sorted({0,2*(nother//4),nother-2}):
                probes.append(probe(l,t,ref,rt,mp,keys,axis,b,z))
        # Additional odd seam tests cover the opposite periodic phase.
        for b in (3,parts[-1][1]-3):
            probes.append(probe(l,t,ref,rt,mp,keys,axis,b,2*(nother//4)))
    total=399*BX*BY+sum(s9.count(k,BX,BY) for k in keys)
    target=399*BX*BY+sum(s9.count(k,BX,BY) for k in s9.allkeys())
    return dict(input_sha256=s9.sha(path),gates=gates,materialized_edges=total,
                missing_edges=target-total,coverage=total/target,
                nominal_fields=48,logical_cross_field_branches=sum(s["materialized"] for s in seams),
                missing_cross_field_branches=sum(s["intended"]-s["materialized"] for s in seams),
                checked_strips=len(probes),checked_layer_regions=len(probes)*len(s9.LAYERS),
                mismatch_count=sum(not s["matched"] for s in probes),passed=all(s["matched"] for s in probes),
                seams=seams,probes=probes)

def main():
    p=argparse.ArgumentParser()
    for n in ("pdk","stage8","stage9","stage10","stage11","integrated","out"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    v8,_=checked(a.stage8,"stage8-audit.json","OMEGA2_GT2N_STAGE8_NOT_SIGNOFF.oas")
    v9,_=checked(a.stage9,"stage9-audit.json","OMEGA2_GT2N_STAGE9_PERIODIC_NOT_SIGNOFF.oas")
    v10,_=checked(a.stage10,"stage10-audit.json","OMEGA2_GT2N_STAGE10_ADAPTIVE_NOT_SIGNOFF.oas")
    v11,p11=checked(a.stage11,"pdn-audit.json","OMEGA2_GT2N_STAGE11_PDN_RESEARCH.oas")
    vi,pi=checked(a.integrated,"integration-audit.json","OMEGA2_GT2N_INTEGRATED_ROUTING_POWER_NOT_SIGNOFF.oas")
    old=[tuple(x) for x in v8["accepted"]]
    legacy=audit(a.pdk,p11,old,s10.unpack(v9["accepted_families"]),False)
    current=audit(a.pdk,pi,old,s10.unpack(v10["accepted_families"]),True)
    assert legacy["materialized_edges"]==v9["wafer"]["materialized_edges"]
    assert current["materialized_edges"]==vi["materialized_edges"]
    result=dict(scope="Phase-matched frontside geometry checks, not foundry stitching or mask qualification",
        original_stage14=legacy,integrated=current,
        production_ready=False,foundry_stitching_qualified=False)
    (a.out/"seam-geometry-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    for n,x in (("original_stage14",legacy),("integrated",current)):
        print(n,json.dumps({k:v for k,v in x.items() if k not in ("probes","seams")},indent=2),flush=True)
        for pr in x["probes"]:
            if not pr["matched"]:print("MISMATCH",n,pr["axis"],pr["boundary"],pr["transverse_macro"],list(pr["polygon_differences"]),flush=True)
    if not legacy["passed"] or not current["passed"]:raise SystemExit(1)
if __name__=="__main__":main()
