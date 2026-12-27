import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import subprocess
import numpy as np
from cohort import F0,F3,HERE,read_json,rows,save_json,sha
from transfer import label,validate

def check(run,replica):
    assert run.resolve()!=replica.resolve()
    assert all(read_json(p/"summary.json")["status"]=="PHASE4_COMPLETE" for p in (run,replica))
    intended=sorted([*run.glob("*.csv"),*run.glob("*.md"),*run.glob("figures/*"),
        *(run/k for k in ("summary.json","plan.json","partitions.json","source_integrity.json"))])
    for p in intended:assert sha(p)==sha(replica/p.relative_to(run)),p.name
    meta={r["file_id"]:r for r in rows(F3/"trials.csv")}
    pairs={r["pair"]:r for r in rows(run/"longitudinal_pairs.csv")}
    key=lambda r:(r["pair"],r["scenario"],r["variant"],r["task"])
    folds={key(r):r for r in read_json(run/"partitions.json")}
    preds=defaultdict(list)
    for r in rows(run/"prediction_by_trial.csv"):preds[key(r)].append(r)
    assert set(folds)==set(preds)
    performance={key(r):r for r in rows(run/"transfer_metrics.csv")}
    for k,f in folds.items():
        p=pairs[f["pair"]];train,test,cal=[f[x] for x in ("train","test","calibration")]
        if f["scenario"]=="LOSO_unseen":
            assert all(meta[i]["subject"]!=p["subject"] for i in train) and not set(train)&set(test)
        else:validate(train,test,cal,meta,p,f["scenario"])
        assert [r["file_id"] for r in preds[k]]==test
        actual=defaultdict(list)
        for r in preds[k]:
            assert label(f["task"],meta[r["file_id"]])==r["actual"]
            actual[r["actual"]].append(int(r["actual"]==r["predicted"]))
        assert np.isclose(np.mean([np.mean(x) for x in actual.values()]),float(performance[k]["ba"]))
        if f["scenario"] in ("C_1","C_2","A_within"):
            assert test==folds[f["pair"],"B_transfer","reference",f["task"]]["test"]
        if f["scenario"].startswith("C_"):
            assert set(Counter(meta[i]["condition"] for i in cal).values())=={int(f["scenario"][-1])}
    manifest=read_json(run/"figures/manifest.json")
    assert len(manifest)==18
    for r in manifest:
        path=run/"figures"/r["file"]
        assert sha(path)==r["sha256"] and all(sha(run/name)==h for name,h in r["sources"].items())
        if path.suffix==".pdf":
            info=subprocess.check_output(["pdfinfo",str(path)],encoding="utf8",errors="replace")
            assert any(l.startswith("Pages:") and l.split()[-1]=="1" for l in info.splitlines())
    for name in ("feature_stability","channel_similarity","within_between_variability"):
        data=rows(run/(name+".csv"))
        assert all(int(r["n_channels"])==8 and int(r["n_earlier"])==int(r["n_later"])==6 for r in data)
        assert len(data)==len(pairs)*8*3*(8 if name=="feature_stability" else 1)
    people=rows(run/"participant_results.csv");main=[p for p in people if p["cohort"]=="principal"]
    assert len(set(p["subject"] for p in main))==len(main)==9
    summary=read_json(run/"summary.json")
    for scenario,entry in summary["common_test_direction"].items():assert np.isclose(np.mean([float(p[scenario]) for p in main]),entry["mean"])
    assert np.isclose(np.median([float(p["rms_r"]) for p in main]),summary["primary_signal"]["median"])
    alias=[r["alias"].strip().casefold() for r in rows(F0/"private/approved.csv")]
    public=[p for p in run.rglob("*") if p.suffix in (".json",".csv",".md",".txt")]
    for p in public:
        text=p.read_text(encoding="utf8").casefold()
        assert ":\\users\\" not in text and ":/users/" not in text and all(a not in text for a in alias if len(a)>3),p.name
    save_json(run/"reproducibility.json",dict(replica=replica.name,identical_files={p.relative_to(run).as_posix():sha(p) for p in intended},
        verified_splits=len(folds),verified_predictions=sum(map(len,preds.values())),public_texts_checked=len(public),
        code={p.name:sha(p) for p in HERE.iterdir() if p.is_file()},verified_pdf=9))

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("run",type=Path);ap.add_argument("replica",type=Path)
    args=ap.parse_args();check(args.run,args.replica)
