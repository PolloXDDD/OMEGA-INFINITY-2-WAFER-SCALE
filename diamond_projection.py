"""Exact separable metrics for a folded diamond-grid projection."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from omega_architecture import TARGET, summary

PITCH_UM = .207
SIDE = 1_000_000
FOLD = 50
MACRO = 100
N = 10000


def local(x,s):
    h,r=divmod(x,FOLD)
    return 2*(FOLD-1-r if h%2 else r)+s,h


def project(node):
    x,y,z,s=node
    u,v=local(x,s)
    return MACRO*y+u,MACRO*z+v


def inverse(col,row):
    y,u=divmod(col,MACRO)
    z,h=divmod(row,MACRO)
    r,s=divmod(u,2)
    return h*FOLD+(FOLD-1-r if h%2 else r),y,z,s


def old_histogram():
    a,b,c=TARGET
    h=Counter({1:a*b*c+(a-1)*b*c,2:a*(b-1)*c})
    for z in range(1,c):
        t=(z%100+50)%100
        u=((z-1)%100+50)%100
        h[abs((t-u)*10000-1)+(10000 if z%100==0 else 0)]+=a*b
    return h


def folded_histogram(f, axes, w, height, snake):
    dims=TARGET
    u,v=axes
    assert w*height==dims[f] and 2*w*dims[u]==height*dims[v]==SIDE
    def point(t,s):
        q,r=divmod(t,w)
        return 2*(w-1-r if snake and q%2 else r)+s,q
    h=Counter()
    for t in range(dims[f]):
        a=point(t,0)
        h[1]+=dims[u]*dims[v]
        if t:
            b=point(t-1,1)
            h[abs(a[0]-b[0])+abs(a[1]-b[1])]+=dims[u]*dims[v]
        h[2*w-1]+=(dims[u]-1)*dims[v]
        h[height+1]+=dims[u]*(dims[v]-1)
    return h


def cut_profile(axis,m):
    # Exact number of A-B edge intervals crossing each cut within one macro.
    # All interior macros are translations; only first/last require separate cases.
    diff=[0]*(MACRO+1)
    start=m*MACRO
    def add(a,b,n):
        lo=max(min(a,b)+1,start)
        hi=min(max(a,b),start+MACRO-1)
        if lo<=hi:
            diff[lo-start]+=n
            diff[hi-start+1]-=n
    for x in range(TARGET[0]):
        a=local(x,0)[axis]
        b=local(x,1)[axis]
        add(start+a,start+b,N)  # same primitive cell
        if x:
            add(start+a,start+local(x-1,1)[axis],N)
        add(start+a,start+b,N-1)  # other un-folded dimension
        if m:
            add(start+a,start-MACRO+b,N)
        if m<N-1:
            add(start+MACRO+a,start+b,N)
    result=[];running=0
    for d in diff[:-1]:
        running+=d;result.append(running)
    return result


def metrics(hist):
    n=sum(hist.values())
    assert n==summary(TARGET)["edges"]
    distance=sum(k*v for k,v in hist.items())
    return dict(histogram_sites=dict(sorted(hist.items())),edges=n,
                mean_um=distance/n*PITCH_UM,max_um=max(hist)*PITCH_UM,
                total_minimum_wire_um=distance*PITCH_UM)


def analyze(pdk):
    old=metrics(old_histogram())
    options=[]
    for f in range(3):
        a=[i for i in range(3) if i!=f]
        for axes in (a,a[::-1]):
            u,v=axes
            w=SIDE//(2*TARGET[u]);h=SIDE//TARGET[v]
            for snake in (False,True):
                hist=folded_histogram(f,axes,w,h,snake)
                options.append(dict(fold_axis=f,axes=axes,width=w,height=h,
                                    snake=snake,**metrics(hist)))
    options.sort(key=lambda x:(x["mean_um"],x["max_um"]))
    chosen=metrics(folded_histogram(0,[1,2],50,100,True))
    profiles={name:{str(m):cut_profile(i,m) for m in (0,1,N-1)}
              for i,name in enumerate(("x","y"))}
    peaks={name:max(max(v) for v in data.values()) for name,data in profiles.items()}
    lef=(pdk/"techlib/gt2_tech.lef").read_text()
    capacities={"HORIZONTAL":0,"VERTICAL":0}
    for name,body in re.findall(r"(?ms)^LAYER (M\d+|RDL)\s*\n(.*?)^END \1\s*$",lef):
        pitch=float(re.search(r"PITCH\s+([\d.]+)",body)[1])
        direction=re.search(r"DIRECTION\s+(\w+)",body)[1]
        # Generous capacity using pitch, full side, and no blockage.
        capacities[direction]+=int(207000/pitch)+1
    total_capacity_um=207000*sum(capacities.values())
    return dict(status="projection_only",target=summary(TARGET),old=old,new=chosen,
                candidates=options,cut_profiles=profiles,peak_cut_edges=peaks,
                frontside_track_capacity=capacities,
                directional_oversubscription={"x":peaks["x"]/capacities["HORIZONTAL"],
                                             "y":peaks["y"]/capacities["VERTICAL"]},
                total_idealized_track_length_um=total_capacity_um,
                total_wire_lower_bound_ratio=chosen["total_minimum_wire_um"]/total_capacity_um,
                source_site=project(summary(TARGET)["source"]),
                max_improvement=old["max_um"]/chosen["max_um"],
                mean_improvement=old["mean_um"]/chosen["mean_um"],
                routed=False,signoff=False,
                caveat="Cut counts are exact for distinct graph edges; pitch estimates assume preferred-direction independent tracks and no via/digital/power blockage. No proof of global optimality.")


def main():
    p=argparse.ArgumentParser();p.add_argument("--pdk",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    report=analyze(a.pdk)
    (a.out/"projection-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("cut_profiles","candidates")},indent=2))

if __name__=="__main__":main()
