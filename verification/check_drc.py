"""Inspect actual DRC report databases; missing reports are errors."""
import argparse
from pathlib import Path
import klayout.rdb as rdb

p = argparse.ArgumentParser()
p.add_argument("directory", type=Path)
a = p.parse_args()
reports = sorted(a.directory.rglob("*.lyrdb"))
if not reports:
    raise SystemExit("DRC report missing")
total = 0
for path in reports:
    report = rdb.ReportDatabase("drc")
    report.load(str(path))
    count = report.num_items()
    print(f"{path}: {count} markers")
    total += count
print(f"Total markers across reports: {total}")
raise SystemExit(1 if total else 0)
