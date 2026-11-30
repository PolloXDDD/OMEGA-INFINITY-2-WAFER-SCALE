"""Exact periodic branch ledger and DC estimate, not extracted impedance."""
import argparse,json,re
from pathlib import Path
from collections import Counter
NX,NY=800000,1250000
BX,BY=NX//20,NY//20
PX,PY=.252,.144

def branch_ledger():
    # Each of 200 primitive A/B pairs has one y and one z seam edge.
    # Seam parity is enough to describe stage 5 and stage 6 candidates.
    import gt2n_dense_wafer as dense
    import gt2n_connected_wafer as prev
    ledger=[]
    for axis in ("H","V"):
        for phase in (0,1):
            for row in range(20):
                for k in range(10):
                    a=2*k+row%2;b=2*k+1-row%2
                    base=(axis=="H" and row in prev.H_ROWS and k==0) or (
                        axis=="V" and row==1 and a in prev.V_COLUMNS[phase])
                    proposals=[f["name"] for f in dense.families() if
                        f["axis"]==axis and f["row"]==row and f["a"]==a and
                        f["phase"] in (phase,None)]
                    if len(proposals)>1 or (base and proposals):raise ValueError("duplicate family")
                    n=(BX//2 if phase==0 else (BX-1)//2)*BY if axis=="H" else (
                        BY//2 if phase==0 else (BY-1)//2)*BX
                    # Number of seam indices 0..size-2 with a given parity.
                    n=(((BX-2-phase)//2+1)*BY if axis=="H" else
                       ((BY-2-phase)//2+1)*BX)
                    ledger.append(dict(axis=axis,seam_parity=phase,row=row,a_col=a,b_col=b,
                        multiplicity=n,status="stage5" if base else "stage6_candidate" if proposals else "unrouted",
                        family=proposals[0] if proposals else None))
    counts=Counter()
    for f in ledger:counts[f["status"]]+=f["multiplicity"]
    expected=200*((BX-1)*BY+BX*(BY-1))
    assert len(ledger)==800 and sum(counts.values())==expected
    assert counts["stage5"]==34999215000
    return ledger,dict(counts)

def dc_estimates(pdk):
    raw=(pdk/"nxtgrd/GT2.itf").read_text()
    rs={m[1]:float(m[2]) for m in re.finditer(r"(?m)^CONDUCTOR\s+(\w+)\s+\{[^}]*?RPSQ=([\d.]+)",raw)}
    rv={m[1]:float(m[2]) for m in re.finditer(r"(?m)^VIA\s+(\w+)\s+\{[^}]*?RPV=([\d.]+)",raw)}
    # Isolated nominal centerline estimates, excluding shared access and loading.
    paths=[
        ("local_horizontal","M2",PX,.012,0),
        ("local_turn","M3",PY,.014,2*rv["V2"]),
        ("stage5_horizontal","M4",19*PX,.021,2*(rv["V2"]+rv["V3"])),
        ("stage5_vertical","M5",20*PY,.021,2*(rv["V2"]+rv["V3"]+rv["V4"])+rs["M4"]*PX/.021),
    ]
    data=[]
    for name,metal,length,width,extra in paths:
        r=rs[metal]*length/width+extra
        data.append(dict(name=name,main_metal=metal,length_um=length,width_um=width,nominal_ohm=r))
    target=max(p["nominal_ohm"] for p in data)
    for p in data:
        # Optional series resistance budget at DC. This is not implemented
        # in layout and cannot equalize capacitance or AC transfer functions.
        p["ideal_extra_series_ohm"]=target-p["nominal_ohm"]
        p["equivalent_extra_M2_length_um"]=(target-p["nominal_ohm"])*.012/rs["M2"]
    return dict(paths=data,target_nominal_ohm=target,matched=False,pex=False,
        caveat="Nominal isolated-path estimate from ITF, not extracted R/C, no shared segment correction or actual compensation.")

def run(pdk,out):
    out.mkdir(parents=True,exist_ok=True)
    ledger,counts=branch_ledger()
    (out/"branch-ledger.json").write_text(json.dumps(ledger,indent=2)+"\n")
    report=dict(seam_edges=counts,local_edges=399*BX*BY,dc=dc_estimates(pdk),
        official_DRC=False,official_LVS=False,official_PEX=False,full_routing=False,
        stage6_candidates_are_not_verified=True)
    (out/"completion-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--pdk",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.pdk,a.out)
