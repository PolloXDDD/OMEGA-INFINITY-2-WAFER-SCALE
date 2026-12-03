"""Stage 10: periodic rip-up/reroute with interstitial M3 vertical trunks.

Preserve every stage-9 logical edge. Rebuild only its replaceable route
families, keeping the hash-verified stage-8 physical hierarchy immutable.
Search multiple orderings; accept only a strictly larger verified edge set.
"""
import argparse,hashlib,json,itertools,random
from collections import Counter,defaultdict
from pathlib import Path
import klayout.db as db
import gt2n_periodic_router as s9
import gt2n_vertical_expansion as old
import gt2n_local_drc as local
import gt2n_connected_wafer as prev
import gt2n_dense_wafer as dense
import gt2n_low_metal_expansion as low

TOP="OMEGA2_GT2N_STAGE10_ADAPTIVE_NOT_SIGNOFF"

class Router(s9.Router):
    def route(self,key,layer,shift,anchor):
        if layer!=3:return super().route(key,layer,shift,anchor)
        if key[0]!="V" or shift==0:return None
        q=self.q;a,b=s9.endpoints(key)
        xa,ya=q(63+a[0]*local.PX),q(88+a[1]*local.PY)
        xb,yb=q(63+b[0]*local.PX),q(88+b[1]*local.PY)
        x=min(xa,xb)+q((84,126,168)[anchor])
        sa,sb=ya+q(shift),yb+q(shift)
        shapes=defaultdict(list)
        def rect(n,*v):shapes[n].append(db.Box(*v))
        def via(xx,yy):
            for n,(a,b,c,d) in self.vs["V2_0"]:
                rect(n,xx+q(a),yy+q(b),xx+q(c),yy+q(d))
        trunk=(x-q(7),min(sa,sb)-q(14),x+q(7),max(sa,sb)+q(14))
        rect("M3",*trunk)
        jogs=[]
        for vx,vy,sy in ((xa,ya,sa),(xb,yb,sb)):
            via(vx,vy);via(vx,sy);via(x,sy)
            rect("M3",vx-q(7),min(vy,sy)-q(14),vx+q(7),max(vy,sy)+q(14))
            jog=(min(x,vx)-q(12),sy-q(6),max(x,vx)+q(12),sy+q(6))
            rect("M2",*jog);jogs.append((jog,sorted([(x,sy),(vx,sy)])))
        merged={}
        for n,rs in shapes.items():
            reg=db.Region()
            for b in rs:reg.insert(b)
            merged[n]=[]
            for poly in reg.merged().each():
                b=poly.bbox()
                if poly.area()!=b.area():return None
                merged[n].append(s9.boxkey(b))
        return dict(key=key,layer=layer,shift=shift,anchor=anchor,shapes=merged,
                    trunk=trunk,terminals=sorted([(x,sa),(x,sb)]),lower=2,upper=3,
                    jog=None,jogs=jogs)

def options(key,vertical_first=True):
    if key[0]=="V" and vertical_first:
        for shift in (-32,32,-47,47,-64,64,-24,24,-56,56):
            for anchor in (1,0,2):yield 3,shift,anchor
    yield from s9.options(key)
    if key[0]=="V" and not vertical_first:
        for shift in (-32,32,-47,47,-64,64,-24,24,-56,56):
            for anchor in (1,0,2):yield 3,shift,anchor

def unpack(a):return [(tuple(k),int(l),int(s),int(h)) for k,l,s,h in a]
def cname(entry):
    k,l,s,h=entry
    return "S10_"+"_".join(map(str,(*k,l,s,h))).replace("-","N")

