"""Full-wafer routing feasibility and bounded verification; never flatten the wafer."""
import argparse,json,math,re
from pathlib import Path
from gt2n_diamond_reference import design
from wafer_gt2n_placement import SOURCE
from omega_architecture import TARGET,summary

def analyze(pdk):
    lef=(pdk/"techlib/gt2_tech.lef").read_text()
    itf=(pdk/"nxtgrd/GT2.itf").read_text()
    layers={}
    for name,body in re.findall(r"(?ms)^LAYER (M\d+|RDL)\s*\n(.*?)^END \1\s*$",lef):
        p=float(re.search(r"PITCH\s+([\d.]+)",body)[1])
        layers[name]=dict(pitch_um=p,tracks=math.ceil(207000/p))
    # At cut col=250000, each logical z-row has one ordinary crossing
    # (physical tile 24/25) and one wrap crossing (99/0).
    # Each transition carries a*b distinct z-neighbor edges.
    crossing_transitions=0
    for z in range(1,TARGET[2]):
        p=((z-1)%100+50)%100
        q=(z%100+50)%100
        crossing_transitions+=int((p<25)!=(q<25))
    edges=crossing_transitions*TARGET[0]*TARGET[1]
    tracks=sum(v["tracks"] for v in layers.values())
    # A generous idealized track model: every frontside routing layer is
    # horizontal across the full cut; no vias, power, digital or blockage costs.
    # It is not a theorem for arbitrary placements, nor an ICV DRC result.
    plan=design(pdk)
    nodes={tuple(x["vertex"]):x["id"] for x in plan["graph"]["gates"]}
    origins={x["id"]:x["origin"] for x in plan["instances"]}
    src=tuple(plan["graph"]["source"])
    # Source position is from its unique label; all other vertices use A access.
    pos={n:(origins[g][0]+21,origins[g][1]+72) for n,g in nodes.items()}
    pos[src]=tuple(next(x["point"] for x in plan["labels"] if x["net"]=="AIN"))
    rs={m[1]:float(m[2]) for m in re.finditer(r"(?m)^CONDUCTOR\s+(\w+)\s+\{[^}]*?RPSQ=([\d.]+)",itf)}
    rv={m[1]:float(m[2]) for m in re.finditer(r"(?m)^VIA\s+(\w+)\s+\{[^}]*?RPV=([\d.]+)",itf)}
    paths=[]
    for e in plan["edge_routes"]:
        a,b=map(tuple,e["endpoints"]); x,y=pos[a];u,v=pos[b];t=e["M4_y_nm"]
        l3=abs(t-y)+abs(t-v);l4=abs(u-x)
        paths.append(dict(endpoints=[a,b],M3_nm=l3,M4_nm=l4,length_nm=l3+l4,
             resistance_ohm=rs["M3"]*l3/14+rs["M4"]*l4/21+2*rv["V3"]))
    lo=min(x["length_nm"] for x in paths);hi=max(x["length_nm"] for x in paths)
    return dict(target=summary(TARGET),projection_cut_col=250000,
        crossing_z_transitions=crossing_transitions,distinct_edges_at_cut=edges,
        idealized_frontside_tracks=tracks,oversubscription=edges/tracks,layers=layers,
        scope="Track-pitch estimate for current projection, independent paths, not a universal impossibility proof",
        length_min_nm=lo,length_max_nm=hi,
        resistance_min_ohm=min(x["resistance_ohm"] for x in paths),
        resistance_max_ohm=max(x["resistance_ohm"] for x in paths),
        paths=paths,matching=False,pex=False,
        icv_drc="NOT_RUN: commercial tool and license required",
        icv_lvs="NOT_RUN: commercial tool and complete independent circuit netlist required",
        foundry_signoff=False)

def main():
    p=argparse.ArgumentParser();p.add_argument("--pdk",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    report=analyze(a.pdk)
    (a.out/"routing-feasibility.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("paths","layers")},indent=2))

if __name__=="__main__":main()
