#!/usr/bin/env python3
"""Hierarchical wafer-scale IHP standard-cell placement experiment, NOT routed."""
import argparse
import hashlib
import json
from pathlib import Path

NAMES = ("sg13g2_inv_1", "sg13g2_nand2_1", "sg13g2_nor2_1")
NX, NY = 51750, 41400
PX, PY = 4.0, 5.0  # um; illustrative placement pitches, not routing guarantees
BX, BY = 150, 100
SX, SY = NX//2, NY//2
TOP = "OMEGA2_IHP_PLACEMENT_NOT_SIGNOFF"


def build(library, output):
    import klayout.db as db
    src = db.Layout()
    src.read(str(library))
    dst = db.Layout()
    dst.dbu = src.dbu
    def q(um):
        value = round(um / dst.dbu)
        if abs(value*dst.dbu-um) > 1e-8:
            raise ValueError("Pitch not on database grid")
        return value

    px, py = q(PX), q(PY)
    ox, oy = q(.5), q(.5)
    cells = []
    for name in NAMES:
        original = src.cell(name)
        if original is None:
            raise ValueError("Missing actual PDK layout: "+name)
        clone = dst.create_cell(name)
        clone.copy_tree(original)
        box = clone.bbox()
        if not (0 <= box.left+ox and box.right+ox <= px
                and 0 <= box.bottom+oy and box.top+oy <= py):
            raise ValueError("Cell geometry outside proposed site: "+name)
        cells.append(clone)

    def array(parent, child, x, y, nx, ny, dx, dy):
        if nx <= 0 or ny <= 0:
            return
        tr = db.Trans(x,y)
        if nx == ny == 1:
            parent.insert(db.CellInstArray(child.cell_index(),tr))
        else:
            parent.insert(db.CellInstArray(child.cell_index(),tr,
                                           db.Vector(dx,0),db.Vector(0,dy),nx,ny))

    def rectangle(parent, x0, y0, nx, ny):
        # Each column has one of three standard-cell types.
        for k,cell in enumerate(cells):
            x=x0+(k-x0)%3
            n=max(0,(x0+nx-1-x)//3+1)
            array(parent,cell,x*px+ox,y0*py+oy,n,ny,3*px,py)

    block=dst.create_cell("OMEGA2_IHP_REGULAR_PLACEMENT_BLOCK")
    rectangle(block,0,0,BX,BY)
    special=dst.create_cell("OMEGA2_IHP_SOURCE_PLACEMENT_BLOCK")
    tx,lx=divmod(SX,BX)
    ty,ly=divmod(SY,BY)
    rectangle(special,0,0,BX,ly)
    rectangle(special,0,ly+1,BX,BY-ly-1)
    rectangle(special,0,ly,lx,1)
    rectangle(special,lx+1,ly,BX-lx-1,1)
    # Abstract location marker only; no physical AIN circuitry has been fabricated.
    special.shapes(dst.layer(902,0)).insert(db.Box(lx*px+ox,ly*py+oy,
                                                  lx*px+2*ox,ly*py+2*oy))
    top=dst.create_cell(TOP)
    nbx,nby=NX//BX,NY//BY
    dx,dy=BX*px,BY*py
    array(top,block,0,0,nbx,ty,dx,dy)
    array(top,block,0,(ty+1)*dy,nbx,nby-ty-1,dx,dy)
    array(top,block,0,ty*dy,tx,1,dx,dy)
    array(top,block,(tx+1)*dx,ty*dy,nbx-tx-1,1,dx,dy)
    array(top,special,tx*dx,ty*dy,1,1,dx,dy)
    top.shapes(dst.layer(903,0)).insert(db.Box(0,0,NX*px,NY*py))
    dst.write(str(output))


def audit(path):
    import klayout.db as db
    layout=db.Layout()
    layout.read(str(path))
    tops=list(layout.top_cells())
    if len(tops)!=1 or tops[0].name!=TOP:
        raise ValueError("Unexpected top cell")
    marker=layout.layer(902,0)
    cache={}
    def count(cell):
        key=cell.cell_index()
        if key in cache:
            return cache[key]
        out={name: int(cell.name==name) for name in NAMES}
        out["AIN_marker"]=sum(1 for _ in cell.shapes(marker).each())
        if cell.name not in NAMES:
            for inst in cell.each_inst():
                sub=count(layout.cell(inst.cell_index))
                n=max(1,inst.na)*max(1,inst.nb)
                for k in out:
                    out[k]+=n*sub[k]
        cache[key]=out
        return out
    actual=count(tops[0])
    expected={n:(NX//3)*NY-int(i==SX%3) for i,n in enumerate(NAMES)}
    expected["AIN_marker"]=1
    if actual!=expected:
        raise ValueError(f"Incorrect hierarchy counts: {actual} != {expected}")
    b=tops[0].bbox()
    if any(abs(v-expected_v)>1e-6 for v,expected_v in
           zip((b.left*layout.dbu,b.bottom*layout.dbu,b.right*layout.dbu,b.top*layout.dbu),
               (0,0,NX*PX,NY*PY))):
        raise ValueError("Unexpected wafer bounding box")
    return dict(status="PDK_placement_only", pdk="ihp-sg13g2",
                sites=NX*NY, cells_by_type=actual,
                actual_standard_cell_instances=sum(actual[n] for n in NAMES),
                pitch_um=[PX,PY], extent_mm=[NX*PX/1000,NY*PY/1000],
                cell_definitions=layout.cells(), bytes=path.stat().st_size,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                routed_BEOL=False, power_routed=False, verified=False,
                note="Real standard-cell mask geometries, unconnected placement; not a processor")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdk",type=Path,required=True)
    p.add_argument("--out",type=Path,default=Path("runs/ihp-wafer-placement"))
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    lib=a.pdk/"libs.ref/sg13g2_stdcell/gds/sg13g2_stdcell.gds"
    path=a.out/"OMEGA2_IHP_PLACEMENT_NOT_SIGNOFF.oas"
    build(lib,path)
    result=audit(path)
    (a.out/"placement-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
