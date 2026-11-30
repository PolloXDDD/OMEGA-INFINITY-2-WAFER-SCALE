"""Stage 5: connect every macro using a verified subset of diamond edges.

Uses real GT2N M4/M5 and default V2/V3/V4 geometry. The complete
diamond has many more edges: this is a connected subgraph, not full routing.
"""
import argparse, json, hashlib
from collections import Counter, defaultdict
from pathlib import Path
import klayout.db as db
import gt2n_local_drc as local
from gt2n_diamond_reference import read_technology
from gt2n_stage2 import unit

TOP="OMEGA2_GT2N_CONNECTED_SUBGRAPH_NOT_SIGNOFF"
M=local.MACRO
H_ROWS=tuple(range(0,20,2))
V_COLUMNS={0:(3,5,7,9),1:(11,13,15,17)}
METALS=("M1","M2","M3","M4","M5")
CUTS=("V1","V2","V3","V4")
NAMES=METALS+CUTS

def build(pdk,cols,rows,source):
    l,base=local.build(pdk,cols,rows,source)
    mp,vs=read_technology(pdk)
    q=lambda n:unit(l,n)
    p,h=q(local.PX),q(local.PY)
    dx,dy=M*p,M*h
    xp,yp=q(63),q(88)
    layers={n:l.layer(*mp[n]) for n in NAMES}
    top=l.create_cell(TOP)
    top.insert(db.CellInstArray(base.cell_index(),db.Trans()))
    bx,by=cols//M,rows//M
    def rect(t,n,x,y,u,v):
        t.shapes(layers[n]).insert(db.Box(x,y,u,v))
    def via(t,key,x,y):
        for n,(a,b,c,d) in vs[key]:
            rect(t,n,x+q(a),y+q(b),x+q(c),y+q(d))
    def array(t,x,y,nx,ny,ax,ay):
        if nx<=0 or ny<=0:return
        if nx==ny==1:
            top.insert(db.CellInstArray(t.cell_index(),db.Trans(x,y)))
        else:
            top.insert(db.CellInstArray(t.cell_index(),db.Trans(x,y),
                                        db.Vector(ax,0),db.Vector(0,ay),nx,ny))
    # For even local row r, A is col 0 of the right macro and B is
    # col 1 of the left macro. Both have identical folded x and z.
    # 19-site wire, 1-site gap to next edge on the same metal track.
    hc=l.create_cell("STAGE5_H10_DIAMOND_EDGES")
    for row in H_ROWS:
        y=yp+row*h
        a=xp+dx;b=xp+p
        rect(hc,"M4",b-q(21),y-q(10.5),a+q(21),y+q(10.5))
        for x in (a,b):
            via(hc,"V2_0",x,y);via(hc,"V3_0",x,y)
    array(hc,0,0,bx-1,by,dx,dy)
    # In odd local row 1, A is odd column and B is col A-1.
    # Alternate four column pairs at successive z seams so each M5 trunk
    # is isolated from the next trunk on the same track. M4 bottom jog
    # is within row 1, away from the horizontal edges in even rows.
    for parity,columns in V_COLUMNS.items():
        vc=l.create_cell(f"STAGE5_V4_DIAMOND_EDGES_PHASE_{parity}")
        for col in columns:
            x=xp+col*p;xb=x-p
            y=yp+h;ya=y+dy
            rect(vc,"M5",x-q(10.5),y-q(21),x+q(10.5),ya+q(21))
            rect(vc,"M4",xb-q(21),y-q(10.5),x+q(21),y+q(10.5))
            via(vc,"V4_0",x,y)
            for key in ("V2_0","V3_0","V4_0"):via(vc,key,x,ya)
            for key in ("V2_0","V3_0"):via(vc,key,xb,y)
        # parity denotes the lower macro row; top endpoints at z+1.
        count=(by-2-parity)//2+1
        array(vc,0,parity*dy,bx,count,dx,2*dy)
    # An unused phase can otherwise become a separate top in a small coupon.
    for t in list(l.top_cells()):
        if t.cell_index()!=top.cell_index():l.delete_cell(t.cell_index())
    return l,top

