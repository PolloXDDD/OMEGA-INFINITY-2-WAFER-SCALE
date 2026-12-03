"""Exact logical graph / ideal DC boundary-condition experiment.

Not transistor simulation or extracted RC. Checks the consequence of
a connected passive resistor network with just one voltage boundary
and ideal high-impedance gate inputs.
"""
import argparse,json
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
import gt2n_periodic_router as s9

def run(side,keys,seed):
    n=side*side
    def index(p):return p[1]*side+p[0]
    edges=set()
    def add(a,b):
        a,b=index(a),index(b)
        e=tuple(sorted((a,b)))
        if e in edges:raise ValueError("Duplicate edge")
        edges.add(e)
    for j in range(side//20):
        for i in range(side//20):
            for r in range(20):
                y=20*j+r
                for c in range(19):add((20*i+c,y),(20*i+c+1,y))
                if r<19:
                    x=20*i+(19 if r%2==0 else 0)
                    add((x,y),(x,y+1))
    for key in keys:
        nx,ny=s9.repetitions(key,side//20,side//20)
        for j in range(ny):
            for i in range(nx):add(*s9.endpoints(key,key[3]+2*i,key[4]+2*j))
    rng=np.random.default_rng(seed);ed=sorted(edges)
    # Arbitrary positive conductances, deliberately unequal.
    conductance=1/rng.uniform(100,2000,len(ed))
    u=np.array([a for a,b in ed]);v=np.array([b for a,b in ed]);g=conductance
    L=coo_matrix((np.r_[g,g,-g,-g],(np.r_[u,v,u,v],np.r_[u,v,v,u])),shape=(n,n)).tocsr()
    source=index((side//2,side//2));free=np.arange(n)!=source
    voltage=np.zeros(n);voltage[source]=.7
    voltage[free]=spsolve(L[free][:,free],-L[free,source].toarray().ravel()*.7)
    currents=g*(voltage[u]-voltage[v])
    spread=float(np.max(np.abs(voltage-.7)))
    assert np.isfinite(voltage).all() and spread<1e-8
    # A current-only source has no finite DC solution without a return:
    # 1^T L=0 implies 1^T I=0. This is not a model of leakage.
    return dict(vertices=n,edges=len(ed),source_voltage_V=.7,
                max_voltage_deviation_V=spread,max_abs_edge_current_A=float(np.max(np.abs(currents))),
                nonuniform_resistance=True,ideal_high_impedance_inputs=True,
                single_voltage_boundary=True,nonzero_current_only_DC_solution=False)
def main():
    p=argparse.ArgumentParser();p.add_argument("--stage8",type=Path,required=True)
    p.add_argument("--stage9",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.parent.mkdir(parents=True,exist_ok=True)
    x=json.loads((a.stage8/"stage8-audit.json").read_text())
    y=json.loads((a.stage9/"stage9-audit.json").read_text())
    keys=s9.ledger([tuple(f) for f in x["accepted"]])
    keys.update(tuple(e[0]) for e in y["accepted_families"])
    report=dict(scope="Ideal resistor network; not extracted transistor-level electrical behavior",
                cases=[run(s,k,2026) for s,k in [(60,keys),(60,s9.allkeys())]],
                conclusion="A connected passive graph with one fixed voltage and no DC sinks has the constant equilibrium. A nonzero injected current needs a return path or transient charge storage.",
                sat_function_verified=False)
    a.out.write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report,indent=2))
if __name__=="__main__":main()
