"""Stage 15: independent terminal offsets for vertical diamond branches.

Preserve the hash-verified integrated routing/power hierarchy. Search only
missing logical edges; no changes to the original functional contract.
"""
import argparse,itertools,json
from collections import Counter,defaultdict
from pathlib import Path
import klayout.db as db
import gt2n_periodic_router as s9
import gt2n_adaptive_router as s10
import gt2n_vertical_expansion as s8
import gt2n_low_metal_expansion as low
import gt2n_dense_wafer as dense
import gt2n_connected_wafer as prev
import gt2n_local_drc as local
import gt2n_backside_mesh as pdn
from verification.wafer_field_audit import checked,multiplicities,frontside_compare
from wafer_gt2n_placement import NAMES

TOP="OMEGA2_GT2N_STAGE15_ASYMMETRIC_NOT_SIGNOFF"
OriginalRouter=s10.Router
SHIFTS=(-24,24,-32,32,-47,47,-64,64,-40,40,-56,56)
ANCHORS=(126,84,168,56,112,140,196)
def encode(a,b):return 1000+(a+80)*161+b+80
def decode(n):
    a,b=divmod(n-1000,161);return a-80,b-80

class Router(OriginalRouter):
    def route(self,key,layer,shift,anchor):
        if layer!=3 or shift<1000:return super().route(key,layer,shift,anchor)
        assert key[0]=="V" and anchor in ANCHORS
        sa,sb=decode(shift)
        q=self.q;a,b=s9.endpoints(key)
        xa,ya=q(63+a[0]*local.PX),q(88+a[1]*local.PY)
        xb,yb=q(63+b[0]*local.PX),q(88+b[1]*local.PY)
        x=min(xa,xb)+q(anchor)
        ha,hb=ya+q(sa),yb+q(sb)
        shapes=defaultdict(list)
        def rect(n,*v):shapes[n].append(db.Box(*v))
        def via(xx,yy):
            for n,(u,v,w,t) in self.vs["V2_0"]:
                rect(n,xx+q(u),yy+q(v),xx+q(w),yy+q(t))
        trunk=(x-q(7),min(ha,hb)-q(14),x+q(7),max(ha,hb)+q(14))
        rect("M3",*trunk);jogs=[]
        for vx,vy,hy in ((xa,ya,ha),(xb,yb,hb)):
            via(vx,vy);via(vx,hy);via(x,hy)
            rect("M3",vx-q(7),min(vy,hy)-q(14),vx+q(7),max(vy,hy)+q(14))
            jog=(min(x,vx)-q(12),hy-q(6),max(x,vx)+q(12),hy+q(6))
            rect("M2",*jog);jogs.append((jog,sorted([(x,hy),(vx,hy)])))
        merged={}
        for n,rs in shapes.items():
            region=db.Region()
            for b in rs:region.insert(b)
            merged[n]=[]
            for poly in region.merged().each():
                b=poly.bbox()
                if poly.area()!=b.area():return None
                merged[n].append(s9.boxkey(b))
        return dict(key=key,layer=layer,shift=shift,anchor=anchor,shapes=merged,
                    trunk=trunk,terminals=sorted([(x,ha),(x,hb)]),lower=2,upper=3,
                    jog=None,jogs=jogs)

def options():
    # Short terminal jogs before longer ones. Include equal displacements
    # only with anchors that were not available in stage 10.
    pairs=sorted(itertools.product(SHIFTS,repeat=2),
                 key=lambda ab:(max(map(abs,ab)),sum(map(abs,ab)),ab[0]==ab[1],ab))
    for a,b in pairs:
        for x in ANCHORS:
            if a==b and x in (84,126,168):continue
            yield 3,encode(a,b),x

def cname(e):
    k,l,s,x=e
    return "S15_"+"_".join(map(str,(*k,l,s,x)))

