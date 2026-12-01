"""OpenILT forward simulation of the actual extracted layout image.

Uses upstream benchmark kernels, not a GT2N lithography process deck.
"""
import argparse,os,sys,json
from pathlib import Path
import numpy as np
from PIL import Image
import torch
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--engine",type=Path,required=True)
    p.add_argument("--mask",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();engine=a.engine.resolve();mask=a.mask.resolve();out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(engine));os.chdir(engine)
    from pylitho.exact import LithoSim
    x=(np.asarray(Image.open(mask).convert("L"))>0).astype(np.float32)
    model=LithoSim("./config/lithosimple.txt")
    device=torch.device("cuda" if torch.cuda.is_available() else "cpu")
    with torch.no_grad():ys=model(torch.tensor(x,device=device))
    metrics={}
    for name,y in zip(("nominal","max","min"),ys):
        z=y.detach().cpu().numpy();assert z.shape==x.shape and np.isfinite(z).all()
        Image.fromarray(np.uint8(np.clip(z,0,1)*255)).save(out/(name+".png"))
        metrics[name]=dict(printed_fraction=float((z>.5).mean()),pixel_disagreement=float(((z>.5)!=(x>0)).mean()))
    (out/"metrics.json").write_text(json.dumps(dict(model="OpenILT upstream ICCAD2013 benchmark kernels",
        calibrated_to_GT2N=False,device=str(device),metrics=metrics),indent=2)+"\n")
if __name__=="__main__":main()
