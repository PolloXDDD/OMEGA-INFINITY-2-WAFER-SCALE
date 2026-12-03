"""Exact repeated-tile metrics for topology-preserving monolithic placements."""
import collections
import itertools
import json
import math
from pathlib import Path

from diamond_slab import capacities
from omega_architecture import TARGET, example, summary


def hilbert(i, side):
    x = y = 0
    s = 1
    while s < side:
        rx = (i // 2) & 1
        ry = (i ^ rx) & 1
        if not ry:
            if rx:
                x, y = s-1-x, s-1-y
            x, y = y, x
        x, y = x+s*rx, y+s*ry
        i //= 4
        s *= 2
    return x, y


def tile(w, h, kind):
    if kind == "bisect":
        def split(x,y,a,b):
            if a*b == 1:
                yield x,y
            elif a >= b:
                yield from split(x,y,a//2,b)
                yield from split(x+a//2,y,a-a//2,b)
            else:
                yield from split(x,y,a,b//2)
                yield from split(x,y+b//2,a,b-b//2)
        cells = list(split(0,0,w,h))
    elif kind == "snake":
        cells = [(i if j%2==0 else w-1-i,j) for j in range(h) for i in range(w)]
    else:
        side = 1 << (max(w,h)-1).bit_length()
        if kind == "hilbert":
            cells = [hilbert(i,side) for i in range(side*side)]
            cells = [(x,y) for x,y in cells if x<w and y<h]
        elif kind == "morton":
            def spread(n):
                return sum(((n>>i)&1)<<(2*i) for i in range(side.bit_length()))
            cells = sorted(itertools.product(range(w),range(h)),key=lambda p:spread(p[0])+2*spread(p[1]))
        else:
            raise ValueError(kind)
    assert len(cells)==len(set(cells))==w*h
    return cells


def score(shape, tiers, w, h, kind, caps):
    a,n,m = shape
    depth = a//tiers
    assert a == depth*tiers and w*h == 2*depth
    order = tile(w,h,kind)
    pitch = (207000/(w*n),207000/(h*m))
    hist = collections.Counter()
    peak = [0,0]
    for parity in range(min(tiers,2)):
        loc = order[::-1] if parity else order
        copies = (tiers+1-parity)//2
        # Each family is anchored at an A primitive cell. dy,dz are
        # neighboring macro displacements and define open-boundary multiplicity.
        families = collections.Counter()
        for x in range(depth):
            u,v = loc[2*x:2*x+2]
            for dy,dz in ((0,0),(-1,0),(0,-1)):
                families[u,v,dy,dz] += 1
            if x:
                families[u,loc[2*x-1],0,0] += 1
        for (u,v,dy,dz),freq in families.items():
            dx = abs(u[0]-v[0]-w*dy)
            dv = abs(u[1]-v[1]-h*dz)
            hist[dx,dv,0] += freq*(n+dy)*(m+dz)*copies
        for axis,(width,blocks,other) in enumerate(((w,n,m),(h,m,n))):
            for block in {0,blocks//2,blocks-1}:
                diff = [0]*(width+1)
                for (u,v,dy,dz),freq in families.items():
                    shift, across = (dy,dz) if axis==0 else (dz,dy)
                    for origin in range(max(0,block-1),min(blocks,block+2)):
                        if not 0<=origin+shift<blocks:
                            continue
                        x0 = (origin-block)*width+u[axis]
                        x1 = (origin-block+shift)*width+v[axis]
                        lo,hi = max(0,min(x0,x1)+1), min(width-1,max(x0,x1))
                        if lo<=hi:
                            weight = freq*(other+across)
                            diff[lo] += weight
                            diff[hi+1] -= weight
                peak[axis] = max(peak[axis],max(itertools.accumulate(diff[:-1])))
    # Reversing alternate tier orders vertically aligns each predecessor-x pair.
    hist[0,0,1] += (tiers-1)*n*m
    edges = sum(hist.values())
    assert edges == summary(shape)["edges"]
    def average(fn):
        return sum(count*fn(x,y,t) for (x,y,t),count in hist.items())/edges
    def length(x,y,t):
        return x*pitch[0]+y*pitch[1]
    mean = average(length)
    # Normalized series-R sensitivity: one ohm per um, one ohm per
    # bend transition, MIV series resistance swept independently.
    def spread(miv):
        def resistance(x,y,t):
            return length(x,y,t)+int(x*y>0)+t*miv
        mu = average(resistance)
        return math.sqrt(average(lambda x,y,t:(resistance(x,y,t)-mu)**2))
    return dict(tiers=tiers,tile=[w,h],curve=kind,edges=edges,
                vertices=2*a*n*m,gates=2*a*n*m-1,peak_cut_HV=peak,
                utilization=max(p/c for p,c in zip(peak,caps)),
                mean_planar_um=mean, max_planar_um=max(length(*key) for key in hist),
                bend_and_intertier_via_lower_bound=round(average(lambda x,y,t:int(x*y>0)+t)*edges),
                intertier_edges=(tiers-1)*n*m, normalized_R_sigma=[spread(v) for v in (1,10)],
                cut_capacity_pass=all(p<=c for p,c in zip(peak,caps)))


def validate():
    shape=(6,3,4)
    for kind in ("hilbert","morton","bisect","snake"):
        data=example(shape)
        order=tile(2,3,kind)
        def project(vertex):
            x,y,z,s=vertex
            tier,i=divmod(x,3)
            u,v=order[2*i+s if tier==0 else 5-(2*i+s)]
            return 2*y+u,3*z+v,tier
        points={project(v) for v in data["nodes"]}
        assert len(points)==data["vertices"]
        pairs=[(project(u),project(v)) for u,v in data["links"]]
        result=score(shape,2,2,3,kind,[100,100])
        for axis in (0,1):
            count=max(sum(u[2]==v[2]==t and min(u[axis],v[axis])<k<=max(u[axis],v[axis])
                          for u,v in pairs) for t in (0,1) for k in range((6,12)[axis]))
            assert count==result["peak_cut_HV"][axis]
        assert sum(u[2]!=v[2] for u,v in pairs)==result["intertier_edges"]
        assert all(u[:2]==v[:2] for u,v in pairs if u[2]!=v[2])


def main():
    validate()
    cap=capacities(Path("pdk"))
    caps=[cap["HORIZONTAL"],cap["VERTICAL"]]
    results=[]
    for tiers in (2,4):
        area=10000//tiers
        for w in range(1,101):
            if area%w or area//w>100:
                continue
            h=area//w
            for kind in ("hilbert","morton","bisect","snake"):
                results.append(score(TARGET,tiers,w,h,kind,caps))
    def objectives(row):
        return (row["tiers"],row["utilization"],row["mean_planar_um"],
                row["bend_and_intertier_via_lower_bound"],*row["normalized_R_sigma"])
    front=[r for r in results if not any(all(x<=y for x,y in zip(objectives(s),objectives(r)))
           and objectives(s)!=objectives(r) for s in results)]
    report=dict(capacity_per_tier=caps, results=results,pareto=front)
    path=Path("runs/original-projection.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report,indent=2))
    for t in (2,4):
        best=min((r for r in results if r["tiers"]==t),key=objectives)
        print(json.dumps(best))
    print("Candidates",len(results),"Pareto",len(front))


if __name__=="__main__":
    main()
