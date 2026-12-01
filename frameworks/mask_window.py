"""Read a bounded M4 window from verified stage 8 OASIS, rasterize and export.

The pixel mapping is for software interoperability ONLY. It does not imply
that the ICCAD2013 optical kernels represent a GT2N EUV scanner.
"""
import argparse,hashlib,json
from pathlib import Path
import klayout.db as db
from PIL import Image,ImageDraw
import numpy as np
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--artifact",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    audit=json.loads((a.artifact/"stage8-audit.json").read_text())
    path=a.artifact/"OMEGA2_GT2N_STAGE8_NOT_SIGNOFF.oas"
    sha=hashlib.sha256(path.read_bytes()).hexdigest()
    assert audit["deployment_allowed"] and sha==audit["wafer"]["sha256"]
    l=db.Layout();l.read(str(path));t=l.top_cell()
    assert t.name=="OMEGA2_GT2N_STAGE8_NOT_SIGNOFF"
    # 1,024 x 1,024 nm around first nominal horizontal field cut,
    # at a non-boundary y coordinate. GT2N M4 drawing = 40/0.
    cx=252*100000;cy=144*20000+88
    q=lambda n:round(n/1000/l.dbu)
    b=db.Box(q(cx-512),q(cy-512),q(cx+512),q(cy+512))
    idx=l.find_layer(40,0)
    if idx is None:raise ValueError("Missing M4")
    region=(db.Region(t.begin_shapes_rec_overlapping(idx,b))&db.Region(b)).merged()
    assert not region.is_empty(),"Empty crop"
    img=Image.new("L",(1024,1024),0);d=ImageDraw.Draw(img)
    def xy(p):return ((p.x-b.left)*l.dbu*1000,(b.top-p.y)*l.dbu*1000)
    for poly in region.each():
        d.polygon([xy(p) for p in poly.each_point_hull()],fill=255)
        for i in range(poly.holes()):
            d.polygon([xy(p) for p in poly.each_point_hole(i)],fill=0)
    img.save(a.out/"M4-layout-input.png")
    x=(np.asarray(img)>0).astype("<f4");x.tofile(a.out/"M4-layout-input.bin")
    assert 0<x.sum()<x.size
    crop=db.Layout();crop.dbu=l.dbu;ct=crop.create_cell("M4_RESEARCH_WINDOW")
    region.transform(db.Trans(-b.left,-b.bottom));ct.shapes(crop.layer(40,0)).insert(region)
    crop.write(str(a.out/"M4-layout-window.gds"))
    (a.out/"mask-audit.json").write_text(json.dumps(dict(sha256=sha,layer=[40,0],
        bbox_nm=[cx-512,cy-512,cx+512,cy+512],pixel_nm=1,fill=float(x.mean()),
        area_nm2=region.area()*(1000*l.dbu)**2,calibrated=False),indent=2)+"\n")
if __name__=="__main__":main()
