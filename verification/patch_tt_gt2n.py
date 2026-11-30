"""Register GT2N in the original Tiny Tapeout viewer (schematic Z stack)."""
import argparse,json
from pathlib import Path

ORDER=["BRDL","BM4","BV3","BM3","BV2","BM2","BV1","BM1","BV0","BPR","VBPR",
       "NWELL","ACT","NSEL","PSEL","GATE","GCUT","DUMMY","SDCON","VG","VSD"]
for i in range(14):
    ORDER.append("M"+str(i))
    if i<13:ORDER.append("V"+str(i))
ORDER.append("V13");ORDER.append("RDL")
def main():
    p=argparse.ArgumentParser();p.add_argument("viewer",type=Path);p.add_argument("pdk",type=Path);a=p.parse_args()
    mapping={}
    for line in (a.pdk/"techlib/gt2_techfile.layermap").read_text().splitlines():
        f=line.split()
        if len(f)==4 and f[1]=="drawing":mapping[f[0]]=int(f[2])
    colors=[[.3,.6,.9,1],[.86,.65,.3,1],[.52,.75,.57,1],[.66,.52,.8,1]]
    entries=[dict(layer_number=mapping[n],layer_datatype=0,name=n,zmin=i*.025,
              zmax=i*.025+.018,color=colors[i%4]) for i,n in enumerate(ORDER) if n in mapping]
    file=a.viewer/"src/pdk_layers.js"
    file.write_text(file.read_text()+"\n// OMEGA GT2N visualization; schematic Z, not calibrated.\nPDK_LAYERS.GT2N = "+json.dumps(entries)+";\n")
if __name__=="__main__":main()
