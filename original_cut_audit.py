"""Cut certificate for the original explorer placement, using rectilinear BEOL."""
import argparse
import json
import re
from decimal import Decimal
from pathlib import Path

from diamond_slab import capacities, dimensions, measure
from omega_architecture import TARGET, example, summary


def half(z, tiles):
    return (z % tiles + tiles // 2) % tiles >= tiles // 2


def cut_demand(shape, tiles):
    x, y, z = shape
    # Each z plane lies wholly on one side. Only predecessor-z edges cross.
    changes = sum(half(i, tiles) != half(i - 1, tiles) for i in range(1, z))
    return changes * x * y


def regression():
    # Enumerate actual graph edges on scaled mosaics, including incomplete rows.
    for tiles in (2, 4, 6):
        for z in (1, tiles - 1, tiles, tiles + 1, 2 * tiles + 3):
            shape = (3, 5, z)
            edges = example(shape)["links"]
            def column(node):
                x, _, plane, sub = node
                return ((plane + tiles // 2) % tiles) * 6 + 2 * x + sub
            cut = 3 * tiles
            actual = sum((column(u) < cut) != (column(v) < cut) for u, v in edges)
            if actual != cut_demand(shape, tiles):
                raise ValueError((shape, tiles, actual))


def audit(lef):
    regression()
    widths = {}
    for layer, body in re.findall(r"(?ms)^LAYER (M\d+|RDL)\s*\n(.*?)^END \1\s*$", lef):
        value = re.search(r"(?m)^\s*WIDTH\s+([\d.]+)\s*;", body)
        widths[layer] = Decimal(value[1])
    if set(widths) != {"M" + str(i) for i in range(14)} | {"RDL"}:
        raise ValueError("Incomplete frontside stack")
    # Full 300 mm chord, both directions, zero spacing and no blockages.
    slots = {n: int(Decimal(300000) // w) for n, w in widths.items()}
    demand = cut_demand(TARGET, 100)
    return dict(target=summary(TARGET), crossing_edges=demand,
                tracks_by_layer=slots, optimistic_capacity=sum(slots.values()),
                excess=demand-sum(slots.values()), bounded_graph_checks=15)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tech_lef", type=Path)
    lef_path = parser.parse_args().tech_lef
    result = audit(lef_path.read_text())
    if lef_path.name != "gt2_tech.lef" or lef_path.parent.name != "techlib":
        # capacities() expects the pinned PDK directory layout.
        parser.error("Supply the path ending in techlib/gt2_tech.lef")
    if dimensions(100) != TARGET:
        raise ValueError("Macro side 100 changed the original graph dimensions")
    cap = capacities(lef_path.parent.parent)
    alt = measure(100, cap)
    result["original_graph_macro100"] = {
        "source_site": alt["source_site"],
        "edges": alt["edges"],
        "peak_cut_edges_HV": alt["peak_cut_edges"],
        "ideal_tracks_HV": [cap["HORIZONTAL"], cap["VERTICAL"]],
        "peak_utilization_HV": alt["idealized_cut_utilization"],
        "max_branch_manhattan_um": alt["max_um"],
        "physical_routing_verified": False,
    }
    print(json.dumps(result, indent=2))
