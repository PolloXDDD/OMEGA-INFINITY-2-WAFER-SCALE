"""Prospective physical stress test of the revised frozen 1.23 ns readout."""
from itertools import product
import json
import re
import subprocess
from pathlib import Path
from diamond_transient import LEFT,RIGHT,deck,node

OUT=Path("runs/frozen-charge")
PROFILES=[("tt",1.8,60,-.05,.5),("ss",1.62,85,.05,.5),
          ("ff",1.98,-20,-.05,.5),("tt",1.8,27,.1,1.0)]


def run(k,profile):
    corner,vdd,temp,skew,probe=profile
    base=deck(0,0,corner,skew,.5).split(".tran")[0]
    base=base.replace(".temp 27",f".temp {temp}").replace("dd 0 1.8",f"dd 0 {vdd}")
    base=base.replace("PULSE(0 1.8",f"PULSE(0 {vdd}")
    base+=f"CprobeL {node(LEFT)} 0 {probe}f\nCprobeR {node(RIGHT)} 0 {probe}f\n"
    ctl=[".control"]
    for p,q in product(range(2),repeat=2):
        ctl.extend([f"alter vp={vdd*p}",f"alter vq={vdd*q}","tran 0.5p 1.3n 0 0.5p"])
        for key,n in (("a",node(LEFT)),("b",node(RIGHT)),("p","p"),("q","q")):
            ctl.append(f"meas tran {key}{p}{q} FIND v({n}) AT=1.23n")
        ctl.append("destroy $curplot")
    path=OUT/f"profile{k}.cir"
    path.write_text(base+"\n"+"\n".join(ctl+["quit",".endc",".end",""]))
    log=path.with_suffix(".log")
    subprocess.run(["ngspice","-b","-o",str(log),str(path)],check=True)
    txt=log.read_text()
    for p,q in product(range(2),repeat=2):
        def measurement(key):
            return float(re.search(rf"(?im)^\s*{key}{p}{q}\s*=\s*([-+.\deE]+)",txt)[1])
        assert abs(measurement("p")-p*vdd)<1e-5 and abs(measurement("q")-q*vdd)<1e-5
        diff=abs(measurement("a")-measurement("b"))
        truth=any((x^p) and (x^q) for x in (0,1))
        row=dict(corner=corner,VDD=vdd,temp_C=temp,skew=skew,probe_fF=probe,
                 signs=[p,q],SAT=truth,diff_V=diff,threshold_V=vdd*.01,predicted_SAT=diff<=vdd*.01)
        print("FROZEN",json.dumps(row))
        yield row


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    rows=[r for k,prof in enumerate(PROFILES) for r in run(k,prof)]
    result=dict(cases=rows,errors=sum(r["SAT"]!=r["predicted_SAT"] for r in rows))
    print("Frozen errors:",result["errors"],"of",len(rows))
    (OUT/"result.json").write_text(json.dumps(result,indent=2))
