"""Verificación independiente a partir de CSV exportados. Opción de comparación entre corridas."""
import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path
from sources import F0, read_json, rows, sha


def verify(run, previous=None):
    summary=read_json(run/"summary.json")
    trials=rows(run/"temporal_trials.csv")
    elig=rows(run/"eligibility.csv")
    prior={r["file_id"]:r for r in rows(F0/"03_trials.csv")}
    assert len(trials)==len(elig)==len(prior)==len({r["file_id"] for r in trials})
    assert set(prior)=={r["file_id"] for r in elig}=={r["file_id"] for r in trials}
    for r in trials:
        o=prior[r["file_id"]]
        assert int(r["samples"])==sum(int(r[k]) for k in ("before","inside","after"))==int(o["sample_count"])
        assert int(r["before"])+int(r["after"])==int(o["outside_stimulus_clock_samples"])
    for e in elig:
        assert int(e["A_samples"])>=int(e["B_samples"])>=int(e["C_samples"])
        for subset in "BC":
            spans=[tuple(map(int,seg.split("-"))) for seg in e[subset+"_rows_1based"].split("|") if seg]
            assert sum(b-a+1 for a,b in spans)==int(e[subset+"_samples"])
            assert all(1<=a<=b<=int(e["A_samples"]) for a,b in spans)
    for r in summary["subsets"]:
        st=r["subset"]
        v=[e for e in elig if e["cohort"]==r["cohort"] and e[st]=="True"]
        assert len(v)==r["trials"] and sum(int(e[st+"_samples"]) for e in v)==r["samples"]
    # Las ventanas, incluida la última cola, particionan cada archivo y canal.
    sample_counts=Counter()
    with (run/"channel_windows.csv").open(encoding="utf8",newline="") as f:
        for w in csv.DictReader(f):
            key=(w["file_id"],w["channel"])
            assert int(w["first_sample"])==sample_counts[key]+1
            sample_counts[key]=int(w["last_sample"])
    for q in rows(run/"channel_metrics.csv"):
        assert sample_counts[q["file_id"],q["channel"]]==int(q["n"])
    figures=read_json(run/"figures/manifest.json")
    assert len(figures)==16
    for f in figures:
        assert sha(run/"figures"/f["file"])==f["sha256"]
        assert all(sha(run/name)==digest for name,digest in f["source_tables"].items())
    # Los IDs seudónimos son admisibles; alias y rutas del equipo quedan en Fase 0 privada.
    aliases=[r["alias"].strip() for r in rows(F0/"private/approved.csv")]
    forbidden=re.compile(r"[A-Za-z]:[\\/]|"+("|".join(re.escape(s) for s in aliases if s)),re.I)
    for path in run.rglob("*"):
        if path.suffix in (".csv",".md",".json",".txt"):
            with path.open(encoding="utf-8-sig") as stream:
                assert not any(forbidden.search(line) for line in stream),path.name
    if previous:
        names=sorted([p.name for p in run.glob("*.csv")]+[p.name for p in run.glob("*.md")]+["summary.json"])
        for name in names:
            assert sha(run/name)==sha(previous/name),name
        for f in figures:
            assert sha(run/"figures"/f["file"])==sha(previous/"figures"/f["file"]),f["file"]
    return dict(trials=len(trials),file_channel_windows_verified=len(sample_counts),figure_exports=len(figures),
                public_text_identity_scan="PASS",independent_run=previous.name if previous else None,
                identical_tables_reports_summary_and_figures=bool(previous))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("run",type=Path)
    parser.add_argument("--compare",type=Path)
    parser.add_argument("--record",action="store_true")
    args=parser.parse_args()
    result=verify(args.run,args.compare)
    if args.record:
        with (args.run/"verification.json").open("x",encoding="utf8") as output:
            json.dump(result,output,indent=2)
    print(result)
