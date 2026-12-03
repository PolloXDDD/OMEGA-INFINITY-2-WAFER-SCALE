"""Stage 13: add multilayer Y/B signal routes to the verified stage-12 coupon.

This is a bounded research netlist, not a functional wafer SAT design.
Preserve existing geometry; all new digital nets must be electrically
isolated from AIN and from one another in the reloaded polygon extraction.
"""
import argparse,json,sys,itertools
from pathlib import Path
from collections import defaultdict,Counter
import klayout.db as db
import gt2n_periodic_router as s9
import gt2n_vertical_expansion as s8
import gt2n_dense_wafer as dense
import gt2n_low_metal_expansion as low
import gt2n_backside_mesh as pdn
import gt2n_local_drc as local
from verification import digital_access as da

TOP="OMEGA2_STAGE13_MULTILAYER_SIGNAL_COUPON_ONLY"
SHIFTS=(32,-32,24,-24,40,-40,20,-20,36,-36,42,-42,28,-28,18,-18)
def candidate(r,a,b,layer,sa,sb,trunk_shift):
    q=r.q
    xa,ya=da.pin_nm(*a);xb,yb=da.pin_nm(*b)
    assert ya==yb
    x,z=q(xa),q(xb);y=q(ya+trunk_shift)
    shapes=defaultdict(list)
    def rect(n,b):shapes[n].append(db.Box(*b))
    def via(k,xx,yy):
        for n,(u,v,w,t) in r.vs[f"V{k}_0"]:
            rect(n,(xx+q(u),yy+q(v),xx+q(w),yy+q(t)))
    if layer==2:
        if sa!=sb or sa!=trunk_shift:return None
        for xx in (x,z):via(1,xx,y)
    else:
        for xx,offset in ((x,sa),(z,sb)):
            y0=q(ya+offset)
            via(1,xx,y0);via(2,xx,y0)
            # Default V2 and V3 M3 pads are 28 and 29 nm tall.
            rect("M3",(xx-q(7),min(y0-q(14),y-q(14.5)),
                      xx+q(7),max(y0+q(14),y+q(14.5))))
            for k in range(3,layer):via(k,xx,y)
    n=f"M{layer}"
    # Derive trunk extension from actual default via landing template.
    u,v,w,t=map(q,dict(r.vs[f"V{layer-1}_0"])[n])
    rect(n,(x+u,y+v,z+w,y+t))
    merged={}
    for n,rs in shapes.items():
        reg=db.Region()
        for b in rs:reg.insert(b)
        merged[n]=[]
        for poly in reg.merged().each():
            b=poly.bbox()
            if poly.area()!=b.area():return None
            merged[n].append(s9.boxkey(b))
    return merged

def options():
    for layer in (2,4,6,8):
        for s in SHIFTS:yield layer,s,s,s
    # Independent landing offsets on either pin; M3 access connects to
    # a separate horizontal trunk. Try short jogs first.
    for layer in (4,6,8):
        for sa,sb,y in sorted(itertools.product((24,-24,40,-40,32,-32),(24,-24,40,-40,32,-32),
                                               (0,32,-32,47,-47,64,-64)),
                              key=lambda t:abs(t[0]-t[2])+abs(t[1]-t[2])):
            yield layer,sa,sb,y

def clear(r,occ,shapes):
    for n,rs in shapes.items():
        for b in rs:
            if n=="M1":
                if not any(s9.contains(old,b) for old in occ.neighbors(n,b)):return False
                continue
            if n in s9.RULES:
                w,h,*_=map(r.q,s9.RULES[n])
                if b[2]-b[0]<w or b[3]-b[1]<h:return False
            if any(s9.touch(b,old) or not occ.compatible(n,b,old) for old in occ.neighbors(n,b)):return False
        for i,b in enumerate(rs):
            for c in rs[:i]:
                if s9.touch(b,c) or not occ.compatible(n,b,c):return False
    return True

