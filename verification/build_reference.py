"""Generate layout and independent reference CDL for the 16-vertex example."""
import argparse
import json
import re
from pathlib import Path

from physical_reference import build, export_oasis, CELLS

TOP = "OMEGA2_REFERENCE_NOT_SIGNOFF"


def make_cdl(graph, library):
    names = {CELLS[g["kind"]][0] for g in graph["gates"]}
    definitions = {}
    for match in re.finditer(r"(?ims)^\.subckt\s+(\S+)[^\n]*\n.*?^\.ends[^\n]*", library):
        name = match.group(1)
        if name in names:
            definitions[name] = match.group(0)
    if definitions.keys() != names:
        raise ValueError(f"Missing CDL cells: {names - definitions.keys()}")
    expected = {"NOT": ["Y", "A", "VDD", "VSS"],
                "NAND2": ["Y", "A", "B", "VDD", "VSS"],
                "NOR2": ["Y", "A", "B", "VDD", "VSS"]}
    for g in graph["gates"]:
        name = CELLS[g["kind"]][0]
        if definitions[name].splitlines()[0].split()[2:] != expected[g["kind"]]:
            raise ValueError("Unexpected CDL pin order: " + name)
    final = graph["sample_output"]
    def net(s):
        return "Y_OUT" if s == final else s
    ports = ["AIN", "VDD", "VSS", "Y_OUT"]
    if any(g["other_pin"] == "PRIMARY" for g in graph["gates"]):
        ports.append("PRIMARY")
    lines = [definitions[n] for n in sorted(names)]
    lines.append(".SUBCKT " + TOP + " " + " ".join(ports))
    for g in graph["gates"]:
        pins = [net(g["output"]), "AIN"]
        if g["other_pin"] is not None:
            pins.append(net(g["other_pin"]))
        pins += ["VDD", "VSS", CELLS[g["kind"]][0]]
        lines.append("X" + g["id"] + " " + " ".join(pins))
    lines.append(".ENDS " + TOP)
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdk", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    lib = a.pdk / "libs.ref/sg13g2_stdcell"
    gds = lib / "gds/sg13g2_stdcell.gds"
    cdl = lib / "cdl/sg13g2_stdcell.cdl"
    plan = build()
    (a.out / "routing.json").write_text(json.dumps(plan, indent=2) + "\n")
    (a.out / (TOP + ".cdl")).write_text(make_cdl(plan["graph"], cdl.read_text()))
    for ext in ("oas", "gds"):
        export_oasis(plan, gds, a.out / (TOP + "." + ext))


if __name__ == "__main__":
    main()