def check_geometry(pdk,path):
    # Reuse independent rule subset, adding M4/M5 rules from official decks.
    local.RULES.update({"M4":(42,21,30,21,24),"M5":(21,42,21,30,24)})
    local.LAYERS=tuple(dict.fromkeys(local.LAYERS+("M4","M5","V3","V4")))
    report=local.check_drc(pdk,path)
    l=db.Layout();l.read(str(path));t=l.top_cell()
    mp,vs=read_technology(pdk);q=lambda n:unit(l,n)
    regs={n:db.Region(t.begin_shapes_rec(l.layer(*mp[n]))).merged() for n in NAMES}
    violations=Counter(report["violations"])
    # Verify all V3/V4 cut dimensions, exact default pad coverage, and
    # conservative square spacing between cut rectangles for V1-V4.
    for v in CUTS:
        boxes,nonrect=local.rectangles(regs[v])
        if nonrect:violations[v+".rectonly"]+=nonrect
        template=dict(vs[v+"_0"])
        a,b,c,d=map(q,template[v])
        for cut in boxes:
            if (cut.width(),cut.height())!=(c-a,d-b):
                violations[v+".cut_size"]+=1;continue
            x,y=cut.left-a,cut.bottom-b
            for n,(u,w,s,t0) in template.items():
                if n==v:continue
                pad=db.Region(db.Box(x+q(u),y+q(w),x+q(s),y+q(t0)))
                if not (pad-regs[n]).is_empty():violations[v+"."+n+".pad"]+=1
        gap=q(18 if v!="V4" else 24)
        boxes.sort(key=lambda b:b.left)
        for i,a in enumerate(boxes):
            for b in boxes[i+1:]:
                if b.left-a.right>=gap:break
                dx=max(0,b.left-a.right,a.left-b.right)
                dy=max(0,b.bottom-a.top,a.bottom-b.top)
                if dx*dx+dy*dy<gap*gap:violations[v+".cut_separation_subset"]+=1
    report.update(violations=dict(violations),total=sum(violations.values()),
                  scope="Independent M1-M5/BPR rectangular DRC subset and V1-V4 default pad coverage and conservative cut spacing")
    return report

