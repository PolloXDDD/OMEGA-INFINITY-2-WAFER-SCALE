"""Instance-dependent gate-charge experiment on an exact 16-vertex diamond."""
import hashlib
import itertools
import json
import math
import re
import subprocess
from pathlib import Path

from omega_architecture import example

OUT = Path("runs/instance-charge")
PDK = Path("/foss/pdks/sky130A")
CELLS = PDK / "libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice"
MODEL = PDK / "libs.tech/ngspice/sky130.lib.spice"
LEFT, RIGHT = (0, 1, 1, 1), (1, 0, 1, 1)
GRID = example((2, 2, 2))


def node(v):
    return "n" + "".join(map(str, v))


def deck(p, q, corner, skew, step):
    text = ["OMEGA differential gate charge", f'.lib "{MODEL}" {corner}',
            f'.include "{CELLS}"', ".temp 27", ".option reltol=1e-5",
            "Vdd dd 0 1.8", f"Vp p 0 {1.8*p}", f"Vq q 0 {1.8*q}",
            f"Vain {node(GRID['source'])} 0 PULSE(0 1.8 1n 200p 200p 2n 10n)"]
    for i, (u, v) in enumerate(GRID["links"]):
        resistance = 10000 * (1 + skew if LEFT in (u,v) else 1)
        text.append(f"R{i} {node(u)} {node(v)} {resistance}")
    for v in GRID["nodes"]:
        if list(v) == GRID["source"]:
            continue
        a = node(v)
        if v in (LEFT, RIGHT):
            b = "p" if v == LEFT else "q"
            text.append(f"X{a} {a} {b} 0 0 dd dd y{a} sky130_fd_sc_hd__nand2_1")
        else:
            text.append(f"X{a} {a} 0 0 dd dd y{a} sky130_fd_sc_hd__inv_1")
        text.append(f"Cout{a} y{a} 0 2f")
    text += [f".tran {step}p 2n 0 {step}p",
             f".meas tran vl FIND v({node(LEFT)}) AT=1.1n",
             f".meas tran vr FIND v({node(RIGHT)}) AT=1.1n", ".end"]
    return "\n".join(text) + "\n"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    lib = CELLS.read_text()
    for gate, pins in (("nand2", "A B VGND VNB VPB VPWR Y"), ("inv", "A VGND VNB VPB VPWR Y")):
        name = f"sky130_fd_sc_hd__{gate}_1"
        match = re.search(r"(?im)^\.subckt\s+" + name + r"[ \t]+([^\n]+)", lib)
        if not match or match[1].strip().lower().split() != pins.lower().split():
            raise ValueError(f"Unexpected {name} interface: {match}")
    rows = []
    for corner, skew, p, q, step in itertools.product(("tt","ss","ff"), (0,.05), (0,1), (0,1), (1,.5)):
        case = OUT / f"{corner}-{skew}-{p}{q}-{step}.cir"
        case.write_text(deck(p,q,corner,skew,step))
        log = case.with_suffix(".log")
        proc = subprocess.run(["ngspice","-b","-o",str(log),str(case)])
        data = log.read_text(errors="replace")
        volts = []
        for key in ("vl","vr"):
            m = re.search(r"(?im)^\s*" + key + r"\s*=\s*([-+.\deE]+)", data)
            if not m or proc.returncode:
                raise RuntimeError(f"{log}: {data[-2000:]}")
            volts.append(float(m[1]))
        diff = abs(volts[0]-volts[1])
        assert math.isfinite(diff)
        truth = any((x ^ p) and (x ^ q) for x in (0,1))
        rows.append(dict(corner=corner, skew=skew, signs=[p,q], step_ps=step,
                         volts=volts, diff_V=diff, SAT=truth, predicted_SAT=diff<=.005))
    changes = [abs(b["diff_V"]-a["diff_V"]) for a,b in zip(rows[::2],rows[1::2])]
    fine = rows[1::2]
    result = dict(cases=rows, threshold_V=.005, max_refinement_error_V=max(changes),
                  max_sat_V=max(r["diff_V"] for r in fine if r["SAT"]),
                  min_unsat_V=min(r["diff_V"] for r in fine if not r["SAT"]),
                  counterexamples=[r for r in fine if r["SAT"] != r["predicted_SAT"]],
                  cells_sha256=hashlib.sha256(CELLS.read_bytes()).hexdigest(),
                  model_entry_sha256=hashlib.sha256(MODEL.read_bytes()).hexdigest())
    (OUT/"result.json").write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k not in ("cases","counterexamples")}))
    print("failed classifications",len(result["counterexamples"]),"of",len(fine))


if __name__ == "__main__":
    main()
