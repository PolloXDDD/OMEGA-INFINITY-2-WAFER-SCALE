"""Stage 11: alternative backside power mesh using exact GT2N via templates.

Changes only BM2/BV1 and adds BM3/BM4/BRDL/BV2-BV4. BPR, BM1,
BV0, all CMOS and frontside geometry are retained. Separate research
artifact; no package contacts, EM/IR signoff or fabrication authorization.
"""
import argparse,json,hashlib,math
from pathlib import Path
from collections import Counter,defaultdict
import klayout.db as db
import gt2n_local_drc as local
from gt2n_diamond_reference import read_technology
from gt2n_stage2 import unit
import gt2n_periodic_router as s9

TOP="OMEGA2_GT2N_STAGE11_PDN_RESEARCH"
METALS=("BPR","BM1","BM2","BM3","BM4","BRDL")
CUTS=("BV0","BV1","BV2","BV3","BV4")
NAMES=METALS+CUTS
# Nominal widths and spacings, a conservative independent subset.
WIDTHS={"BPR":32,"BM1":56,"BM2":384,"BM3":360,"BM4":360,"BRDL":1600}
MINSPACE={"BPR":112,"BM1":56,"BM2":56,"BM3":360,"BM4":360,"BRDL":1600}
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def nstripes(start,step,end,margin):
    return max(0,(end-margin-start)//step+1)
def plan(cols,rows):
    w,h=cols*local.PX,rows*local.PY
    # (direction, first center in nm, period, number, polarity of index 0)
    # BPR row 0 = VSS; BM1 column 0 = VSS.
    specs={
        "BM1":("V",84,252,cols,0),
        "BM2":("H",16+5*144,5*144,nstripes(16+5*144,5*144,h,192),1),
        "BM3":("V",4*252,4*252,nstripes(4*252,4*252,w,800),0),
        "BM4":("H",16+10*144,10*144,nstripes(16+10*144,10*144,h,380),0),
        "BRDL":("V",8*252,16*252,nstripes(8*252,16*252,w,840),0)}
    assert all(x[3]>=2 for x in specs.values())
    return w,h,specs
def parity_group(spec,p):
    _,first,step,n,pol=spec
    k=p^pol
    return first+k*step,2*step,max(0,(n-1-k)//2+1)
def build(pdk,l,base,cols,rows):
    w,h,specs=plan(cols,rows)
    mp,vs=read_technology(pdk);q=lambda n:unit(l,n)
    idx={n:l.layer(*mp[n]) for n in NAMES}
    # Existing narrow BM2 rails cannot receive the default BV2 pad
    # (384 nm in y), because opposite-polarity rails are 144 nm apart.
    # Remove only BM2 and BV1 from the two original PDN template cells.
    rail=l.cell("BPR_BM2_SHARED_RAIL")
    stack=l.cell("BPR_BM2_SUPPLY_VIAS")
    if rail is None or stack is None:raise ValueError("Unexpected input hierarchy")
    if rail.shapes(idx["BM2"]).is_empty() or stack.shapes(idx["BV1"]).is_empty():
        raise ValueError("Expected original power shapes absent")
    rail.shapes(idx["BM2"]).clear()
    stack.shapes(idx["BM2"]).clear();stack.shapes(idx["BV1"]).clear()
    # Existing BV1 BM1 landing pads are contained in the continuous BM1
    # columns. Retain them; no frontside or BPR/BV0 changes.
    top=l.create_cell(TOP);top.insert(db.CellInstArray(base.cell_index(),db.Trans()))
    expected={}
    def array(cell,x,y,nx,ny,dx,dy):
        if min(nx,ny)<1:return
        tr=db.Trans(q(x),q(y))
        if nx==ny==1:top.insert(db.CellInstArray(cell.cell_index(),tr))
        else:top.insert(db.CellInstArray(cell.cell_index(),tr,db.Vector(q(dx),0),db.Vector(0,q(dy)),nx,ny))
        expected[cell.name]=expected.get(cell.name,0)+nx*ny
    for n,(direction,start,period,count,pol) in specs.items():
        if n=="BM1":continue
        c=l.create_cell("S11_"+n+"_STRIPE");half=WIDTHS[n]/2
        if direction=="V":
            c.shapes(idx[n]).insert(db.Box(q(-half),0,q(half),q(h+32)))
            array(c,start,0,count,1,period,h)
        else:
            c.shapes(idx[n]).insert(db.Box(0,q(-half),q(w),q(half)))
            array(c,0,start,1,count,w,period)
    for via,xname,yname in (("BV1","BM1","BM2"),("BV2","BM3","BM2"),
                            ("BV3","BM3","BM4"),("BV4","BRDL","BM4")):
        cell=l.create_cell("S11_"+via+"_CONTACT")
        for n,(a,b,c,d) in vs[via+"_0"]:
            cell.shapes(idx[n]).insert(db.Box(q(a),q(b),q(c),q(d)))
        for p in (0,1):
            x,dx,nx=parity_group(specs[xname],p);y,dy,ny=parity_group(specs[yname],p)
            array(cell,x,y,nx,ny,dx,dy)
    return top,expected
def regions(l,top,mp):
    return {n:db.Region(top.begin_shapes_rec(l.layer(*mp[n]))).merged() for n in NAMES}
def extract(pdk,path,cols,rows,source):
    l=db.Layout();l.read(str(path));t=l.top_cell();mp,vs=read_technology(pdk)
    q=lambda n:unit(l,n);w,h,specs=plan(cols,rows)
    regs=regions(l,t,mp);polys=[];by=defaultdict(list);bins=defaultdict(list)
    pitch=q(1008)
    def tiles(b):
        for x in range(b.left//pitch,b.right//pitch+1):
            for y in range(b.bottom//pitch,b.top//pitch+1):yield x,y
    violations=Counter()
    for n,reg in regs.items():
        for poly in reg.each():
            b=poly.bbox();i=len(polys);polys.append((n,poly,b));by[n].append(i)
            for x,y in tiles(b):bins[n,x,y].append(i)
            if poly.area()!=b.area():violations[n+".rectonly"]+=1
            if n in METALS:
                # Lower layers have finite-width rails; upper layers
                # require at least their nominal stripe width.
                if min(b.width(),b.height())<q(WIDTHS[n]):violations[n+".width"]+=1
    for n in METALS:
        boxes=sorted((polys[i][2] for i in by[n]),key=lambda b:b.left)
        gap=q(MINSPACE[n])
        for i,b in enumerate(boxes):
            for c in boxes[i+1:]:
                if c.left-b.right>=gap:break
                dx=max(0,b.left-c.right,c.left-b.right)
                dy=max(0,b.bottom-c.top,c.bottom-b.top)
                if dx*dx+dy*dy<gap*gap:violations[n+".spacing"]+=1
    parent=list(range(len(polys)))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    def join(i,j):parent[root(i)]=root(j)
    for k,v in enumerate(CUTS):
        template=dict(vs[v+"_0"]);a,b,c,d=map(q,template[v])
        adjacent=(METALS[k],METALS[k+1])
        for i in by[v]:
            _,poly,box=polys[i]
            if (box.width(),box.height())!=(c-a,d-b):
                violations[v+".cut_size"]+=1;continue
            x,y=box.left-a,box.bottom-b
            for n in adjacent:
                aa,bb,cc,dd=map(q,template[n])
                pad=db.Region(db.Box(x+aa,y+bb,x+cc,y+dd))
                if not (pad-regs[n]).is_empty():violations[v+"."+n+".pad"]+=1
                choices={j for u,z in tiles(box) for j in bins.get((n,u,z),())}
                matches=[j for j in choices if not (db.Region(poly)&db.Region(polys[j][1])).is_empty()]
                if len(matches)!=1:violations[v+"."+n+".contacts"]+=1
                else:
                    if not (db.Region(poly)-db.Region(polys[matches[0]][1])).is_empty():
                        violations[v+"."+n+".cut_coverage"]+=1
                    join(i,matches[0])
        gap=q({"BV0":18,"BV1":56,"BV2":56,"BV3":360,"BV4":360}[v])
        boxes=sorted((polys[i][2] for i in by[v]),key=lambda b:b.left)
        for i,b in enumerate(boxes):
            for c in boxes[i+1:]:
                if c.left-b.right>=gap:break
                dx=max(0,b.left-c.right,c.left-b.right);dy=max(0,b.bottom-c.top,c.bottom-b.top)
                if dx*dx+dy*dy<gap*gap:violations[v+".cut_spacing_subset"]+=1
    def component(n,x,y):
        pt=db.Point(q(x),q(y))
        hits={root(i) for i in bins.get((n,pt.x//pitch,pt.y//pitch),()) if polys[i][1].inside(pt)}
        if len(hits)!=1:raise ValueError("Missing or ambiguous "+str((n,x,y)))
        return next(iter(hits))
    vss=component("BPR",63,16);vdd=component("BPR",63,160)
    if vss==vdd:violations["VDD_VSS_SHORT"]+=1
    rails=[vss,vdd]
    checked=0
    for row in range(rows):
        for col in range(cols):
            if (col,row)==source:continue
            x=col*local.PX+63
            # Actual LEF VSS/VDD pin centers at y=0 and y=144,
            # swapped by the odd-row mirror.
            if component("BPR",x,16+row*144)!=rails[row%2]:
                violations["cell_supply_lower"]+=1
            if component("BPR",x,16+(row+1)*144)!=rails[1-row%2]:
                violations["cell_supply_upper"]+=1
            checked+=2
    for n,(direction,start,period,count,pol) in specs.items():
        for i in range(count):
            a=start+i*period
            x,y=(a,h/2) if direction=="V" else (w/2,a)
            if component(n,x,y)!=rails[(i+pol)%2]:violations[n+".polarity"]+=1
    components={root(i) for i in range(len(polys))}
    if components!=set(rails):violations["floating_or_extra_components"]+=1
    return dict(scope="Bounded backside metal/cut extraction, default via pads, nominal width/spacing subset",
                supply_components=len(components),vdd_vss_isolated=vss!=vdd,
                cell_supply_pins_verified=checked,metal_components={n:len(by[n]) for n in METALS},
                via_counts={n:len(by[n]) for n in CUTS},violations=dict(violations),
                total=sum(violations.values()),passed=not sum(violations.values()),
                official_signoff=False)
def same_frontside(pdk,before,after,side=None):
    a=db.Layout();a.read(str(before));b=db.Layout();b.read(str(after))
    ta,tb=a.top_cell(),b.top_cell();mp,_=read_technology(pdk)
    assert a.dbu==b.dbu
    assert ta.bbox().width()==tb.bbox().width()
    # Compare actual regions in several bounded windows across wafer.
    ncol,nrow=(side,side) if side else (local.NX,local.NY)
    q=lambda n:unit(a,n)
    points=[(0,0),(ncol//2-4,nrow//2-4),(ncol-8,nrow-8)]
    checked=0
    for col,row in points:
        box=db.Box(q(col*local.PX),q(row*local.PY),q((col+8)*local.PX),q((row+8)*local.PY))
        for n in s9.LAYERS:
            ai=a.find_layer(*mp[n]);bi=b.find_layer(*mp[n])
            ra=db.Region() if ai is None else db.Region(ta.begin_shapes_rec_overlapping(ai,box))&db.Region(box)
            rb=db.Region() if bi is None else db.Region(tb.begin_shapes_rec_overlapping(bi,box))&db.Region(box)
            if not (ra^rb).is_empty():raise ValueError("Frontside changed "+n)
            checked+=1
    return checked
def coupon(pdk,out,side):
    source=(20,30)
    l,t=local.build(pdk,side,side,source)
    before=out/f"pdn-original-{side}.gds";l.write(str(before))
    top,expected=build(pdk,l,t,side,side)
    after=out/f"pdn-mesh-{side}.gds";l.write(str(after))
    report=extract(pdk,after,side,side,source)
    report["unchanged_frontside_windows_layers"]=same_frontside(pdk,before,after,side)
    print(json.dumps(report,indent=2),flush=True)
    return report
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--pdk",type=Path,required=True);p.add_argument("--artifact",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    audit=json.loads((a.artifact/"stage9-audit.json").read_text())
    path=a.artifact/"OMEGA2_GT2N_STAGE9_PERIODIC_NOT_SIGNOFF.oas"
    assert audit["deployment_allowed"] and sha(path)==audit["wafer"]["sha256"]
    reports=[coupon(a.pdk,a.out,side) for side in (80,120)]
    result=dict(input_sha256=sha(path),routing_coverage=audit["wafer"]["coverage"],
                materialized_edges=audit["wafer"]["materialized_edges"],reports=reports,
                deployment_allowed=all(r["passed"] for r in reports),production_ready=False,
                package_connections=False,em_ir_thermal_verified=False)
    if result["deployment_allowed"]:
        l=db.Layout();l.read(str(path));base=l.top_cell()
        assert base.name==s9.TOP
        top,expected=build(a.pdk,l,base,local.NX,local.NY)
        output=a.out/"OMEGA2_GT2N_STAGE11_PDN_RESEARCH.oas";l.write(str(output))
        re=db.Layout();re.read(str(output));t=re.top_cell();assert t.name==TOP
        counts=Counter()
        for inst in t.each_inst():counts[re.cell(inst.cell_index).name]+=max(1,inst.na)*max(1,inst.nb)
        assert counts==dict(expected,**{s9.TOP:1})
        result["wafer"]=dict(sha256=sha(output),file_bytes=output.stat().st_size,
            added_stripes_and_vias=expected,unchanged_frontside_windows_layers=same_frontside(a.pdk,path,output))
    # Scale-only power sensitivity, not a prediction of gate leakage.
    result["hypothetical_total_current_A"]={str(i):i*(local.NX*local.NY-1) for i in (1e-15,1e-12,1e-9)}
    (a.out/"pdn-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="reports"},indent=2),flush=True)
if __name__=="__main__":main()
