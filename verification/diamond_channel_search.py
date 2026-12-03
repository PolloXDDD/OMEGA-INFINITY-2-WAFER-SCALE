"""Per-row and per-column interval routing audit on the original folded graph."""
from collections import defaultdict
import heapq
import json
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


def local_demand(w,h,curve,rule,parity):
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
    return [max(map(color,rows.values())) for rows in channels]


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
    Path("runs/channel-report.json").write_text(json.dumps(results,indent=2))


if __name__=="__main__":
    main()
