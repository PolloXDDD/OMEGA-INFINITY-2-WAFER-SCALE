"""Dimensionless transient RC experiment on accepted and complete graphs.

Uses hypothetical equal C and positive randomized conductances, not PEX.
No fabricated physical time or SAT performance is reported.
"""
import argparse,json
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix,eye
from scipy.sparse.linalg import spsolve
import gt2n_periodic_router as s9

def run(side,keys):
    n=side*side
    def index(p):return p[1]*side+p[0]
    edges=set()
    def add(a,b):
        e=tuple(sorted((index(a),index(b))))
        assert e not in edges;edges.add(e)
    for j in range(side//20):
        for i in range(side//20):
            for r in range(20):
                y=j*20+r
                for c in range(19):add((i*20+c,y),(i*20+c+1,y))
                if r<19:
                    x=i*20+(19 if r%2==0 else 0);add((x,y),(x,y+1))
    for key in sorted(keys):
        nx,ny=s9.repetitions(key,side//20,side//20)
        for j in range(ny):
            for i in range(nx):add(*s9.endpoints(key,key[3]+2*i,key[4]+2*j))
    ed=sorted(edges);u=np.array([a for a,b in ed]);v=np.array([b for a,b in ed])
    g=1/np.random.default_rng(2026).uniform(.5,2,len(ed))
    L=coo_matrix((np.r_[g,g,-g,-g],(np.r_[u,v,u,v],np.r_[u,v,v,u])),shape=(n,n)).tocsr()
    source=index((side//2,side//2));free=np.arange(n)!=source
    A=L[free][:,free].tocsc();b=-L[free,source].toarray().ravel()
    dc=spsolve(A,b);assert np.max(np.abs(dc-1))<1e-8
    # Integrate normalized C dv/dt = -Lv + source by implicit Euler,
    # with logarithmic steps. Repeat at half step size to expose error.
    ts=np.r_[0.,np.geomspace(1e-2,1e6,81)]
    def integrate(substeps):
        state=np.zeros(n-1);I=eye(n-1,format="csc");rows=[]
        for a,t in zip(ts[:-1],ts[1:]):
            dt=(t-a)/substeps;matrix=I+dt*A
            for _ in range(substeps):
                new=spsolve(matrix,state+dt*b)
                assert new.min()>=-1e-9 and new.max()<=1+1e-8
                assert np.min(new-state)>-1e-8
                state=new
            rows.append(dict(time_over_R0C0=float(t),min_voltage_over_Vin=float(state.min()),
                             mean_voltage_over_Vin=float(state.mean()),fraction_above_half=float((state>=.5).mean())))
        return rows,state
    coarse,x=integrate(1);fine,y=integrate(2)
    # Comparison of numerical step-size effects, not an error bound.
    err=max(abs(a["min_voltage_over_Vin"]-b["min_voltage_over_Vin"]) for a,b in zip(coarse,fine))
    return dict(vertices=n,edges=len(ed),dc_max_deviation=float(np.max(np.abs(dc-1))),
                time_series=fine,step_refinement_max_min_voltage_difference=err,
                final_max_deviation=float(np.max(np.abs(y-1))))
def main():
    p=argparse.ArgumentParser();p.add_argument("--stage8",type=Path,required=True)
    p.add_argument("--stage9",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.parent.mkdir(parents=True,exist_ok=True)
    x=json.loads((a.stage8/"stage8-audit.json").read_text());y=json.loads((a.stage9/"stage9-audit.json").read_text())
    keys=s9.ledger([tuple(f) for f in x["accepted"]]);keys.update(tuple(e[0]) for e in y["accepted_families"])
    result=dict(scope="Normalized linear RC, no transistor feedback, not calibrated",
                accepted_graph=run(40,keys),complete_graph=run(40,s9.allkeys()),
                sat_function_verified=False,physical_time_verified=False)
    a.out.write_text(json.dumps(result,indent=2)+"\n")
    for k in ("accepted_graph","complete_graph"):
        z=result[k];print(k,json.dumps({a:b for a,b in z.items() if a!="time_series"}),flush=True)
if __name__=="__main__":main()
