"""Bounded digital Y-to-B access feasibility on the actual routed diamond.

This is NOT the wafer Circuit-SAT netlist. Test a deliberately specified
reference triplet only; never replicate it across the production wafer.
"""
import argparse,json
from pathlib import Path
from collections import defaultdict,Counter
import klayout.db as db
import gt2n_periodic_router as s9
import gt2n_vertical_expansion as s8
import gt2n_backside_mesh as pdn
import gt2n_local_drc as local
import gt2n_connected_wafer as prev
import gt2n_dense_wafer as dense
from gt2n_stage2 import unit
from gt2n_diamond_reference import read_technology

TOP="OMEGA2_STAGE12_DIGITAL_ACCESS_COUPON_ONLY"
def load(folder,stage,name):
    a=json.loads((folder/f"stage{stage}-audit.json").read_text())
    assert a["deployment_allowed"] and s9.sha(folder/name)==a["wafer"]["sha256"]
    return a
def pin_nm(col,row,p):
    return 63+col*local.PX+{"A":0,"Y":42,"B":84}[p],88+row*local.PY
def intended(side,source):
    for row in range(side):
        for col in range(side-1):
            if (col+1)%3==0 or (col,row)==source or (col+1,row)==source:continue
            yield ((col,row,"Y"),(col+1,row,"B"))
def route(pdk,l,base,side,source):
    r=s9.Router(pdk,l);q=r.q
    occ=s9.Occupancy(r,base)
    top=l.create_cell(TOP);top.insert(db.CellInstArray(base.cell_index(),db.Trans()))
    accepted=[];missing=[]
    for a,b in intended(side,source):
        xa,ya=pin_nm(*a);xb,yb=pin_nm(*b);assert ya==yb
        for shift in (32,-32,40,-40,24,-24,36,-36,42,-42):
            y=q(ya+shift);x,z=q(xa),q(xb)
            shapes=defaultdict(list)
            shapes["M2"].append((x-q(12),y-q(6),z+q(12),y+q(6)))
            for vx in (x,z):
                for n,(u,v,w,t) in r.vs["V1_0"]:
                    shapes[n].append((vx+q(u),y+q(v),vx+q(w),y+q(t)))
            # M1 must land inside an existing pin. M2 and V1 may not
            # touch any existing conductor/cut, including analog access.
            if any(not any(s9.contains(old,p) for old in occ.neighbors("M1",p)) for p in shapes["M1"]):continue
            good=True
            for n in ("M2","V1"):
                for p in shapes[n]:
                    if any(s9.touch(p,old) or not occ.compatible(n,p,old) for old in occ.neighbors(n,p)):
                        good=False;break
                if not good:break
            if not good:continue
            # V1 default M2 pads are contained in this trunk.
            trunk=shapes["M2"][0]
            assert all(s9.contains(trunk,p) for p in shapes["M2"])
            top.shapes(r.layers["M2"]).insert(db.Box(*trunk));occ.add("M2",trunk)
            for p in shapes["V1"]:
                top.shapes(r.layers["V1"]).insert(db.Box(*p));occ.add("V1",p)
            accepted.append(dict(driver=a,sink=b,shift_nm=shift));break
        else:missing.append(dict(driver=a,sink=b))
    return top,accepted,missing

