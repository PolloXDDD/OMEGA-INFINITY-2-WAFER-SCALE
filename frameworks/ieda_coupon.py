"""Generate independent iEDA LEF/DEF reader coupon using pinned GT2N LEF.

Two actual named standard-cell instances, deliberately unrouted. This checks
data interchange, not the physical routing of the analog graph.
"""
import argparse,json,re,shutil
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument("--pdk",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    lef=a.pdk/"lef/tt/gt2_6t_w13_svt.lef"
    tech=a.pdk/"techlib/gt2_tech.lef"
    shutil.copyfile(lef,a.out/"cells.lef");shutil.copyfile(tech,a.out/"tech.lef")
    names=re.findall(r"(?m)^MACRO\s+(\S+)",lef.read_text())
    inv=next(n for n in names if re.search(r"_inv_x1_",n,re.I))
    nand=next(n for n in names if re.search(r"_nand2_x1_",n,re.I))
    (a.out/"coupon.def").write_text(f"""VERSION 5.8 ;
DIVIDERCHAR "/" ;
BUSBITCHARS "[]" ;
DESIGN omega_interchange ;
UNITS DISTANCE MICRONS 1000 ;
DIEAREA ( 0 0 ) ( 5040 2880 ) ;
COMPONENTS 2 ;
- u0 {inv} + PLACED ( 252 144 ) N ;
- u1 {nand} + PLACED ( 504 144 ) N ;
END COMPONENTS
PINS 0 ;
END PINS
NETS 1 ;
- n0 ( u0 Y ) ( u1 B ) ;
END NETS
END DESIGN
""")
    cfg={"INPUT":{"tech_lef_path":"","lef_paths":"","def_path":"","verilog_path":"","lib_path":"","sdc_path":""},"OUTPUT":{"output_dir_path":"/work"},"LayerSettings":{"routing_layer_1st":"M0"}}
    (a.out/"db.json").write_text(json.dumps(cfg))
    (a.out/"readback.tcl").write_text("""db_init -config /work/db.json -output_dir_path /work
tech_lef_init -path /work/tech.lef
lef_init -path /work/cells.lef
def_init -path /work/coupon.def
def_save -path /work/readback.def
exit
""")
if __name__=="__main__":main()