def extract(pdk,path,cols,rows,source):
    """Read actual polygons and extract connectivity in a bounded coupon."""
    l=db.Layout();l.read(str(path));t=l.top_cell()
    mp,_=read_technology(pdk);q=lambda n:unit(l,n)
    regs={n:db.Region(t.begin_shapes_rec(l.layer(*mp[n]))).merged() for n in NAMES}
    polys=[];by=defaultdict(list);bins=defaultdict(list)
    pitch=q(504)
    def tiles(box):
        for i in range(box.left//pitch,box.right//pitch+1):
            for j in range(box.bottom//pitch,box.top//pitch+1):yield i,j
    for n,r in regs.items():
        for poly in r.each():
            i=len(polys);polys.append(poly);by[n].append(i)
            for u,v in tiles(poly.bbox()):bins[n,u,v].append(i)
    parent=list(range(len(polys)))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for k,v in enumerate(CUTS,1):
        for i in by[v]:
            p=polys[i]
            for n in (f"M{k}",f"M{k+1}"):
                choices={j for u,w in tiles(p.bbox()) for j in bins[n,u,w]}
                matches=[j for j in choices if not (db.Region(p)&db.Region(polys[j])).is_empty()]
                if len(matches)!=1:raise ValueError(f"{v} touches {len(matches)} {n} components")
                parent[root(i)]=root(matches[0])
    def pin(n,x,y):
        pt=db.Point(x,y)
        hits=[j for j in bins[n,x//pitch,y//pitch] if polys[j].inside(pt)]
        if len(hits)!=1:raise ValueError(f"Ambiguous/missing {n} point {x},{y}")
        return hits[0]
    xp,yp=q(63),q(88);px,py=q(local.PX),q(local.PY)
    sr=root(pin("M2",source[0]*px+xp,source[1]*py+yp))
    count=0
    for row in range(rows):
        for col in range(cols):
            x=col*px+xp;y=row*py+yp
            if root(pin("M2",x,y))!=sr:raise ValueError("Open vertex")
            if (col,row)==source:continue
            if root(pin("M1",x,y))!=sr:raise ValueError("Open CMOS A")
            if root(pin("M1",x+q(42),y))==sr:raise ValueError("CMOS Y short")
            if col%3 and root(pin("M1",x+q(84),y))==sr:raise ValueError("CMOS B short")
            count+=1
    bx,by0=cols//M,rows//M
    # Check each horizontal and vertical trunk is geometrically present at
    # both designated endpoints and that trunks on each layer are distinct.
    # V1/V2 joins are already physically extracted above.
    hs=set();vert=set()
    for z in range(by0):
        for y in range(bx-1):
            for r in H_ROWS:
                a=(y+1)*M*px+xp;b=y*M*px+px+xp;yy=z*M*py+r*py+yp
                h1=pin("M4",a,yy);h2=pin("M4",b,yy)
                if h1!=h2 or h1 in hs or root(h1)!=sr:raise ValueError("H trunk merge/open")
                hs.add(h1)
    for z in range(by0-1):
        for y in range(bx):
            for col in V_COLUMNS[z%2]:
                x=(y*M+col)*px+xp;yy=(z*M+1)*py+yp
                v1=pin("M5",x,yy);v2=pin("M5",x,yy+M*py)
                if v1!=v2 or v1 in vert or root(v1)!=sr:raise ValueError("V trunk merge/open")
                vert.add(v1)
    return dict(verified_vertices=cols*rows,verified_cmos_A_pins=count,
                connected_AIN_components=1,verified_H_edges=len(hs),verified_V_edges=len(vert),
                scope="Actual reloaded bounded metal/cut polygons, no transistor-level LVS")

def count_wafer(path,cols,rows):
    l=db.Layout();l.read(str(path));t=l.top_cell()
    if t.name!=TOP:raise ValueError("Wrong top")
    actual=Counter()
    for i in t.each_inst():
        name=l.cell(i.cell_index).name
        actual[name]+=max(1,i.na)*max(1,i.nb)
    bx,by=cols//M,rows//M
    h=actual["STAGE5_H10_DIAMOND_EDGES"]*len(H_ROWS)
    v=sum(actual[f"STAGE5_V4_DIAMOND_EDGES_PHASE_{p}"]*len(c)
          for p,c in V_COLUMNS.items())
    if h!=10*(bx-1)*by or v!=4*bx*(by-1):raise ValueError("Wafer seam count")
    expected=200*((bx-1)*by+bx*(by-1))
    local_edges=399*bx*by
    return dict(physical_H_edges=h,physical_V_edges=v,local_edges=local_edges,
                missing_interblock_edges=expected-h-v,
                fraction_edges_materialized=(local_edges+h+v)/(local_edges+expected),
                macro_graph_connected_by_construction=True,
                full_wafer_extraction=False,full_diamond_routed=False,signoff=False,
                file_bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest())

def main():
    p=argparse.ArgumentParser();p.add_argument("--pdk",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    # 3x3 macros exercises all gate phases and both vertical seam phases.
    cols=rows=60;source=(20,30)
    l,t=build(a.pdk,cols,rows,source)
    path=a.out/"connected-seam-coupon.gds";l.write(str(path))
    report=check_geometry(a.pdk,path)
    try:report["extraction"]=extract(a.pdk,path,cols,rows,source)
    except ValueError as e:report["extraction_error"]=str(e)
    report["deployment_allowed"]=report["total"]==0 and "extraction" in report
    if report["deployment_allowed"]:
        full=a.out/"OMEGA2_GT2N_CONNECTED_SUBGRAPH_NOT_SIGNOFF.oas"
        l,t=build(a.pdk,local.NX,local.NY,local.SOURCE);l.write(str(full))
        report["wafer"]=count_wafer(full,local.NX,local.NY)
    report["full_diamond_deployed"]=False
    report["official_icv_run"]=False
    (a.out/"stage5-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))

if __name__=="__main__":main()