def extract(pdk,path,side,source,accepted):
    l=db.Layout();l.read(str(path));top=l.top_cell();mp,_=read_technology(pdk)
    q=lambda n:unit(l,n);step=q(504)
    regs={n:db.Region(top.begin_shapes_rec(l.layer(*mp[n]))).merged() for n in s9.LAYERS}
    polys=[];by=defaultdict(list);bins=defaultdict(list)
    def tiles(b):
        for i in range(b.left//step,b.right//step+1):
            for j in range(b.bottom//step,b.top//step+1):yield i,j
    for n,reg in regs.items():
        for p in reg.each():
            i=len(polys);polys.append(p);by[n].append(i)
            for x,y in tiles(p.bbox()):bins[n,x,y].append(i)
    parent=list(range(len(polys)))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for k,n in enumerate(s9.CUTS,1):
        for i in by[n]:
            p=polys[i]
            for metal in (f"M{k}",f"M{k+1}"):
                cand={j for x,y in tiles(p.bbox()) for j in bins[metal,x,y]}
                matches=[j for j in cand if not (db.Region(p)&db.Region(polys[j])).is_empty()]
                if len(matches)!=1:raise ValueError("Unexpected via contacts "+n)
                parent[root(i)]=root(matches[0])
    def component(n,x,y):
        pt=db.Point(q(x),q(y))
        found={root(i) for i in bins[n,pt.x//step,pt.y//step] if polys[i].inside(pt)}
        if len(found)!=1:raise ValueError("Unexpected pin "+str((n,x,y)))
        return next(iter(found))
    sr=component("M2",*pin_nm(*source,"A"))
    pinsets=defaultdict(set);analog=0
    for row in range(side):
        for col in range(side):
            if (col,row)==source:continue
            if component("M1",*pin_nm(col,row,"A"))!=sr:raise ValueError("Open A")
            analog+=1
            for p in ("Y","B") if col%3 else ("Y",):
                k=component("M1",*pin_nm(col,row,p))
                if k==sr:raise ValueError("Digital short to AIN")
                pinsets[k].add((col,row,p))
    expected={frozenset((tuple(e["driver"]),tuple(e["sink"]))) for e in accepted}
    actual={frozenset(v) for v in pinsets.values() if len(v)>1}
    if actual!=expected:raise ValueError("Unexpected digital pin groups")
    return dict(analog_pins=analog,verified_digital_nets=len(actual),digital_pins=sum(map(len,pinsets.values())),
                unintended_pin_groups=0,digital_to_AIN_shorts=0)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--pdk",type=Path,required=True);p.add_argument("--stage8",type=Path,required=True)
    p.add_argument("--stage9",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    v8=load(a.stage8,8,"OMEGA2_GT2N_STAGE8_NOT_SIGNOFF.oas")
    v9=load(a.stage9,9,"OMEGA2_GT2N_STAGE9_PERIODIC_NOT_SIGNOFF.oas")
    old=[tuple(f) for f in v8["accepted"]]
    chosen=[(tuple(k),l,s,h) for k,l,s,h in v9["accepted_families"]]
    side=60;source=(20,30)
    l,base=s8.build(a.pdk,side,side,source,old)
    base=s9.deploy(a.pdk,l,base,side,side,chosen)
    base,_=pdn.build(a.pdk,l,base,side,side)
    t,accepted,missing=route(a.pdk,l,base,side,source)
    path=a.out/"YB_REFERENCE_COUPON_ONLY.gds";l.write(str(path))
    dense.METALS=s9.METALS;dense.CUTS=s9.CUTS;dense.NAMES=s9.LAYERS
    local.RULES.update(s9.RULES)
    drc=dense.geometry(a.pdk,path)
    result=dict(scope="Fixed bounded Y/B interconnect feasibility; NOT a SAT implementation",
        requested_nets=len(accepted)+len(missing),routed_nets=len(accepted),
        unrouted_nets=len(missing),routes=accepted,missing=missing,drc=drc,
        production_ready=False,full_wafer_deployed=False)
    try:
        result["extraction"]=extract(a.pdk,path,side,source,accepted)
        result["old9"]=s9.verify_new(a.pdk,path,side,side,chosen)
        result["old8"]=s8.verify(a.pdk,path,side,side,old)
        result["power"]=pdn.extract(a.pdk,path,side,side,source)
    except ValueError as e:result["error"]=str(e)
    result["passed"]=bool(accepted) and drc["total"]==0 and result.get("power",{}).get("passed",False)
    (a.out/"digital-access-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("routes","missing")},indent=2),flush=True)
    if not result["passed"]:raise SystemExit(1)
if __name__=="__main__":main()
