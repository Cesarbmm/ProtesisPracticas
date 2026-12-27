"""Comprobación independiente desde las tablas persistidas, sin leer señales."""
import argparse
import csv
import json
import re
from collections import Counter,defaultdict
from pathlib import Path
from statistics import median
from characterize import F0,F1,read_json,rows,sha


def verify(run, compare=None):
    s=read_json(run/"summary.json")
    assert s["status"]=="PHASE2_COMPLETE"
    elig=rows(run/"phase_eligibility.csv")
    index={(e["file_id"],e["phase"]):e for e in elig}
    assert len(index)==len(elig)
    hist=rows(F1/"eligibility.csv")
    population={r["file_id"] for r in hist if r["cohort"]=="principal"}
    strict={r["file_id"] for r in hist if r["cohort"]=="principal" and r["C"]=="True"}
    assert {k[0] for k in index}==population and {r["file_id"] for r in elig if r["strict"]=="True"}==strict
    counts=Counter(r["phase"] for r in elig if r["selected"]=="True")
    assert all(counts[k]==v["trials"] for k,v in s["phase_counts"].items())
    nwin=0
    seen=set()
    with (run/"phase_windows.csv").open(encoding="utf8",newline="") as stream:
        for w in csv.DictReader(stream):
            k=w["file_id"],w["phase"]
            first,last=int(w["first"]),int(w["last"])
            ranges=index[k]["rows_1based"].split("|")
            assert last-first==49 and any(int(x.split("-")[0])<=first and last<=int(x.split("-")[1]) for x in ranges if x)
            key=(*k,w["channel"],w["bin"])
            assert key not in seen
            seen.add(key);nwin+=1
    for res in rows(run/"paired_summary.csv"):
        if res["policy"]!="selected" or res["mode"]!="phase":continue
        per_file=defaultdict(list)
        for r in rows(run/"paired_prepare_move.csv"):
            if (r["policy"],r["mode"])==("selected","phase"):
                per_file[(r["subject"],r["session"],r["file_id"])].append(float(r["prepare"])-float(r["move"]))
        per_cap=defaultdict(list)
        for (subject,cap,fid),vals in per_file.items():per_cap[subject,cap].append(median(vals))
        per_subject=defaultdict(list)
        for (subject,cap),vals in per_cap.items():per_subject[subject].append(median(vals))
        assert abs(median([median(z) for z in per_subject.values()])-float(res["median"]))<1e-13
    figs=read_json(run/"figures/manifest.json")
    assert len(figs)==18
    for f in figs:
        assert sha(run/"figures"/f["file"])==f["sha256"] and all(sha(run/k)==v for k,v in f["inputs"].items())
    aliases=[r["alias"] for r in rows(F0/"private/approved.csv")]
    pattern=re.compile(r"[A-Za-z]:[\\/]|"+"|".join(re.escape(x) for x in aliases if x),re.I)
    for path in run.rglob("*"):
        if path.suffix in (".csv",".json",".md",".txt"):
            with path.open(encoding="utf-8-sig") as stream:
                assert not any(pattern.search(line) for line in stream),path.name
    if compare:
        files=[*run.glob("*.csv"),*run.glob("*.md"),run/"summary.json",*(run/"figures").iterdir()]
        assert all(sha(f)==sha(compare/f.relative_to(run)) for f in files)
    return dict(trials=len(population),windows_by_channel=nwin,phase_masks=len(index),figure_exports=len(figs),
                text_privacy_check="PASS",compared_run=compare.name if compare else None)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("run",type=Path)
    p.add_argument("--compare",type=Path)
    p.add_argument("--record",action="store_true")
    a=p.parse_args()
    result=verify(a.run,a.compare)
    if a.record:
        with (a.run/"verification.json").open("x",encoding="utf8") as f:
            json.dump(result,f,indent=2)
    print(result)
