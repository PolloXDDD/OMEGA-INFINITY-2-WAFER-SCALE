"""Stage 9: periodic automatic seam router, conservative bounded verification.

The wafer is never flattened. Search 2x2 macro parity families against
actual stage-8 coupon polygons, then independently check reloaded geometry.
No foundry signoff or analog SAT correctness claim.
"""
import argparse,hashlib,json,itertools,time
from collections import Counter,defaultdict
from pathlib import Path
import klayout.db as db
import gt2n_local_drc as local
import gt2n_connected_wafer as prev
import gt2n_dense_wafer as dense
import gt2n_low_metal_expansion as low
import gt2n_vertical_expansion as old
from gt2n_diamond_reference import read_technology
from gt2n_stage2 import unit

TOP="OMEGA2_GT2N_STAGE9_PERIODIC_NOT_SIGNOFF"
METALS=tuple(f"M{i}" for i in range(1,10))
CUTS=tuple(f"V{i}" for i in range(1,9))
LAYERS=METALS+CUTS
RULES={"M1":(14,28,14,20,16),"M2":(24,12,17,12,15),
       "M3":(14,28,14,20,16),"M4":(42,21,30,21,24),
       "M5":(21,42,21,30,24),"M6":(55,38,55,38,45),
       "M7":(38,55,38,55,45),"M8":(55,38,55,38,45),
       "M9":(38,55,38,55,45)}
# Each key describes one true diamond edge family in a 2x2 macro period.
# axis, local row, local pair, macro-x parity, macro-y parity.
def allkeys():
    return {(a,r,k,x,y) for a in ("H","V") for r in range(20)
            for k in range(10) for x in range(2) for y in range(2)}
