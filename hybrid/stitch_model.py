"""Research-only two-field overlap coupon and exact seam inventory.

No lithography simulation, mask assignment, or foundry tolerance claim.
"""
import argparse,json
from collections import Counter
from pathlib import Path
import klayout.db as db
import gt2n_local_drc as local
import gt2n_connected_wafer as prev
import gt2n_dense_wafer as dense
import gt2n_low_metal_expansion as low

def ledger(field,accepted):
    families=dense.families()+low.families(accepted)
    data=[]
    for s in field["seams"]:
        axis=s["axis"];p=s["parity"]
        counts=Counter()
        counts["M4" if axis=="H" else "M5"]=10 if axis=="H" else len(prev.V_COLUMNS[p])
        for f in families:
            if f["axis"]==axis and f["phase"] in (None,p):
                counts[f"M{f['layer']}"]+=1
        transverse=local.NY//20 if axis=="H" else local.NX//20
        physical={n:v*transverse for n,v in counts.items()}
        assert sum(physical.values())==s["materialized_branches"]
        data.append(dict(**s,trunk_family_layers=physical))
    return data

def coupon(out):
    # 0.5 nm database grid, nominal widths from the pinned GT2N ITF.
    # Two rectangles model the overlapping images of one crossing wire.
    # Overlap and errors are hypothetical, not scanner specifications.
    widths={"M2":12,"M4":21,"M5":21,"M7":38}
    overlaps=(20,40,80)
    shifts=(0,1,2,4,8,12,20,40,80)
    result=[]
    l=db.Layout();l.dbu=.0005;t=l.create_cell("RESEARCH_STITCH_COUPON_NOT_MASKS")
    q=lambda n:round(n*2)
    left=l.layer(900,0);right=l.layer(901,0);joint=l.layer(902,0)
    i=0
    for n,w in widths.items():
        for overlap in overlaps:
            for transverse in shifts:
                for longitudinal in shifts:
                    a=db.Box(-400,-q(w)//2,q(overlap)//2,q(w)//2)
                    b=db.Box(-q(overlap)//2+q(longitudinal),-q(w)//2+q(transverse),
                             400+q(longitudinal),q(w)//2+q(transverse))
                    intersection=db.Region(a)&db.Region(b)
                    connected=intersection.area()>0
                    width=max(0,w-transverse)
                    length=max(0,overlap-longitudinal)
                    assert connected==(width>0 and length>0)
                    result.append(dict(layer=n,nominal_width_nm=w,overlap_nm=overlap,
                        transverse_shift_nm=transverse,longitudinal_shift_nm=longitudinal,
                        overlap_width_nm=width,overlap_length_nm=length,
                        connected=connected,retains_nominal_width=connected and width>=w))
                    # Include a compact representative set of actual polygons.
                    if longitudinal==4 and transverse in (0,2,8,20):
                        tr=db.Trans((i%8)*1200,(i//8)*300);i+=1
                        t.shapes(left).insert(a.transformed(tr));t.shapes(right).insert(b.transformed(tr))
                        intersection.transform(tr);t.shapes(joint).insert(intersection)
    path=out/"ABSTRACT_STITCH_COUPON_NOT_MASKS.gds";l.write(str(path))
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument("--fields",type=Path,required=True)
    p.add_argument("--audit",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    fields=json.loads(a.fields.read_text());stage=json.loads(a.audit.read_text())
    seams=ledger(fields,stage["accepted_groups"]);cases=coupon(a.out)
    result=dict(scope="geometric overlap sensitivity, not manufacturing rules",
        field_count=fields["field_count"],seams=seams,scenarios=len(cases),
        geometrically_connected=sum(c["connected"] for c in cases),
        retain_nominal_width=sum(c["retains_nominal_width"] for c in cases),
        cases=cases,actual_mask_partition=False,foundry_overlay_spec=None,
        stitching_qualified=False,production_ready=False)
    (a.out/"stitch-audit.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("seams","cases")},indent=2))
if __name__=="__main__":main()
