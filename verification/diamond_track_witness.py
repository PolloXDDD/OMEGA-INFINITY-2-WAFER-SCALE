"""Construct and replay named GT2N trunk assignments on a two-tier diamond coupon."""
import gzip
import heapq
import itertools
import json
import re
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from original_projection_search import tile
from omega_architecture import summary

W,H=50,100
COL,ROW=414,207  # nm per site
SHAPE=(5000,3,3)


def nm(value):
    n=Decimal(value)*1000
    assert n==int(n)
    return int(n)


def layers(lef):
    found=[]
    for name,body in re.findall(r"(?ms)^LAYER (M\d+|RDL)\s*\n(.*?)^END \1\s*$",lef):
        def field(k):
            m=re.search(r"(?m)^\s*"+k+r"\s+([\d.]+)\s*;",body)
            return nm(m[1]) if m else None
        axis=0 if "DIRECTION HORIZONTAL" in body else 1
        pitch,width,gap,offset=(field(k) for k in ("PITCH","WIDTH","SPACING","OFFSET"))
        if None in (pitch,width,gap) or width+gap>pitch:
            continue
        found.append((axis,name,pitch,width,gap,offset or 0))
    return found


def demands(pool, flip_z=False):
    groups=defaultdict(list)
    order=tile(W,H,"snake")
    def position(v):
        x,y,z,s=v
        t,i=divmod(x,2500)
        sub=s^(z%2) if flip_z else s
        u,b=order[(2*i+sub) if t==0 else -1-(2*i+sub)]
        return t,y*W+u,z*H+b
    edges=vertical=0
    for x,y,z in itertools.product(*(range(d) for d in SHAPE)):
        t,ux,uy=position((x,y,z,0))
        for direction,(a,b,c) in enumerate(((x,y,z),(x-1,y,z),(x,y-1,z),(x,y,z-1))):
            if min(a,b,c)<0:
                continue
            edges+=1
            t2,vx,vy=position((a,b,c,1))
            if t!=t2:
                assert (ux,uy)==(vx,vy)
                vertical+=1
                continue
            edge=((x*3+y)*3+z)*4+direction
            if ux!=vx:
                groups[t,0,uy//pool].append((min(ux,vx)*COL,max(ux,vx)*COL,edge))
            if uy!=vy:
                groups[t,1,vx//pool].append((min(uy,vy)*ROW,max(uy,vy)*ROW,edge))
    assert edges==summary(SHAPE)["edges"] and vertical==9
    return groups,edges,vertical


def allocate(pool,stack,out,flip_z=False):
    groups,edges,mivs=demands(pool,flip_z)
    assigned=missing=0
    index={name:(pitch,width,gap,offset) for _,name,pitch,width,gap,offset in stack}
    with gzip.open(out,"wt") as writer:
        for (tier,axis,band),intervals in sorted(groups.items()):
            unit=(ROW,COL)[axis]
            hi=min((band+1)*pool,(3*H,3*W)[axis])*unit
            lo=band*pool*unit
            avail=[]
            for direction,name,pitch,width,gap,offset in stack:
                if direction!=axis:
                    continue
                first=(lo-offset+pitch-1)//pitch
                for k in range(first,(hi-1-offset)//pitch+1):
                    heapq.heappush(avail,(-1,name,offset+k*pitch))
            for start,end,edge in sorted(intervals):
                if not avail or avail[0][0]>start:
                    missing+=1
                    continue
                _,name,track=heapq.heappop(avail)
                pitch,width,gap,offset=index[name]
                # Square ends extend width/2 at each end. Keep the scalar
                # spacing as well as width when reusing a collinear track.
                heapq.heappush(avail,(end+width+gap,name,track))
                writer.write(json.dumps([edge,tier,axis,name,track,start,end])+"\n")
                assigned+=1
    # Replay the file independently against logical intervals and LEF pitch/gap.
    by_track=defaultdict(list)
    identity=set()
    expected={(t,a,e):(s,f,b) for (t,a,b),items in groups.items() for s,f,e in items}
    with gzip.open(out,"rt") as reader:
        for line in reader:
            edge,t,a,name,coord,s,e=json.loads(line)
            key=(t,a,edge)
            assert key not in identity and key in expected
            identity.add(key)
            start,end,band=expected[key]
            assert (s,e)==(start,end) and coord//(pool*(ROW,COL)[a])==band
            pitch,width,gap,offset=index[name]
            assert (coord-offset)%pitch==0
            by_track[t,name,coord].append((s,e))
    for (_,name,_),spans in by_track.items():
        spans.sort()
        _,width,gap,_=index[name]
        assert all(right+width+gap<=left for (_,right),(left,_) in zip(spans,spans[1:]))
    assert assigned==len(identity) and assigned+missing==len(expected)
    return dict(pool=pool,vertices=90000,edges=edges,intertier=mivs,requested_segments=len(expected),
                placed=assigned,unplaced=missing,complete_trunk_witness=not missing)


if __name__=="__main__":
    stack=layers(Path("pdk/techlib/gt2_tech.lef").read_text())
    folder=Path("runs/track-witness")
    folder.mkdir(parents=True,exist_ok=True)
    rows=[allocate(p,stack,folder/f"z-parity-{p}.jsonl.gz",True) for p in (4,8)]
    (folder/"report.json").write_text(json.dumps(rows,indent=2))
    print(json.dumps(rows))
