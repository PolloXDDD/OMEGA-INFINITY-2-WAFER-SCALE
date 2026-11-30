"""Stage 2A: hierarchical backside PDN, plus bounded frontside access search.
No commercial DRC, LVS, PEX or manufacturing qualification.
"""
import argparse,json,math
from pathlib import Path
import klayout.db as db
from diamond_slab import dimensions,project
from wafer_gt2n_placement import build,audit,load_cells
from gt2n_global_metal import synthesize,audit_stage1,specifications,TOP as STAGE1
from gt2n_diamond_reference import read_technology

SIDE=1_000_000
TOP="OMEGA2_GT2N_STAGE2_POWER_GEOMETRY"
WINDOW="GT2N_WAFER_WINDOW"

def unit(l,nm):
    v=round(nm/(1000*l.dbu))
    if abs(v*1000*l.dbu-nm)>1e-7:
        raise ValueError(f"Off grid {nm}")
    return v

def power(pdk,stage1,output,oxnm,oynm):
    l=db.Layout();l.read(str(stage1));base=l.top_cell()
    if base.name!=STAGE1:raise ValueError("Wrong base")
    q=lambda n:unit(l,n)
    p=q(207);end=SIDE*p
    if abs(oynm-31.5)>1e-7:
        raise ValueError("Unexpected vertical placement origin")
    x0=q(oxnm+42)
    mapping,vias=read_technology(pdk)
    layers={n:l.layer(*mapping[n]) for n in ("BPR","BM1","BM2","BV0","BV1")}
    for n in ("BM1","BM2","BV0","BV1"):
        if not base.bbox(layers[n]).empty():raise ValueError("PDN layer already occupied "+n)
    top=l.create_cell(TOP)
    top.insert(db.CellInstArray(base.cell_index(),db.Trans()))
    def arr(cell,x,y,nx,ny,dx,dy):
        if nx<1 or ny<1:return
        if nx==ny==1:
            top.insert(db.CellInstArray(cell.cell_index(),db.Trans(x,y)))
        else:
            top.insert(db.CellInstArray(cell.cell_index(),db.Trans(x,y),
                        db.Vector(dx,0),db.Vector(0,dy),nx,ny))
    # Each internal BPR stripe merges the two equal-polarity rails.
    # At 207 nm row pitch, 95 nm merged width leaves 112 nm spacing.
    stripe=l.create_cell("PDN_BPR_BM2_INTERIOR")
    stripe.shapes(layers["BPR"]).insert(db.Box(0,-q(47.5),end,q(47.5)))
    stripe.shapes(layers["BM2"]).insert(db.Box(0,-q(28),end,q(28)))
    arr(stripe,0,p,1,SIDE-1,end,p)
    edge=l.create_cell("PDN_BPR_BM2_EDGE_VSS")
    edge.shapes(layers["BPR"]).insert(db.Box(0,-q(16),end,q(16)))
    edge.shapes(layers["BM2"]).insert(db.Box(0,-q(28),end,q(28)))
    arr(edge,0,q(31.5),1,1,end,p)
    arr(edge,0,end-q(31.5),1,1,end,p)
    vertical=l.create_cell("PDN_BM1_COLUMN")
    vertical.shapes(layers["BM1"]).insert(db.Box(-q(28),0,q(28),end))
    arr(vertical,x0,0,SIDE,1,p,end)
    contact=l.create_cell("PDN_BV0_BV1_CONTACT")
    for via in ("BV0_0","BV1_0"):
        for name,(a,b,c,d) in vias[via]:
            contact.shapes(layers[name]).insert(db.Box(q(a),q(b),q(c),q(d)))
    # Even BM1 columns are VSS; odd columns VDD. Only same-polarity
    # BM2/BPR crossings receive the contact stack.
    arr(contact,x0,p*2,SIDE//2,SIDE//2-1,2*p,2*p)
    arr(contact,x0+p,p,SIDE//2,SIDE//2,2*p,2*p)
    # Outer BM1 via pads may overhang the boundary by 8.5 nm; keep
    # that explicit in the audit rather than claim a 207 mm exact bbox.
    arr(contact,x0,q(31.5),SIDE//2,1,2*p,p)
    arr(contact,x0,end-q(31.5),SIDE//2,1,2*p,p)
    l.write(str(output))

def power_audit(pdk,path):
    """Inspect reloaded hierarchy and a bounded actual geometry window."""
    l=db.Layout();l.read(str(path));t=l.top_cell();p=unit(l,207)
    mapping,_=read_technology(pdk)
    counts={}
    for inst in t.each_inst():
        name=l.cell(inst.cell_index).name
        counts[name]=counts.get(name,0)+max(1,inst.na)*max(1,inst.nb)
    expected={"PDN_BPR_BM2_INTERIOR":SIDE-1,"PDN_BPR_BM2_EDGE_VSS":2,
              "PDN_BM1_COLUMN":SIDE,"PDN_BV0_BV1_CONTACT":SIDE//2*(SIDE+1),STAGE1:1}
    if counts!=expected:raise ValueError(f"PDN counts wrong {counts}")
    # Sample 6 by 6 sites, away from source and edge. Extract metal and cut
    # rectangles from the actual OASIS. Union overlaps only within layers
    # and across actual via layers; verify the two polarities stay separate.
    start=1000*p;end=start+6*p
    window=db.Box(start,start,end,end)
    regs={}
    for n in ("BPR","BM1","BM2","BV0","BV1"):
        idx=l.layer(*mapping[n])
        regs[n]=db.Region(t.begin_shapes_rec_overlapping(idx,window)) & db.Region(window)
        regs[n].merge()
    polys=[(n,poly) for n,reg in regs.items() for poly in reg.each()]
    parents=list(range(len(polys)))
    def find(i):
        while parents[i]!=i:
            parents[i]=parents[parents[i]];i=parents[i]
        return i
    for i,(n,a) in enumerate(polys):
        for j,(m,b) in enumerate(polys[:i]):
            if n==m or {n,m} in ({"BPR","BV0"},{"BM1","BV0"},{"BM1","BV1"},{"BM2","BV1"}):
                if not (db.Region(a)&db.Region(b)).is_empty():
                    parents[find(i)]=find(j)
    def component(n,x,y):
        pt=db.Point(x,y)
        hits={find(i) for i,(m,poly) in enumerate(polys) if n==m and poly.inside(pt)}
        if len(hits)!=1:raise ValueError(f"Missing unique rail {n} {x} {y}")
        return next(iter(hits))
    vss=component("BPR",start+unit(l,100),start+unit(l,10))
    vdd=component("BPR",start+unit(l,100),start+p)
    if vss==vdd:raise ValueError("Power short in sample")
    for i in range(6):
        # Both physical rails of each row must belong to intended polarity.
        lo=start+i*p+unit(l,31.5);hi=lo+unit(l,144)
        for y,want in ((lo,vdd if i%2 else vss),(hi,vss if i%2 else vdd)):
            if component("BPR",start+unit(l,80),y)!=want:
                raise ValueError("Power open/wrong polarity")
    return dict(status="PDN_geometry_and_bounded_connectivity",counts=counts,
                nominal_interior_BPR_gap_nm=112,local_power_short=False,
                six_row_rail_continuity=True,source_no_direct_power_connection="design intent",
                sample_scope="6x6 sites; actual reloaded BPR/BM1/BM2/BV0/BV1 polygons",
                bbox_um=[v*l.dbu for v in (t.bbox().left,t.bbox().bottom,t.bbox().right,t.bbox().top)],
                ir_drop=False,electromigration=False,signoff=False)

def access_search(pdk,path,out,oxnm,oynm):
    """Attempt short via stacks on real wafer window; fail closed on collisions."""
    l=db.Layout();l.read(str(path));top=l.top_cell()
    q=lambda n:unit(l,n)
    p=q(207)
    mapping,vias=read_technology(pdk)
    # Use an aligned 24-site window across macro seams.
    c0,r0=499980,499980;size=24
    box=db.Box(c0*p,r0*p,(c0+size)*p,(r0+size)*p)
    dst=db.Layout();dst.dbu=l.dbu;t=dst.create_cell(WINDOW)
    original={}
    for n in [f"M{i}" for i in range(1,12)]+[f"V{i}" for i in range(1,11)]:
        idx=l.layer(*mapping[n])
        reg=db.Region(top.begin_shapes_rec_overlapping(idx,box))&db.Region(box)
        reg.transform(db.Trans(-box.left,-box.bottom))
        original[n]=reg.merged()
    for idx in l.layer_indices():
        info=l.get_info(idx)
        if info.datatype!=0 or info.layer in (902,903):continue
        region=db.Region(top.begin_shapes_rec_overlapping(idx,box))&db.Region(box)
        if not region.is_empty():
            region.transform(db.Trans(-box.left,-box.bottom))
            t.shapes(dst.layer(info)).insert(region)
    spacing={1:14,2:12,3:14,4:21,5:21,6:38,7:38,8:38,9:38,10:56,11:56}
    occupied={n:db.Region() for n in original}
    def point_region(n,x,y):
        point=db.Point(x,y)
        reg=db.Region()
        for poly in original[n].each():
            if poly.inside(point):reg.insert(poly)
        return reg
    def test_stack(start,x,y,allow_start,target_y):
        """One vertical stack plus local M10 jog to correct row."""
        shapes={}
        for i in range(start,10):
            for name,(a,b,c,d) in vias[f"V{i}_0"]:
                shapes.setdefault(name,db.Region()).insert(db.Box(x+q(a),y+q(b),x+q(c),y+q(d)))
        shapes.setdefault("M10",db.Region()).insert(db.Box(x-q(28),min(y,target_y)-q(28),
                                                           x+q(28),max(y,target_y)+q(28)))
        target=point_region("M10",x,target_y)
        if target.is_empty() or allow_start.is_empty():return None
        for name,reg in shapes.items():
            if name.startswith("M"):
                allowed=allow_start if name==f"M{start}" else target if name=="M10" else db.Region()
                obstacles=(original[name]-allowed)+occupied[name]
                gap=q(spacing[int(name[1:])])
            else:
                obstacles=original[name]+occupied[name]
                gap=q(12 if int(name[1:])<=2 else 21 if int(name[1:])<=5 else 38)
            if not (reg & obstacles.sized(gap)).is_empty():return None
        if (shapes[f"M{start}"]&allow_start).is_empty() or (shapes["M10"]&target).is_empty():return None
        return shapes
    def commit(shapes):
        for name,reg in shapes.items():
            occupied[name]+=reg
            t.shapes(dst.layer(*mapping[name])).insert(reg)
    results=[]
    # Attempt all A pins of 4 central sites, excluding the AIN vacancy.
    for col,row in ((19,19),(20,19),(19,20),(20,20)):
        x=col*p+q(oxnm+21)
        center=row*p+p//2
        allowed=point_region("M1",x,center)
        result=None
        for delta in (0,-7,7,-14,14,-21,21,-28,28,-35,35):
            y=center+q(delta)
            result=test_stack(1,x,y,allowed,center)
            if result is not None:commit(result);break
        results.append(dict(kind="CMOS_A",site=[c0+col,r0+row],connected=result is not None))
    # For each orientation, select a real trunk spanning the macro seam and
    # attempt both terminal stacks atomically. The vertical B endpoint is
    # shifted by one site; the M10 row runs continuously across that site.
    for axis in ("H","V"):
        completed=False;attempts=0
        for s in specifications():
            if s["axis"]!=axis:continue
            par=s["parity"];period=s["period"];first=s["first_pair"]
            for pair in range((c0+18)//2,(c0+24)//2):
                if pair<first or (pair-first)%period:continue
                along=2*pair+par-(c0 if axis=="H" else r0)
                other=20+par
                layer=int(s["layer"][1:]);d=s["distance_sites"]
                for shift in (14,21,28,35,42):
                    if axis=="H":
                        a=(along*p+p//2-q(shift),other*p+q(s["offset_nm"]))
                        b=((along-d)*p+p//2+q(shift),a[1])
                        ya=yb=other*p+p//2
                    else:
                        a=(other*p+q(s["offset_nm"]),along*p+p//2-q(shift))
                        b=(a[0],(along-d)*p+p//2+q(shift))
                        ya=along*p+p//2;yb=(along-d)*p+p//2
                    if min(*a,*b)<q(80) or max(*a,*b)>size*p-q(80):continue
                    attempts+=1
                    allow=point_region(s["layer"],*a)
                    if allow.is_empty() or (allow&point_region(s["layer"],*b)).is_empty():continue
                    sa=test_stack(layer,*a,allow,ya)
                    if sa is None:continue
                    sb=test_stack(layer,*b,allow,yb)
                    if sb is None:continue
                    # For V paths the B endpoint is in the adjacent column,
                    # on the same continuous M10 chain, but the individual
                    # per-vertex tap is not resolved by this experiment.
                    commit(sa);commit(sb);completed=True;break
                if completed:break
            if completed:break
        results.append(dict(kind=axis+"_trunk_two_ends",connected=completed,attempts=attempts,
                            scope="macro chain only; not independent vertex impedance"))
    dst.write(str(out))
    return dict(status="bounded_access_experiment",window_origin=[c0,r0],size_sites=size,
                attempts=results,connected_count=sum(x["connected"] for x in results),
                full_wafer_frontside_connected=False,signoff=False,
                method="actual OASIS polygons, default via rectangles, conservative square spacing against non-target metal")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--pdk",type=Path,required=True)
    parser.add_argument("--out",type=Path,default=Path("runs/stage2"))
    a=parser.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    lib=a.pdk/"gds/gt2_6t_std_cells_w13_svt.gds"
    l,_,_,ox,oy=load_cells(lib)
    oxnm=ox*l.dbu*1000;oynm=oy*l.dbu*1000
    dims=dimensions(20);source=project(tuple(d//2 for d in dims)+(0,),20)
    base=a.out/"mirrored-placement.oas"
    build(lib,base,a.out/"base-preview.gds",source,mirror_rows=True)
    placement=audit(base,source)
    stage1=a.out/"mirrored-stage1.oas"
    spacing=synthesize(a.pdk,base,stage1)
    metal=audit_stage1(stage1,spacing)
    result=a.out/"OMEGA2_GT2N_STAGE2_POWER_NOT_SIGNOFF.oas"
    power(a.pdk,stage1,result,oxnm,oynm)
    pdn=power_audit(a.pdk,result)
    report=dict(placement=placement,stage1=metal,power=pdn)
    (a.out/"stage2-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    access=access_search(a.pdk,result,a.out/"stage2-access-window.gds",oxnm,oynm)
    (a.out/"access-audit.json").write_text(json.dumps(access,indent=2)+"\n")
    print(json.dumps(access,indent=2))

if __name__=="__main__":main()
