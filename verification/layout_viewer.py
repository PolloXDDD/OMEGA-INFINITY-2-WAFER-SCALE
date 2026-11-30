"""Standalone SVG/HTML viewer for the actual reference GDS, not a mask editor."""
import argparse
import collections
import html
import struct
from pathlib import Path


def read_gds(path):
    cells = {}; cell = None; elem = None; dbu = None
    data = Path(path).read_bytes(); i = 0
    while i < len(data):
        n,t,d = struct.unpack_from('>HBB', data, i)
        if n < 4 or i+n > len(data): raise ValueError('Invalid GDS record')
        v = data[i+4:i+n]; i += n
        if t == 3:
            r = v[8:16]
            dbu = int.from_bytes(r[1:],'big')/2**56 * 16.0**((r[0]&127)-64) * 1e6
        elif t == 6:
            cell = v.rstrip(b'\0').decode(); cells[cell] = []
        elif t in (8,10,12): elem = {'type':t}
        elif t in (9,11,21,45): raise ValueError('Unsupported GDS element')
        elif elem is not None:
            if t in (13,14,22): elem[t] = struct.unpack('>h',v)[0]
            elif t == 16: elem[t] = list(struct.iter_unpack('>ii',v))
            elif t in (18,25): elem[t] = v.rstrip(b'\0').decode(errors='replace')
            elif elem['type']==10 and t in (26,27,28): raise ValueError('Unsupported transformed SREF')
            elif t == 17: cells[cell].append(elem); elem = None
    if not dbu: raise ValueError('No database units')
    refs = {e[18] for es in cells.values() for e in es if e['type']==10}
    tops = set(cells)-refs
    if len(tops)!=1: raise ValueError('Expected one top cell')
    top=tops.pop(); layers=collections.defaultdict(list)
    def walk(name,x=0,y=0):
        for e in cells[name]:
            if e['type']==10:
                a,b=e[16][0];walk(e[18],x+a,y+b)
            elif e['type']==8:
                layers[e[13],e[14]].append([(round((x+a)*dbu,6),round(-(y+b)*dbu,6)) for a,b in e[16]])
    walk(top)
    return top,layers


def render(path,out):
    top,layers=read_gds(path)
    pts=[p for ps in layers.values() for poly in ps for p in poly]
    x=min(p[0] for p in pts);y=min(p[1] for p in pts)
    w=max(p[0] for p in pts)-x;h=max(p[1] for p in pts)-y
    box=[x-2,y-2,w+4,h+4]
    names={8:'Metal1',10:'Metal2',30:'Metal3',19:'Via1',29:'Via2'}
    palette=['#6fcde8','#ffb66b','#95db80','#cc83ec','#e97989','#b3b9ed']
    groups=[];controls=[]
    for i,(key,polys) in enumerate(sorted(layers.items())):
        l,d=key;color=palette[i%len(palette)]
        name=names.get(l,'GDS layer '+str(l))+f' / {d}';gid=f'l{i}'
        shapes=''.join('<polygon points="'+' '.join(f'{a},{b}' for a,b in p)+'"/>' for p in polys)
        groups.append(f'<g id="{gid}" fill="{color}" stroke="{color}" stroke-width="0.025" opacity="0.65">{shapes}</g>')
        controls.append(f'<label><input type="checkbox" checked onchange="document.getElementById(\'{gid}\').style.display=this.checked?\'\':\'none\'"> <span style="color:{color}">■</span> {name} ({len(polys)})</label>')
    view=' '.join(map(str,box)); title=html.escape(top)
    doc=f'''<!doctype html><html lang="es"><meta charset="utf-8"><title>OMEGA — layout viewer</title><style>body{{margin:0;background:#121922;color:#e2e8f0;font:15px system-ui}}header{{padding:15px 20px}}main{{display:flex;gap:12px;padding:0 16px 16px}}aside{{min-width:190px;max-height:75vh;overflow:auto}}label{{display:block;padding:5px}}button{{margin:4px;padding:8px}}svg{{width:100%;height:75vh;background:#080c13;border:1px solid #526174;touch-action:none}}section{{flex:1;min-width:0}}small{{color:#a7b4c5}}@media(max-width:700px){{main{{display:block}}aside{{max-height:180px}}}}</style><header><h2>OMEGA INFINITY 2 — visor GDS</h2><p>{title} · {w:.2f} × {h:.2f} µm · {sum(map(len,layers.values()))} polígonos</p><small>Layout experimental, no aprobado para fabricación. Colores ilustrativos por capa. No se muestran textos GDS ni marcadores DRC.</small></header><main><aside><button onclick="reset()">Restablecer zoom</button>{''.join(controls)}</aside><section><svg id="v" viewBox="{view}" xmlns="http://www.w3.org/2000/svg">{''.join(groups)}</svg><p>Rueda: zoom · arrastrar: mover · casillas: mostrar/ocultar capas</p></section></main><script>const v=document.getElementById('v'),initial=[{','.join(map(str,box))}];let b=[...initial],p=null;function draw(){{v.setAttribute('viewBox',b.join(' '))}}function reset(){{b=[...initial];draw()}}function point(e){{let q=v.createSVGPoint();q.x=e.clientX;q.y=e.clientY;return q.matrixTransform(v.getScreenCTM().inverse())}}v.addEventListener('wheel',e=>{{e.preventDefault();let q=point(e),f=e.deltaY>0?1.2:1/1.2;b=[q.x+(b[0]-q.x)*f,q.y+(b[1]-q.y)*f,b[2]*f,b[3]*f];draw()}},{{passive:false}});v.addEventListener('pointerdown',e=>{{p=point(e);v.setPointerCapture(e.pointerId)}});v.addEventListener('pointermove',e=>{{if(!p)return;let q=point(e);b[0]+=p.x-q.x;b[1]+=p.y-q.y;draw()}});v.addEventListener('pointerup',()=>p=null);v.addEventListener('pointercancel',()=>p=null);</script></html>'''
    Path(out).write_text(doc,encoding='utf-8')
    print(f'{len(layers)} layers, {sum(map(len,layers.values()))} polygons; {out}')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('gds');p.add_argument('html')
    a=p.parse_args();render(a.gds,a.html)
