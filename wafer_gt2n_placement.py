#!/usr/bin/env python3
"""GT2N predictive PDK: hierarchical CMOS placement, NOT a routed circuit."""
import argparse
import hashlib
import json
from pathlib import Path
from omega_architecture import TARGET, summary
from wafer_oasis import project

NAMES = ("gt2_6t_inv_x1_w13_svt", "gt2_6t_nand2_x1_w13_svt", "gt2_6t_nor2_x1_w13_svt")
SIDE = 1_000_000
BLOCK = 1000
PITCH = .207  # um
TOP = "OMEGA2_GT2N_PLACEMENT_NOT_SIGNOFF"
SOURCE = project(summary(TARGET)["source"])


def load_cells(library):
    import klayout.db as db
    src = db.Layout()
    src.read(str(library))
    dst = db.Layout()
    dst.dbu = src.dbu
    pitch = round(PITCH / dst.dbu)
    if abs(pitch*dst.dbu-PITCH) > 1e-10:
        raise ValueError("207 nm pitch is not on GDS database grid")
    cells = []
    for name in NAMES:
        original = src.cell(name)
        if original is None:
            raise ValueError("Missing GT2N GDS cell: "+name)
        clone = dst.create_cell(name)
        clone.copy_tree(original)
        if clone.bbox().empty():
            raise ValueError("Empty PDK cell: "+name)
        cells.append(clone)
    boxes = [c.bbox() for c in cells]
    left = min(b.left for b in boxes)
    right = max(b.right for b in boxes)
    bottom = min(b.bottom for b in boxes)
    top = max(b.top for b in boxes)
    # Common placement origin; bounding boxes include overhanging supply features.
    if right-left > pitch or top-bottom > pitch:
        raise ValueError(f"Actual GDS geometry exceeds 207 nm site: {boxes}")
    ox = (pitch-(right-left))//2-left
    oy = (pitch-(top-bottom))//2-bottom
    return dst, cells, pitch, ox, oy


