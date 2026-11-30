#!/usr/bin/env python3
"""Write and audit a hierarchical OASIS architectural site map. NOT mask data."""
import argparse
import hashlib
import json
from pathlib import Path

from omega_architecture import TARGET, summary

PITCH_NM = 207
LEVELS = 6
SIDE = 10 ** LEVELS
ABSTRACT = {"BEOL_SITE": (900, 0), "CMOS_SITE": (901, 0),
            "AIN_SITE": (902, 0), "OUTLINE": (903, 0)}
TOP = "OMEGA2_ABSTRACT_NOT_MASK_DATA"


def project(node):
    x, y, z, s = node
    return (((z % 100 + 50) % 100) * 10000 + 2*x + s,
            (z // 100) * 10000 + y)


def source_site():
    return project(summary(TARGET)["source"])


def build(path):
    import klayout.db as db
    layout = db.Layout()
    layout.dbu = 0.001  # micrometers, exactly one nm
    layers = {n: layout.layer(*pair) for n, pair in ABSTRACT.items()}
    leaf = layout.create_cell("ABSTRACT_SITE")
    src_leaf = layout.create_cell("ABSTRACT_SOURCE_SITE")
    for cell in (leaf, src_leaf):
        cell.shapes(layers["BEOL_SITE"]).insert(db.Box(75, 75, 132, 132))
    leaf.shapes(layers["CMOS_SITE"]).insert(db.Box(20, 20, 60, 60))
    src_leaf.shapes(layers["AIN_SITE"]).insert(db.Box(20, 20, 60, 60))
    normal = [leaf]

    def array(cell, child, start_x, start_y, nx, ny, step):
        if nx <= 0 or ny <= 0:
            return
        trans = db.Trans(start_x * step, start_y * step)
        if nx == 1 and ny == 1:
            cell.insert(db.CellInstArray(child.cell_index(), trans))
        else:
            cell.insert(db.CellInstArray(child.cell_index(), trans,
                         db.Vector(step, 0), db.Vector(0, step), nx, ny))

    for level in range(1, LEVELS + 1):
        cell = layout.create_cell(f"ABSTRACT_BLOCK_{level}")
        array(cell, normal[-1], 0, 0, 10, 10, PITCH_NM * 10 ** (level - 1))
        normal.append(cell)

    def special(level, x, y):
        if level == 0:
            assert (x, y) == (0, 0)
            return src_leaf
        stride = 10 ** (level - 1)
        ix, rx = divmod(x, stride)
        iy, ry = divmod(y, stride)
        step = PITCH_NM * stride
        cell = layout.create_cell(TOP if level == LEVELS else f"ABSTRACT_AIN_BLOCK_{level}")
        child = normal[level-1]
        # Disjoint rectangles cover all 100 child positions except the AIN branch.
        array(cell, child, 0, 0, 10, iy, step)
        array(cell, child, 0, iy + 1, 10, 9 - iy, step)
        array(cell, child, 0, iy, ix, 1, step)
        array(cell, child, ix + 1, iy, 9 - ix, 1, step)
        array(cell, special(level-1, rx, ry), ix, iy, 1, 1, step)
        return cell

    top = special(LEVELS, *source_site())
    side_nm = SIDE * PITCH_NM
    top.shapes(layers["OUTLINE"]).insert(db.Box(0, 0, side_nm, side_nm))
    # Normal level 6 is unused: remove it so that the file has only one top cell.
    layout.delete_cell(normal[-1].cell_index())
    layout.write(str(path))


def audit(path):
    import klayout.db as db
    layout = db.Layout()
    layout.read(str(path))
    tops = list(layout.top_cells())
    if len(tops) != 1 or tops[0].name != TOP:
        raise ValueError("Unexpected top cell")
    top = tops[0]
    if abs(layout.dbu - 0.001) > 1e-12:
        raise ValueError("Unexpected database unit")
    layers = {n: layout.layer(*pair) for n, pair in ABSTRACT.items()}
    memo = {}
    def count(cell):
        key = cell.cell_index()
        if key in memo:
            return memo[key]
        result = {n: sum(1 for _ in cell.shapes(idx).each()) for n,idx in layers.items()}
        for inst in cell.each_inst():
            k = max(1, inst.na) * max(1, inst.nb)
            sub = count(layout.cell(inst.cell_index))
            for n in result:
                result[n] += k * sub[n]
        memo[key] = result
        return result

    actual = count(top)
    expected = {"BEOL_SITE": SIDE**2, "CMOS_SITE": SIDE**2-1,
                "AIN_SITE": 1, "OUTLINE": 1}
    if actual != expected:
        raise ValueError(f"Bad expanded hierarchy count: {actual}")

    # Walk only the unique branch containing the single source marker.
    def locate(cell, ox=0, oy=0):
        if cell.shapes(layers["AIN_SITE"]).size():
            return ox, oy
        for inst in cell.each_inst():
            sub = layout.cell(inst.cell_index)
            if count(sub)["AIN_SITE"]:
                if max(1,inst.na)*max(1,inst.nb) != 1:
                    raise ValueError("Source replicated")
                d = inst.trans.disp
                return locate(sub, ox+d.x, oy+d.y)
        raise ValueError("Source missing")
    expected_origin = tuple(v*PITCH_NM for v in source_site())
    if locate(top) != expected_origin:
        raise ValueError("Incorrect source position")
    b = top.bbox()
    if (b.left,b.bottom,b.right,b.top) != (0,0,SIDE*PITCH_NM,SIDE*PITCH_NM):
        raise ValueError("Incorrect bounding box")
    if layout.cells() > 100:
        raise ValueError("Unexpectedly large hierarchy")
    return {"status":"abstract_position_map_only", "top":TOP,
            "expanded_marker_counts":actual, "source_col_row":source_site(),
            "pitch_nm":PITCH_NM,"side_mm":SIDE*PITCH_NM/1e6,
            "stored_cells":layout.cells(), "file_bytes":path.stat().st_size,
            "sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
            "contains_transistors":False,"contains_routed_beol":False,
            "qualified_for_fabrication":False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("runs/wafer-oasis"))
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "OMEGA2_ABSTRACT_NOT_MASK_DATA.oas"
    build(path)
    report = audit(path)
    (args.out/"hierarchy-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
