"""Stage-15 seam capacity and updated nominal resistance diagnostic.

Read the accepted wafer. Measure hypothetical independent straight-track
capacity in sampled strips, ignoring off-strip congestion and vias.
This is not detailed routing, a global upper bound, or foundry signoff.
"""
import argparse,json,re,math
from pathlib import Path
from collections import Counter
import klayout.db as db
import gt2n_periodic_router as s9
import gt2n_adaptive_router as s10
import gt2n_asymmetric_router as s15
import gt2n_local_drc as local
from gt2n_diamond_reference import read_technology
from verification.wafer_field_audit import checked,family_layers
from verification.seam_geometry import strip
from verification.branch_resistance import tables,ledger,weighted_quantile

def track_rules(pdk):
    raw=(pdk/"nxtgrd/GT2.itf").read_text()
    rule={}
    for m in re.finditer(r"(?m)^CONDUCTOR\s+(M\d+)\s+\{([^}]*)\}",raw):
        fields=dict(re.findall(r"(\w+)=([\d.]+)",m[2]))
        rule[m[1]]=(float(fields["WMIN"])*1000,float(fields["SMIN"])*1000)
    assert all(f"M{i}" in rule for i in range(1,14))
    return rule

def free_tracks(length,width,gap,intervals):
    # Padded projections of existing shapes. Keep gap from both
    # artificial window ends so adjacent windows cannot double-count.
    blocked=[(0,gap),(length-gap,length)]
    blocked.extend((max(0,a-gap),min(length,b+gap)) for a,b in intervals)
    merged=[]
    for a,b in sorted(blocked):
        if b<=a:continue
        if merged and a<=merged[-1][1]:merged[-1][1]=max(b,merged[-1][1])
        else:merged.append([a,b])
    spaces=[];x=0
    for a,b in merged:
        if a>x:spaces.append(a-x)
        x=max(x,b)
    if x<length:spaces.append(length-x)
    n=sum(max(0,math.floor((d+gap+1e-9)/(width+gap))) for d in spaces)
    return dict(independent_tracks=n,largest_gap_nm=max(spaces,default=0),unblocked_nm=sum(spaces))

def layer_capacity(l,t,mp,rules,axis,box):
    nm=l.dbu*1000
    length=(box.height() if axis=="H" else box.width())*nm
    result={}
    for i in range(1,14):
        n=f"M{i}";idx=l.find_layer(*mp[n])
        reg=db.Region() if idx is None else (db.Region(t.begin_shapes_rec_overlapping(idx,box))&db.Region(box)).merged()
        intervals=[]
        for p in reg.each():
            b=p.bbox()
            intervals.append(((b.bottom-box.bottom)*nm,(b.top-box.bottom)*nm) if axis=="H" else
                             ((b.left-box.left)*nm,(b.right-box.left)*nm))
        width,gap=rules[n]
        preferred=(i%2==0 if axis=="H" else i%2==1)
        result[n]=dict(preferred=preferred,width_nm=width,spacing_nm=gap,
                       occupied_polygons=len(intervals),**free_tracks(length,width,gap,intervals))
    return result

def seam_samples(l,t,mp,rules,keys):
    samples=[]
    # Six macro-column phases (cell sequence modulo 3 and route parity
    # modulo 2), two macro-row phases. Away from wafer boundaries/source.
    for axis in ("H","V"):
        phases=((b,z) for b in range(120,126) for z in range(120,122)) if axis=="H" else (
                (b,z) for b in range(120,122) for z in range(120,126))
        for b,z in phases:
            logical=Counter(n for k,n in keys.items() if k[0]==axis and
                    (k[3] if axis=="H" else k[4])==(b-1)%2)
            needed=400-sum(logical.values());assert needed>=0
            layers=layer_capacity(l,t,mp,rules,axis,strip(l,axis,b,z))
            active=sum(x["independent_tracks"] for n,x in layers.items() if x["preferred"] and n not in ("M10","M11","M12","M13"))
            all_preferred=sum(x["independent_tracks"] for x in layers.values() if x["preferred"])
            upper=sum(x["independent_tracks"] for n,x in layers.items() if x["preferred"] and n in ("M10","M11","M12","M13"))
            samples.append(dict(axis=axis,boundary=b,transverse_macro=z,missing_logical_branches=needed,
                existing_logical_by_layer=dict(logical),free_preferred_M1_M9=active,
                free_preferred_M10_M13=upper,free_preferred_M1_M13=all_preferred,
                deficit_if_all_missing_cross_in_this_window=max(0,needed-all_preferred),layers=layers))
    return samples