def overlay(pdk,l,base,cols,rows,entries):
    r=Router(pdk,l);t=l.create_cell(TOP);t.insert(db.CellInstArray(base.cell_index(),db.Trans()))
    for e in entries:
        k=e[0];z=r.route(*e);assert z is not None
        cell=l.create_cell(cname(e))
        for n,rs in z["shapes"].items():
            for b in rs:cell.shapes(r.layers[n]).insert(db.Box(*b))
        nx,ny=s9.repetitions(k,cols//20,rows//20)
        if min(nx,ny)==0:continue
        tr=db.Trans(k[3]*r.dx,k[4]*r.dy)
        if nx==ny==1:t.insert(db.CellInstArray(cell.cell_index(),tr))
        else:t.insert(db.CellInstArray(cell.cell_index(),tr,db.Vector(2*r.dx,0),db.Vector(0,2*r.dy),nx,ny))
    return t

def base_coupon(pdk,side,old,prior,power):
    l,b=s8.build(pdk,side,side,(20,30),old)
    t=s10.deploy(pdk,l,b,side,side,prior)
    if power:t,_=pdn.build(pdk,l,t,side,side)
    return l,t

def search(pdk,old,prior,used,side=120):
    l,t=base_coupon(pdk,side,old,prior,False)
    r=Router(pdk,l);occ=s9.Occupancy(r,t)
    keys=sorted((k for k in s9.allkeys()-used if k[0]=="V"),
                key=lambda k:(k[1],k[2],k[3]^k[4],k[3],k[4]))
    opts=list(options());chosen=[];tested=0
    for i,k in enumerate(keys):
        s9.logical_check(k)
        for layer,shift,anchor in opts:
            tested+=1;z=r.route(k,layer,shift,anchor)
            if z is not None and occ.attempt(z,side//20,side//20):
                chosen.append((k,layer,shift,anchor));break
        if i%40==0:print("search",i+1,"of",len(keys),"tested",tested,"accepted",len(chosen),flush=True)
    return chosen,tested,len(keys)

def coupon(pdk,out,side,old,prior,entries,tag):
    l,b=base_coupon(pdk,side,old,prior,True)
    overlay(pdk,l,b,side,side,entries)
    path=out/f"coupon-{tag}-{side}.gds";l.write(str(path))
    dense.METALS=s9.METALS;dense.CUTS=s9.CUTS;dense.NAMES=s9.LAYERS
    local.RULES.update(s9.RULES)
    report=dense.geometry(pdk,path)
    try:
        if report["total"]==0:
            report["standard_trunks"]=s9.verify_new(pdk,path,side,side,[e for e in prior if e[1]!=3])
            # Use the unchanged prior independent extraction with extended
            # route reconstruction. It checks distinct trunks, exact cut
            # sets on both jogs and no unintended upper-metal cut.
            s10.Router=Router
            try:
                report["interstitial_trunks"]=s10.verify_interstitial(pdk,path,side,
                    [e for e in prior if e[1]==3]+entries)
            finally:s10.Router=OriginalRouter
            report["old8"]=s8.verify(pdk,path,side,side,old)
            report["old7"]=low.verify_new(pdk,path,side,side,low.families(low.GROUPS))
            report["old6"]=dense.verify_extra(pdk,path,side,side)
            report["connectivity"]=prev.extract(pdk,path,side,side,(20,30))
            report["power"]=pdn.extract(pdk,path,side,side,(20,30))
    except ValueError as e:report["error"]=str(e)
    report["passed"]=report["total"]==0 and report.get("power",{}).get("passed",False)
    report["coupon"]=path.name;report["new_families"]=len(entries)
    print(json.dumps(report,indent=2),flush=True)
    return report

def main():
    p=argparse.ArgumentParser()
    for n in ("pdk","stage8","stage10","integrated","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    v8,_=checked(a.stage8,"stage8-audit.json","OMEGA2_GT2N_STAGE8_NOT_SIGNOFF.oas")
    v10,p10=checked(a.stage10,"stage10-audit.json","OMEGA2_GT2N_STAGE10_ADAPTIVE_NOT_SIGNOFF.oas")
    vi,pi=checked(a.integrated,"integration-audit.json","OMEGA2_GT2N_INTEGRATED_ROUTING_POWER_NOT_SIGNOFF.oas")
    assert vi["input_stage10_sha256"]==s9.sha(p10)
    old=[tuple(f) for f in v8["accepted"]];prior=s10.unpack(v10["accepted_families"])
    used=s9.ledger(old);pk={e[0] for e in prior}
    assert len(pk)==len(prior) and not used&pk
    used.update(pk)
    bx,by=local.NX//20,local.NY//20
    baseline=399*bx*by+sum(s9.count(k,bx,by) for k in used)
    target=399*bx*by+sum(s9.count(k,bx,by) for k in s9.allkeys())
    assert baseline==vi["materialized_edges"]==v10["wafer"]["materialized_edges"]
    assert target-baseline==vi["missing_edges"]
    chosen,tested,missing_vertical=search(a.pdk,old,prior,used)
    (a.out/"candidates.json").write_text(json.dumps(chosen,indent=2)+"\n")
    reports=[];accepted=[]
    for n in dict.fromkeys((len(chosen),len(chosen)//2,len(chosen)//4)):
        if n<=0:continue
        batch=chosen[:n]
        for side in (80,120):
            rr=coupon(a.pdk,a.out,side,old,prior,batch,f"n{n}");reports.append(rr)
            if not rr["passed"]:break
        else:accepted=batch;break
    result=dict(baseline_edges=baseline,intended_edges=target,
                missing_vertical_families_searched=missing_vertical,candidate_routes_tested=tested,
                candidates=len(chosen),accepted_families=accepted,reports=reports,
                deployment_allowed=bool(accepted),production_ready=False,official_signoff=False)
    if accepted:
        keys={e[0] for e in accepted};assert len(keys)==len(accepted) and not keys&used
        before=db.Layout();before.read(str(pi));base_name=before.top_cell().name;assert base_name==pdn.TOP
        l=db.Layout();l.read(str(pi));overlay(a.pdk,l,l.top_cell(),local.NX,local.NY,accepted)
        path=a.out/"OMEGA2_GT2N_STAGE15_ASYMMETRIC_NOT_SIGNOFF.oas";l.write(str(path))
        re=db.Layout();re.read(str(path));top=re.top_cell();assert top.name==TOP
        old_counts=multiplicities(before,before.top_cell());counts=multiplicities(re,top)
        assert all(counts[n]==num for n,num in old_counts.items())
        mp=Router(a.pdk,re).mp
        preserved=frontside_compare(before,re,base_name,mp)
        # Existing backside drawing shapes are also unchanged: the overlay
        # contains only M2/M3/V2 and original hierarchy has no edits.
        for e in accepted:assert counts[cname(e)]==s9.count(e[0],bx,by)
        added=sum(s9.count(e[0],bx,by) for e in accepted)
        gates={n:counts[n] for n in NAMES};assert sum(gates.values())==local.NX*local.NY-1
        result["wafer"]=dict(added_edges=added,materialized_edges=baseline+added,
            missing_edges=target-baseline-added,coverage=(baseline+added)/target,
            sha256=s9.sha(path),file_bytes=path.stat().st_size,gate_counts=gates,
            frontside_preservation=preserved)
    (a.out/"stage15-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("reports","accepted_families")},indent=2),flush=True)
    if not accepted:raise SystemExit("No verified improvement; integrated baseline retained")
if __name__=="__main__":main()
