"""Render only a bounded GT2N GDS sample using its real layer numbers."""
import argparse
import json
import sys
from pathlib import Path
import klayout.db as db
from layout_3d import PAGE

# Display order and schematic heights in um, NOT calibrated layer thicknesses.
ORDER=[(960,"BM3"),(950,"BV2"),(940,"BM2"),(930,"BV1"),(920,"BM1"),(910,"BV0"),(1,"NWELL"),(2,"ACT"),(3,"GATE"),(4,"DUMMY"),(5,"GCUT"),
       (6,"NSEL"),(7,"PSEL"),(8,"BPR"),(9,"VBPR"),(10,"SDCON"),
       (11,"VSD"),(12,"VG"),(20,"M0"),(22,"V0"),(25,"M1"),(27,"V1"),
       (30,"M2"),(32,"V2"),(35,"M3"),(37,"V3"),(40,"M4"),(42,"V4"),(45,"M5"),(47,"V5"),(50,"M6"),(52,"V6"),(55,"M7"),(57,"V7"),(60,"M8"),(62,"V8"),(65,"M9"),(67,"V9"),(70,"M10"),(72,"V10"),(75,"M11")]
PALETTE=["#70808d","#93c987","#e18aa2","#929fb2","#b08cc7","#e6b777",
         "#d5a2a2","#d6bf70","#a5a9b3","#99c3d0","#a3b0c1","#b6a4da",
         "#f2b46d","#b2bbc7","#568de8","#a0a9b6","#60b6cb","#a0a9b6",
         "#9c9ce8","#a0a9b6","#d1bc80"]


def render(path,out):
    l=db.Layout();l.read(str(path));top=l.top_cell()
    if top.name not in ("OMEGA2_GT2N_PREVIEW_6X6","OMEGA2_GT2N_DIAMOND_REFERENCE","GT2N_WAFER_WINDOW"):
        raise ValueError("Only bounded preview supported")
    top.flatten(True)
    layers=[]
    for i,(num,name) in enumerate(ORDER):
        idx=l.find_layer(num,0)
        if idx is None or idx<0:
            continue
        polygons=[]
        for shape in top.shapes(idx).each():
            if shape.is_box():
                poly=db.Polygon(shape.box)
            elif shape.is_polygon() or shape.is_simple_polygon() or shape.is_path():
                poly=shape.polygon
            else:
                continue
            polygons.append([[p.x*l.dbu,-p.y*l.dbu] for p in poly.each_point_hull()])
        if polygons:
            layers.append(dict(name=name,z0=i*.012,z1=i*.012+.008,color=PALETTE[i%len(PALETTE)],polys=polygons))
    pts=[p for layer in layers for poly in layer["polys"] for p in poly]
    if not pts:
        raise ValueError("No GT2N preview shapes")
    xs,ys=zip(*pts)
    model=dict(top=top.name,layers=layers,bounds=[min(xs),min(ys),max(xs),max(ys)],
               count=sum(len(layer["polys"]) for layer in layers))
    page=PAGE.replace("OMEGA INFINITY 2 / visor 3D","OMEGA INFINITY 2 / GT2N 2 nm")
    page=page.replace("__MODEL__",json.dumps(model,separators=(",",":")).replace("<","\\u003c"))
    Path(out).write_text(page,encoding="utf-8")
    print(f"GT2N preview: {model['count']} polygons")


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("gds");p.add_argument("html")
    a=p.parse_args();render(a.gds,a.html)
