"""Inventory the actual pinned public PDK files without claiming a runnable flow."""
import json,os,urllib.request
from pathlib import Path
lock=json.loads(Path("frameworks/lock.json").read_text())
out=Path("runs/framework-inventory");out.mkdir(parents=True,exist_ok=True)
results=[]
for t in lock["tools"]:
    if t["repo"] not in ("PHIMO-Group/PKP3","xuguangsun/2D-customized-PDK","openecos-projects/icsprout55-pdk"):continue
    url=f"https://api.github.com/repos/{t['repo']}/git/trees/{t['commit']}?recursive=1"
    headers={"Accept":"application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):headers["Authorization"]="Bearer "+os.environ["GITHUB_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=60) as response:tree=json.load(response)
    files=[n["path"] for n in tree["tree"] if n["type"]=="blob"]
    counts={ext:sum(f.lower().endswith(ext) for f in files) for ext in (".lef",".lib",".gds",".oas",".va",".v",".cdl",".sp",".tcl",".tf",".itf",".rs",".drc")}
    results.append(dict(repo=t["repo"],commit=t["commit"],file_count=len(files),truncated=tree.get("truncated"),suffix_counts=counts,files=files,flow_executed=False))
(out/"inventory.json").write_text(json.dumps(results,indent=2)+"\n")
print(json.dumps([{k:v for k,v in x.items() if k!="files"} for x in results],indent=2))
