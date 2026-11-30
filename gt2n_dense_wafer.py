"""Stage 6: denser physical seam routing on the unchanged stage-5 slab.

All added families are real diamond edges; still an incomplete diamond.
Gate deployment on independent DRC subset and bounded polygon extraction.
"""
import argparse,json,hashlib
from collections import Counter,defaultdict
from pathlib import Path
import klayout.db as db
import gt2n_local_drc as local
import gt2n_connected_wafer as prev
from gt2n_diamond_reference import read_technology
from gt2n_stage2 import unit

TOP="OMEGA2_GT2N_DENSE_SUBGRAPH_NOT_SIGNOFF"
M=20
EXTRA_H=[]
for row in range(0,20,2):
    EXTRA_H.append((row,3,-47,None))
    if row!=2:EXTRA_H.append((row,6,47,None))
for row in range(3,20,2):
    EXTRA_H.extend(((row,2,-47,0),(row,2,47,1),(row,6,0,0)))
EXTRA_V=[(1,1,0,5,0),(1,19,1,5,0)]
for phase,cols in [(0,(2,4,6,8)),(1,(10,12,14,16))]:
    EXTRA_V.extend((2,c,phase,7,47) for c in cols)
METALS=tuple(f"M{i}" for i in range(1,8))
CUTS=tuple(f"V{i}" for i in range(1,7))
NAMES=METALS+CUTS

def families():
    out=[]
    for i,(row,k,shift,phase) in enumerate(EXTRA_H):
        a=2*k+row%2;b=2*k+1-row%2
        out.append(dict(name=f"DENSE_H_{i}",axis="H",row=row,a=a,b=b,
                        shift=shift,phase=phase,layer=4))
    for i,(row,col,phase,layer,shift) in enumerate(EXTRA_V):
        out.append(dict(name=f"DENSE_V_{i}",axis="V",row=row,a=col,b=col+1-2*(row%2),
                        shift=shift,phase=phase,layer=layer))
    return out

