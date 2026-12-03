"""Exhaustive finite check of the Boolean common-A gate reduction.

Proof: for each fixed A, NOT(A) is constant and NAND(A,B), NOR(A,B)
are either constant or NOT(B). Induction on an acyclic Y/B circuit
shows every output is constant or a literal of a single primary B input.
This does not rule out analog transients, variable A or active feedback.
"""
import argparse,itertools,json
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    rows=list(itertools.product((0,1),repeat=4))
    inputs=[tuple(r[i] for r in rows) for i in range(4)]
    zero=(0,)*len(rows);one=(1,)*len(rows)
    literals={zero,one,*inputs,*(tuple(1-x for x in f) for f in inputs)}
    reports=[]
    for A in (0,1):
        funcs={zero,one,*inputs}
        while True:
            new={tuple(1-A for _ in rows)}
            for B in funcs:
                new.add(tuple(1-(A&b) for b in B))
                new.add(tuple(1-(A|b) for b in B))
            if new<=funcs:break
            funcs|=new
        assert funcs<=literals
        and2=tuple(r[0]&r[1] for r in rows)
        xor2=tuple(r[0]^r[1] for r in rows)
        assert and2 not in funcs and xor2 not in funcs
        reports.append(dict(common_A=A,reachable_functions=len(funcs),
                            all_constant_or_single_literal=True,and2_reachable=False,xor2_reachable=False))
    result=dict(scope="Fixed common Boolean A, acyclic B/Y wiring and ordinary NOT/NAND/NOR semantics",
                variables=4,cases=reports,universal_argument="Induction: unary or constant operations cannot combine two independent B signals.",
                static_boolean_model_universal=False,transient_or_feedback_model_tested=False,
                production_ready=False)
    a.out.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result,indent=2))
if __name__=="__main__":main()
