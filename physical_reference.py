"""IHP SG13G2 reference routing, not a sign-off or full-wafer implementation."""
import argparse
import json
from pathlib import Path
from omega_architecture import example

LAYERS = {'M1': (8,0), 'V1': (19,0), 'M2': (10,0), 'V2': (29,0), 'M3': (30,0)}
# Pin access coordinates (nm), inside Metal1 rectangles in sg13g2_stdcell.lef.
CELLS = {'NOT': ('sg13g2_inv_1',1440,{'A':(470,1685),'Y':(970,1000)}),
         'NAND2': ('sg13g2_nand2_1',1920,{'A':(1435,1685),'B':(475,1685),'Y':(960,1600)}),
         'NOR2': ('sg13g2_nor2_1',1920,{'A':(515,1685),'B':(1410,1685),'Y':(1020,900)})}


def build(shape=(2,2,2)):
    graph=example(shape)
    if graph['vertices']>128:
        raise ValueError('Reference geometry limited to 128 vertices')
    src=tuple(graph['source']); nodes=[n for n in graph['nodes'] if n!=src]
    nodes.insert(len(nodes)//2,src)
    origins={n:5000+10000*i for i,n in enumerate(nodes)}
    boxes=[]; labels=[]; instances=[]; positions={src:(origins[src]+1000,5000)}
    pins={}; routes=[]
    def rect(layer, net, x1,y1,x2,y2):
        boxes.append(dict(layer=layer,net=net,box=[x1,y1,x2,y2]))
    def wire(layer,net,a,b,width=200):
        x,y=a; u,v=b; h=width//2
        if x!=u and y!=v: raise ValueError('Non-Manhattan segment')
        rect(layer,net,min(x,u)-h,min(y,v)-h,max(x,u)+h,max(y,v)+h)
    def via(which,net,p):
        x,y=p
        lower,upper=('M1','M2') if which=='V1' else ('M2','M3')
        rect(which,net,x-95,y-95,x+95,y+95)
        # Metal1 uses asymmetric enclosure to fit the standard-cell signal pins.
        hx=105 if lower=='M1' else 145
        rect(lower,net,x-hx,y-145,x+hx,y+145)
        ux=105 if which=='V1' else 145
        rect(upper,net,x-ux,y-145,x+ux,y+145)
    for gate in graph['gates']:
        n=gate['vertex']; x=origins[n]; name,width,access=CELLS[gate['kind']]
        instances.append(dict(id=gate['id'],cell=name,origin=[x,0],width=width))
        for pin,(u,v) in access.items(): pins[(gate['id'],pin)]=(x+u,v)
        positions[n]=pins[(gate['id'],'A')]
        via('V1','AIN',positions[n])
    # A distinct horizontal Metal3 lane per edge, connected only at endpoint vias.
    incident={n:[] for n in nodes}
    for k,(u,v) in enumerate(graph['links']):
        y=10000+2000*k; a=(positions[u][0],y); b=(positions[v][0],y)
        wire('M3','AIN',a,b,300); via('V2','AIN',a); via('V2','AIN',b)
        incident[u].append(y); incident[v].append(y)
        routes.append(dict(endpoints=[u,v],track_y=y))
    for n in nodes:
        x,y=positions[n]; lo=min([y]+incident[n]); hi=max([y]+incident[n])
        wire('M2','AIN',(x,lo),(x,hi),200)
    labels.append(dict(layer='M2',net='AIN',point=list(positions[src])))
    # Reference digital chain uses separate lanes below the cell row.
    outputs={g['output']:pins[(g['id'],'Y')] for g in graph['gates']}
    for i,g in enumerate(graph['gates']):
        if g['other_pin'] is None: continue
        b=pins[(g['id'],'B')]; net=g['other_pin']; y=-5000-2000*i
        via('V1',net,b); wire('M2',net,b,(b[0],y)); via('V2',net,(b[0],y))
        a=outputs.get(net)
        if a is None:
            a=(1000,y); labels.append(dict(layer='M3',net=net,point=list(a)))
        else:
            via('V1',net,a); wire('M2',net,a,(a[0],y)); via('V2',net,(a[0],y))
        wire('M3',net,(a[0],y),(b[0],y),300)
    p=outputs[graph['sample_output']]
    labels.append(dict(layer='M1',net='Y_OUT',point=list(p)))
    # Standard-cell supply rails are independent from the analog grid.
    for net,y in [('VSS',0),('VDD',3780)]:
        wire('M1',net,(5000,y),(max(origins.values())+1920,y),440)
        labels.append(dict(layer='M1',net=net,point=[5000,y]))
    return dict(pdk='ihp-sg13g2',units='nm',qualified=False,shape=list(shape),
                graph=graph,instances=instances,boxes=boxes,labels=labels,edge_routes=routes,
                direct_grid_gnd=False)


def export_oasis(plan, library_path, output):
    """Import actual standard-cell transistor layouts and add reference routes."""
    import klayout.db as db
    lib=db.Layout(); lib.read(str(library_path))
    dst=db.Layout(); dst.dbu=lib.dbu; top=dst.create_cell('OMEGA2_REFERENCE_NOT_SIGNOFF')
    def coord(n): return round(n/(1000*dst.dbu))
    refs={}
    for i in plan['instances']:
        name=i['cell']
        if name not in refs:
            cell=lib.cell(name)
            if cell is None: raise ValueError('Missing PDK cell: '+name)
            target=dst.create_cell(name); target.copy_tree(cell); refs[name]=target
        x,y=map(coord,i['origin'])
        top.insert(db.CellInstArray(refs[name].cell_index(),db.Trans(x,y)))
    for b in plan['boxes']:
        layer=dst.layer(*LAYERS[b['layer']]); top.shapes(layer).insert(db.Box(*map(coord,b['box'])))
    # Internal library pin names are not external ports of this assembled circuit.
    for metal in (8,10,30,50,67,126,134):
        for purpose in (2,25):
            layer=dst.layer(metal,purpose)
            for cell in dst.each_cell():
                if cell.cell_index()!=top.cell_index():
                    cell.shapes(layer).clear()
    # IHP pin geometry is datatype 2; text is datatype 25.
    for item in plan['labels']:
        metal=LAYERS[item['layer']][0]; x,y=map(coord,item['point'])
        h=coord(50)
        top.shapes(dst.layer(metal,2)).insert(db.Box(x-h,y-h,x+h,y+h))
        top.shapes(dst.layer(metal,25)).insert(db.Text(item['net'],db.Trans(x,y)))
    dst.write(str(output))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,default=Path('runs/physical_reference'))
    ap.add_argument('--cell-gds',type=Path,help='IHP SG13G2 standard-cell GDS library')
    args=ap.parse_args(); args.out.mkdir(parents=True,exist_ok=True)
    plan=build(); (args.out/'routing.json').write_text(json.dumps(plan,indent=2)+'\n')
    if args.cell_gds:
        export_oasis(plan,args.cell_gds,args.out/'omega2_reference_NOT_SIGNOFF.oas')
    print('Reference only; DRC/LVS/PEX and foundry sign-off not performed')

if __name__=='__main__': main()