def resistance_update(pdk,old,prior,asym):
    rs,w,rv=tables(pdk);entries=ledger(old,prior,rs,w,rv)
    bx,by=local.NX//20,local.NY//20
    for k,l,s,anchor in asym:
        assert l==3
        sa,sb=s15.decode(s)
        # A is in the upper macro; its displacement increases trunk
        # length, while B displacement decreases it.
        lengths=((3,abs(20*local.PY+sa-sb)),(3,abs(sa)+abs(sb)),(2,local.PX))
        wires=[dict(layer=f"M{i}",length_nm=d,width_nm=w[f"M{i}"],
                    resistance_ohm=rs[f"M{i}"]*d/w[f"M{i}"]) for i,d in lengths if d]
        r=sum(x["resistance_ohm"] for x in wires)+6*rv["V2"]
        entries.append(dict(label="stage15_asymmetric_V",key=k,multiplicity=s9.count(k,bx,by),
                            wires=wires,vias={"V2":6},nominal_ohm=r))
    n=sum(x["multiplicity"] for x in entries)
    hi=max(x["nominal_ohm"] for x in entries)
    lo=min(x["nominal_ohm"] for x in entries)
    for x in entries:
        x["ideal_extra_ohm"]=hi-x["nominal_ohm"]
        x["equivalent_extra_M2_nm"]=x["ideal_extra_ohm"]*w["M2"]/rs["M2"]
    total_nm=sum(x["multiplicity"]*x["equivalent_extra_M2_nm"] for x in entries)
    area=total_nm*w["M2"]/1e12
    wafer_area=local.NX*local.PX*local.NY*local.PY/1e12
    return dict(scope="Isolated nominal DC centerline estimates; not PEX",
        represented_edges=n,route_classes=len(entries),min_ohm=lo,max_ohm=hi,max_min_ratio=hi/lo,
        weighted_mean_ohm=sum(x["multiplicity"]*x["nominal_ohm"] for x in entries)/n,
        weighted_quantiles_ohm={str(q):weighted_quantile(entries,q) for q in (.1,.5,.9,.99)},
        series_only_added_conductor_area_mm2=area,series_only_equivalent_M2_length_m=total_nm/1e9,
        series_only_area_ratio=area/wafer_area,entries=entries,pex=False,impedance_matched=False)

def main():
    p=argparse.ArgumentParser()
    for n in ("pdk","stage8","stage10","stage15","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    v8,_=checked(a.stage8,"stage8-audit.json","OMEGA2_GT2N_STAGE8_NOT_SIGNOFF.oas")
    v10,_=checked(a.stage10,"stage10-audit.json","OMEGA2_GT2N_STAGE10_ADAPTIVE_NOT_SIGNOFF.oas")
    v15,path=checked(a.stage15,"stage15-audit.json","OMEGA2_GT2N_STAGE15_ASYMMETRIC_NOT_SIGNOFF.oas")
    old=[tuple(f) for f in v8["accepted"]]
    prior=s10.unpack(v10["accepted_families"]);asym=s10.unpack(v15["accepted_families"])
    keys=family_layers(old,prior+asym)
    bx,by=local.NX//20,local.NY//20
    total=399*bx*by+sum(s9.count(k,bx,by) for k in keys)
    assert total==v15["wafer"]["materialized_edges"]
    l=db.Layout();l.read(str(path));t=l.top_cell();assert t.name==s15.TOP
    mp,_=read_technology(a.pdk)
    samples=seam_samples(l,t,mp,track_rules(a.pdk),keys)
    resistance=resistance_update(a.pdk,old,prior,asym)
    assert resistance["represented_edges"]==total
    summary={}
    for axis in ("H","V"):
        a0=[x for x in samples if x["axis"]==axis]
        summary[axis]={k:[min(x[k] for x in a0),max(x[k] for x in a0)] for k in
            ("missing_logical_branches","free_preferred_M1_M9","free_preferred_M10_M13",
             "free_preferred_M1_M13","deficit_if_all_missing_cross_in_this_window")}
    result=dict(scope="Sampled strip independent-track capacity with nominal ITF width/space; not a full router",
        input_sha256=s9.sha(path),materialized_edges=total,missing_edges=v15["wafer"]["missing_edges"],
        sample_count=len(samples),summary=summary,samples=samples,
        layout_modified=False,off_strip_access_verified=False,official_signoff=False,production_ready=False)
    (a.out/"capacity.json").write_text(json.dumps(result,indent=2)+"\n")
    (a.out/"resistance-stage15.json").write_text(json.dumps(resistance,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="samples"},indent=2),flush=True)
    print(json.dumps({k:v for k,v in resistance.items() if k!="entries"},indent=2),flush=True)
if __name__=="__main__":main()
