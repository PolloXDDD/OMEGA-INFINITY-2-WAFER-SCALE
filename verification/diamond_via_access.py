"""Screen default via towers against frozen trunks in the zero-bend coupon."""
import bisect
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import random
import re

from diamond_track_witness import layers, COL, ROW
from original_projection_search import tile

ORDER=tile(50,100,"snake")


def nodes(e):
    index,d=divmod(e,4)
    index,z=divmod(index,3)
    x,y=divmod(index,3)
    return (x,y,z,0),(x-int(d==1),y-int(d==2),z-int(d==3),1)


def position(v):
    x,y,z,s=v
    t,i=divmod(x,2500)
    k=2*i+(s^(z%2))
    u,w=ORDER[k if not t else -1-k]
    return ((y*50+u)*COL,(z*100+w)*ROW)


def main():
    lef=Path("pdk/techlib/gt2_tech.lef").read_text()
    stack={n:(a,w) for a,n,_,w,_,_ in layers(lef)}
    pads={}
    for i,body in re.findall(r"(?ms)^VIA V(\d+)_0 DEFAULT\s*\n(.*?)^END V\d+_0",lef):
        pads[int(i)]=[(n,tuple(round(float(z)*2000) for z in vals.split()))
                      for n,vals in re.findall(r"LAYER (M\d+|RDL)\s*;\s*RECT\s+([-\d.\s]+)\s*;",body)]
        assert len(pads[int(i)])==2
    towers={k:[p for j in range(k) for p in pads[j]] for k in range(1,15)}
    rows=defaultdict(list)
    candidates=[]
    with gzip.open("input/z-parity-8.jsonl.gz","rt") as reader:
        for line in reader:
            e,t,a,n,c,s,f=json.loads(line)
            width=stack[n][1]
            rows[t,n,c].append((2*s-width,2*f+width,e))
            if n!="M0":
                candidates.append((e,t,a,n,c,s,f))
    coords=defaultdict(list)
    starts={}
    for (t,n,c),spans in rows.items():
        spans.sort()
        coords[t,n].append(c)
        starts[t,n,c]=[s for s,_,_ in spans]
    for values in coords.values():
        values.sort()
    def clear(edge,t,top,x,y,vertex):
        # Doubled nm coordinates preserve half-nanometer LEF enclosures.
        for n,(l,b,r,u) in towers[top]:
            axis,width=stack[n]
            left,bottom,right,upper=2*x+l,2*y+b,2*x+r,2*y+u
            along=(left,right) if axis==0 else (bottom,upper)
            cross=(bottom,upper) if axis==0 else (left,right)
            values=coords[t,n]
            lo=bisect.bisect_left(values,(cross[0]-width)/2)
            hi=bisect.bisect_right(values,(cross[1]+width)/2)
            for c in values[lo:hi]:
                spans=rows[t,n,c]
                k=bisect.bisect_right(starts[t,n,c],along[1])-1
                while k>=0 and spans[k][1]>=along[0]:
                    other=spans[k][2]
                    if other!=edge and vertex not in nodes(other):
                        return False
                    k-=1
        return True
    rng=random.Random(1729)
    counts=Counter()
    examples=[]
    for e,t,a,n,c,s,f in rng.sample(candidates,min(2048,len(candidates))):
        level=14 if n=="RDL" else int(n[1:])
        ends=sorted(nodes(e),key=lambda v:position(v)[a])
        for start,sign,v in ((s,1,ends[0]),(f,-1,ends[1])):
            assert position(v)[a]==start
            for offset in (0,24,48,96,192,384,768):
                if offset>f-s:
                    continue
                along=start+sign*offset
                x,y=(along,c) if a==0 else (c,along)
                if clear(e,t,level,x,y,v):
                    counts["clear_at_end" if not offset else "rescued_by_shift"]+=1
                    break
            else:
                counts["blocked"]+=1
                if len(examples)<16:
                    examples.append(dict(edge=e,vertex=v,metal=n))
    result=dict(counts=counts,blocked_examples=examples,seed=1729)
    print("ACCESS",json.dumps(result))
    Path("via-screen.json").write_text(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