def placements(f,bx,by):
    phase=f["phase"]
    first=0 if phase is None else phase
    period=1 if phase is None else 2
    if f["axis"]=="H":
        return first,0,max(0,(bx-2-first)//period+1),by,period,1
    return 0,first,bx,max(0,(by-2-first)//period+1),1,period

def check_plan():
    # Exact logical coordinate check and no duplicate edge intent in a
    # representative 4x4 macro array, including previous stage-5 edges.
    def folded(col,row):
        y,u=divmod(col,20);z,h=divmod(row,20)
        r,s=divmod(u,2)
        return (h*10+(9-r if h%2 else r),y,z,s^(h%2))
    seen=set()
    def edge(a,b):
        x,y,z,s=folded(*a);u,v,w,t=folded(*b)
        assert (s,t)==(0,1)
        assert (u,v,w) in ((x,y-1,z),(x,y,z-1))
        key=(a,b)
        if key in seen:raise ValueError("Duplicate branch "+str(key))
        seen.add(key)
    for z in range(4):
        for y in range(3):
            for row in prev.H_ROWS:edge((20*(y+1),20*z+row),(20*y+1,20*z+row))
    for z in range(3):
        for y in range(4):
            for col in prev.V_COLUMNS[z%2]:edge((20*y+col,20*(z+1)+1),(20*y+col-1,20*z+1))
    for f in families():
        x,y,nx,ny,dx,dy=placements(f,4,4)
        for j in range(ny):
            for i in range(nx):
                u,v=x+i*dx,y+j*dy
                a=(20*(u+(f["axis"]=="H"))+f["a"],20*(v+(f["axis"]=="V"))+f["row"])
                b=(20*u+f["b"],20*v+f["row"])
                edge(a,b)
    return len(seen)

def build(pdk,cols,rows,source):
    l,base=prev.build(pdk,cols,rows,source)
    mp,vs=read_technology(pdk);q=lambda n:unit(l,n)
    p,h=q(local.PX),q(local.PY);dx,dy=20*p,20*h;xp,yp=q(63),q(88)
    top=l.create_cell(TOP);top.insert(db.CellInstArray(base.cell_index(),db.Trans()))
    layers={n:l.layer(*mp[n]) for n in NAMES}
    def box(t,n,x,y,u,v):
        t.shapes(layers[n]).insert(db.Box(x,y,u,v))
    def via(t,k,x,y):
        for n,(a,b,c,d) in vs[f"V{k}_0"]:
            box(t,n,x+q(a),y+q(b),x+q(c),y+q(d))
    def access(t,x,y0,y):
        via(t,2,x,y0)
        # M3 is vertical. The official V3 M3 pad is 29 nm long.
        box(t,"M3",x-q(7),min(y0,y)-q(14.5),x+q(7),max(y0,y)+q(14.5))
        via(t,3,x,y)
    for f in families():
        t=l.create_cell(f["name"]);r=f["row"];y0=yp+r*h;y=y0+q(f["shift"])
        a=xp+f["a"]*p;b=xp+f["b"]*p
        if f["axis"]=="H":
            a+=dx
            box(t,"M4",b-q(21),y-q(10.5),a+q(21),y+q(10.5))
            access(t,a,y0,y);access(t,b,y0,y)
        else:
            ya=y+dy;k=f["layer"]
            width=q(21 if k==5 else 38);pad=q(21 if k==5 else 27.5)
            box(t,f"M{k}",a-width//2,y-pad,a+width//2,ya+pad)
            box(t,"M4",min(a,b)-q(21),y-q(10.5),max(a,b)+q(21),y+q(10.5))
            access(t,b,y0,y);access(t,a,y0+dy,ya)
            for j in range(4,k):
                via(t,j,a,y);via(t,j,a,ya)
        x0,y1,nx,ny,ix,iy=placements(f,cols//20,rows//20)
        if nx and ny:
            tr=db.Trans(x0*dx,y1*dy)
            if nx==ny==1:top.insert(db.CellInstArray(t.cell_index(),tr))
            else:top.insert(db.CellInstArray(t.cell_index(),tr,db.Vector(ix*dx,0),
                                             db.Vector(0,iy*dy),nx,ny))
    for unused in list(l.top_cells()):
        if unused.cell_index()!=top.cell_index():l.delete_cell(unused.cell_index())
    return l,top

def geometry(pdk,path):
    prev.METALS=METALS;prev.CUTS=CUTS;prev.NAMES=NAMES
    local.RULES.update({"M6":(55,38,55,38,45),"M7":(38,55,38,55,45)})
    local.LAYERS=tuple(dict.fromkeys(local.LAYERS+NAMES))
    report=prev.check_geometry(pdk,path)
    # M7 rectangular rules above are conservative independent extensions,
    # not an official M7 ICV rule deck.
    report["scope"]="Stage 5 rule subset plus M6 official dimensions/spacing and conservative M7 LEF-based extension; V1-V6 cut/pad checks"
    return report

def verify_extra(pdk,path,cols,rows):
    l=db.Layout();l.read(str(path));top=l.top_cell();mp,_=read_technology(pdk)
    q=lambda n:unit(l,n);p,h=q(local.PX),q(local.PY);dx,dy=20*p,20*h
    xp,yp=q(63),q(88)
    regs={n:db.Region(top.begin_shapes_rec(l.layer(*mp[n]))).merged() for n in NAMES}
    # Verify a distinct physical trunk with exact expected rectangle at
    # each intended edge. The base extraction checks global A connectivity.
    indexed={}
    for n in ("M4","M5","M7"):
        indexed[n]={tuple((b.left,b.bottom,b.right,b.top)) for poly in regs[n].each()
                    for b in [poly.bbox()] if poly.area()==b.area()}
    checked=Counter()
    for f in families():
        x0,y0,nx,ny,ix,iy=placements(f,cols//20,rows//20)
        for j in range(ny):
            for i in range(nx):
                ox=(x0+i*ix)*dx;oy=(y0+j*iy)*dy
                y=oy+yp+f["row"]*h+q(f["shift"])
                a=ox+xp+f["a"]*p;b=ox+xp+f["b"]*p
                if f["axis"]=="H":
                    a+=dx
                    expected=(b-q(21),y-q(10.5),a+q(21),y+q(10.5))
                else:
                    half=q(10.5 if f["layer"]==5 else 19)
                    pad=q(21 if f["layer"]==5 else 27.5)
                    expected=(a-half,y-pad,a+half,y+dy+pad)
                n=f"M{f['layer']}"
                if expected not in indexed[n]:raise ValueError(f"Missing or merged {f['name']} trunk {expected}")
                checked[f["axis"]]+=1
    return dict(verified_added_H_edges=checked["H"],verified_added_V_edges=checked["V"],
                scope="Distinct trunk rectangles in reloaded GDS plus default via coverage from DRC subset")

def wafer_audit(path,cols,rows):
    l=db.Layout();l.read(str(path));t=l.top_cell()
    if t.name!=TOP:raise ValueError("Wrong top")
    actual=Counter()
    for i in t.each_inst():actual[l.cell(i.cell_index).name]+=max(1,i.na)*max(1,i.nb)
    bx,by=cols//20,rows//20
    extra=Counter()
    for f in families():
        _,_,nx,ny,_,_=placements(f,bx,by)
        if actual[f["name"]]!=nx*ny:raise ValueError("Wrong hierarchy count "+f["name"])
        extra[f["axis"]]+=nx*ny
    local_edges=399*bx*by
    h=10*(bx-1)*by+extra["H"];v=4*bx*(by-1)+extra["V"]
    intended=local_edges+200*((bx-1)*by+bx*(by-1))
    total=local_edges+h+v
    return dict(vertices=cols*rows,gate_instances=cols*rows-1,
                added_H_edges=extra["H"],added_V_edges=extra["V"],
                materialized_edges=total,intended_edges=intended,
                missing_edges=intended-total,coverage=total/intended,
                file_bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                full_diamond_routed=False,signoff=False)

def main():
    p=argparse.ArgumentParser();p.add_argument("--pdk",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    plan=check_plan()
    # Four macro columns and rows cover both seam phases, repeated adjacent
    # seams, all gate phases, and a vacant source. Not exhaustive wafer DRC.
    cols=rows=80;source=(20,30)
    l,t=build(a.pdk,cols,rows,source);path=a.out/"dense-coupon.gds";l.write(str(path))
    report=geometry(a.pdk,path);report["logical_edges_in_plan_test"]=plan
    try:
        report["extraction"]=prev.extract(a.pdk,path,cols,rows,source)
        report["added_trunks"]=verify_extra(a.pdk,path,cols,rows)
    except ValueError as e:report["extraction_error"]=str(e)
    report["deployment_allowed"]=report["total"]==0 and "added_trunks" in report
    if report["deployment_allowed"]:
        path=a.out/"OMEGA2_GT2N_DENSE_SUBGRAPH_NOT_SIGNOFF.oas"
        l,t=build(a.pdk,local.NX,local.NY,local.SOURCE);l.write(str(path))
        report["wafer"]=wafer_audit(path,local.NX,local.NY)
    report["official_icv_run"]=False
    report["full_diamond_deployed"]=False
    (a.out/"stage6-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
