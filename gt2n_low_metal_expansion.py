"""Stage 7: additional horizontal diamond branches on low metal.

Use M2 lanes displaced from the local M2 chain, with M3 and V2 at
the two designated vertices. Preserve all previously approved geometry.
Bounded DRC subset and explicit two-terminal extraction gate deployment.
"""
import argparse, json, hashlib
from collections import Counter, defaultdict
from pathlib import Path
import klayout.db as db
import gt2n_local_drc as local
import gt2n_connected_wafer as prev
import gt2n_dense_wafer as dense
from gt2n_diamond_reference import read_technology
from gt2n_stage2 import unit

TOP="OMEGA2_GT2N_LOW_METAL_EXPANSION_NOT_SIGNOFF"
GROUPS=("even_inner","even_outer","odd")
def families(groups):
    fs=[]
    for row in range(20):
        if row%2==0:
            options=[]
            if "even_inner" in groups:options.extend(((1,-32,None),(2,32,None)))
            if "even_outer" in groups:options.extend(((4,-64,None),(5,64,None)))
        else:
            options=[(1,-32,0),(1,32,1)] if "odd" in groups else []
        for k,shift,phase in options:
            fs.append(dict(name=f"STAGE7_H_R{row}_K{k}_P{phase}",
                           axis="H",row=row,a=2*k+row%2,b=2*k+1-row%2,
                           shift=shift,phase=phase,layer=2))
    return fs

def verify_plan(fs):
    # Stage 5/6 and new families on four macros; reject duplicate logical edges.
    old=dense.families()
    dense.families=lambda:old+fs
    try:return dense.check_plan()
    finally:dense.families=lambda:old

