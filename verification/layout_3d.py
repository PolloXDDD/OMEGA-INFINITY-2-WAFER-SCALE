"""Offline 3D extrusion of reference GDS polygons; illustrative process heights."""
import argparse
import json
from pathlib import Path
from layout_viewer import read_gds

STACK = {
    31: ('NWell', -.5, .01, '#697586'), 1: ('Activ', -.12, .02, '#a6d88c'),
    5: ('GatPoly', 0, .16, '#e18aa2'), 6: ('Contact', 0, .64, '#a6abb3'),
    8: ('Metal1', .64, 1.06, '#f6c477'), 19: ('Via1', 1.06, 1.6, '#a0a9b6'),
    10: ('Metal2', 1.6, 2.09, '#568de8'), 29: ('Via2', 2.09, 2.63, '#a0a9b6'),
    30: ('Metal3', 2.63, 3.12, '#a6c5ed'), 49: ('Via3', 3.12, 3.66, '#9ba8bc'),
    50: ('Metal4', 3.66, 4.15, '#50bcd5'), 66: ('Via4', 4.15, 4.69, '#9ba8bc'),
    67: ('Metal5', 4.69, 5.18, '#9c8bd9'), 125: ('TopVia1', 5.18, 6.07, '#939dac'),
    126: ('TopMetal1', 6.07, 8.07, '#c7aa6b'), 133: ('TopVia2', 8.07, 10.87, '#939dac'),
    134: ('TopMetal2', 10.87, 13.87, '#d3bc83'),
}

