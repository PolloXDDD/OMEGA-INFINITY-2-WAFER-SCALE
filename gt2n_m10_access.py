"""Stage 17: horizontal M10 trunks with displaced via-stack access.
Independent experiment on stage 15; not merged with stage 16.
"""
import argparse,itertools,json
from pathlib import Path
from collections import Counter,defaultdict
import klayout.db as db
import gt2n_periodic_router as s9
import gt2n_adaptive_router as s10
import gt2n_asymmetric_router as s15
import gt2n_vertical_expansion as s8
import gt2n_low_metal_expansion as low
import gt2n_dense_wafer as dense
import gt2n_connected_wafer as prev
import gt2n_local_drc as local
import gt2n_backside_mesh as pdn
from verification.wafer_field_audit import checked,multiplicities,frontside_compare
from wafer_gt2n_placement import NAMES

TOP="OMEGA2_GT2N_STAGE17_M10_NOT_SIGNOFF"
# LEF M10 nominal width/space 56 nm, EOL 57 nm, corner 66 nm.
# Conservative 78 nm x 56 nm minimum rectangle for default V9 landing.
def configure():
    s9.METALS=tuple(f"M{i}" for i in range(1,11))
    s9.CUTS=tuple(f"V{i}" for i in range(1,10))
    s9.LAYERS=s9.METALS+s9.CUTS
    s9.RULES["M10"]=(78,56,57,56,66)

OFFSETS=(-112,112,-84,84,-56,56,-140,140,-168,168)
SHIFTS=(0,-32,32,-47,47,-64,64,-24,24)
def encode(a,b):return (a+200)*401+b+200
def decode(n):
    a,b=divmod(n,401);return a-200,b-200

class Router(s15.Router):
    def route(self,key,layer,shift,anchor):
        if layer!=10:return super().route(key,layer,shift,anchor)
        assert key[0]=="H"
        da,db0=decode(anchor)
        q=self.q;a,b=s9.endpoints(key)
        xa,ya=q(63+a[0]*local.PX),q(88+a[1]*local.PY)
        xb,yb=q(63+b[0]*local.PX),q(88+b[1]*local.PY)
        assert ya==yb
        y=ya+q(shift);xxa,xxb=xa+q(da),xb+q(db0)
        shapes=defaultdict(list)
        def rect(n,*v):shapes[n].append(db.Box(*v))
        def via(k,x,y):
            for n,(u,v,w,t) in self.vs[f"V{k}_0"]:
                rect(n,x+q(u),y+q(v),x+q(w),y+q(t))
        u,v,w,t=map(q,dict(self.vs["V9_0"])["M10"])
        trunk=(min(xxa,xxb)+u,y+v,max(xxa,xxb)+w,y+t)
        rect("M10",*trunk);jogs=[]
        for vx,vy,x in ((xa,ya,xxa),(xb,yb,xxb)):
            via(2,vx,vy);via(3,vx,y)
            rect("M3",vx-q(7),min(vy-q(14),y-q(14.5)),
                 vx+q(7),max(vy+q(14),y+q(14.5)))
            jog=(min(x,vx)-q(21),y-q(10.5),max(x,vx)+q(21),y+q(10.5))
            rect("M4",*jog)
            for k in range(4,10):via(k,x,y)
            jogs.append((jog,(vx,y),(x,y)))
        merged={}
        for n,rs in shapes.items():
            region=db.Region()
            for b in rs:region.insert(b)
            merged[n]=[]
            for p in region.merged().each():
                b=p.bbox()
                if p.area()!=b.area():return None
                merged[n].append(s9.boxkey(b))
        return dict(key=key,layer=layer,shift=shift,anchor=anchor,shapes=merged,
                    trunk=trunk,terminals=sorted([(xxa,y),(xxb,y)]),jogs=jogs)

class Occupancy(s9.Occupancy):
    def __init__(self,r,t):
        super().__init__(r,t);self.reach=r.q(80)
    def compatible(self,n,a,b):
        if n=="V9":
            if s9.touch(a,b):return False
            dx=max(0,a[0]-b[2],b[0]-a[2]);dy=max(0,a[1]-b[3],b[1]-a[3])
            return dx*dx+dy*dy>=self.r.q(38)**2
        return super().compatible(n,a,b)

def options():
    pairs=sorted(itertools.product(OFFSETS,repeat=2),key=lambda ab:(max(map(abs,ab)),sum(map(abs,ab)),ab))
    for a,b in pairs:
        for s in SHIFTS:yield 10,s,encode(a,b)

def cname(e):return "S17_"+"_".join(map(str,(*e[0],*e[1:])))

def overlay(pdk,l,base,cols,rows,entries):
    r=Router(pdk,l);t=l.create_cell(TOP)
    t.insert(db.CellInstArray(base.cell_index(),db.Trans()))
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

