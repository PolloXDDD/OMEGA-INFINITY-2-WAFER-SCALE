"""Stage 1: full-wafer physical GT2N tracks and connected local chains.

Interblock tracks do NOT yet connect to CMOS/chain ports. No sign-off.
No flat enumeration of the trillion vertices.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

from diamond_slab import project, dimensions, RECOMMENDED
from omega_architecture import summary
from gt2n_diamond_reference import read_technology
from wafer_gt2n_placement import build, audit, TOP as BASE

TOP="OMEGA2_GT2N_STAGE1_GLOBAL_METAL"
SIDE=1_000_000
M=20
N=SIDE//M
PITCH_NM=207
PAIRS=SIDE//2
FIRST=M//2
H_LANES=[(2,30),(2,78),(2,126),(2,174),(4,35),(4,103),(4,171),
         (6,50),(6,150),(8,50),(8,150)]
V_LANES=[(3,30),(3,78),(3,126),(3,174),(5,35),(5,103),(5,171),
         (7,50),(7,150),(9,50),(9,150)]


def rules(pdk):
    lef=(pdk/"techlib/gt2_tech.lef").read_text()
    result={}
    for name,body in re.findall(r"(?ms)^LAYER (M\d+)\s*\n(.*?)^END \1\s*$",lef):
        result[name]={key:float(re.search(r"\b"+key+r"\s+([\d.]+)",body)[1])*1000
                      for key in ("WIDTH","SPACING","PITCH")}
    return result


def specifications():
    """One periodic array per lane and parity; exact endpoint-site mapping."""
    entries=[]
    for axis,lanes in (("H",H_LANES),("V",V_LANES)):
        for parity in (0,1):
            distance=(19+2*parity) if axis=="H" else 20
            period=10 if axis=="H" and parity==0 else 11
            for i,(layer,offset) in enumerate(lanes[:period]):
                k=FIRST+i
                count=(PAIRS-1-k)//period+1
                entries.append(dict(axis=axis,parity=parity,phase=i,layer=f"M{layer}",
                     offset_nm=offset,distance_sites=distance,period=period,first_pair=k,
                     along_count=count,perpendicular_count=PAIRS,
                     instances=count*PAIRS,
                     name=f"STAGE1_{axis}{parity}_LANE{i:02d}"))
    return entries


def analytic_spacing(specs,rule):
    """Simple rectangular trunk separation only, not all GT2N design rules."""
    out={}
    for axis,lanes in (("H",H_LANES),("V",V_LANES)):
        for layer in sorted({x[0] for x in lanes}):
            name=f"M{layer}"
            offsets=sorted(v for n,v in lanes if n==layer)
            gaps=[b-a for a,b in zip(offsets,offsets[1:])]
            gaps.append(PITCH_NM+offsets[0]-offsets[-1])
            cross=min(gaps)-rule[name]["WIDTH"]
            along=min((2*s["period"]-s["distance_sites"])*PITCH_NM
                      for s in specs if s["layer"]==name)
            if min(cross,along)+1e-9<rule[name]["SPACING"]:
                raise ValueError(f"Insufficient nominal separation on {name}")
            out[name]=dict(cross_track_edge_gap_nm=cross,
                           along_track_end_gap_nm=along,
                           lef_min_spacing_nm=rule[name]["SPACING"])
    return out


def synthesize(pdk,placement,out):
    import klayout.db as db
    l=db.Layout();l.read(str(placement));base=l.top_cell()
    if base.name!=BASE:
        raise ValueError("Unexpected placement database")
    mapping,vias=read_technology(pdk);rule=rules(pdk)
    specs=specifications()
    spacing=analytic_spacing(specs,rule)
    def q(nm):
        v=round(nm/(1000*l.dbu))
        if abs(v*1000*l.dbu-nm)>1e-7:
            raise ValueError(f"Not on database grid: {nm} nm")
        return v
    p=q(PITCH_NM);half=p//2
    layer_ids={name:l.layer(*mapping[name]) for name in
               [f"M{i}" for i in range(2,12)]+["V10"]}
    # No existing standard-cell metal in the chosen global routing layers.
    for name,idx in layer_ids.items():
        if not base.bbox(idx).empty():
            raise ValueError(f"Base placement already uses {name}; cannot overlay safely")
    top=l.create_cell(TOP)
    top.insert(db.CellInstArray(base.cell_index(),db.Trans()))
    def arr(cell,x,y,nx,ny,dx,dy):
        top.insert(db.CellInstArray(cell.cell_index(),db.Trans(x,y),
                                   db.Vector(dx,0),db.Vector(0,dy),nx,ny))
    for s in specs:
        cell=l.create_cell(s["name"])
        width=q(rule[s["layer"]]["WIDTH"])
        h=width//2
        offset=q(s["offset_nm"])
        distance=s["distance_sites"]*p
        k=s["first_pair"];par=s["parity"];n=s["along_count"];step=2*s["period"]*p
        if s["axis"]=="H":
            cell.shapes(layer_ids[s["layer"]]).insert(db.Box(-distance,offset-h,0,offset+width-h))
            arr(cell,(2*k+par)*p+half,par*p,n,PAIRS,step,2*p)
        else:
            cell.shapes(layer_ids[s["layer"]]).insert(db.Box(offset-h,-distance,offset+width-h,0))
            arr(cell,par*p,(2*k+par)*p+half,PAIRS,n,2*p,step)
    # All 400 sites of each macro are joined by a true serpentine chain.
    # Rails M10, turns M11, official default V10 via stack at each turn.
    chain=l.create_cell("STAGE1_CONNECTED_LOCAL_CHAIN_20X20")
    for row in range(M):
        y=row*p+half
        w=q(rule["M10"]["WIDTH"]);h=w//2
        chain.shapes(layer_ids["M10"]).insert(db.Box(half-h,y-h,(M-1)*p+half+w-h,y+w-h))
    for row in range(M-1):
        x=((M-1) if row%2==0 else 0)*p+half
        y=row*p+half
        w=q(rule["M11"]["WIDTH"]);h=w//2
        chain.shapes(layer_ids["M11"]).insert(db.Box(x-h,y-h,x+w-h,y+p+w-h))
        for yy in (y,y+p):
            for name,(a,b,c,d) in vias["V10_0"]:
                chain.shapes(layer_ids[name]).insert(db.Box(x+q(a),yy+q(b),x+q(c),yy+q(d)))
    arr(chain,0,0,N,N,M*p,M*p)
    l.write(str(out))
    return spacing


def audit_stage1(path,spacing):
    import klayout.db as db
    l=db.Layout();l.read(str(path));top=l.top_cell()
    if top.name!=TOP:
        raise ValueError("Stage1 top mismatch")
    specs={s["name"]:s for s in specifications()}
    actual={}
    local_chains=0
    base_count=0
    for inst in top.each_inst():
        child=l.cell(inst.cell_index)
        count=max(1,inst.na)*max(1,inst.nb)
        if child.name in specs:
            s=specs[child.name]
            actual[child.name]=actual.get(child.name,0)+count
        elif child.name=="STAGE1_CONNECTED_LOCAL_CHAIN_20X20":
            local_chains+=count
        elif child.name==BASE:
            base_count+=count
        else:
            raise ValueError("Unexpected instance "+child.name)
    if actual!={k:s["instances"] for k,s in specs.items()}:
        raise ValueError("Track array count mismatch")
    if local_chains!=N*N or base_count!=1:
        raise ValueError("Local chain/base hierarchy mismatch")
    h=sum(actual[k] for k,s in specs.items() if s["axis"]=="H")
    v=sum(actual[k] for k,s in specs.items() if s["axis"]=="V")
    a,b,c=dimensions(M)
    if h!=a*(b-1)*c or v!=a*b*(c-1):
        raise ValueError("Intermacro edge count mismatch")
    local=(M*M-1)*local_chains
    if local+h+v!=summary(dimensions(M))["edges"]:
        raise ValueError("Edge accounting mismatch")
    chain=l.cell("STAGE1_CONNECTED_LOCAL_CHAIN_20X20")
    vi=l.find_layer(72,0)
    if vi is None or vi<0 or chain.shapes(vi).size()!=2*(M-1):
        raise ValueError("Local V10 cut count mismatch")
    p=round(PITCH_NM/(1000*l.dbu));bbox=top.bbox()
    if (bbox.left,bbox.bottom,bbox.right,bbox.top)!=(0,0,SIDE*p,SIDE*p):
        raise ValueError("Wafer extent changed")
    return dict(status="physical_global_metal_stage1_not_connected",shape=dimensions(M),
                vertices=10**12,gate_sites=10**12-1,
                horizontal_interblock_trunks=h,vertical_interblock_trunks=v,
                total_interblock_trunks=h+v,
                connected_local_chains=local_chains,local_chain_edges=local,
                v10_local_vias=2*(M-1)*local_chains,
                graph_edge_intent_covered=local+h+v,
                interblock_endpoints_connected=False,cmos_pins_connected=False,
                power_routed=False,matched_impedance=False,signoff=False,
                nominal_trunk_spacing=spacing,
                file_bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                stored_cells=l.cells(),
                caveat="Trunks are physical metal rectangles, not completed edges. "
                       "Local chains connected by V10 in intended geometry only. "
                       "No transistor extraction, full DRC, LVS, PEX or fabrication approval.")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--pdk",type=Path,required=True)
    parser.add_argument("--out",type=Path,default=Path("runs/stage1"))
    a=parser.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    lib=a.pdk/"gds/gt2_6t_std_cells_w13_svt.gds"
    dims=dimensions(M)
    source=project(tuple(d//2 for d in dims)+(0,),M)
    placement=a.out/"base-placement.oas"
    build(lib,placement,a.out/"base-preview.gds",source)
    (a.out/"placement-audit.json").write_text(json.dumps(audit(placement,source),indent=2)+"\n")
    path=a.out/"OMEGA2_GT2N_GLOBAL_METAL_STAGE1.oas"
    spacing=synthesize(a.pdk,placement,path)
    report=audit_stage1(path,spacing)
    (a.out/"stage1-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))

if __name__=="__main__":main()
