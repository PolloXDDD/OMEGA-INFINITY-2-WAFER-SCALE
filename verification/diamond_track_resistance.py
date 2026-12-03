"""Optimize bounded assigned trunks with GT2 ITF sheet and via resistances."""
from collections import Counter, defaultdict
import gzip
import heapq
import json
import math
from pathlib import Path
import re
import statistics

from diamond_track_witness import demands,layers,ROW,COL,W,H

OUT=Path("runs/track-resistance")
POOL=8


def main():
    tech=Path("pdk/nxtgrd/GT2.itf").read_text()
    sheet={n:float(v) for n,v in re.findall(r"(?m)^CONDUCTOR (M\d+|RDL) \{[^}]*RPSQ=([\d.]+)",tech)}
    vias={int(i):float(v) for i,v in re.findall(r"(?m)^VIA V(\d+) \{[^}]*RPV=([\d.]+)",tech)}
    stack=layers(Path("pdk/techlib/gt2_tech.lef").read_text())
    groups,edges,mivs=demands(POOL,flip_z=True)
    total_parts=Counter(e for intervals in groups.values() for _,_,e in intervals)
    level={name:14 if name=="RDL" else int(name[1:]) for _,name,*_ in stack}
    width={name:w for _,name,_,w,_,_ in stack}
    height={n:sum(vias[i] for i in range(l)) for n,l in level.items()}
    OUT.mkdir(parents=True,exist_ok=True)
    summaries=[]
    for target in (None,500,1000,2000):
        name="original" if target is None else str(target)
        outfile=OUT/f"{name}.jsonl.gz"
        absent=0
        with gzip.open(outfile,"wt") as writer:
            for (tier,axis,band),intervals in sorted(groups.items()):
                unit=(ROW,COL)[axis]
                lo=band*POOL*unit
                hi=min((band+1)*POOL,(3*H,3*W)[axis])*unit
                queues={}
                for d,n,pitch,w,gap,off in stack:
                    if d!=axis:
                        continue
                    tracks=[(-1,off+i*pitch) for i in range((lo-off+pitch-1)//pitch,(hi-1-off)//pitch+1)]
                    if tracks:
                        queues[n]=(tracks,w+gap)
                for start,end,e in sorted(intervals):
                    options=[]
                    for n,(q,_) in queues.items():
                        when,coord=q[0]
                        if when<=start:
                            estimate=sheet[n]*(end-start)/width[n]+2*height[n]/total_parts[e]
                            cost=when if target is None else abs(estimate-target/total_parts[e])
                            options.append((cost,n,coord))
                    if not options:
                        absent+=1
                        continue
                    _,n,coord=min(options)
                    q,space=queues[n]
                    heapq.heapreplace(q,(end+space,coord))
                    writer.write(json.dumps([e,tier,axis,n,coord,start,end])+"\n")
        # Rebuild edges and replay every track. Exclude incomplete designs from ranking.
        per_edge=defaultdict(list)
        used=defaultdict(list)
        expected={(t,a,e):(s,f,b) for (t,a,b),items in groups.items() for s,f,e in items}
        geometry={n:(d,p,w,g,o) for d,n,p,w,g,o in stack}
        with gzip.open(outfile,"rt") as reader:
            for line in reader:
                e,t,a,n,c,s,f=json.loads(line)
                es,ef,band=expected.pop((t,a,e))
                d,p,w,g,offset=geometry[n]
                assert (s,f)==(es,ef) and a==d and (c-offset)%p==0 and c//(POOL*(ROW,COL)[a])==band
                used[t,n,c].append((s,f))
                per_edge[e].append((n,f-s))
        assert len(expected)==absent
        for (_,n,_),v in used.items():
            v.sort()
            _,_,w,g,_=geometry[n]
            assert all(b+w+g<=c for (_,b),(c,_) in zip(v,v[1:]))
        row=dict(target_ohm=target,unplaced=absent)
        if not absent:
            vals=[]
            nv=0
            for segs in per_edge.values():
                top=max((n for n,_ in segs),key=level.get)
                nv+=2*level[top]
                vals.append(sum(sheet[n]*length/width[n] for n,length in segs)+2*height[top])
            assert len(vals)==edges-mivs
            row.update(modeled_edges=len(vals),excluded_MIV_edges=mivs,std_ohm=statistics.pstdev(vals),
                       mean_ohm=statistics.mean(vals),min_ohm=min(vals),max_ohm=max(vals),
                       ideal_via_count=nv)
        summaries.append(row)
        print("RESISTANCE",json.dumps(row))
    (OUT/"summary.json").write_text(json.dumps(summaries,indent=2))


if __name__=="__main__":
    main()