def deploy(pdk,l,base,cols,rows,chosen):
    r=Router(pdk,l);top=l.create_cell(TOP);top.insert(db.CellInstArray(base.cell_index(),db.Trans()))
    for entry in chosen:
        key,layer,shift,anchor=entry
        route=r.route(*entry)
        if route is None:raise ValueError("Invalid route "+str(entry))
        cell=l.create_cell(cname(entry))
        for n,rs in route["shapes"].items():
            for b in rs:cell.shapes(r.layers[n]).insert(db.Box(*b))
        nx,ny=s9.repetitions(key,cols//20,rows//20)
        tr=db.Trans(key[3]*r.dx,key[4]*r.dy)
        if min(nx,ny)==0:continue
        if nx==ny==1:top.insert(db.CellInstArray(cell.cell_index(),tr))
        else:top.insert(db.CellInstArray(cell.cell_index(),tr,db.Vector(2*r.dx,0),db.Vector(0,2*r.dy),nx,ny))
    return top

def score(entries):
    return sum(s9.count(e[0],local.NX//20,local.NY//20) for e in entries)

def search(pdk,oldfs,used,prior,mode,side=120):
    l,t=old.build(pdk,side,side,(20,30),oldfs)
    r=Router(pdk,l)
    baseline={e[0]:e for e in prior}
    if mode=="preserve":
        t=s9.deploy(pdk,l,t,side,side,prior)
        chosen=list(prior)
    else:chosen=[]
    occ=s9.Occupancy(r,t)
    tested=0
    def add(key,prefs):
        nonlocal tested
        for layer,shift,anchor in dict.fromkeys(prefs):
            tested+=1
            route=r.route(key,layer,shift,anchor)
            if route is not None and occ.attempt(route,side//20,side//20):
                chosen.append((key,layer,shift,anchor));return True
        return False
    if mode!="preserve":
        # Rip up stage 9 only; all its keys must be recovered. Try their
        # original geometry as fallback. A failed recovery invalidates this run.
        order=sorted(baseline,key=lambda k:(k[0]!="V",k[1],k[2],k[3],k[4]))
        if mode=="reverse":order.reverse()
        for k in order:
            prefs=list(options(k))+[baseline[k][1:]]
            if mode=="reverse":prefs=[baseline[k][1:]]+prefs
            if not add(k,prefs):
                print("recovery failed",mode,k,flush=True)
                return [],tested
    missing=s9.allkeys()-used-{e[0] for e in chosen}
    if mode=="reverse":
        order=sorted(missing,key=lambda k:(k[0]!="V",-k[2],-k[1],k[4],k[3]))
    elif mode=="vertical":
        order=sorted(missing,key=lambda k:(k[0]!="V",k[2],k[1],k[3],k[4]))
    else:
        order=sorted(missing,key=lambda k:(k[0]!="V",k[1],k[2],k[3]^k[4],k[3],k[4]))
    for k in order:
        s9.logical_check(k);add(k,options(k))
    assert set(baseline)<={e[0] for e in chosen}
    print("mode",mode,"tested",tested,"families",len(chosen),"edges",score(chosen),flush=True)
    return chosen,tested

def verify_interstitial(pdk,path,side,entries):
    l=db.Layout();l.read(str(path));t=l.top_cell();r=Router(pdk,l)
    regs={n:db.Region(t.begin_shapes_rec(idx)).merged() for n,idx in r.layers.items()}
    boxes={n:{s9.boxkey(p.bbox()) for p in regs[n].each() if p.area()==p.bbox().area()} for n in ("M2","M3")}
    step=r.q(504);cuts=defaultdict(lambda:defaultdict(list))
    for n in ("V2","V3"):
        for p in regs[n].each():
            b=p.bbox()
            for u in range(b.left//step,b.right//step+1):
                for v in range(b.bottom//step,b.top//step+1):cuts[n][u,v].append(s9.boxkey(b))
    def contacts(n,b):
        cand={c for u in range(b[0]//step,b[2]//step+1) for v in range(b[1]//step,b[3]//step+1) for c in cuts[n].get((u,v),())}
        return sorted(((c[0]+c[2])//2,(c[1]+c[3])//2) for c in cand if s9.overlap(c,b))
    seen=set()
    for e in entries:
        k=e[0];z=r.route(*e)
        nx,ny=s9.repetitions(k,side//20,side//20)
        for j in range(ny):
            for i in range(nx):
                ox=(k[3]+2*i)*r.dx;oy=(k[4]+2*j)*r.dy
                b=s9.translate(z["trunk"],ox,oy)
                if b not in boxes["M3"] or b in seen:raise ValueError("Merged/missing M3 trunk")
                seen.add(b)
                if contacts("V2",b)!=sorted((x+ox,y+oy) for x,y in z["terminals"]):raise ValueError("Unexpected M3 cut")
                if contacts("V3",b):raise ValueError("Unexpected upper M3 contact")
                for jog,terms in z["jogs"]:
                    g=s9.translate(jog,ox,oy)
                    if g not in boxes["M2"]:raise ValueError("Merged/missing M2 jog")
                    if contacts("V2",g)!=sorted((x+ox,y+oy) for x,y in terms):raise ValueError("Unexpected jog cut")
                for n,rs in z["shapes"].items():
                    for rect in rs:
                        if not (db.Region(db.Box(*s9.translate(rect,ox,oy)))-regs[n]).is_empty():
                            raise ValueError("Missing route polygon")
    return len(seen)

def coupon(pdk,out,oldfs,chosen,side,tag):
    l,b=old.build(pdk,side,side,(20,30),oldfs)
    t=deploy(pdk,l,b,side,side,chosen);path=out/f"coupon-{tag}-{side}.gds";l.write(str(path))
    dense.METALS=s9.METALS;dense.CUTS=s9.CUTS;dense.NAMES=s9.LAYERS
    local.RULES.update(s9.RULES)
    report=dense.geometry(pdk,path);report["coupon"]=path.name
    try:
        if report["total"]==0:
            report["standard_trunks"]=s9.verify_new(pdk,path,side,side,[e for e in chosen if e[1]!=3])
            report["interstitial_trunks"]=verify_interstitial(pdk,path,side,[e for e in chosen if e[1]==3])
            report["old8"]=old.verify(pdk,path,side,side,oldfs)
            report["old7"]=low.verify_new(pdk,path,side,side,low.families(low.GROUPS))
            report["old6"]=dense.verify_extra(pdk,path,side,side)
            report["connectivity"]=prev.extract(pdk,path,side,side,(20,30))
    except ValueError as e:report["error"]=str(e)
    report["passed"]=report["total"]==0 and "connectivity" in report
    print(json.dumps(report,indent=2),flush=True)
    return report

def read_input(folder,stage,filename):
    audit=json.loads((folder/f"stage{stage}-audit.json").read_text())
    path=folder/filename
    if not audit["deployment_allowed"] or s9.sha(path)!=audit["wafer"]["sha256"]:
        raise ValueError("Unverified input "+str(path))
    return audit,path

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--pdk",type=Path,required=True);p.add_argument("--stage8",type=Path,required=True)
    p.add_argument("--stage9",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    a8,path8=read_input(a.stage8,8,"OMEGA2_GT2N_STAGE8_NOT_SIGNOFF.oas")
    a9,path9=read_input(a.stage9,9,"OMEGA2_GT2N_STAGE9_PERIODIC_NOT_SIGNOFF.oas")
    oldfs=[tuple(f) for f in a8["accepted"]];prior=unpack(a9["accepted_families"])
    used=s9.ledger(oldfs);prior_keys={e[0] for e in prior}
    bx,by=local.NX//20,local.NY//20
    baseline=399*bx*by+sum(s9.count(k,bx,by) for k in used)
    intended=399*bx*by+sum(s9.count(k,bx,by) for k in s9.allkeys())
    assert len(prior_keys)==len(prior) and not used&prior_keys
    assert baseline==a8["wafer"]["materialized_edges"]
    assert baseline+score(prior)==a9["wafer"]["materialized_edges"]
    assert intended==a9["intended_edges"]
    # Independently read stage 9 array counts and stage 8 parent.
    l=db.Layout();l.read(str(path9));top=l.top_cell();assert top.name==s9.TOP
    counts=Counter()
    for inst in top.each_inst():counts[l.cell(inst.cell_index).name]+=max(1,inst.na)*max(1,inst.nb)
    assert counts[old.TOP]==1
    for e in prior:assert counts[s9.cname(*e)]==s9.count(e[0],bx,by)
    candidates=[];runs=[]
    for mode in ("preserve","vertical","reverse"):
        chosen,tested=search(a.pdk,oldfs,used,prior,mode)
        runs.append(dict(mode=mode,tested=tested,families=len(chosen),edges=score(chosen)))
        if score(chosen)>score(prior):candidates.append((mode,chosen))
    candidates.sort(key=lambda p:score(p[1]),reverse=True)
    (a.out/"search.json").write_text(json.dumps(dict(runs=runs,candidates=candidates),indent=2)+"\n")
    accepted=[];reports=[];selected=None
    # Try at most two distinct improving solutions. No loss of an existing
    # edge is accepted even when its physical route changes.
    for mode,chosen in candidates[:2]:
        for side in (80,120):
            r=coupon(a.pdk,a.out,oldfs,chosen,side,mode);reports.append(r)
            if not r["passed"]:break
        else:accepted=chosen;selected=mode;break
    result=dict(baseline_edges=a9["wafer"]["materialized_edges"],intended_edges=intended,
                search_runs=runs,selected=selected,accepted_families=accepted,reports=reports,
                deployment_allowed=bool(accepted),official_signoff=False,full_wafer_extraction=False)
    if accepted:
        keys={e[0] for e in accepted}
        assert len(keys)==len(accepted) and prior_keys<=keys and not keys&used
        l=db.Layout();l.read(str(path8));base=l.top_cell();assert base.name==old.TOP
        deploy(a.pdk,l,base,local.NX,local.NY,accepted)
        path=a.out/"OMEGA2_GT2N_STAGE10_ADAPTIVE_NOT_SIGNOFF.oas";l.write(str(path))
        re=db.Layout();re.read(str(path));t=re.top_cell();assert t.name==TOP
        counts=Counter()
        for i in t.each_inst():counts[re.cell(i.cell_index).name]+=max(1,i.na)*max(1,i.nb)
        assert counts[old.TOP]==1
        layer_counts=Counter()
        for e in accepted:
            n=s9.count(e[0],bx,by);assert counts[cname(e)]==n
            layer_counts[f"M{e[1]}"]+=n
        total=baseline+sum(layer_counts.values())
        assert total>result["baseline_edges"]
        result["wafer"]=dict(added_edges=total-result["baseline_edges"],materialized_edges=total,
            missing_edges=intended-total,coverage=total/intended,sha256=s9.sha(path),
            file_bytes=path.stat().st_size,replaceable_edges_by_layer=dict(layer_counts),
            rerouted_prior_families=sum(e not in prior for e in accepted if e[0] in prior_keys))
    (a.out/"stage10-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("reports","accepted_families")},indent=2),flush=True)
if __name__=="__main__":main()