def build(library, output, preview, source=SOURCE, mirror_rows=False):
    import klayout.db as db
    dst,cells,p,ox,oy = load_cells(library)
    def array(parent,child,x,y,nx,ny,dx,dy):
        if nx<=0 or ny<=0:
            return
        trans=db.Trans(x,y)
        if nx==ny==1:
            parent.insert(db.CellInstArray(child.cell_index(),trans))
        else:
            parent.insert(db.CellInstArray(child.cell_index(),trans,
                          db.Vector(dx,0),db.Vector(0,dy),nx,ny))

    mirrored=[]
    if mirror_rows:
        for cell in cells:
            wrapper=dst.create_cell("FLIP_ROW_"+cell.name)
            h=round(.144/dst.dbu)
            if abs(h*dst.dbu-.144)>1e-10:
                raise ValueError("Cell height is off database grid")
            wrapper.insert(db.CellInstArray(cell.cell_index(),db.Trans(0,True,0,h)))
            if wrapper.bbox().bottom+oy<0 or wrapper.bbox().top+oy>p:
                raise ValueError("Mirrored cell does not fit site")
            mirrored.append(wrapper)

    def rectangle(parent,x0,y0,nx,ny,phase):
        for k,cell in enumerate(cells):
            x=x0+(k-phase-x0)%3
            n=max(0,(x0+nx-1-x)//3+1)
            if not mirror_rows:
                array(parent,cell,x*p+ox,y0*p+oy,n,ny,3*p,p)
            else:
                for parity in (0,1):
                    y=y0+(parity-y0)%2
                    rows=max(0,(y0+ny-1-y)//2+1)
                    ref=mirrored[k] if parity else cell
                    array(parent,ref,x*p+ox,y*p+oy,n,rows,3*p,2*p)

    # Block length 1000 is not divisible by three; use three phase variants
    # to preserve the global column assignment throughout the entire wafer.
    blocks=[]
    for phase in range(3):
        cell=dst.create_cell(f"GT2N_BLOCK_PHASE_{phase}")
        rectangle(cell,0,0,BLOCK,BLOCK,phase)
        blocks.append(cell)
    tx,lx=divmod(source[0],BLOCK)
    ty,ly=divmod(source[1],BLOCK)
    special=dst.create_cell("GT2N_BLOCK_WITH_AIN_SITE")
    phase=(tx*BLOCK)%3
    rectangle(special,0,0,BLOCK,ly,phase)
    rectangle(special,0,ly+1,BLOCK,BLOCK-ly-1,phase)
    rectangle(special,0,ly,lx,1,phase)
    rectangle(special,lx+1,ly,BLOCK-lx-1,1,phase)
    special.shapes(dst.layer(902,0)).insert(db.Box(lx*p+p//4,ly*p+p//4,
                                                 lx*p+3*p//4,ly*p+3*p//4))
    top=dst.create_cell(TOP)
    nb=SIDE//BLOCK
    step=BLOCK*p
    def blocks_rect(x0,y0,nx,ny):
        for phase,cell in enumerate(blocks):
            x=x0+(phase-x0)%3  # BLOCK % 3 == 1
            n=max(0,(x0+nx-1-x)//3+1)
            array(top,cell,x*step,y0*step,n,ny,3*step,step)
    blocks_rect(0,0,nb,ty)
    blocks_rect(0,ty+1,nb,nb-ty-1)
    blocks_rect(0,ty,tx,1)
    blocks_rect(tx+1,ty,nb-tx-1,1)
    array(top,special,tx*step,ty*step,1,1,step,step)
    top.shapes(dst.layer(903,0)).insert(db.Box(0,0,SIDE*p,SIDE*p))
    dst.write(str(output))

    # Separate, bounded actual-GDS sample for browser inspection.
    small,small_cells,q,sx,sy=load_cells(library)
    sample=small.create_cell("OMEGA2_GT2N_PREVIEW_6X6")
    for x in range(6):
        for y in range(6):
            sample.insert(db.CellInstArray(small_cells[x%3].cell_index(),
                                          db.Trans(x*q+sx,y*q+sy)))
    small.write(str(preview))


def audit(path, source=SOURCE):
    import klayout.db as db
    layout=db.Layout()
    layout.read(str(path))
    tops=list(layout.top_cells())
    if len(tops)!=1 or tops[0].name!=TOP:
        raise ValueError("Incorrect top cell")
    top=tops[0]
    marker=layout.layer(902,0)
    cache={}
    def count(cell):
        key=cell.cell_index()
        if key in cache:
            return cache[key]
        out={n:int(cell.name==n) for n in NAMES}
        out["AIN_marker"]=sum(1 for _ in cell.shapes(marker).each())
        if cell.name not in NAMES:
            for inst in cell.each_inst():
                sub=count(layout.cell(inst.cell_index))
                n=max(1,inst.na)*max(1,inst.nb)
                for k in out:
                    out[k]+=n*sub[k]
        cache[key]=out
        return out

    expected={n:((SIDE+2-i)//3)*SIDE-int(i==source[0]%3)
              for i,n in enumerate(NAMES)}
    expected["AIN_marker"]=1
    actual=count(top)
    if actual!=expected:
        raise ValueError(f"Incorrect expanded cell counts: {actual} != {expected}")
    def locate(cell,x=0,y=0):
        if cell.shapes(marker).size():
            b=next(iter(cell.shapes(marker).each())).box
            return (x+b.left,y+b.bottom)
        for inst in cell.each_inst():
            child=layout.cell(inst.cell_index)
            if count(child)["AIN_marker"]:
                if max(1,inst.na)*max(1,inst.nb)!=1:
                    raise ValueError("AIN branch repeated")
                d=inst.trans.disp
                return locate(child,x+d.x,y+d.y)
        raise ValueError("AIN missing")
    p=round(PITCH/layout.dbu)
    if locate(top)!=tuple(v*p+p//4 for v in source):
        raise ValueError("AIN at wrong site")
    b=top.bbox()
    if (b.left,b.bottom,b.right,b.top)!=(0,0,SIDE*p,SIDE*p):
        raise ValueError("Unexpected placement extent")
    return dict(status="GT2N_predictive_placement_only",pdk="GT2N",
                cells_by_type=actual,actual_standard_cell_instances=sum(actual[n] for n in NAMES),
                sites=SIDE**2,source_col_row=source,pitch_nm=PITCH*1000,
                extent_mm=[SIDE*PITCH/1000]*2,cell_definitions=layout.cells(),
                bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                routed_BEOL=False,power_routed=False,signoff=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdk",type=Path,required=True)
    p.add_argument("--out",type=Path,default=Path("runs/gt2n-wafer"))
    p.add_argument("--projection",choices=("legacy","folded"),default="legacy")
    a=p.parse_args()
    from diamond_projection import project as folded_project
    source=folded_project(summary(TARGET)["source"]) if a.projection=="folded" else SOURCE
    a.out.mkdir(parents=True,exist_ok=True)
    lib=a.pdk/"gds/gt2_6t_std_cells_w13_svt.gds"
    path=a.out/"OMEGA2_GT2N_PLACEMENT_NOT_SIGNOFF.oas"
    build(lib,path,a.out/"GT2N_preview_6x6.gds",source)
    report=audit(path,source)
    report["projection"]=a.projection
    (a.out/"placement-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