def base_coupon(pdk,side,old,prior,asym,power):
    l,b=s15.base_coupon(pdk,side,old,prior,power)
    return l,s15.overlay(pdk,l,b,side,side,asym)

def search(pdk,old,prior,asym,used,side=120):
    l,t=base_coupon(pdk,side,old,prior,asym,False)
    r=Router(pdk,l);occ=Occupancy(r,t)
    keys=sorted((k for k in s9.allkeys()-used if k[0]=="H"),
                key=lambda k:(k[1],k[2],k[3]^k[4],k[3],k[4]))
    opts=list(options());chosen=[];tested=0
    for i,k in enumerate(keys):
        s9.logical_check(k)
        for l,s,x in opts:
            tested+=1;z=r.route(k,l,s,x)
            if z is not None and occ.attempt(z,side//20,side//20):
                chosen.append((k,l,s,x));break
        if i%40==0:print("search",i+1,"/",len(keys),"tested",tested,"accepted",len(chosen),flush=True)
    return chosen,tested,len(keys)

def verify(pdk,path,side,entries):
    l=db.Layout();l.read(str(path));r=Router(pdk,l);t=l.top_cell()
    regs={n:db.Region(t.begin_shapes_rec(idx)).merged() for n,idx in r.layers.items()}
    boxes={n:{s9.boxkey(p.bbox()) for p in regs[n].each() if p.area()==p.bbox().area()}
           for n in ("M4","M10")}
    step=r.q(504);cuts=defaultdict(lambda:defaultdict(list))
    for n in s9.CUTS:
        for p in regs[n].each():
            b=p.bbox()
            for x in range(b.left//step,b.right//step+1):
                for y in range(b.bottom//step,b.top//step+1):cuts[n][x,y].append(s9.boxkey(b))
    def contacts(n,b):
        cand={c for x in range(b[0]//step,b[2]//step+1) for y in range(b[1]//step,b[3]//step+1)
              for c in cuts[n].get((x,y),())}
        return sorted(((c[0]+c[2])//2,(c[1]+c[3])//2) for c in cand if s9.overlap(c,b))
    # Independent V9 minimum spacing verification (38 nm); the
    # older generic cut check uses a weaker default for unknown cuts.
    cuts9=sorted((s9.boxkey(p.bbox()) for p in regs["V9"].each()))
    gap=r.q(38)
    for i,a in enumerate(cuts9):
        for b in cuts9[i+1:]:
            if b[0]-a[2]>=gap:break
            dx=max(0,a[0]-b[2],b[0]-a[2]);dy=max(0,a[1]-b[3],b[1]-a[3])
            if dx*dx+dy*dy<gap*gap:raise ValueError("V9 spacing")
    seen=set()
    for e in entries:
        k,layer,_,_=e;z=r.route(*e);n=f"M{layer}"
        nx,ny=s9.repetitions(k,side//20,side//20)
        for j in range(ny):
            for i in range(nx):
                ox=(k[3]+2*i)*r.dx;oy=(k[4]+2*j)*r.dy
                b=s9.translate(z["trunk"],ox,oy)
                if b not in boxes[n] or (n,b) in seen:raise ValueError("Missing or merged upper trunk")
                seen.add((n,b))
                if contacts(f"V{layer-1}",b)!=sorted((x+ox,y+oy) for x,y in z["terminals"]):
                    raise ValueError("Unexpected upper-trunk terminal cut")
                if contacts(f"V{layer}",b):raise ValueError("Unexpected upper contact")
                for jog,v3,v4 in z["jogs"]:
                    g=s9.translate(jog,ox,oy)
                    if g not in boxes["M4"]:raise ValueError("Missing or merged M4 jog")
                    for v,(x,y) in (("V3",v3),("V4",v4)):
                        if contacts(v,g)!=[(x+ox,y+oy)]:raise ValueError("Unexpected M4 jog cut")
                for layer_name,rs in z["shapes"].items():
                    for b in rs:
                        if not (db.Region(db.Box(*s9.translate(b,ox,oy)))-regs[layer_name]).is_empty():
                            raise ValueError("Missing route polygon")
    return len(seen)

def coupon(pdk,out,side,old,prior,asym,entries,tag):
    l,b=base_coupon(pdk,side,old,prior,asym,True)
    overlay(pdk,l,b,side,side,entries)
    path=out/f"coupon-{tag}-{side}.gds";l.write(str(path))
    dense.METALS=s9.METALS;dense.CUTS=s9.CUTS;dense.NAMES=s9.LAYERS
    local.RULES.update(s9.RULES)
    report=dense.geometry(pdk,path)
    try:
        if report["total"]==0:
            report["new_M10_trunks"]=verify(pdk,path,side,entries)
            report["standard_trunks"]=s9.verify_new(pdk,path,side,side,[e for e in prior if e[1]!=3])
            saved=s10.Router;s10.Router=s15.Router
            try:report["interstitial_trunks"]=s10.verify_interstitial(pdk,path,side,[e for e in prior if e[1]==3]+asym)
            finally:s10.Router=saved
            report["old8"]=s8.verify(pdk,path,side,side,old)
            report["old7"]=low.verify_new(pdk,path,side,side,low.families(low.GROUPS))
            report["old6"]=dense.verify_extra(pdk,path,side,side)
            report["connectivity"]=prev.extract(pdk,path,side,side,(20,30))
            report["power"]=pdn.extract(pdk,path,side,side,(20,30))
    except ValueError as e:report["error"]=str(e)
    report["passed"]=report["total"]==0 and report.get("power",{}).get("passed",False)
    report["coupon"]=path.name
    print(json.dumps(report,indent=2),flush=True)
    return report

def main():
    configure()
    p=argparse.ArgumentParser()
    for n in ("pdk","stage8","stage10","stage15","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    v8,_=checked(a.stage8,"stage8-audit.json","OMEGA2_GT2N_STAGE8_NOT_SIGNOFF.oas")
    v10,_=checked(a.stage10,"stage10-audit.json","OMEGA2_GT2N_STAGE10_ADAPTIVE_NOT_SIGNOFF.oas")
    v15,p15=checked(a.stage15,"stage15-audit.json","OMEGA2_GT2N_STAGE15_ASYMMETRIC_NOT_SIGNOFF.oas")
    old=[tuple(f) for f in v8["accepted"]]
    prior=s10.unpack(v10["accepted_families"]);asym=s10.unpack(v15["accepted_families"])
    used=s9.ledger(old)
    for e in prior+asym:
        assert e[0] not in used;used.add(e[0])
    bx,by=local.NX//20,local.NY//20
    baseline=399*bx*by+sum(s9.count(k,bx,by) for k in used)
    target=399*bx*by+sum(s9.count(k,bx,by) for k in s9.allkeys())
    assert baseline==v15["wafer"]["materialized_edges"] and target-baseline==v15["wafer"]["missing_edges"]
    chosen,tested,searched=search(a.pdk,old,prior,asym,used)
    (a.out/"candidates.json").write_text(json.dumps(chosen,indent=2)+"\n")
    accepted=[];reports=[]
    for n in dict.fromkeys((len(chosen),len(chosen)//2,len(chosen)//4)):
        if n<=0:continue
        batch=chosen[:n]
        for side in (80,120):
            rr=coupon(a.pdk,a.out,side,old,prior,asym,batch,f"n{n}");reports.append(rr)
            if not rr["passed"]:break
        else:accepted=batch;break
    result=dict(baseline_edges=baseline,intended_edges=target,missing_horizontal_families_searched=searched,
                candidate_routes_tested=tested,candidates=len(chosen),accepted_families=accepted,
                reports=reports,deployment_allowed=bool(accepted),production_ready=False,official_signoff=False)
    if accepted:
        keys={e[0] for e in accepted};assert len(keys)==len(accepted) and not keys&used
        before=db.Layout();before.read(str(p15));assert before.top_cell().name==s15.TOP
        l=db.Layout();l.read(str(p15));overlay(a.pdk,l,l.top_cell(),local.NX,local.NY,accepted)
        path=a.out/"OMEGA2_GT2N_STAGE17_M10_NOT_SIGNOFF.oas";l.write(str(path))
        re=db.Layout();re.read(str(path));top=re.top_cell();assert top.name==TOP
        priorcounts=multiplicities(before,before.top_cell());counts=multiplicities(re,top)
        assert all(counts[n]==num for n,num in priorcounts.items())
        preserved=frontside_compare(before,re,s15.TOP,Router(a.pdk,re).mp)
        bylayer=Counter()
        for e in accepted:
            n=s9.count(e[0],bx,by);assert counts[cname(e)]==n
            bylayer[f"M{e[1]}"]+=n
        added=sum(bylayer.values());gates={n:counts[n] for n in NAMES}
        assert sum(gates.values())==local.NX*local.NY-1
        result["wafer"]=dict(added_edges=added,materialized_edges=baseline+added,
            missing_edges=target-baseline-added,coverage=(baseline+added)/target,added_by_layer=dict(bylayer),
            sha256=s9.sha(path),file_bytes=path.stat().st_size,gate_counts=gates,
            frontside_preservation=preserved)
    (a.out/"stage17-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("reports","accepted_families")},indent=2),flush=True)
    if not accepted:raise SystemExit("No verified improvement; stage 15 retained")
if __name__=="__main__":main()
