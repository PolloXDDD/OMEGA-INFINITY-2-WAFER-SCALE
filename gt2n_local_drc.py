"""GT2N low-metal local diamond routing with fail-closed DRC subset.

Independent full-wafer alternative: 800000 x 1250000 sites, 252 x 144 nm.
No intermacro edges, digital netlist or package supply. Never signoff.
"""
import argparse,json,math
from collections import Counter
from pathlib import Path
import klayout.db as db
from gt2n_diamond_reference import read_technology
from wafer_gt2n_placement import load_cells,NAMES
from gt2n_stage2 import unit

NX,NY=800000,1250000
MACRO=20
PX,PY=252,144
SOURCE=(NX//2,NY//2+10)
TOP="OMEGA2_GT2N_LOCAL_ROUTING_NOT_SIGNOFF"
# From the official GT2N ICV M1/M2/M3 files; independent subset,
# conservative rectangular implementation, not the ICV executable.
RULES={"M1":(14,28,14,20,16),"M2":(24,12,17,12,15),
       "M3":(14,28,14,20,16)}
LAYERS=("M1","M2","M3","V1","V2","BPR","BM1","BM2","BV0","BV1")

def build(pdk,cols,rows,source=None):
    if cols%20 or rows%20:raise ValueError("20-site macro alignment")
    lib=pdk/"gds/gt2_6t_std_cells_w13_svt.gds"
    l,cells,_,_,_=load_cells(lib)
    q=lambda nm:unit(l,nm)
    mp,vs=read_technology(pdk)
    layers={n:l.layer(*mp[n]) for n in LAYERS}
    p,h=q(PX),q(PY)
    ox=q(42);oy=q(16)
    xpin=ox+q(21);ypin=oy+q(72)
    for c in cells:
        b=c.bbox()
        if b.left+ox<0 or b.right+ox>p:raise ValueError("Cell does not fit width")
    def arr(t,c,x,y,nx=1,ny=1,dx=0,dy=0,mirror=False):
        if min(nx,ny)<1:return
        tr=db.Trans(0,mirror,x,y)
        if nx==ny==1:t.insert(db.CellInstArray(c.cell_index(),tr))
        else:t.insert(db.CellInstArray(c.cell_index(),tr,db.Vector(dx,0),db.Vector(0,dy),nx,ny))
    def rect(t,n,x,y,u,v):
        t.shapes(layers[n]).insert(db.Box(x,y,u,v))
    def via(t,key,x,y):
        for n,(a,b,c,d) in vs[key]:
            rect(t,n,x+q(a),y+q(b),x+q(c),y+q(d))
    # Local path A0-B0-A1-B1 ... serpentine. Every site has an A pin
    # access in M2; at row turns M3 bridges using V2.
    def block(phase,missing=None):
        t=l.create_cell(f"LOCAL_MACRO_PHASE_{phase}"+("_AIN" if missing else ""))
        for row in range(MACRO):
            y=ypin+row*h
            rect(t,"M2",xpin-q(12),y-q(6),xpin+(MACRO-1)*p+q(12),y+q(6))
            for col in range(MACRO):
                if missing==(col,row):continue
                c=cells[(col+phase)%3]
                arr(t,c,ox+col*p,oy+row*h+(h if row%2 else 0),mirror=bool(row%2))
                via(t,"V1_0",xpin+col*p,y)
            if row<MACRO-1:
                x=xpin+((MACRO-1) if row%2==0 else 0)*p
                rect(t,"M3",x-q(7),y-q(14),x+q(7),y+h+q(14))
                via(t,"V2_0",x,y);via(t,"V2_0",x,y+h)
        if missing:
            col,row=missing
            # Unique source site has no CMOS. M2 remains an internal chain node.
            t.shapes(l.layer(902,0)).insert(db.Box(col*p+xpin-q(5),row*h+ypin-q(5),
                                                   col*p+xpin+q(5),row*h+ypin+q(5)))
        return t
    macros=[block(k) for k in range(3)]
    top=l.create_cell(TOP)
    bx,by=cols//MACRO,rows//MACRO
    dx,dy=MACRO*p,MACRO*h
    def blocks(x,y,nx,ny):
        for phase,c in enumerate(macros):
            # Macro width 20 = 2 mod 3; global physical column phase.
            start=x+((2*phase-x)%3)
            n=max(0,(x+nx-1-start)//3+1)
            arr(top,c,start*dx,y*dy,n,ny,3*dx,dy)
    if source is None:
        blocks(0,0,bx,by)
    else:
        sx,lx=divmod(source[0],MACRO);sy,ly=divmod(source[1],MACRO)
        blocks(0,0,bx,sy)
        blocks(0,sy+1,bx,by-sy-1)
        blocks(0,sy,sx,1)
        blocks(sx+1,sy,bx-sx-1,1)
        arr(top,block(sx*MACRO%3,(lx,ly)),sx*dx,sy*dy)
    # Continuous BPR of exact 32 nm width at the shared row boundaries.
    width=cols*p
    height=rows*h
    rail=l.create_cell("BPR_BM2_SHARED_RAIL")
    rect(rail,"BPR",0,-q(16),width,q(16))
    rect(rail,"BM2",0,-q(28),width,q(28))
    arr(top,rail,0,oy,1,rows+1,width,h)
    vertical=l.create_cell("BM1_SUPPLY_COLUMN")
    rect(vertical,"BM1",-q(28),0,q(28),height+2*oy)
    arr(top,vertical,q(84),0,cols,1,p,height)
    contact=l.create_cell("BPR_BM2_SUPPLY_VIAS")
    via(contact,"BV0_0",0,0);via(contact,"BV1_0",0,0)
    arr(top,contact,q(84),oy,cols//2,rows//2+1,2*p,2*h)
    arr(top,contact,q(84)+p,oy+h,cols//2,rows//2,2*p,2*h)
    # Rail pads overhang by 24 nm at the two outside boundaries.
    # Use actual extent rather than pretend an exact 201.6 x 180 mm bbox.
    for unused in list(l.top_cells()):
        if unused.cell_index()!=top.cell_index():
            l.delete_cell(unused.cell_index())
    return l,top

def rectangles(region):
    result=[];nonrect=0
    for poly in region.each_merged():
        b=poly.bbox()
        if poly.area()!=b.area():nonrect+=1
        else:result.append(b)
    return result,nonrect

def check_drc(pdk,path):
    l=db.Layout();l.read(str(path));top=l.top_cell()
    mapping,vs=read_technology(pdk)
    q=lambda n:unit(l,n)
    regs={n:db.Region(top.begin_shapes_rec(l.layer(*mapping[n]))).merged() for n in LAYERS}
    violations=Counter()
    counts={}
    for n,rule in RULES.items():
        minx,miny,gx,gy,corner=map(q,rule)
        boxes,nonrect=rectangles(regs[n])
        counts[n]=len(boxes)+nonrect
        if nonrect:violations[n+".rectonly"]+=nonrect
        for b in boxes:
            if b.width()<minx or b.height()<miny:violations[n+".min_dimensions"]+=1
        # Directional spacing for disjoint rectangular components; corner
        # check uses Euclidean separation. Rule subset does not emulate all ICV semantics.
        boxes.sort(key=lambda b:b.left)
        reach=max(gx,gy,corner)
        for i,b in enumerate(boxes):
            for c in boxes[i+1:]:
                if c.left-b.right>=reach:break
                dx=max(0,b.left-c.right,c.left-b.right)
                dy=max(0,b.bottom-c.top,c.bottom-b.top)
                if dy==0 and 0<dx<gx:violations[n+".x_spacing"]+=1
                if dx==0 and 0<dy<gy:violations[n+".y_spacing"]+=1
                if dx>0 and dy>0 and dx*dx+dy*dy<corner*corner:
                    violations[n+".corner"]+=1
    boxes,nonrect=rectangles(regs["BPR"])
    if nonrect:violations["BPR.rectonly"]+=nonrect
    for b in boxes:
        if b.height()!=q(32):violations["BPR.exact_width"]+=1
    boxes.sort(key=lambda b:b.bottom)
    for i,b in enumerate(boxes):
        for c in boxes[i+1:]:
            if c.bottom-b.top>=q(112):break
            if max(b.left,c.left)<min(b.right,c.right) and c.bottom>=b.top:
                violations["BPR.vertical_spacing"]+=1
    # Coverage of official default cut and landing-pad rectangles at each
    # frontside via. Checks exact cut size and presence, not full ICV via rules.
    for v in ("V1","V2"):
        boxes,nonrect=rectangles(regs[v])
        if nonrect:violations[v+".rectonly"]+=nonrect
        tmpl=dict(vs[v+"_0"])
        a,b,c,d=map(q,tmpl[v])
        for cut in boxes:
            if (cut.width(),cut.height())!=(c-a,d-b):
                violations[v+".cut_size"]+=1;continue
            x,y=cut.left-a,cut.bottom-b
            for m,(u,w,s,t) in tmpl.items():
                if m==v:continue
                pad=db.Region(db.Box(x+q(u),y+q(w),x+q(s),y+q(t)))
                if not (pad-regs[m]).is_empty():violations[v+"."+m+".landing"]+=1
    return dict(scope="Independent rectangular subset of GT2N ICV M1-M3 and BPR; V1/V2 default pad coverage",
                violations=dict(violations),total=sum(violations.values()),merged_components=counts,
                official_icv_run=False,signoff=False)

def local_connectivity(pdk,path,cols,rows,source=None):
    # Verify actual reloaded M1 pin polygons, V1 and V2 landings, and
    # M2/M3 graph connectivity within a bounded coupon.
    l=db.Layout();l.read(str(path));top=l.top_cell()
    mp,_=read_technology(pdk);q=lambda n:unit(l,n)
    regs={n:db.Region(top.begin_shapes_rec(l.layer(*mp[n]))).merged() for n in ("M1","M2","M3","V1","V2")}
    polys=[(n,p) for n,r in regs.items() for p in r.each()]
    # Spatial index on each via for both adjacent metals.
    by={n:[] for n in regs}
    parent=list(range(len(polys)))
    for i,(n,p) in enumerate(polys):by[n].append(i)
    def root(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
        return i
    for v,adj in (("V1",("M1","M2")),("V2",("M2","M3"))):
        for i in by[v]:
            _,p=polys[i]
            for n in adj:
                for j in by[n]:
                    _,b=polys[j]
                    if p.bbox().overlaps(b.bbox()) and not (db.Region(p)&db.Region(b)).is_empty():
                        parent[root(i)]=root(j)
    def comp(n,x,y):
        ids=[root(i) for i in by[n] if polys[i][1].inside(db.Point(x,y))]
        if len(ids)!=1:raise ValueError("Missing/ambiguous pin "+str((n,x,y)))
        return ids[0]
    macro_components=set();n_pins=0
    for by0 in range(0,rows,20):
        for bx0 in range(0,cols,20):
            seen=set()
            for row in range(by0,by0+20):
                for col in range(bx0,bx0+20):
                    x=q(col*PX+63);y=q(row*PY+88)
                    seen.add(comp("M2",x,y))
                    if (col,row)==source:continue
                    if comp("M1",x,y)!=comp("M2",x,y):raise ValueError("Open CMOS A")
                    n_pins+=1
                    # Output and second input may not be shorted to A.
                    if comp("M1",q(col*PX+105),y)==comp("M2",x,y):
                        raise ValueError("A to Y short")
                    if col%3!=0 and comp("M1",q(col*PX+147),y)==comp("M2",x,y):
                        raise ValueError("A to B short")
            if len(seen)!=1:raise ValueError("Local chain is disconnected")
            if seen&macro_components:raise ValueError("Unintended macro-to-macro short")
            macro_components|=seen
    return dict(verified_cmos_A_pins=n_pins,distinct_connected_macro_chains=len(macro_components),
                checked_interblock_edges=0,scope="bounded actual GDS M1/M2/M3/V1/V2 polygons")

def hierarchy_audit(path):
    l=db.Layout();l.read(str(path));top=l.top_cell();cache={}
    def count(c):
        k=c.cell_index()
        if k in cache:return cache[k]
        result=Counter({c.name:1})
        if c.name not in NAMES:
            for i in c.each_inst():
                n=max(1,i.na)*max(1,i.nb)
                for name,v in count(l.cell(i.cell_index)).items():result[name]+=n*v
        cache[k]=result;return result
    counts=count(top)
    gates=sum(counts[n] for n in NAMES)
    macros=sum(v for n,v in counts.items() if n.startswith("LOCAL_MACRO_PHASE_"))
    if gates!=NX*NY-1 or macros!=NX*NY//400:raise ValueError("Hierarchy accounting failed")
    return dict(gate_instances=gates,macro_instances=macros,
                local_edges=399*macros,missing_interblock_edges=200*((NX//20-1)*(NY//20)+(NX//20)*(NY//20-1)),
                actual_extent_um=[top.bbox().width()*l.dbu,top.bbox().height()*l.dbu],
                full_wafer_routed=False,signoff=False)

def main():
    p=argparse.ArgumentParser();p.add_argument("--pdk",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    path=a.out/"local-seam-coupon.gds"
    # Two by two macros, includes boundaries and unique vacant source.
    l,t=build(a.pdk,40,40,(20,30));l.write(str(path))
    report=check_drc(a.pdk,path)
    try:
        report["connectivity"]=local_connectivity(a.pdk,path,40,40,(20,30))
    except ValueError as e:
        report["connectivity_error"]=str(e)
    passed=report["total"]==0 and "connectivity" in report
    report["local_deployment_allowed"]=passed
    if passed:
        full=a.out/"OMEGA2_GT2N_LOCAL_ROUTING_PARTIAL.oas"
        l,t=build(a.pdk,NX,NY,SOURCE);l.write(str(full))
        report["partial_wafer"]=hierarchy_audit(full)
    report["full_wafer_deployment_allowed"]=False
    report["blockers"]=["intermacro routes not implemented for alternate lattice",
                        "official ICV deck not executed; commercial executable/license not available",
                        "LVS, PEX, power integrity, fabrication not verified"]
    (a.out/"stage4-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))

if __name__=="__main__":main()
