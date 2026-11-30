"""OMEGA hybrid kit: audit verified wafer artifact and plan nominal fields.

The output is a research field manifest, not lithography mask data.
No flattening of the trillion-site layout, no cross-PDK merging.
"""
import argparse,hashlib,json
from pathlib import Path
import klayout.db as db
import gt2n_local_drc as local
import gt2n_dense_wafer as dense
import gt2n_connected_wafer as prev
import gt2n_low_metal_expansion as low

ROOT=Path(__file__).resolve().parent.parent
LOCK=json.loads((ROOT/"hybrid/lock.json").read_text())

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def partition(n,step):
    return [(i,min(n,i+step)) for i in range(0,n,step)]
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--artifact",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    report=json.loads((a.artifact/"stage7-audit.json").read_text())
    if not report["deployment_allowed"]:raise ValueError("Stage7 gate not passed")
    path=a.artifact/"OMEGA2_GT2N_LOW_METAL_EXPANSION_NOT_SIGNOFF.oas"
    if sha(path)!=report["wafer"]["sha256"]:raise ValueError("Artifact hash mismatch")
    fs=low.families(report["accepted_groups"])
    audit=low.audit_full(path,fs)
    for k in ("materialized_edges","missing_edges","added_edges","sha256"):
        if audit[k]!=report["wafer"][k]:raise ValueError("Audit disagreement "+k)
    l=db.Layout();l.read(str(path));top=l.top_cell()
    if top.name!=low.TOP:raise ValueError("Wrong top")
    bx,by=local.NX//20,local.NY//20
    px,py=local.PX*20/1000,local.PY*20/1000
    x=partition(bx,LOCK["field_plan"]["macro_columns"])
    y=partition(by,LOCK["field_plan"]["macro_rows"])
    fields=[]
    for j,(v,w) in enumerate(y):
        for i,(s,t) in enumerate(x):
            fields.append(dict(id=f"F{i:02d}_{j:02d}",macro_bbox=[s,v,t,w],
                nominal_bbox_um=[s*px,v*py,t*px,w*py],sites=(t-s)*(w-v)*400))
            assert (t-s)*px<=LOCK["field_plan"]["max_width_um"]
            assert (w-v)*py<=LOCK["field_plan"]["max_height_um"]
    assert sum(f["sites"] for f in fields)==local.NX*local.NY
    # Every field cut coincides with a macro seam; the stage-5/6/7
    # logical branch ledger therefore gives exact seam crossing counts.
    new=dense.families()+fs
    seams=[]
    for axis,parts,nother in (("H",x,by),("V",y,bx)):
        for lo,hi in parts[:-1]:
            seam=hi-1
            base=10 if axis=="H" else len(prev.V_COLUMNS[seam%2])
            count=base+sum(f["axis"]==axis and f["phase"] in (None,seam%2) for f in new)
            seams.append(dict(axis=axis,macro_boundary=hi,parity=seam%2,
                intended_branches=200*nother,materialized_branches=count*nother,
                missing_branches=(200-count)*nother))
    result=dict(scope="nominal research partition, not exposure masks",source_sha256=sha(path),
        original_oasis_extent_um=[top.bbox().width()*l.dbu,top.bbox().height()*l.dbu],
        field_count=len(fields),fields=fields,seams=seams,
        total_intended_cross_field_branches=sum(s["intended_branches"] for s in seams),
        total_materialized_cross_field_branches=sum(s["materialized_branches"] for s in seams),
        total_missing_cross_field_branches=sum(s["missing_branches"] for s in seams),
        routing=audit,reticle_alignment_rules_verified=False,stitching_qualified=False,
        complete_diamond=False,production_mask_ready=False,
        reason="No foundry-authorized GT2N process or exposure/stitching specification. Nominal partition only.")
    (a.out/"field-plan.json").write_text(json.dumps(result,indent=2)+"\n")
    # Separate abstract OASIS for field outlines; never confuse it with mask layers.
    model=db.Layout();model.dbu=.001;t=model.create_cell("ABSTRACT_FIELD_PLAN_ONLY")
    layer=model.layer(900,0)
    for f in fields:
        t.shapes(layer).insert(db.Box(*[round(v/model.dbu) for v in f["nominal_bbox_um"]]))
    model.write(str(a.out/"ABSTRACT_FIELD_PLAN_ONLY.oas"))
    print(json.dumps({k:v for k,v in result.items() if k not in ("fields","seams")},indent=2))
if __name__=="__main__":main()
