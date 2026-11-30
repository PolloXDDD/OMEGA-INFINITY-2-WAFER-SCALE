"""Bounded multilayer maze router for actual GT2N wafer geometry.

A* with lateral motion and individually placed official via stacks.
Only an experimental geometry check, not an industrial detailed router.
"""
import argparse
from collections import defaultdict
import heapq
import itertools
import json
from pathlib import Path
import re
import klayout.db as db
from gt2n_diamond_reference import read_technology
from gt2n_global_metal import specifications
from wafer_gt2n_placement import load_cells
from gt2n_stage2 import unit

ORIGIN=499980
SIZE=24
STEP_NM=7
MAX_EXPANSIONS=65000

def technology(pdk):
    mapping,vias=read_technology(pdk)
    text=(pdk/"techlib/gt2_tech.lef").read_text()
    rules={}
    for name,body in re.findall(r"(?ms)^LAYER ((?:M|V)\d+)\s*\n(.*?)^END \1\s*$",text):
        vals={}
        for key in ("WIDTH","SPACING","AREA"):
            m=re.search(r"\b"+key+r"\s+([\d.]+)",body)
            if m:vals[key]=float(m[1])
        rules[name]=vals
    return mapping,vias,rules

class Router:
    def __init__(self,pdk,gds):
        self.layout=db.Layout()
        self.layout.read(str(gds))
        self.top=self.layout.top_cell()
        if self.top.name!="GT2N_WAFER_WINDOW":raise ValueError("Expected bounded wafer window")
        self.mapping,self.vias,self.rules=technology(pdk)
        self.pitch=self.q(207)
        self.step=self.q(STEP_NM)
        self.limit=SIZE*self.pitch
        self.names=[f"M{i}" for i in range(1,11)]+[f"V{i}" for i in range(1,10)]
        self.original={}
        self.added={n:db.Region() for n in self.names}
        for n in self.names:
            idx=self.layout.layer(*self.mapping[n])
            self.original[n]=db.Region(self.top.shapes(idx)).merged()

    def q(self,n):return unit(self.layout,n)
    def point_region(self,n,x,y):
        pt=db.Point(x,y)
        reg=db.Region()
        for poly in self.original[n].each():
            if poly.inside(pt):reg.insert(poly)
        return reg

    def move(self,a,b):
        x,y,z=a;u,v,w=b
        if z!=w:
            if (x,y)!=(u,v) or abs(z-w)!=1:raise ValueError("Invalid via")
            return [(name,db.Box(x+self.q(l),y+self.q(d),x+self.q(r),y+self.q(t)))
                    for name,(l,d,r,t) in self.vias[f"V{min(z,w)}_0"]]
        name=f"M{z}"
        width=self.q(self.rules[name]["WIDTH"]*1000)
        h=width//2
        # Extend small steps to satisfy simple isolated-rectangle area rule.
        area=self.rules[name].get("AREA",0)/(self.layout.dbu**2)
        length=max(abs(u-x)+abs(v-y)+width,int(-(-area//width)))
        extra=length-(abs(u-x)+abs(v-y))
        a0=extra//2;a1=extra-a0
        if x!=u:
            box=db.Box(min(x,u)-a0,y-h,max(x,u)+a1,y+width-h)
        else:
            box=db.Box(x-h,min(y,v)-a0,x+width-h,max(y,v)+a1)
        return [(name,box)]

    def route(self,start,goal,margin_nm=250,max_expansions=MAX_EXPANSIONS):
        sx,sy,sz=start;gx,gy,gz=goal
        sn,gn=f"M{sz}",f"M{gz}"
        allowed_start=self.point_region(sn,sx,sy)
        allowed_goal=self.point_region(gn,gx,gy)
        if allowed_start.is_empty() or allowed_goal.is_empty():
            return None,dict(status="terminal_not_found",expanded=0)
        margin=self.q(margin_nm)
        xmin=max(self.q(80),min(sx,gx)-margin)
        ymin=max(self.q(80),min(sy,gy)-margin)
        xmax=min(self.limit-self.q(80),max(sx,gx)+margin)
        ymax=min(self.limit-self.q(80),max(sy,gy)+margin)
        window=db.Region(db.Box(xmin-self.q(100),ymin-self.q(100),
                                xmax+self.q(100),ymax+self.q(100)))
        obstacles={}
        for n in self.names:
            reg=self.original[n]
            if n==sn:reg=reg-allowed_start
            if n==gn:reg=reg-allowed_goal
            reg=(reg+self.added[n])&window
            obstacles[n]=reg.merged().sized(self.q(self.rules[n]["SPACING"]*1000))
        # All points on the intended M10 row in a small neighborhood of
        # the target coordinate are legitimate sample contact positions.
        goal_radius=self.q(70)
        def at_goal(a):
            x,y,z=a
            return z==gz and abs(x-gx)+abs(y-gy)<=goal_radius and any(
                poly.inside(db.Point(x,y)) for poly in allowed_goal.each())
        def heuristic(a):
            x,y,z=a
            return max(0,abs(x-gx)+abs(y-gy)-goal_radius)/self.step+abs(z-gz)*5
        cache={}
        def legal(a,b):
            key=(a,b) if a<=b else (b,a)
            if key in cache:return cache[key]
            result=True
            for name,rect in self.move(a,b):
                if (rect.left<0 or rect.bottom<0 or rect.right>self.limit or rect.top>self.limit
                        or not (db.Region(rect)&obstacles[name]).is_empty()):
                    result=False;break
            cache[key]=result
            return result
        serial=itertools.count()
        todo=[(heuristic(start),next(serial),0,start)]
        cost={start:0};prev={};expanded=0;end=None
        while todo and expanded<max_expansions:
            _,_,d,a=heapq.heappop(todo)
            if d!=cost.get(a):continue
            expanded+=1
            if at_goal(a):end=a;break
            x,y,z=a
            for dx,dy,dz in ((self.step,0,0),(-self.step,0,0),(0,self.step,0),(0,-self.step,0),(0,0,1),(0,0,-1)):
                b=(x+dx,y+dy,z+dz)
                if not (xmin<=b[0]<=xmax and ymin<=b[1]<=ymax and 1<=b[2]<=10):continue
                # Penalize nonpreferred direction but permit it in this experiment.
                penalty=5 if dz else 1 if (dx and z%2==0) or (dy and z%2==1) else 2
                nd=d+penalty
                if nd>=cost.get(b,float("inf")) or not legal(a,b):continue
                cost[b]=nd;prev[b]=a
                heapq.heappush(todo,(nd+heuristic(b),next(serial),nd,b))
        if end is None:
            return None,dict(status="budget_exhausted" if todo else "no_path_on_grid",expanded=expanded)
        states=[end]
        while states[-1]!=start:states.append(prev[states[-1]])
        states.reverse()
        regions={n:db.Region() for n in self.names}
        for a,b in zip(states,states[1:]):
            for n,rect in self.move(a,b):regions[n].insert(rect)
        # Independent checks on assembled geometry; each adjacent motion must
        # physically connect via the common metal pad or same-layer overlap.
        for n,reg in regions.items():
            if not (reg&obstacles[n]).is_empty():
                raise ValueError("Assembled route collision")
        if (regions[sn]&allowed_start).is_empty() or (regions[gn]&allowed_goal).is_empty():
            raise ValueError("Route missing terminal contact")
        vias=sum(a[2]!=b[2] for a,b in zip(states,states[1:]))
        planar=sum(abs(a[0]-b[0])+abs(a[1]-b[1]) for a,b in zip(states,states[1:]))
        # The route is modeled as a connected union of metal and via rectangles.
        # Actual extraction is performed after file readback below.
        return regions,dict(status="routed_geometry",expanded=expanded,via_moves=vias,
            lateral_nm=planar*self.layout.dbu*1000,
            via_locations=[[a[0],a[1],min(a[2],b[2])] for a,b in zip(states,states[1:]) if a[2]!=b[2]],
            states=states,start=start,goal=end)

    def commit(self,regions):
        for n,reg in regions.items():
            if reg.is_empty():continue
            self.added[n]+=reg
            self.top.shapes(self.layout.layer(*self.mapping[n])).insert(reg.merged())

    def restore(self,saved):
        self.added={n:r.dup() for n,r in saved.items()}

    def readback(self,path,results):
        self.layout.write(str(path))
        l=db.Layout();l.read(str(path));top=l.top_cell()
        for n,reg in self.added.items():
            if reg.is_empty():continue
            actual=db.Region(top.shapes(l.layer(*self.mapping[n])))
            if not (reg-actual).is_empty():raise ValueError("Missing written route polygon")
        # Verify route centerline and all via cuts in the written GDS.
        # This is geometry-only, not extraction of devices or all other nets.
        geometry={}
        for n in self.names:
            geometry[n]=db.Region(top.shapes(l.layer(*self.mapping[n])))
        verified=0
        for result in results:
            if result["status"]!="routed_geometry":continue
            states=[tuple(a) for a in result["states"]]
            for a,b in zip(states,states[1:]):
                for name,rect in self.move(a,b):
                    if not (db.Region(rect)-geometry[name]).is_empty():
                        raise ValueError("Written path discontinuity")
            verified+=1
        return verified

def run(pdk,gds,out):
    out.mkdir(parents=True,exist_ok=True)
    router=Router(pdk,gds);p=router.pitch
    lib=pdk/"gds/gt2_6t_std_cells_w13_svt.gds"
    l,_,_,ox,oy=load_cells(lib)
    oxnm=ox*l.dbu*1000;oynm=oy*l.dbu*1000
    results=[]
    for col,row in ((19,19),(20,19),(19,20),(20,20)):
        x=col*p+router.q(oxnm+21)
        y=row*p+router.q(oynm+72)
        g=(col*p+p//2,row*p+p//2,10)
        reg,report=router.route((x,y,1),g)
        report.update(kind="CMOS_A",site=[ORIGIN+col,ORIGIN+row])
        if reg is not None:router.commit(reg)
        results.append(report)
    # Try complete trunk pairs. Commit both or neither. Unlike stage 2,
    # the goal is explicitly the appropriate vertex neighborhood.
    trunks=[]
    for axis in ("H","V"):
        completed=False;attempts=[]
        for s in specifications():
            if s["axis"]!=axis:continue
            par=s["parity"];period=s["period"];first=s["first_pair"]
            for pair in range((ORIGIN+18)//2,(ORIGIN+24)//2):
                if pair<first or (pair-first)%period:continue
                along=2*pair+par-ORIGIN;other=20+par
                d=s["distance_sites"];layer=int(s["layer"][1:])
                shift=router.q(21)
                if axis=="H":
                    a=(along*p+p//2-shift,other*p+router.q(s["offset_nm"]),layer)
                    b=((along-d)*p+p//2+shift,a[1],layer)
                    ga=(along*p+p//2,other*p+p//2,10)
                    gb=((along-d)*p+p//2,other*p+p//2,10)
                else:
                    a=(other*p+router.q(s["offset_nm"]),along*p+p//2-shift,layer)
                    b=(a[0],(along-d)*p+p//2+shift,layer)
                    ga=(other*p+p//2,along*p+p//2,10)
                    gb=((other+1-2*par)*p+p//2,(along-d)*p+p//2,10)
                if any(not router.q(80)<=v<=router.limit-router.q(80) for pt in (a,b,ga,gb) for v in pt[:2]):continue
                if (router.point_region(s["layer"],*a[:2])&router.point_region(s["layer"],*b[:2])).is_empty():continue
                sa,ra=router.route(a,ga,margin_nm=220,max_expansions=25000)
                attempts.append(dict(first=ra["status"],expanded=ra["expanded"]))
                if sa is None:continue
                saved={n:r.dup() for n,r in router.added.items()}
                # Reserve first candidate while searching second; do not write
                # either to layout until both succeed.
                for n,reg in sa.items():router.added[n]+=reg
                sb,rb=router.route(b,gb,margin_nm=220,max_expansions=25000)
                router.restore(saved)
                attempts[-1].update(second=rb["status"],expanded_second=rb["expanded"])
                if sb is None:continue
                router.commit(sa);router.commit(sb)
                ra.update(kind=axis+"_endpoint_A");rb.update(kind=axis+"_endpoint_B")
                results.extend((ra,rb));completed=True;break
            if completed:break
            if len(attempts)>=4:break
        trunks.append(dict(axis=axis,both_ends_connected=completed,attempts=attempts))
    path=out/"stage3-routed-window.gds"
    verified=router.readback(path,results)
    report=dict(status="bounded_multilayer_geometry_experiment",window_origin=[ORIGIN,ORIGIN],
        step_nm=STEP_NM,cmOS_pins_attempted=4,
        cmos_pins_routed=sum(x["kind"]=="CMOS_A" and x["status"]=="routed_geometry" for x in results),
        trunks=trunks,verified_written_paths=verified,results=results,
        full_wafer_routed=False,signoff=False,
        caveat="A* uses discrete grid, local bounds, minimum width/area for wires and simple spacing. "
               "Default vias; no EOL, preferred track enforcement, self-spacing, device extraction, impedance or signoff. "
               "The existing M10 row is a shared local chain; a contact is not proof of independent edge topology.")
    (out/"stage3-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--pdk",type=Path,required=True)
    p.add_argument("--gds",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.pdk,a.gds,a.out)
