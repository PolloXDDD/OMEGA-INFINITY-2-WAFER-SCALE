"""Per-row and per-column interval routing audit on the original folded graph."""
from collections import defaultdict
import itertools
import heapq
import json
import math
from pathlib import Path
import re

from original_projection_search import tile


def track_budget(band_um, direction, lef):
    # Integer nm, guaranteed track-center count for arbitrary grid phase.
    nm = round(1000*band_um)
    budgets = []
    for _,body in re.findall(r"(?ms)^LAYER (M\d+|RDL)\s*\n(.*?)^END \1\s*$",lef):
        if re.search(r"DIRECTION\s+"+direction,body):
            pitch = float(re.search(r"PITCH\s+([\d.]+)",body)[1])
            budgets.append(nm//round(1000*pitch))
    return sum(budgets)


def color(intervals):
    # Left-edge coloring for closed intervals, including conflicting end sites.
    ends=[]
    for lo,hi in sorted(intervals):
        if ends and ends[0]<lo:
            heapq.heapreplace(ends,hi)
        else:
            heapq.heappush(ends,hi)
    return len(ends)


def channel_intervals(w,h,curve,rule,parity):
    order=tile(w,h,curve)
    if parity:
        order.reverse()
    channels=[defaultdict(list),defaultdict(list)]
    for y in range(3):
        for z in range(3):
            for x in range(w*h//2):
                u,v=order[2*x:2*x+2]
                routes=[(v,0,0),(v,-1,0),(v,0,-1)]
                if x:
                    routes.append((order[2*x-1],0,0))
                for b,dy,dz in routes:
                    if not 0<=y+dy<3 or not 0<=z+dz<3:
                        continue
                    ux,uy=w*y+u[0],h*z+u[1]
                    vx,vy=w*(y+dy)+b[0],h*(z+dz)+b[1]
                    horizontal_first = rule=="HV" or (rule=="alternate" and x%2==0)
                    if ux!=vx:
                        channels[0][uy if horizontal_first else vy].append(tuple(sorted((ux,vx))))
                    if uy!=vy:
                        channels[1][vx if horizontal_first else ux].append(tuple(sorted((uy,vy))))
    # All possible local overlaps occur in three consecutive tiles:
    # each branch stays inside one tile or crosses one adjoining seam.
    return channels


def local_demand(w,h,curve,rule,parity):
    rows_by_axis=channel_intervals(w,h,curve,rule,parity)
    return [max(map(color,rows.values())) for rows in rows_by_axis]


def main():
    data=json.loads(Path("runs/original-projection.json").read_text())
    lef=Path("pdk/techlib/gt2_tech.lef").read_text()
    results=[]
    for candidate in data["results"]:
        if not candidate["cut_capacity_pass"]:
            continue
        w,h=candidate["tile"]
        caps=[track_budget(20.7/h,"HORIZONTAL",lef),track_budget(20.7/w,"VERTICAL",lef)]
        for rule in ("HV","VH","alternate"):
            sides=[local_demand(w,h,candidate["curve"],rule,p) for p in (0,1)]
            demand=list(map(max,zip(*sides)))
            results.append(dict(tiers=candidate["tiers"],tile=[w,h],curve=candidate["curve"],
                                rule=rule,tracks_HV=demand,available_HV=caps,
                                peak=max(d/c for d,c in zip(demand,caps))))
    for tiers in (2,4):
        print(json.dumps(min((r for r in results if r["tiers"]==tiers),key=lambda r:r["peak"])))
    print("Channel candidates",len(results))
    # Pool adjacent parallel lanes. Permit short access jogs within each band.
    # Check every starting phase across three tiles, including seam-straddling bands.
    w,h=50,100
    pools=[]
    for size in (2,4,8):
        demand=[0,0]
        for parity in (0,1):
            pair=channel_intervals(w,h,"snake","HV",parity)
            for axis,lines in enumerate(pair):
                for start in range(3*(h,w)[axis]-size+1):
                    intervals=itertools.chain.from_iterable(lines.get(i,()) for i in range(start,start+size))
                    demand[axis]=max(demand[axis],color(intervals))
        cap=[track_budget(size*20.7/h,"HORIZONTAL",lef),track_budget(size*20.7/w,"VERTICAL",lef)]
        row=dict(pool=size,demand=demand,capacity=cap,pass_both=all(x<=y for x,y in zip(demand,cap)),
                 max_access_jog_um=[size*20.7/h,size*20.7/w])
        pools.append(row)
        print("Pooled strips",json.dumps(row))
    Path("runs/pooled-strips.json").write_text(json.dumps(pools,indent=2))
    # Change the layer stack for this experiment. Skip the previously rejected
    # single-tier/reference-stack target; search additional 24 nm signal layers.
    extras=[]
    for tiers,w,h in ((1,100,100),(2,50,100),(4,50,50)):
        depths=set(range(min(2,tiers)))
        cap=[track_budget(20.7/h,"HORIZONTAL",lef),track_budget(20.7/w,"VERTICAL",lef)]
        gain=[round(20700/h)//24,round(20700/w)//24]
        for kind in ("snake","morton","hilbert","bisect"):
            for rule in ("HV","VH","alternate"):
                demands=list(map(max,zip(*(local_demand(w,h,kind,rule,p) for p in depths))))
                extra=[max(0,math.ceil((d-c)/g)) for d,c,g in zip(demands,cap,gain)]
                extras.append(dict(tiers=tiers,tile=[w,h],curve=kind,rule=rule,demand=demands,
                    base_guaranteed_tracks=cap,extra_signal_layers_HV=extra,
                    added_layer_pitch_nm=24,increment_per_layer=gain))
        best=min((c for c in extras if c["tiers"]==tiers),
                 key=lambda c:(sum(c["extra_signal_layers_HV"]),sum(c["demand"])))
        print("Enhanced stack",json.dumps(best))
    Path("runs/enhanced-stack.json").write_text(json.dumps(extras,indent=2))
    Path("runs/channel-report.json").write_text(json.dumps(results,indent=2))


if __name__=="__main__":
    main()