PAGE = '''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>OMEGA 2 — 3D</title><style>
*{box-sizing:border-box}body{margin:0;background:#101722;color:#e8edf6;font:14px system-ui}header{padding:16px 20px}h1{margin:0 0 6px;font-size:23px}p{margin:6px 0;color:#b2bfd1}main{display:flex;gap:12px;padding:0 16px}aside{width:215px;flex-shrink:0}label{display:block;padding:5px}button{padding:8px;margin:3px;background:#27384d;border:1px solid #5a6c84;color:white;border-radius:6px}canvas{display:block;width:100%;height:72vh;background:#080e18;border:1px solid #46556c;touch-action:none}section{flex:1;min-width:0}input[type=range]{width:100%}small{color:#a4b5cb}@media(max-width:650px){main{display:block}aside{width:100%}canvas{height:55vh}}
</style><header><h1>OMEGA INFINITY 2 / visor 3D</h1><p id="info"></p><small>Geometría XY del GDS real. Alturas Z ilustrativas; no es una reconstrucción física certificada. Vista de referencia, no wafer-scale.</small></header><main><aside><button id="reset">Restablecer</button><button id="top">Vista superior</button><label>Separación vertical <output id="val">5×</output><input id="z" type="range" min="1" max="25" value="5"></label><div id="layers"></div><small>Arrastra para girar. Rueda para zoom. Mayús + arrastrar para desplazar.</small></aside><section><canvas id="view"></canvas><p>Capas de proceso visibles; textos y marcadores DRC omitidos.</p></section></main><script>
const model=__MODEL__, cv=document.querySelector('#view'),ctx=cv.getContext('2d'),z=document.querySelector('#z');
const visible=new Set(model.layers.map((l,i)=>i));let yaw=-.55,pitch=.85,zoom=1,panX=0,panY=0,drag=null,queued=false;
const [minX,minY,maxX,maxY]=model.bounds,cx=(minX+maxX)/2,cy=(minY+maxY)/2,span=Math.max(maxX-minX,maxY-minY,1);
document.querySelector('#info').textContent=model.top+' · '+model.count+' polígonos · '+model.layers.length+' capas · '+(maxX-minX).toFixed(2)+' × '+(maxY-minY).toFixed(2)+' µm';
for(const [i,l] of model.layers.entries()){let label=document.createElement('label'),box=document.createElement('input'),sw=document.createElement('span');box.type='checkbox';box.checked=true;box.onchange=()=>{box.checked?visible.add(i):visible.delete(i);request()};sw.textContent=' ■ ';sw.style.color=l.color;label.append(box,sw,document.createTextNode(l.name+' ('+l.polys.length+')'));document.querySelector('#layers').append(label)}
function request(){if(!queued){queued=true;requestAnimationFrame(()=>{queued=false;draw()})}}
function draw(){const d=Math.min(devicePixelRatio||1,2),w=cv.clientWidth,h=cv.clientHeight;cv.width=Math.max(1,Math.round(w*d));cv.height=Math.max(1,Math.round(h*d));ctx.setTransform(d,0,0,d,0,0);ctx.clearRect(0,0,w,h);const scale=.87*Math.min(w,h)/span*zoom,az=+z.value,c=Math.cos(yaw),s=Math.sin(yaw),cp=Math.cos(pitch),sp=Math.sin(pitch);let faces=[];
function project(x,y,v){x-=cx;y-=cy;v*=az;let a=c*x-s*y,b=s*x+c*y;return [w/2+panX+scale*a,h/2+panY+scale*(b*cp-v*sp),b*sp+v*cp]}
function face(points,color,side){let depth=points.reduce((n,p)=>n+p[2],0)/points.length;faces.push({points,color,side,depth})}
for(const [i,l] of model.layers.entries()){if(!visible.has(i))continue;for(const poly of l.polys){if(poly.length<3)continue;let a=poly.map(p=>project(p[0],p[1],l.z0)),b=poly.map(p=>project(p[0],p[1],l.z1));face(b,l.color,false);for(let j=0;j<poly.length;j++){let k=(j+1)%poly.length;face([a[j],a[k],b[k],b[j]],l.color,true)}}}
faces.sort((a,b)=>a.depth-b.depth);for(const f of faces){ctx.beginPath();f.points.forEach((p,i)=>i?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]));ctx.closePath();ctx.fillStyle=f.color;ctx.globalAlpha=f.side?.58:.92;ctx.fill('evenodd');ctx.strokeStyle='#101722';ctx.globalAlpha=.23;ctx.lineWidth=.45;ctx.stroke()}ctx.globalAlpha=1}
cv.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY,pan:e.shiftKey||e.button===1};cv.setPointerCapture(e.pointerId)});cv.addEventListener('pointermove',e=>{if(!drag)return;let dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(drag.pan){panX+=dx;panY+=dy}else{yaw+=dx*.008;pitch=Math.max(0,Math.min(1.5,pitch+dy*.008))}drag.x=e.clientX;drag.y=e.clientY;request()});for(const e of ['pointerup','pointercancel','lostpointercapture'])cv.addEventListener(e,()=>drag=null);cv.addEventListener('wheel',e=>{e.preventDefault();zoom=Math.max(.2,Math.min(200,zoom*Math.exp(-e.deltaY*.001)));request()},{passive:false});z.oninput=()=>{document.querySelector('#val').value=z.value+'×';request()};document.querySelector('#reset').onclick=()=>{yaw=-.55;pitch=.85;zoom=1;panX=panY=0;request()};document.querySelector('#top').onclick=()=>{yaw=0;pitch=0;request()};addEventListener('resize',request);request();
</script></html>'''


def render(gds, output):
    top, raw = read_gds(gds)
    layers = []
    for (layer, purpose), polys in sorted(raw.items()):
        if layer not in STACK or purpose not in (0, 22):
            continue
        name, z0, z1, color = STACK[layer]
        if purpose == 22:
            name += ' fill'
        layers.append(dict(name=name, z0=z0, z1=z1, color=color,
                           polys=[p[:-1] if p[0] == p[-1] else p for p in polys if len(p)>2]))
    pts = [p for l in layers for poly in l['polys'] for p in poly]
    if not pts:
        raise ValueError('No supported process geometry in GDS')
    xs, ys = zip(*pts)
    model = dict(top=top, layers=layers, bounds=[min(xs), min(ys), max(xs), max(ys)],
                 count=sum(len(l['polys']) for l in layers))
    payload = json.dumps(model, separators=(',', ':')).replace('<', '\\u003c')
    Path(output).write_text(PAGE.replace('__MODEL__', payload), encoding='utf-8')
    print(f"3D viewer: {model['count']} polygons in {len(layers)} layers")


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('gds'); p.add_argument('html'); a = p.parse_args()
    render(a.gds, a.html)