def ledger(oldfs):
    used=set()
    def insert(axis,row,k,x,y):
        key=(axis,row,k,x,y)
        if key in used:raise ValueError("Duplicate baseline key "+str(key))
        used.add(key)
    for row in prev.H_ROWS:
        for x,y in itertools.product(range(2),repeat=2):insert("H",row,0,x,y)
    for y,cols in prev.V_COLUMNS.items():
        for col in cols:
            for x in range(2):insert("V",1,col//2,x,y)
    for f in dense.families()+low.families(low.GROUPS):
        for x,y in itertools.product(range(2),repeat=2):
            if f["phase"] is None or f["phase"]==(x if f["axis"]=="H" else y):
                insert(f["axis"],f["row"],f["a"]//2,x,y)
    for x,col,y,row in oldfs:insert("V",row,col//2,x,y)
    return used
def repetitions(key,bx,by):
    axis,_,_,x,y=key
    return (max(0,(bx-1-(axis=="H")-x)//2+1),
            max(0,(by-1-(axis=="V")-y)//2+1))
def count(key,bx,by):
    n,m=repetitions(key,bx,by);return n*m
def endpoints(key,i=0,j=0):
    axis,r,k,_,_=key
    a=2*k+r%2;b=2*k+1-r%2
    return (20*(i+(axis=="H"))+a,20*(j+(axis=="V"))+r),(20*i+b,20*j+r)
def logical_check(key):
    def fold(p):
        col,row=p;y,u=divmod(col,20);z,h=divmod(row,20);r,s=divmod(u,2)
        return h*10+(9-r if h%2 else r),y,z,s^(h%2)
    a,b=map(fold,endpoints(key,2,2))
    x,y,z,s=a
    assert s==0 and b[3]==1
    assert b[:3]==((x,y-1,z) if key[0]=="H" else (x,y,z-1))
def boxkey(b):return b.left,b.bottom,b.right,b.top
def contains(a,b):return a[0]<=b[0] and a[1]<=b[1] and a[2]>=b[2] and a[3]>=b[3]
def translate(b,x,y):return b[0]+x,b[1]+y,b[2]+x,b[3]+y
def overlap(a,b):return min(a[2],b[2])>max(a[0],b[0]) and min(a[3],b[3])>max(a[1],b[1])
def touch(a,b):return min(a[2],b[2])>=max(a[0],b[0]) and min(a[3],b[3])>=max(a[1],b[1])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

class Router:
    def __init__(self,pdk,layout):
        self.l=layout;self.mp,self.vs=read_technology(pdk)
        self.q=lambda n:unit(layout,n)
        self.dx,self.dy=self.q(20*local.PX),self.q(20*local.PY)
        self.layers={n:layout.layer(*self.mp[n]) for n in LAYERS}
    def route(self,key,layer,shift,anchor):
        q=self.q;axis=key[0]
        a,b=endpoints(key)
        xa,ya=q(63+a[0]*local.PX),q(88+a[1]*local.PY)
        xb,yb=q(63+b[0]*local.PX),q(88+b[1]*local.PY)
        d=q(shift);sa,sb=ya+d,yb+d
        shapes=defaultdict(list)
        def rect(n,x,y,u,v):shapes[n].append(db.Box(x,y,u,v))
        def via(k,x,y):
            for n,(a,b,c,d) in self.vs[f"V{k}_0"]:
                rect(n,x+q(a),y+q(b),x+q(c),y+q(d))
        def access(x,y,s,k):
            via(2,x,y)
            # M3 access connects the designated center landing to the
            # offset V2 or V3. All later stacks use exact default pads.
            half=q(14 if k==2 else 14.5)
            rect("M3",x-q(7),min(y-q(14),s-half),x+q(7),max(y+q(14),s+half))
            if k==2:via(2,x,s)
            else:
                for j in range(3,k):via(j,x,s)
        jog=None
        if axis=="H":
            assert sa==sb
            n=f"M{layer}"
            if layer==2:half,pad=q(6),q(12)
            elif layer==4:half,pad=q(10.5),q(21)
            else:half,pad=q(19),q(27.5)
            trunk=(min(xa,xb)-pad,sa-half,max(xa,xb)+pad,sa+half)
            rect(n,*trunk);access(xa,ya,sa,layer);access(xb,yb,sb,layer)
            terminals=[(xa,sa),(xb,sb)]
            lower=2 if layer==2 else layer-1
            upper=None if layer==2 else layer
        else:
            n=f"M{layer}";x=xa if anchor==0 else xb
            half,pad=(q(10.5),q(21)) if layer==5 else (q(19),q(27.5))
            trunk=(x-half,min(sa,sb)-pad,x+half,max(sa,sb)+pad)
            rect(n,*trunk)
            # M4 horizontal jog at the opposite end, with only V3 on
            # the vertex end and V4 on the trunk end.
            jx,jy,js=(xb,yb,sb) if anchor==0 else (xa,ya,sa)
            sx,sy,ss=(xa,ya,sa) if anchor==0 else (xb,yb,sb)
            access(sx,sy,ss,layer)
            access(jx,jy,js,4)
            jog=(min(x,jx)-q(21),js-q(10.5),max(x,jx)+q(21),js+q(10.5))
            rect("M4",*jog)
            for k in range(4,layer):via(k,x,js)
            terminals=[(x,sa),(x,sb)]
            lower=layer-1;upper=layer
        merged={}
        for n,rs in shapes.items():
            reg=db.Region()
            for b in rs:reg.insert(b)
            merged[n]=[]
            for poly in reg.merged().each():
                b=poly.bbox()
                if poly.area()!=b.area():return None
                merged[n].append(boxkey(b))
        return dict(key=key,layer=layer,shift=shift,anchor=anchor,shapes=merged,
                    trunk=trunk,terminals=terminals,lower=lower,upper=upper,
                    jog=jog,jog_v3=(jx,js) if jog else None,jog_v4=(x,js) if jog else None)

class Occupancy:
    """Conservative spatial index of actual merged baseline rectangles."""
    def __init__(self,router,top):
        self.r=router;self.bin=router.q(504);self.reach=router.q(60)
        self.bins=defaultdict(list)
        for n,idx in router.layers.items():
            for poly in db.Region(top.begin_shapes_rec(idx)).merged().each():
                b=poly.bbox()
                if poly.area()!=b.area():raise ValueError("Nonrectangular baseline "+n)
                self.add(n,boxkey(b))
    def tiles(self,b,margin=0):
        return itertools.product(range((b[0]-margin)//self.bin,(b[2]+margin)//self.bin+1),
                                 range((b[1]-margin)//self.bin,(b[3]+margin)//self.bin+1))
    def add(self,n,b):
        for x,y in self.tiles(b):self.bins[n,x,y].append(b)
    def neighbors(self,n,b):
        return {c for x,y in self.tiles(b,self.reach) for c in self.bins.get((n,x,y),())}
    def compatible(self,n,a,b):
        q=self.r.q
        if touch(a,b):
            # Shared terminal access on the original chain only, not
            # shared upper-metal trunks. M3 unions must stay local.
            if n=="M2" and a[2]-a[0]<=q(24) and a[3]-a[1]<=q(12) and contains(b,a):return True
            if n=="V2" and a==b:return True
            if n=="M3" and a[0]==b[0] and a[2]==b[2] and max(a[3],b[3])-min(a[1],b[1])<=q(120):return True
            return False
        dx=max(0,a[0]-b[2],b[0]-a[2]);dy=max(0,a[1]-b[3],b[1]-a[3])
        if n in RULES:
            _,_,gx,gy,diag=map(q,RULES[n])
            return not ((dy==0 and dx<gx) or (dx==0 and dy<gy) or (dx>0 and dy>0 and dx*dx+dy*dy<diag*diag))
        gap=q(38 if n in ("V7","V8") else 24 if n=="V4" else 18)
        return dx*dx+dy*dy>=gap*gap
    def attempt(self,route,bx,by):
        r=self.r;key=route["key"];_,_,_,xp,yp=key
        nx,ny=repetitions(key,bx,by)
        pending=[]
        scratch=defaultdict(list)
        for j in range(ny):
            for i in range(nx):
                ox=(xp+2*i)*r.dx;oy=(yp+2*j)*r.dy
                for n,rects in route["shapes"].items():
                    for rect in rects:
                        a=translate(rect,ox,oy)
                        if n in RULES:
                            w,h,*_=map(r.q,RULES[n])
                            if a[2]-a[0]<w or a[3]-a[1]<h:return False
                        if any(not self.compatible(n,a,b) for b in self.neighbors(n,a)):return False
                        other={b for u,v in self.tiles(a,self.reach) for b in scratch.get((n,u,v),())}
                        if any(not self.compatible(n,a,b) for b in other):return False
                        pending.append((n,a))
                        for u,v in self.tiles(a):scratch[n,u,v].append(a)
        for n,a in pending:self.add(n,a)
        return True

def options(key):
    if key[0]=="H":
        # Try low metal first, then independent high horizontal layers.
        for layer in (2,4,6,8):
            for shift in (-32,32,-64,64,-47,47,0,-24,24,-56,56):
                if layer==2 and shift==0:continue
                yield layer,shift,0
    else:
        for layer in (5,7,9):
            for shift in (0,-47,47,-32,32,-64,64,-24,24,-56,56):
                for anchor in (0,1):yield layer,shift,anchor

def search(pdk,oldfs,used,side,limit):
    l,t=old.build(pdk,side,side,(20,30),oldfs)
    r=Router(pdk,l);occ=Occupancy(r,t);chosen=[];tested=0
    missing=allkeys()-used
    # Mix axes; spread across rows and parity, deterministic.
    order=sorted(missing,key=lambda k:(k[1],k[2],k[3]^k[4],k[0],k[3],k[4]))
    for k in order:
        logical_check(k)
        for layer,shift,anchor in options(k):
            tested+=1
            route=r.route(k,layer,shift,anchor)
            if route is not None and occ.attempt(route,side//20,side//20):
                chosen.append((k,layer,shift,anchor));break
        if limit and len(chosen)>=limit:break
        if tested%500==0:print("searched",tested,"accepted",len(chosen),flush=True)
    return chosen,tested

def cname(k,layer,shift,anchor):
    return "S9_"+"_".join(map(str,(*k,layer,shift,anchor))).replace("-","N")
def deploy(pdk,l,base,cols,rows,chosen):
    r=Router(pdk,l);top=l.create_cell(TOP);top.insert(db.CellInstArray(base.cell_index(),db.Trans()))
    for key,layer,shift,anchor in chosen:
        route=r.route(key,layer,shift,anchor)
        if route is None:raise ValueError("Nonrectangular route")
        cell=l.create_cell(cname(key,layer,shift,anchor))
        for n,rs in route["shapes"].items():
            for b in rs:cell.shapes(r.layers[n]).insert(db.Box(*b))
        nx,ny=repetitions(key,cols//20,rows//20);_,_,_,x,y=key
        tr=db.Trans(x*r.dx,y*r.dy)
        if min(nx,ny)==0:continue
        if nx==ny==1:top.insert(db.CellInstArray(cell.cell_index(),tr))
        else:top.insert(db.CellInstArray(cell.cell_index(),tr,db.Vector(2*r.dx,0),db.Vector(0,2*r.dy),nx,ny))
    return top

def verify_new(pdk,path,cols,rows,chosen):
    l=db.Layout();l.read(str(path));t=l.top_cell();r=Router(pdk,l)
    regs={n:db.Region(t.begin_shapes_rec(idx)).merged() for n,idx in r.layers.items()}
    boxes={n:{boxkey(p.bbox()) for p in reg.each() if p.area()==p.bbox().area()} for n,reg in regs.items() if n in METALS}
    cuts=defaultdict(lambda:defaultdict(list));step=r.q(504)
    for n in CUTS:
        for poly in regs[n].each():
            b=poly.bbox()
            for u in range(b.left//step,b.right//step+1):
                for v in range(b.bottom//step,b.top//step+1):cuts[n][u,v].append(boxkey(b))
    def contacts(n,b):
        if n is None or n not in CUTS:return []
        cand={c for u in range(b[0]//step,b[2]//step+1) for v in range(b[1]//step,b[3]//step+1) for c in cuts[n].get((u,v),())}
        return sorted(((c[0]+c[2])//2,(c[1]+c[3])//2) for c in cand if overlap(c,b))
    seen=set()
    for key,layer,shift,anchor in chosen:
        z=r.route(key,layer,shift,anchor);n=f"M{layer}";nx,ny=repetitions(key,cols//20,rows//20)
        for j in range(ny):
            for i in range(nx):
                ox=(key[3]+2*i)*r.dx;oy=(key[4]+2*j)*r.dy
                b=translate(z["trunk"],ox,oy);ident=(n,b)
                if b not in boxes[n] or ident in seen:raise ValueError("Missing or merged new trunk")
                seen.add(ident)
                wanted=sorted((x+ox,y+oy) for x,y in z["terminals"])
                if contacts("V"+str(z["lower"]),b)!=wanted:raise ValueError("Wrong trunk terminal cuts")
                if z["upper"] and contacts("V"+str(z["upper"]),b):raise ValueError("Unexpected upper contact")
                if z["jog"]:
                    g=translate(z["jog"],ox,oy)
                    if g not in boxes["M4"]:raise ValueError("Missing or merged new jog")
                    for v,k in [("V3","jog_v3"),("V4","jog_v4")]:
                        x,y=z[k]
                        if contacts(v,g)!=[(x+ox,y+oy)]:raise ValueError("Wrong jog contacts")
                # All individual route polygons must survive readback.
                for layer_name,rects in z["shapes"].items():
                    for b0 in rects:
                        b1=db.Box(*translate(b0,ox,oy))
                        if not (db.Region(b1)-regs[layer_name]).is_empty():raise ValueError("Missing new shape")
    return len(seen)

def coupon(pdk,out,oldfs,chosen,side,tag):
    l,b=old.build(pdk,side,side,(20,30),oldfs)
    t=deploy(pdk,l,b,side,side,chosen);path=out/f"coupon-{tag}-{side}.gds";l.write(str(path))
    dense.METALS=METALS;dense.CUTS=CUTS;dense.NAMES=LAYERS
    local.RULES.update(RULES)
    report=dense.geometry(pdk,path)
    report["coupon"]=path.name
    report["families"]=len(chosen)
    report["scope"]="Bounded independent M1-M9/V1-V8 rectangle/pad checks; M8/M9 conservative LEF-derived rules; no official signoff"
    try:
        if report["total"]==0:
            report["new_trunks"]=verify_new(pdk,path,side,side,chosen)
            report["old8"]=old.verify(pdk,path,side,side,oldfs)
            report["old7"]=low.verify_new(pdk,path,side,side,low.families(low.GROUPS))
            report["old6"]=dense.verify_extra(pdk,path,side,side)
            report["connectivity"]=prev.extract(pdk,path,side,side,(20,30))
    except ValueError as e:report["error"]=str(e)
    report["passed"]=report["total"]==0 and "connectivity" in report
    print(json.dumps(report,indent=2),flush=True)
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--pdk",type=Path,required=True);p.add_argument("--artifact",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--limit",type=int,default=0)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    audit=json.loads((a.artifact/"stage8-audit.json").read_text())
    full=a.artifact/"OMEGA2_GT2N_STAGE8_NOT_SIGNOFF.oas"
    assert audit["deployment_allowed"] and sha(full)==audit["wafer"]["sha256"]
    oldfs=[tuple(f) for f in audit["accepted"]]
    used=ledger(oldfs);bx,by=local.NX//20,local.NY//20
    baseline=399*bx*by+sum(count(k,bx,by) for k in used)
    intended=399*bx*by+sum(count(k,bx,by) for k in allkeys())
    assert baseline==audit["wafer"]["materialized_edges"]
    assert intended-baseline==audit["wafer"]["missing_edges"]
    for k in allkeys():logical_check(k)
    print("baseline",baseline,"missing periodic families",len(allkeys()-used),flush=True)
    # Six macro columns cover both period-2 seam and period-3 gate phases.
    chosen,tested=search(a.pdk,oldfs,used,120,a.limit)
    print("screened",tested,"accepted candidates",len(chosen),flush=True)
    (a.out/"candidates.json").write_text(json.dumps(chosen,indent=2)+"\n")
    reports=[];accepted=[]
    # Fail closed. Try the whole set, then smaller prefixes if necessary.
    for n in dict.fromkeys((len(chosen),len(chosen)//2,len(chosen)//4)):
        if n<=0:continue
        batch=chosen[:n];r=coupon(a.pdk,a.out,oldfs,batch,80,f"n{n}");reports.append(r)
        if not r["passed"]:continue
        r=coupon(a.pdk,a.out,oldfs,batch,120,f"n{n}");reports.append(r)
        if r["passed"]:accepted=batch;break
    result=dict(baseline_edges=baseline,intended_edges=intended,candidate_routes_tested=tested,
                candidate_families=len(chosen),accepted_families=accepted,
                reports=reports,deployment_allowed=bool(accepted),
                full_wafer_extraction=False,official_signoff=False)
    if accepted:
        keys=[x[0] for x in accepted];assert len(set(keys))==len(keys) and not set(keys)&used
        l=db.Layout();l.read(str(full));base=l.top_cell();assert base.name==old.TOP
        top=deploy(a.pdk,l,base,local.NX,local.NY,accepted)
        path=a.out/"OMEGA2_GT2N_STAGE9_PERIODIC_NOT_SIGNOFF.oas";l.write(str(path))
        re=db.Layout();re.read(str(path));t=re.top_cell();assert t.name==TOP
        counts=Counter()
        for i in t.each_inst():counts[re.cell(i.cell_index).name]+=max(1,i.na)*max(1,i.nb)
        assert counts[old.TOP]==1
        bylayer=Counter();byaxis=Counter()
        for k,layer,s,h in accepted:
            n=count(k,bx,by);assert counts[cname(k,layer,s,h)]==n
            bylayer[f"M{layer}"]+=n;byaxis[k[0]]+=n
        added=sum(bylayer.values())
        result["wafer"]=dict(added_edges=added,materialized_edges=baseline+added,
            missing_edges=intended-baseline-added,coverage=(baseline+added)/intended,
            added_by_layer=dict(bylayer),added_by_axis=dict(byaxis),
            sha256=sha(path),file_bytes=path.stat().st_size)
    (a.out/"stage9-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("reports","accepted_families")},indent=2),flush=True)
if __name__=="__main__":main()