def pair(e):return tuple(e["driver"]),tuple(e["sink"])
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--pdk",type=Path,required=True);p.add_argument("--stage8",type=Path,required=True)
    p.add_argument("--stage9",type=Path,required=True);p.add_argument("--stage12",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    v8=da.load(a.stage8,8,"OMEGA2_GT2N_STAGE8_NOT_SIGNOFF.oas")
    v9=da.load(a.stage9,9,"OMEGA2_GT2N_STAGE9_PERIODIC_NOT_SIGNOFF.oas")
    old=[tuple(f) for f in v8["accepted"]]
    chosen=[(tuple(k),l,s,h) for k,l,s,h in v9["accepted_families"]]
    v12=json.loads((a.stage12/"digital-access-audit.json").read_text())
    assert v12["passed"]
    source=(20,30);side=60
    path=a.stage12/"YB_REFERENCE_COUPON_ONLY.gds"
    previous=v12["routes"];missing=v12["missing"]
    wanted=set(da.intended(side,source))
    assert len({pair(e) for e in previous+missing})==len(previous)+len(missing)
    assert {pair(e) for e in previous+missing}==wanted
    assert da.extract(a.pdk,path,side,source,previous)["verified_digital_nets"]==len(previous)
    l=db.Layout();l.read(str(path));base=l.top_cell();assert base.name==da.TOP
    r=s9.Router(a.pdk,l);occ=s9.Occupancy(r,base)
    top=l.create_cell(TOP);top.insert(db.CellInstArray(base.cell_index(),db.Trans()))
    accepted=[];unrouted=[];tested=0;bylayer=Counter()
    opts=list(dict.fromkeys(options()))
    for e in missing:
        u,v=pair(e)
        for layer,sa,sb,sy in opts:
            tested+=1
            sh=candidate(r,u,v,layer,sa,sb,sy)
            if sh is None or not clear(r,occ,sh):continue
            for n,rs in sh.items():
                if n=="M1":continue
                for b in rs:
                    top.shapes(r.layers[n]).insert(db.Box(*b));occ.add(n,b)
            accepted.append(dict(driver=u,sink=v,layer=layer,landing_offsets_nm=[sa,sb],trunk_offset_nm=sy))
            bylayer[f"M{layer}"]+=1;break
        else:unrouted.append(e)
    full=previous+accepted
    output=a.out/"YB_MULTILAYER_COUPON_ONLY.gds";l.write(str(output))
    dense.METALS=s9.METALS;dense.CUTS=s9.CUTS;dense.NAMES=s9.LAYERS
    local.RULES.update(s9.RULES)
    drc=dense.geometry(a.pdk,output)
    result=dict(scope="Bounded reference netlist only",requested_nets=len(wanted),previous_nets=len(previous),
                added_nets=len(accepted),routed_nets=len(full),unrouted_nets=len(unrouted),
                candidate_routes_tested=tested,added_by_layer=dict(bylayer),drc=drc,routes=full,
                missing=unrouted,production_ready=False,full_wafer_deployed=False)
    try:
        result["extraction"]=da.extract(a.pdk,output,side,source,full)
        result["old9"]=s9.verify_new(a.pdk,output,side,side,chosen)
        result["old8"]=s8.verify(a.pdk,output,side,side,old)
        result["old7"]=low.verify_new(a.pdk,output,side,side,low.families(low.GROUPS))
        result["old6"]=dense.verify_extra(a.pdk,output,side,side)
        result["power"]=pdn.extract(a.pdk,output,side,side,source)
    except ValueError as exc:result["error"]=str(exc)
    result["passed"]=bool(accepted) and drc["total"]==0 and result.get("power",{}).get("passed",False)
    result["reference_netlist_complete"]=result["passed"] and not unrouted
    result["input_sha256"]=s9.sha(path);result["output_sha256"]=s9.sha(output)
    (a.out/"stage13-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("routes","missing")},indent=2),flush=True)
    if not result["passed"]:raise SystemExit(1)
if __name__=="__main__":main()
