"""Wafer hierarchy and nominal exposure interface audit, not mask release.

Read actual OASIS without flattening. Verify repeated instances, frontside
preservation through the PDN change, and geometry crossing nominal seams.
"""
import argparse,json,hashlib,itertools,functools
from collections import Counter
from pathlib import Path
import klayout.db as db
import gt2n_local_drc as local
import gt2n_periodic_router as s9
import gt2n_vertical_expansion as s8
import gt2n_dense_wafer as dense
import gt2n_connected_wafer as prev
import gt2n_low_metal_expansion as low
import gt2n_backside_mesh as pdn
from wafer_gt2n_placement import NAMES
from gt2n_stage2 import unit
from gt2n_diamond_reference import read_technology

def checked(folder,report,name):
    a=json.loads((folder/report).read_text());p=folder/name
    assert a["deployment_allowed"] and s9.sha(p)==a["wafer"]["sha256"]
    return a,p

def family_layers(old,chosen):
    keys={}
    def put(k,layer):
        assert k not in keys,k
        s9.logical_check(k);keys[k]=f"M{layer}"
    for row in prev.H_ROWS:
        for x,y in itertools.product(range(2),repeat=2):put(("H",row,0,x,y),4)
    for y,cols in prev.V_COLUMNS.items():
        for col in cols:
            for x in range(2):put(("V",1,col//2,x,y),5)
    for f in dense.families()+low.families(low.GROUPS):
        for x,y in itertools.product(range(2),repeat=2):
            if f["phase"] is None or f["phase"]==(x if f["axis"]=="H" else y):
                put((f["axis"],f["row"],f["a"]//2,x,y),f["layer"])
    for x,col,y,row in old:put(("V",row,col//2,x,y),5)
    for k,layer,shift,anchor in chosen:put(tuple(k),layer)
    assert set(keys)==s9.ledger(old)|{tuple(e[0]) for e in chosen}
    return keys

def multiplicities(l,t):
    @functools.lru_cache(None)
    def count(i):
        c=l.cell(i);result=Counter({c.name:1})
        for inst in c.each_inst():
            mult=max(1,inst.na)*max(1,inst.nb)
            for n,num in count(inst.cell_index).items():result[n]+=num*mult
        return result
    return count(t.cell_index())

def direct_arrays(l,c):
    result=Counter()
    for i in c.each_inst():
        # Axis order can change during OASIS serialization.
        axes=tuple(sorted((int(n),int(v.x),int(v.y)) for n,v in ((i.na,i.a),(i.nb,i.b)) if n>1))
        result[(l.cell(i.cell_index).name,str(i.cplx_trans),axes)]+=1
    return result

def frontside_compare(a,b,root,mp):
    excluded={mp[n] for n in pdn.NAMES}
    layers={(a.get_info(i).layer,a.get_info(i).datatype) for i in a.layer_indices()}
    layers|={(b.get_info(i).layer,b.get_info(i).datatype) for i in b.layer_indices()}
    # Physical drawing geometry only; no text or annotation equivalence claim.
    layers=sorted(x for x in layers if x[1]==0 and x not in excluded)
    visited=set();checked=0
    def reg(l,c,pair):
        idx=l.find_layer(*pair)
        return db.Region() if idx is None else db.Region(c.shapes(idx)).merged()
    def walk(name):
        nonlocal checked
        if name in visited:return
        visited.add(name)
        x,y=a.cell(name),b.cell(name)
        assert x is not None and y is not None,name
        assert direct_arrays(a,x)==direct_arrays(b,y),name
        for pair in layers:
            assert (reg(a,x,pair)^reg(b,y,pair)).is_empty(),(name,pair)
            checked+=1
        for i in x.each_inst():walk(a.cell(i.cell_index).name)
    walk(root)
    return dict(cell_definitions=len(visited),drawing_layer_comparisons=checked,unchanged=True)

def partition(n,size):return [(i,min(i+size,n)) for i in range(0,n,size)]
def parity_count(n,p):return (n+1-p)//2

def seam_geometry(l,top,mp,axis,boundary,transverse,keys):
    q=lambda n:unit(l,n)
    dx,dy=20*local.PX,20*local.PY
    seam=boundary-1
    assert transverse%2==0
    if axis=="H":
        x=q(boundary*dx);y=q(transverse*dy)
        box=db.Box(x-q(1),y,x+q(1),y+q(2*dy))
    else:
        x=q(transverse*dx);y=q(boundary*dy)
        box=db.Box(x,y-q(1),x+q(2*dx),y+q(1))
    expected=Counter()
    for k,n in keys.items():
        if k[0]!=axis:continue
        if (k[3] if axis=="H" else k[4])==seam%2:expected[n]+=1
    actual=Counter();crossings={}
    for n in s9.METALS:
        idx=l.find_layer(*mp[n])
        if idx is None:continue
        reg=(db.Region(top.begin_shapes_rec_overlapping(idx,box))&db.Region(box)).merged()
        for poly in reg.each():
            b=poly.bbox()
            if axis=="H" and b.left==box.left and b.right==box.right:
                actual[n]+=1;crossings.setdefault(n,[]).append([(b.bottom-box.bottom)*l.dbu*1000,(b.top-box.bottom)*l.dbu*1000])
            if axis=="V" and b.bottom==box.bottom and b.top==box.top:
                actual[n]+=1;crossings.setdefault(n,[]).append([(b.left-box.left)*l.dbu*1000,(b.right-box.left)*l.dbu*1000])
    return dict(transverse_macro=transverse,expected=dict(expected),actual=dict(actual),
                matched=actual==expected,offset_intervals_nm={n:sorted(v) for n,v in crossings.items()})

def main():
    p=argparse.ArgumentParser()
    for arg in ("pdk","stage8","stage9","stage11","out"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    v8,p8=checked(a.stage8,"stage8-audit.json","OMEGA2_GT2N_STAGE8_NOT_SIGNOFF.oas")
    v9,p9=checked(a.stage9,"stage9-audit.json","OMEGA2_GT2N_STAGE9_PERIODIC_NOT_SIGNOFF.oas")
    v11,p11=checked(a.stage11,"pdn-audit.json","OMEGA2_GT2N_STAGE11_PDN_RESEARCH.oas")
    assert v11["input_sha256"]==s9.sha(p9)
    keys=family_layers([tuple(e) for e in v8["accepted"]],v9["accepted_families"])
    bx,by=local.NX//20,local.NY//20
    internal=399*bx*by;total=internal+sum(s9.count(k,bx,by) for k in keys)
    intended=internal+sum(s9.count(k,bx,by) for k in s9.allkeys())
    assert total==v9["wafer"]["materialized_edges"]==v11["materialized_edges"]
    assert intended==v9["intended_edges"]
    before=db.Layout();before.read(str(p9));l=db.Layout();l.read(str(p11));t=l.top_cell()
    assert t.name==pdn.TOP and before.top_cell().name==s9.TOP and before.dbu==l.dbu
    mp,_=read_technology(a.pdk)
    preserved=frontside_compare(before,l,s9.TOP,mp)
    mult=multiplicities(l,t)
    expected_gates={n:((local.NX+2-i)//3)*local.NY-int(local.SOURCE[0]%3==i) for i,n in enumerate(NAMES)}
    actual_gates={n:mult[n] for n in NAMES}
    assert actual_gates==expected_gates
    assert sum(actual_gates.values())==local.NX*local.NY-1
    assert sum(mult[n] for n in mult if n.startswith("LOCAL_MACRO_PHASE_") and n.endswith("_AIN"))==1
    # Independently audit each physical branch template multiplicity.
    assert mult["STAGE5_H10_DIAMOND_EDGES"]==(bx-1)*by
    for parity in (0,1):
        assert mult[f"STAGE5_V4_DIAMOND_EDGES_PHASE_{parity}"]==bx*parity_count(by-1,parity)
    for f in dense.families()+low.families(low.GROUPS):
        _,_,nx,ny,_,_=dense.placements(f,bx,by)
        assert mult[f["name"]]==nx*ny
    for f in v8["accepted"]:
        _,_,nx,ny=s8.placement(tuple(f),bx,by)
        assert mult[s8.name(tuple(f))]==nx*ny
    for k,layer,s,h in v9["accepted_families"]:
        assert mult[s9.cname(tuple(k),layer,s,h)]==s9.count(tuple(k),bx,by)
    for n,count in v11["wafer"]["added_stripes_and_vias"].items():assert mult[n]==count
    # Nominal fields aligned to macro boundaries, not qualified scanner masks.
    dx,dy=local.PX*20/1000,local.PY*20/1000
    xs,ys=partition(bx,5000),partition(by,10500)
    fields=[dict(id=f"F{i:02d}_{j:02d}",macro_bbox=[x,y,u,v],bbox_um=[x*dx,y*dy,u*dx,v*dy],
        sites=400*(u-x)*(v-y)) for j,(y,v) in enumerate(ys) for i,(x,u) in enumerate(xs)]
    assert len(fields)==48 and sum(f["sites"] for f in fields)==local.NX*local.NY
    seams=[]
    for axis,parts,nother in (("H",xs,by),("V",ys,bx)):
        for _,boundary in parts[:-1]:
            seam=boundary-1
            layers=Counter()
            for k,n in keys.items():
                if k[0]!=axis or (k[3] if axis=="H" else k[4])!=seam%2:continue
                layers[n]+=parity_count(nother,k[4] if axis=="H" else k[3])
            total_seam=sum(layers.values())
            probes=sorted({0,2*(nother//4),2*((nother-2)//2)})
            samples=[seam_geometry(l,t,mp,axis,boundary,z,keys) for z in probes]
            seams.append(dict(axis=axis,boundary=boundary,intended=200*nother,materialized=total_seam,
                missing=200*nother-total_seam,by_layer=dict(layers),samples=samples))
    mismatches=[dict(axis=s["axis"],boundary=s["boundary"],**p) for s in seams for p in s["samples"] if not p["matched"]]
    report=dict(scope="Exact hierarchical counts and nominal seam cross-section samples; not full DRC/LVS/PEX",
        seam_checks_passed=not mismatches,seam_mismatches=[{k:v for k,v in p.items() if k!="offset_intervals_nm"} for p in mismatches],
        input_sha256=s9.sha(p11),gate_counts=actual_gates,total_gates=sum(actual_gates.values()),
        vertices=local.NX*local.NY,frontside_preservation=preserved,materialized_edges=total,
        intended_edges=intended,missing_edges=intended-total,coverage=total/intended,fields=fields,seams=seams,
        total_cross_field_branches=sum(s["materialized"] for s in seams),
        missing_cross_field_branches=sum(s["missing"] for s in seams),
        sampled_cross_sections=sum(len(s["samples"]) for s in seams),
        foundry_authorization=False,production_mask_ready=False,production_ready=False)
    (a.out/"wafer-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("fields","seams")},indent=2),flush=True)
    if mismatches:raise SystemExit(1)
if __name__=="__main__":main()
