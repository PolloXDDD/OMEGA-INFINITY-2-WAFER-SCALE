"""Aspect-ratio sweep of one-trillion-vertex diamond slabs, NOT physical routing."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from omega_architecture import TARGET, summary

SIDE=1_000_000
PITCH_UM=.207
SIZES=(100,40,20,10,8,4,2)
RECOMMENDED=20


def dimensions(m):
    if m<2 or m%2 or SIDE%m:
        raise ValueError("Macro side must be even and divide the wafer site count")
    return m*m//2,SIDE//m,SIDE//m


def local(x,s,m):
    h,r=divmod(x,m//2)
    # Reverse sublattice order on odd rows as well as primitive cell order.
    # Every internal chain edge has distance exactly one site.
    return 2*(m//2-1-r if h%2 else r)+(s^(h%2)),h


def project(node,m=RECOMMENDED):
    x,y,z,s=node
    u,v=local(x,s,m)
    return m*y+u,m*z+v


def inverse(col,row,m=RECOMMENDED):
    y,u=divmod(col,m)
    z,h=divmod(row,m)
    r,s=divmod(u,2)
    return h*(m//2)+(m//2-1-r if h%2 else r),y,z,s^(h%2)


def neighbors(node,m=RECOMMENDED):
    x,y,z,s=node
    a,b,c=dimensions(m)
    if s==0:
        return [(u,v,w,1) for u,v,w in ((x,y,z),(x-1,y,z),(x,y-1,z),(x,y,z-1))
                if 0<=u<a and 0<=v<b and 0<=w<c]
    return [(u,v,w,0) for u,v,w in ((x,y,z),(x+1,y,z),(x,y+1,z),(x,y,z+1))
            if 0<=u<a and 0<=v<b and 0<=w<c]


def histogram(m):
    a,n,_=dimensions(m)
    h=Counter()
    for x in range(a):
        u,v=local(x,0,m)
        p,q=local(x,1,m)
        h[abs(u-p)+abs(v-q)]+=n*n
        if x:
            p0,q0=local(x-1,1,m)
            h[abs(u-p0)+abs(v-q0)]+=n*n
        h[abs(m+u-p)]+=n*(n-1)
        h[m+abs(u-p)]+=n*(n-1)
    assert sum(h.values())==summary(dimensions(m))["edges"]
    return h


def cut_profile(axis,block,m):
    a,n,_=dimensions(m)
    diff=[0]*(m+1)
    start=block*m
    def add(u,v,count):
        lo=max(min(u,v)+1,start)
        hi=min(max(u,v),start+m-1)
        if lo<=hi:
            diff[lo-start]+=count
            diff[hi-start+1]-=count
    for x in range(a):
        u=local(x,0,m)[axis]
        v=local(x,1,m)[axis]
        add(start+u,start+v,n)
        if x:
            add(start+u,start+local(x-1,1,m)[axis],n)
        add(start+u,start+v,n-1)
        if block:
            add(start+u,start-m+v,n)
        if block<n-1:
            add(start+m+u,start+v,n)
    total=0;out=[]
    for d in diff[:-1]:
        total+=d;out.append(total)
    return out


def capacities(pdk):
    lef=(pdk/"techlib/gt2_tech.lef").read_text()
    result={"HORIZONTAL":0,"VERTICAL":0}
    for name,body in re.findall(r"(?ms)^LAYER (M\d+|RDL)\s*\n(.*?)^END \1\s*$",lef):
        p=float(re.search(r"PITCH\s+([\d.]+)",body)[1])
        direction=re.search(r"DIRECTION\s+(\w+)",body)[1]
        result[direction]+=int(207000/p)+1
    if min(result.values())<=0:
        raise ValueError("No usable track estimates")
    return result


def measure(m,cap):
    shape=dimensions(m)
    a,n,_=shape
    h=histogram(m)
    edges=sum(h.values())
    wire=sum(d*v for d,v in h.items())*PITCH_UM
    peak=[max(max(cut_profile(i,b,m)) for b in (0,1,n-1)) for i in (0,1)]
    ratios=[peak[0]/cap["HORIZONTAL"],peak[1]/cap["VERTICAL"]]
    return dict(macro_side=m,shape=shape,vertices=2*a*n*n,gates=2*a*n*n-1,
                edges=edges,edge_count_decrease=summary(TARGET)["edges"]-edges,
                histogram=dict(sorted(h.items())),mean_um=wire/edges,max_um=max(h)*PITCH_UM,
                peak_cut_edges=peak,idealized_cut_utilization=ratios,
                utilization_if_half_tracks_reserved=[2*r for r in ratios],
                total_wire_ratio=wire/(207000*sum(cap.values())),
                source_site=project((a//2,n//2,n//2,0),m),routed=False)


def analyze(pdk):
    cap=capacities(pdk)
    candidates=[measure(m,cap) for m in SIZES]
    # Largest tested slab retaining at least 50% theoretical directional capacity.
    feasible=[x for x in candidates if max(x["idealized_cut_utilization"])<=.5]
    selected=max(feasible,key=lambda x:x["macro_side"]) if feasible else None
    return dict(status="alternative_graph_aspect_ratio_experiment",capacity=cap,
                original_shape=TARGET,original_edges=summary(TARGET)["edges"],
                candidate_family=candidates,selected=selected,
                same_vertex_count=True,same_graph=False,routed=False,signoff=False,
                caveat="Exact endpoint distances and cut demand, idealized pitch capacity only. "
                       "Changing dimensions changes the graph and edge count. No proof of routing, "
                       "impedance matching or global optimality. Original design unchanged.")


def main():
    p=argparse.ArgumentParser();p.add_argument("--pdk",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    report=analyze(a.pdk)
    (a.out/"slab-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    selected=report["selected"]
    if selected is None:
        raise RuntimeError("No candidate meets idealized target")
    # Physical placement only: same library, new unique AIN vacancy.
    from wafer_gt2n_placement import build,audit
    lib=a.pdk/"gds/gt2_6t_std_cells_w13_svt.gds"
    path=a.out/"OMEGA2_GT2N_SLAB_PLACEMENT_NOT_ROUTED.oas"
    src=tuple(selected["source_site"])
    build(lib,path,a.out/"preview.gds",src)
    placement=audit(path,src)
    placement["projection"]="diamond_slab_experimental"
    placement["graph_shape"]=selected["shape"]
    placement["graph_edges"]=selected["edges"]
    (a.out/"placement-audit.json").write_text(json.dumps(placement,indent=2)+"\n")

if __name__=="__main__":main()
