"""Optimize sublattice orientation on the unmodified two-tier diamond."""
from collections import Counter
from itertools import accumulate,product
import json
import math
from pathlib import Path
from original_projection_search import tile
from omega_architecture import summary,TARGET,example


def evaluate(shape,w,h,mask,check=False):
    a,n,m=shape
    depth=w*h//2
    tiers=a//depth
    assert tiers==2 and a==2*depth
    order=tile(w,h,"snake")
    def offset(t,y,z,i,s):
        flip=((y&1) if mask&1 else 0)^((z&1) if mask&2 else 0)
        k=2*i+(s^flip)
        return order[k if not t else -1-k]
    def project(node):
        x,y,z,s=node
        t,i=divmod(x,depth)
        u,v=offset(t,y,z,i,s)
        return t,w*y+u,h*z+v
    hist=Counter()
    profiles={}
    for t,yp,zp in product(range(tiers),range(2),range(2)):
        counts=Counter()
        for i in range(depth):
            u=offset(t,yp,zp,i,0)
            for dy,dz in ((0,0),(-1,0),(0,-1)):
                v=offset(t,yp+dy,zp+dz,i,1)
                counts[u,v,dy,dz]+=1
            if i:
                v=offset(t,yp,zp,i-1,1)
                counts[u,v,0,0]+=1
        for (u,v,dy,dz),freq in counts.items():
            def multiplicity(size,parity,shift):
                return len(range(parity,size,2)) - int(shift==-1 and parity==0)
            copies=multiplicity(n,yp,dy)*multiplicity(m,zp,dz)
            x=abs(v[0]+w*dy-u[0])
            y=abs(v[1]+h*dz-u[1])
            hist[x,y,0]+=freq*copies
            for axis,(width,blocks,parity,perp) in enumerate(((w,n,yp,multiplicity(m,zp,dz)),
                                                            (h,m,zp,multiplicity(n,yp,dy)))):
                # All same-parity interior blocks are translationally identical.
                for block in {0,1,2,blocks-2,blocks-1}:
                    if not 0<=block<blocks:
                        continue
                    key=(t,axis,block)
                    if key not in profiles:
                        profiles[key]=[0]*(width+1)
                    shifts=(dy,dz)[axis]
                    for origin in (block-1,block,block+1):
                        if origin%2!=parity or not 0<=origin<blocks or not 0<=origin+shifts<blocks:
                            continue
                        p=(origin-block)*width+u[axis]
                        q=(origin-block+shifts)*width+v[axis]
                        lo=max(0,min(p,q)+1)
                        hi=min(width-1,max(p,q))
                        if lo<=hi:
                            line=profiles[key]
                            line[lo]+=freq*perp
                            line[hi+1]-=freq*perp
    for yp,zp in product(range(2),repeat=2):
        assert offset(0,yp,zp,depth-1,1)==offset(1,yp,zp,0,0)
    hist[0,0,1]+=n*m
    total=sum(hist.values())
    assert total==summary(shape)["edges"]
    peak=[max(max(accumulate(v[:-1])) for (t,d,b),v in profiles.items() if d==axis) for axis in (0,1)]
    if check:
        sample=example(shape)
        assert len({project(v) for v in sample["nodes"]})==sample["vertices"]
        pairs=[(project(u),project(v)) for u,v in sample["links"]]
        actual=Counter((abs(u[1]-v[1]),abs(u[2]-v[2]),int(u[0]!=v[0])) for u,v in pairs)
        assert actual==hist
        for d in (0,1):
            p=d+1
            direct=max(sum(u[0]==v[0]==t and min(u[p],v[p])<k<=max(u[p],v[p]) for u,v in pairs)
                       for t in (0,1) for k in range((w*n,h*m)[d]))
            assert direct==peak[d]
    lengths={(x,y,t):x*207000/(w*n)+y*207000/(h*m) for x,y,t in hist}
    mean=sum(lengths[k]*num for k,num in hist.items())/total
    return dict(parity_mask=mask,edge_count=total,peak_cut_HV=peak,intertier_edges=n*m,
                planar_bends=sum(num for (x,y,t),num in hist.items() if x and y),
                mean_planar_um=mean,planar_sigma_um=math.sqrt(sum((lengths[k]-mean)**2*num for k,num in hist.items())/total))


if __name__=="__main__":
    results=[]
    for mask in range(4):
        evaluate((8,5,6),4,2,mask,True)
        row=evaluate(TARGET,50,100,mask)
        results.append(row)
        print("PARITY",json.dumps(row))
    folder=Path("runs/parity-search")
    folder.mkdir(parents=True,exist_ok=True)
    (folder/"result.json").write_text(json.dumps(results,indent=2))
