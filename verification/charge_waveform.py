"""Select a sampling instant on TT only and test fixed-time charge readout."""
import bisect
import itertools
import json
import subprocess
from pathlib import Path
from diamond_transient import GRID, LEFT, RIGHT, deck, node

OUT=Path("runs/charge-waveform")
TIMES=[1e-9+i*5e-12 for i in range(1,121)]


def run_corner(corner):
    path=OUT/f"{corner}.cir"
    base=deck(0,0,corner,0,1).split(".tran")[0]
    control=[".control","set wr_singlescale","set wr_vecnames","set numdgt=12"]
    cases=list(itertools.product((0,.05),(0,1),(0,1),(1,.5)))
    for i,(skew,p,q,step) in enumerate(cases):
        control.extend([f"alter vp={p*1.8}",f"alter vq={q*1.8}"])
        for k,(a,b) in enumerate(GRID["links"]):
            if LEFT in (a,b):
                control.append(f"alter r{k}={10000*(1+skew)}")
        control.extend([f"tran {step}p 1.65n 0 {step}p",
            f"wrdata {OUT}/{corner}-{i}.dat v({node(LEFT)}) v({node(RIGHT)}) v(p) v(q)",
            "destroy $curplot"])
    path.write_text(base+"\n"+"\n".join(control+["quit",".endc",".end",""]))
    log=OUT/f"{corner}.log"
    subprocess.run(["ngspice","-b","-o",str(log),str(path)],check=True)
    data=[]
    for i,(skew,p,q,step) in enumerate(cases):
        trace=OUT/f"{corner}-{i}.dat"
        rows=[list(map(float,l.split())) for l in trace.read_text().splitlines()[1:]]
        assert all(len(row)==5 for row in rows)
        assert abs(rows[-1][3]-1.8*p)<1e-6 and abs(rows[-1][4]-1.8*q)<1e-6
        axis=[r[0] for r in rows]
        assert axis[0]<=TIMES[0] and axis[-1]>=TIMES[-1]
        values=[]
        for t in TIMES:
            k=bisect.bisect_left(axis,t)
            lo,hi=rows[k-1],rows[k]
            frac=(t-lo[0])/(hi[0]-lo[0])
            values.append(abs((1-frac)*(lo[1]-lo[2])+frac*(hi[1]-hi[2])))
        data.append(dict(corner=corner,skew=skew,signs=[p,q],step_ps=step,trace=values,
                         SAT=any((x^p) and (x^q) for x in (0,1))))
    return data


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    rows=[row for corner in ("tt","ss","ff") for row in run_corner(corner)]
    fine=rows[1::2]
    cal=[r for r in fine if r["corner"]=="tt" and r["skew"]==0]
    assert len(cal)==4
    def limits(data,i):
        return (max(r["trace"][i] for r in data if r["SAT"]),
                min(r["trace"][i] for r in data if not r["SAT"]))
    def gap(i):
        low,high=limits(cal,i)
        return high-low
    selected=max(range(len(TIMES)),key=gap)
    threshold=sum(limits(cal,selected))/2
    hold=[r for r in fine if r not in cal]
    results=[]
    for r in fine:
        d=r["trace"][selected]
        entry={k:v for k,v in r.items() if k!="trace"}
        entry.update(diff_V=d,predicted_SAT=d<=threshold)
        results.append(entry)
        print("CASE",json.dumps(entry))
    low,high=limits(hold,selected)
    report=dict(time_ns=TIMES[selected]*1e9,threshold_V=threshold,nominal_gap_V=gap(selected),
                held_out_cases=len(hold),held_out_failures=sum((r["trace"][selected]<=threshold)!=r["SAT"] for r in hold),
                holdout_max_SAT_V=low,holdout_min_UNSAT_V=high,
                min_holdout_margin_V=min(threshold-low,high-threshold),
                timestep_error_V=max(abs(a["trace"][selected]-b["trace"][selected]) for a,b in zip(rows[::2],fine)))
    print("WAVEFORM",json.dumps(report))
    (OUT/"report.json").write_text(json.dumps(dict(**report,cases=results,traces=rows,times_s=TIMES)))


if __name__=="__main__":
    main()
