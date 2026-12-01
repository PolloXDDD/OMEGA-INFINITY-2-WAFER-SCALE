"""Run SiliconCompiler's supported target on the existing bounded SAT RTL.

No full-wafer synthesis. Never import generated digital GDS into the custom
analog wafer until the PDK revision, cell views and interfaces match.
"""
import argparse,json,os
from pathlib import Path
from importlib.metadata import version
from siliconcompiler import ASIC,Design
from siliconcompiler.targets import gt2n_demo,icsprout55_demo
ROOT=Path(__file__).resolve().parents[1]
TOP="tt_um_polloxddd_omega_infinity_2"
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--pdk",choices=["gt2n","icsprout55"],required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--configure-only",action="store_true")
    a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    # Keep all output and data sources under repository root for Docker mounts.
    os.chdir(ROOT)
    design=Design(TOP)
    design.set_dataroot("omega",str(ROOT/"README.md"))
    design.set_topmodule(TOP,fileset="rtl")
    for f in ("src/project.v","src/omega_sat_reference.v"):
        design.add_file(f,dataroot="omega",fileset="rtl")
    design.add_file("frameworks/omega.sdc",dataroot="omega",fileset="sdc")
    project=ASIC(design);project.add_fileset(["rtl","sdc"])
    (gt2n_demo if a.pdk=="gt2n" else icsprout55_demo)(project)
    if a.pdk=="gt2n":
        project.constraint.area.set_density(5)
        project.constraint.area.set_coremargin(5.04)
    project.option.scheduler.set_name("docker")
    result=dict(pdk=a.pdk,siliconcompiler=version("siliconcompiler"),
                lambdapdk=version("lambdapdk"),scope="bounded digital reference",
                qualified_signoff=False,wafer_compatible=False)
    (out/"configuration.json").write_text(json.dumps(result,indent=2)+"\n")
    if a.configure_only:return
    # SC's actual build directory is retained by the CI artifact.
    success=project.run()
    if success is False:raise RuntimeError("SiliconCompiler failed")
    project.summary()
    files=list((ROOT/"build").rglob("*.gds"))+list((ROOT/"build").rglob("*.gds.gz"))
    if not files:raise RuntimeError("No generated GDS found")
    result.update(flow_completed=True,gds=[str(f.relative_to(ROOT)) for f in files])
    (out/"result.json").write_text(json.dumps(result,indent=2)+"\n")
if __name__=="__main__":main()
