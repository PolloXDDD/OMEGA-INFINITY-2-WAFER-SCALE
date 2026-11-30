"""Process-independent diamond grid and CMOS attachment specification."""
import argparse
import json
from itertools import product
from pathlib import Path

TARGET = (5000, 10000, 10000)


def summary(shape):
    a, b, c = shape
    if min(shape) < 1:
        raise ValueError('Positive dimensions required')
    cells = a*b*c
    return dict(shape=list(shape), vertices=2*cells, cmos_gates=2*cells-1,
                edges=4*cells-b*c-a*c-a*b, source=[a//2,b//2,c//2,0],
                topology='diamond', max_degree=4, direct_grid_gnd=False,
                qualified=False)


def example(shape):
    info = summary(shape)
    if info['vertices'] > 4096:
        raise ValueError('Explicit export limited to 4096 vertices; use summary')
    a,b,c = shape
    vertices = list(product(range(a),range(b),range(c),range(2)))
    source = tuple(info['source'])
    edges = []
    for x,y,z,s in vertices:
        if s == 0:
            for u,v,w in [(x,y,z),(x-1,y,z),(x,y-1,z),(x,y,z-1)]:
                if 0<=u<a and 0<=v<b and 0<=w<c:
                    edges.append(((x,y,z,0),(u,v,w,1)))
    gates = []
    previous = 'PRIMARY'
    for node in vertices:
        if node == source:
            continue
        kind = ('NOT','NAND2','NOR2')[len(gates)%3]
        gid = f'G{len(gates)}'
        gates.append(dict(id=gid, kind=kind, vertex=node, grid_pin='A',
                          other_pin=None if kind=='NOT' else previous, output=gid+'_Y'))
        previous = gid+'_Y'
    return dict(**info, nodes=vertices, links=edges, gates=gates,
                cmos_supply=['VDD','VSS'], analog_port='AIN', sample_output=previous)


def diagram(data):
    a,b,c=data['shape']
    if max(a,b,c)>5:
        raise ValueError('Diagram limited to five cells per dimension')
    def xy(n):
        x,y,z,s=n
        return (55+100*x+35*z+25*s, 65+92*y+22*z-16*s)
    w=110+100*a+35*c
    h=110+92*b+22*c
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">',
           f'<rect width="{w}" height="{h}" fill="white"/>',
           '<text x="12" y="20" font-size="13">OMEGA 2 — conceptual topology (not mask data)</text>']
    for u,v in data['links']:
        x,y=xy(u); xx,yy=xy(v)
        parts.append(f'<path d="M{x},{y} L{xx},{yy}" stroke="#4489bd" fill="none"/>')
    for gate in data['gates']:
        x,y=xy(gate['vertex'])
        parts.append(f'<path d="M{x},{y} v12" stroke="#26845b"/><rect x="{x-10}" y="{y+12}" width="20" height="12" fill="#26845b"/><text x="{x}" y="{y+21}" text-anchor="middle" font-size="8" fill="white">{gate["id"]}</text>')
    for n in data['nodes']:
        x,y=xy(n); src=list(n)==data['source']; color='#d79a26' if src else '#4489bd'
        parts.append(f'<circle cx="{x}" cy="{y}" r="4" fill="{color}"/>')
        if src:
            parts.append(f'<text x="{x+6}" y="{y-6}" font-size="10">AIN</text>')
    return '\n'.join(parts+['</svg>'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,default=Path('runs/architecture'))
    p.add_argument('--sample',nargs=3,type=int,default=[2,2,2])
    args=p.parse_args(); args.out.mkdir(parents=True,exist_ok=True)
    sample=example(tuple(args.sample))
    for name,data in [('target',summary(TARGET)),('sample',sample)]:
        (args.out/(name+'.json')).write_text(json.dumps(data,indent=2)+'\n')
    (args.out/'sample.svg').write_text(diagram(sample))


if __name__=='__main__':
    main()