def build(pdk,cols,rows,source,fs):
    l,base=dense.build(pdk,cols,rows,source)
    mp,vs=read_technology(pdk)
    q=lambda n:unit(l,n)
    p,h=q(local.PX),q(local.PY)
    dx,dy=20*p,20*h;xp,yp=q(63),q(88)
    layers={n:l.layer(*mp[n]) for n in ("M2","M3","V2")}
    top=l.create_cell(TOP);top.insert(db.CellInstArray(base.cell_index(),db.Trans()))
    def box(t,n,x,y,u,v):
        t.shapes(layers[n]).insert(db.Box(x,y,u,v))
    def via(t,x,y):
        for n,(a,b,c,d) in vs["V2_0"]:
            box(t,n,x+q(a),y+q(b),x+q(c),y+q(d))
    for f in fs:
        t=l.create_cell(f["name"])
        y0=yp+f["row"]*h;y=y0+q(f["shift"])
        a=xp+f["a"]*p+dx;b=xp+f["b"]*p
        box(t,"M2",b-q(12),y-q(6),a+q(12),y+q(6))
        for x in (a,b):
            via(t,x,y0);via(t,x,y)
            box(t,"M3",x-q(7),min(y0,y)-q(14),x+q(7),max(y0,y)+q(14))
        i,j,nx,ny,ix,iy=dense.placements(f,cols//20,rows//20)
        if nx and ny:
            tr=db.Trans(i*dx,j*dy)
            if nx==ny==1:top.insert(db.CellInstArray(t.cell_index(),tr))
            else:top.insert(db.CellInstArray(t.cell_index(),tr,db.Vector(ix*dx,0),
                                             db.Vector(0,iy*dy),nx,ny))
    for t in list(l.top_cells()):
        if t.cell_index()!=top.cell_index():l.delete_cell(t.cell_index())
    return l,top

def verify_new(pdk,path,cols,rows,fs):
    l=db.Layout();l.read(str(path));top=l.top_cell();mp,vs=read_technology(pdk)
    q=lambda n:unit(l,n);p,h=q(local.PX),q(local.PY)
    dx,dy=20*p,20*h;xp,yp=q(63),q(88)
    regs={n:db.Region(top.begin_shapes_rec(l.layer(*mp[n]))).merged() for n in ("M2","M3","V2")}
    def key(b):return (b.left,b.bottom,b.right,b.top)
    boxes={key(b):b for poly in regs["M2"].each() for b in [poly.bbox()] if poly.area()==b.area()}
    # Bin actual V2 cuts to verify each new trunk has precisely its two
    # intended contacts, no intermediate tap. Verify both M3 access spans
    # and their landing on the original center-row M2.
    cuts=defaultdict(list)
    for poly in regs["V2"].each():
        b=poly.bbox()
        cuts[b.center().y].append(b)
    checked=set()
    for f in fs:
        i,j,nx,ny,ix,iy=dense.placements(f,cols//20,rows//20)
        for v in range(ny):
            for u in range(nx):
                ox=(i+u*ix)*dx;oy=(j+v*iy)*dy
                y0=oy+yp+f["row"]*h;y=y0+q(f["shift"])
                a=ox+xp+f["a"]*p+dx;b=ox+xp+f["b"]*p
                expected=(b-q(12),y-q(6),a+q(12),y+q(6))
                if expected not in boxes or expected in checked:
                    raise ValueError("Missing/merged/duplicate M2 trunk "+str(expected))
                checked.add(expected)
                contacts=sorted(c.center().x for c in cuts[y] if boxes[expected].overlaps(c))
                if contacts!=[b,a]:raise ValueError("Wrong contacts on new M2 trunk: "+str(contacts))
                for x in (a,b):
                    if x not in [c.center().x for c in cuts[y0]]:
                        raise ValueError("Missing center-row cut")
                    access=db.Region(db.Box(x-q(7),min(y0,y),x+q(7),max(y0,y)))
                    if not (access-regs["M3"]).is_empty():
                        raise ValueError("M3 terminal access open")
                    landing=db.Region(db.Box(x-q(7),y0-q(6),x+q(7),y0+q(6)))
                    if not (landing-regs["M2"]).is_empty():
                        raise ValueError("M2 center-row landing open")
    return dict(verified_new_branches=len(checked),exact_two_terminal_cuts=True)

def coupon(pdk,out,groups,side=60):
    fs=families(groups);plan=verify_plan(fs)
    source=(20,30);path=out/("coupon-"+"-".join(groups)+f"-{side}.gds")
    l,t=build(pdk,side,side,source,fs);l.write(str(path))
    report=dense.geometry(pdk,path)
    report.update(groups=list(groups),logical_plan_edges=plan,coupon=path.name)
    try:
        report["new_terminals"]=verify_new(pdk,path,side,side,fs)
        report["extraction"]=prev.extract(pdk,path,side,side,source)
        report["previous_trunks"]=dense.verify_extra(pdk,path,side,side)
    except ValueError as e:report["extraction_error"]=str(e)
    report["passed"]=report["total"]==0 and "previous_trunks" in report
    print(json.dumps(report,indent=2),flush=True)
    return report

def audit_full(path,fs):
    l=db.Layout();l.read(str(path));t=l.top_cell()
    if t.name!=TOP:raise ValueError("Wrong top")
    counts=Counter()
    for i in t.each_inst():counts[l.cell(i.cell_index).name]+=max(1,i.na)*max(1,i.nb)
    bx,by=local.NX//20,local.NY//20
    added=0
    for f in fs:
        _,_,nx,ny,_,_=dense.placements(f,bx,by)
        if counts[f["name"]]!=nx*ny:raise ValueError("Array count "+f["name"])
        added+=nx*ny
    # Read the previous stage hierarchy too, rather than assume its count.
    parent=l.cell(dense.TOP)
    old=Counter()
    for i in parent.each_inst():old[l.cell(i.cell_index).name]+=max(1,i.na)*max(1,i.nb)
    old_extra=0
    for f in dense.families():
        _,_,nx,ny,_,_=dense.placements(f,bx,by)
        if old[f["name"]]!=nx*ny:raise ValueError("Previous hierarchy count")
        old_extra+=nx*ny
    previous=399*bx*by+10*(bx-1)*by+4*bx*(by-1)+old_extra
    intended=399*bx*by+200*((bx-1)*by+bx*(by-1))
    return dict(previous_edges=previous,added_edges=added,materialized_edges=previous+added,
                missing_edges=intended-previous-added,coverage=(previous+added)/intended,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),file_bytes=path.stat().st_size,
                full_diamond=False,official_drc=False,signoff=False)

def main():
    p=argparse.ArgumentParser();p.add_argument("--pdk",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    # Try all three groups together first. If rejected, greedily retain
    # only groups passing independent coupon checks. Never waive a rule.
    attempts=[];accepted=list(GROUPS)
    report=coupon(a.pdk,a.out,accepted);attempts.append(report)
    if not report["passed"]:
        accepted=[]
        for g in GROUPS:
            candidate=accepted+[g]
            report=coupon(a.pdk,a.out,candidate);attempts.append(report)
            if report["passed"]:accepted=candidate
    final=None
    if accepted:
        final=coupon(a.pdk,a.out,accepted,80);attempts.append(final)
    result=dict(attempts=attempts,accepted_groups=accepted,
                deployment_allowed=bool(final and final["passed"]),
                official_icv=False,full_diamond_routed=False)
    if result["deployment_allowed"]:
        fs=families(accepted)
        l,t=build(a.pdk,local.NX,local.NY,local.SOURCE,fs)
        path=a.out/"OMEGA2_GT2N_LOW_METAL_EXPANSION_NOT_SIGNOFF.oas";l.write(str(path))
        result["wafer"]=audit_full(path,fs)
    (a.out/"stage7-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="attempts"},indent=2),flush=True)
if __name__=="__main__":main()
