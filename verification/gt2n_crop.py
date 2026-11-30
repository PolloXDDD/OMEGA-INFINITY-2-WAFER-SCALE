"""Export a bounded physical window of the actual OASIS for Tiny Tapeout Viewer."""
import argparse,json,math,re
from pathlib import Path
import klayout.db as db

def crop(path,out,col,row,size):
    if not 1<=size<=64 or not 0<=col<=1000000-size or not 0<=row<=1000000-size:
        raise ValueError("Window must be inside wafer; maximum 64x64 sites")
    l=db.Layout();l.read(str(path));top=l.top_cell()
    if top.name not in ("OMEGA2_GT2N_PLACEMENT_NOT_SIGNOFF","OMEGA2_GT2N_STAGE1_GLOBAL_METAL"):
        raise ValueError("Unexpected wafer database")
    p=round(.207/l.dbu)
    box=db.Box(col*p,row*p,(col+size)*p,(row+size)*p)
    dst=db.Layout();dst.dbu=l.dbu;t=dst.create_cell("GT2N_WAFER_WINDOW")
    for idx in l.layer_indices():
        info=l.get_info(idx)
        if info.datatype!=0 or info.layer in (902,903):continue
        region=db.Region(top.begin_shapes_rec_overlapping(idx,box)) & db.Region(box)
        if not region.is_empty():
            region.transform(db.Trans(-box.left,-box.bottom))
            t.shapes(dst.layer(info)).insert(region)
    dst.write(str(out))

def main():
    p=argparse.ArgumentParser();p.add_argument("oas",type=Path);p.add_argument("gds",type=Path)
    p.add_argument("--col",type=int,default=504990);p.add_argument("--row",type=int,default=504990)
    p.add_argument("--size",type=int,default=20);a=p.parse_args()
    crop(a.oas,a.gds,a.col,a.row,a.size)

if __name__=="__main__":main()
