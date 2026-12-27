"""Fuentes congeladas; no importa lectores de adquisición ni estimadores."""
import csv
import hashlib
import json
from pathlib import Path
from functools import lru_cache

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
RESULT=BASE/"results"
RUNS=[RESULT/s for s in (
    "phase0_audit/run_20261122_000655","phase1_signal_quality/run_20261122_012435",
    "phase2_exploratory/run_20261122_115126","phase3_separability/run_20261122_161348",
    "phase4_longitudinal/run_20261123_013001")]
SUMMARY=["08_summary.json"]+["summary.json"]*4
def obj(path):return json.loads(path.read_text(encoding="utf-8-sig"))
def stream(path):
    with path.open(encoding="utf-8-sig",newline="") as source:yield from csv.DictReader(source)
@lru_cache(None)
def records(i,name):return list(stream(RUNS[i]/name))
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def dump(path,value):path.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2),encoding="utf8")
def table(path,rows):
    with path.open("w",encoding="utf8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader();writer.writerows(rows)
def check(condition,detail):
    if not condition:raise ValueError(detail)
def snapshot():
    historical={str(i)+"/"+p.relative_to(root).as_posix():sha(p) for i,root in enumerate(RUNS) for p in root.rglob("*") if p.is_file()}
    manifest=records(0,"11_provenance_manifest.csv")
    paths={r["file_id"]:r["source"] for r in records(0,"private/files.csv")}
    raw={}
    for r in manifest:
        fid=r["file_id"]
        p=(BASE/"data_acquisition"/paths[fid]).resolve()
        check(p.is_relative_to((BASE/"data_acquisition").resolve()),"Fuera de alcance")
        if p.suffix.lower()==".mat":
            raw[fid]=sha(p);check(raw[fid]==r["sha256"],fid+" integridad")
    return historical,raw
def digest_dict(d):
    return hashlib.sha256(json.dumps(d,sort_keys=True).encode()).hexdigest()
