#!/usr/bin/env python3
"""Conceptual wafer floorplan only. No process layers or electrical connectivity."""
import argparse
import json
import math
from pathlib import Path


def plan(side=207.0, wafer=300.0, edge=3.0, field_x=26.0, field_y=33.0):
    if not all(math.isfinite(v) and v > 0 for v in (side, wafer, field_x, field_y)):
        raise ValueError('Dimensions must be finite and positive')
    if not math.isfinite(edge) or not 0 <= edge < wafer / 2:
        raise ValueError('Invalid edge exclusion')
    if side / math.sqrt(2) > wafer / 2 - edge + 1e-9:
        raise ValueError('Square corners exceed usable wafer radius')
    nx, ny = math.ceil(side / field_x), math.ceil(side / field_y)
    dx, dy = side / nx, side / ny
    fields = [{'x_mm': i * dx, 'y_mm': j * dy, 'width_mm': dx, 'height_mm': dy}
              for j in range(ny) for i in range(nx)]
    return {'status': 'conceptual_only', 'wafer_mm': wafer, 'edge_mm': edge,
            'side_mm': side, 'area_mm2': side * side, 'columns': nx, 'rows': ny,
            'fields': fields, 'electrical_stitching': False, 'foundry_qualified': False}


def svg(p):
    w, s = p['wafer_mm'], p['side_mm']
    offset = (w - s) / 2
    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {w}">',
                f'<circle cx="{w/2}" cy="{w/2}" r="{w/2}" fill="#eeeeee" stroke="#555"/>',
                f'<circle cx="{w/2}" cy="{w/2}" r="{w/2-p["edge_mm"]}" fill="none" stroke="#888" stroke-dasharray="2 2"/>']
    for f in p['fields']:
        elements.append(f'<rect x="{offset+f["x_mm"]}" y="{offset+f["y_mm"]}" width="{f["width_mm"]}" height="{f["height_mm"]}" fill="#a7d9d0" stroke="#32675f" stroke-width="0.2"/>')
    elements.append('</svg>')
    return '\n'.join(elements)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name, default in [('side', 207.0), ('wafer', 300.0), ('edge', 3.0), ('field-x', 26.0), ('field-y', 33.0)]:
        ap.add_argument('--' + name, type=float, default=default)
    ap.add_argument('--out', type=Path, default=Path('runs/wafer'))
    a = ap.parse_args()
    try:
        p = plan(a.side, a.wafer, a.edge, a.field_x, a.field_y)
    except ValueError as e:
        ap.error(str(e))
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / 'floorplan.json').write_text(json.dumps(p, indent=2) + '\n')
    (a.out / 'floorplan.svg').write_text(svg(p))
    print(f'{p["side_mm"]} mm square; {p["columns"]} x {p["rows"]} exposure field placeholders; NOT FOR FABRICATION')


if __name__ == '__main__':
    main()
