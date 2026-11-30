#!/usr/bin/env python3
"""Routed, bounded GT2N diamond reference; experimental, not foundry sign-off."""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from omega_architecture import example, summary, TARGET
from wafer_gt2n_placement import load_cells, NAMES

TOP="OMEGA2_GT2N_DIAMOND_REFERENCE"
KINDS=dict(zip(("NOT","NAND2","NOR2"),NAMES))


def read_technology(pdk):
    tech=(pdk/"techlib/gt2_tech.lef").read_text()
    mapping={}
    for line in (pdk/"techlib/gt2_techfile.layermap").read_text().splitlines():
        f=line.split()
        if len(f)==4 and f[1]=="drawing":
            mapping[f[0]]=(int(f[2]),int(f[3]))
    vias={}
    for m in re.finditer(r"(?ms)^VIA\s+(\S+)\s+DEFAULT\s*\n(.*?)^END\s+\1\s*$",tech):
        layer=None;rects=[]
        for line in m[2].splitlines():
            f=line.split()
            if not f:continue
            if f[0]=="LAYER":layer=f[1]
            if f[0]=="RECT":
                rects.append((layer,[round(float(v)*1000,6) for v in f[1:5]]))
        vias[m[1]]=rects
    return mapping,vias


def design(pdk):
    mapping,vias=read_technology(pdk)
    graph=example((2,2,2))
    nodes=list(graph["nodes"])
    src=tuple(graph["source"])
    nodes.remove(src);nodes.insert(10,src)
    origins={n:(1000*(i%4)+160*(i//4),1000*(i//4)) for i,n in enumerate(nodes)}
    shapes=[];instances=[];labels=[];edge_routes=[]
    def rect(layer,net,b,draw=True):
        if layer not in mapping:raise ValueError("Unknown GT2N layer "+layer)
        x,y,u,v=b
        if not (x<u and y<v):raise ValueError("Invalid rectangle")
        shapes.append(dict(layer=layer,net=net,box=list(b),draw=draw))
    def via(name,net,x,y):
        if name not in vias:raise ValueError("Missing official default via "+name)
        for layer,(a,b,c,d) in vias[name]:
            rect(layer,net,(x+a,y+b,x+c,y+d))
    def wire(layer,net,a,b,width):
        x,y=a;u,v=b
        if x!=u and y!=v:raise ValueError("Non-Manhattan route")
        h=width/2
        rect(layer,net,(min(x,u)-h,min(y,v)-h,max(x,u)+h,max(y,v)+h))
    def label(layer,net,x,y):
        labels.append(dict(layer=layer,net=net,point=[x,y]))
    # The LEF signal pin rectangles are independently included in connectivity
    # audit but not drawn again: the imported GDS already contains the cells.
    pins={};vertex_pin={src:(origins[src][0]+21,origins[src][1]+72)}
    analog_incident=defaultdict(list)
    outputs={};inputs={}
    for gate in graph["gates"]:
        node=gate["vertex"];x,y=origins[node]
        kind=gate["kind"];gid=gate["id"]
        instances.append(dict(cell=KINDS[kind],id=gid,origin=[x,y]))
        width=84 if kind=="NOT" else 126
        for pin,u,net in [("A",21,"AIN"),("Y",63,gate["output"])]+(
                [] if kind=="NOT" else [("B",105,gate["other_pin"])]):
            pins[gid,pin]=(x+u,y+72)
            rect("M1",net,(x+u-7,y+15,x+u+7,y+129),False)
        vertex_pin[node]=pins[gid,"A"]
        outputs[gate["output"]]=pins[gid,"Y"]
        if kind!="NOT":inputs[gate["other_pin"]]=pins[gid,"B"]
        for net,yy,xx in [("VSS",y,x+21),("VDD",y+144,x+63)]:
            rect("BPR",net,(x,yy-16,x+width,yy+16),False)
            via("BV0_0",net,xx,yy)
            lane=y-200 if net=="VSS" else y+344
            wire("BM1",net,(xx,yy),(xx,lane),56)
            via("BV1_0",net,xx,lane)
    def access(net,pt):
        x,y=pt;via("V1_0",net,x,y);via("V2_0",net,x,y)
    for node,pt in vertex_pin.items():
        if node!=src:access("AIN",pt)
    for i,(a,b) in enumerate(graph["links"]):
        y=4200+i*84;ax=vertex_pin[a][0];bx=vertex_pin[b][0]
        wire("M4","AIN",(ax,y),(bx,y),21)
        via("V3_0","AIN",ax,y);via("V3_0","AIN",bx,y)
        analog_incident[a].append(y);analog_incident[b].append(y)
        edge_routes.append(dict(endpoints=[a,b],M4_y_nm=y))
    for node,(x,y) in vertex_pin.items():
        lanes=analog_incident[node]
        if not lanes:raise ValueError("Disconnected diamond vertex")
        wire("M3","AIN",(x,min([y]+lanes)),(x,max([y]+lanes)),14)
    label("M3","AIN",*vertex_pin[src])
    # Fixed illustrative gate chain (not programmable Circuit-SAT).
    for i,(net,b) in enumerate(inputs.items()):
        y=-500-i*84
        access(net,b)
        a=outputs.get(net)
        if a is None:
            a=(-1000,y);label("M4",net,*a)
        else:
            access(net,a)
            wire("M3",net,a,(a[0],y),14)
            via("V3_0",net,a[0],y)
        wire("M3",net,b,(b[0],y),14)
        via("V3_0",net,b[0],y)
        wire("M4",net,(a[0],y),(b[0],y),21)
    label("M1",graph["sample_output"],*outputs[graph["sample_output"]])
    # Backside power distribution: horizontal BM2 rails and separate BM3 trunks.
    # Frontside AIN has no connection to either power supply.
    for net,tx in [("VSS",-500),("VDD",4100)]:
        lanes=[]
        for row in range(4):
            nodes_row=[n for n,(x,y) in origins.items() if y==row*1000 and n!=src]
            contacts=[origins[n][0]+(21 if net=="VSS" else 63) for n in nodes_row]
            y=row*1000+(-200 if net=="VSS" else 344)
            lanes.append(y)
            x=max(contacts) if net=="VSS" else min(contacts)
            wire("BM2",net,(x,y),(tx,y),56)
            via("BV2_0",net,tx,y)
        wire("BM3",net,(tx,min(lanes)),(tx,max(lanes)),360)
        label("BM3",net,tx,lanes[0])
    return dict(graph=graph,instances=instances,shapes=shapes,labels=labels,
                edge_routes=edge_routes,units="nm",pdk="GT2N",
                mapping=mapping,qualified=False)


def audit_geometry(plan):
    # Model connectivity using geometric overlap, not intended net tags.
    # LEF pin rectangles stand in for cell ports; no transistor extraction.
    shapes=plan["shapes"];n=len(shapes);parent=list(range(n))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b:parent[b]=a
    def touch(a,b):
        x,y,u,v=a["box"];xx,yy,uu,vv=b["box"]
        return max(x,xx)<=min(u,uu) and max(y,yy)<=min(v,vv)
    cross={"V1":{"M1","M2"},"V2":{"M2","M3"},"V3":{"M3","M4"},
           "BV0":{"BPR","BM1"},"BV1":{"BM1","BM2"},"BV2":{"BM2","BM3"}}
    by=defaultdict(list)
    for i,a in enumerate(shapes):by[a["layer"]].append(i)
    for layer,indices in by.items():
        for pos,i in enumerate(indices):
            for j in indices[pos+1:]:
                if touch(shapes[i],shapes[j]):union(i,j)
        for adjacent in cross.get(layer,()):
            for i in indices:
                for j in by[adjacent]:
                    if touch(shapes[i],shapes[j]):union(i,j)
    components=defaultdict(set);nets=defaultdict(set)
    for i,a in enumerate(shapes):
        root=find(i);components[root].add(a["net"]);nets[a["net"]].add(root)
    shorts=[sorted(v) for v in components.values() if len(v)>1]
    opens={k:len(v) for k,v in nets.items() if len(v)>1}
    if shorts or opens:raise ValueError(f"Geometry audit: shorts={shorts}, opens={opens}")
    graph=plan["graph"]
    intended={tuple(sorted((tuple(a),tuple(b)))) for a,b in graph["links"]}
    actual={tuple(sorted((tuple(a),tuple(b)))) for a,b in
            (x["endpoints"] for x in plan["edge_routes"])}
    if actual!=intended:raise ValueError("Diamond edge intent mismatch")
    return dict(vertices=graph["vertices"],gates=len(graph["gates"]),
                intended_diamond_edges=len(actual),conductive_components=len(components),
                geometry_short_count=len(shorts),geometry_open_count=len(opens),
                source_net="AIN",power_nets=["VDD","VSS"],
                scope="added rectangles plus LEF ports; not DRC/LVS/PEX",
                equal_path_lengths=False,full_wafer_routed=False,qualified=False)


def export(plan,pdk,out):
    import klayout.db as db
    lib=pdk/"gds/gt2_6t_std_cells_w13_svt.gds"
    dst,cells,_,_,_=load_cells(lib)
    refs={c.name:c for c in cells}
    top=dst.create_cell(TOP)
    def q(nm):
        v=round(nm/(1000*dst.dbu))
        if abs(v*1000*dst.dbu-nm)>1e-7:
            raise ValueError(f"Off database grid: {nm} nm")
        return v
    for i in plan["instances"]:
        x,y=map(q,i["origin"])
        top.insert(db.CellInstArray(refs[i["cell"]].cell_index(),db.Trans(x,y)))
    for s in plan["shapes"]:
        if s["draw"]:
            layer=dst.layer(*plan["mapping"][s["layer"]])
            top.shapes(layer).insert(db.Box(*map(q,s["box"])))
    for s in plan["labels"]:
        l=plan["mapping"][s["layer"]][0]
        x,y=map(q,s["point"])
        top.shapes(dst.layer(l,20)).insert(db.Text(s["net"],db.Trans(x,y)))
    for ext in ("gds","oas"):
        dst.write(str(out/(TOP+"."+ext)))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdk",type=Path,required=True)
    p.add_argument("--out",type=Path,default=Path("runs/gt2n-diamond"))
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    plan=design(a.pdk)
    (a.out/"routing-plan.json").write_text(json.dumps(plan,indent=2)+"\n")
    report=audit_geometry(plan)
    (a.out/"geometry-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    (a.out/"full-wafer-target.json").write_text(json.dumps(summary(TARGET),indent=2)+"\n")
    export(plan,a.pdk,a.out)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
