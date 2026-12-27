import argparse
import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
from datetime import datetime,timedelta,timezone
from pathlib import Path
from threadpoolctl import threadpool_limits
from cohort import CODE,F0,F1,F2,F3,HERE,PLAN,ROOT,load_data,pairs_from_design,read_json,rows,save_json,sha,table
from stability import compare
from transfer import evaluate

DEST=CODE/"results/phase4_longitudinal"

def fingerprint():
    approved=read_json(F3/"inputs.json")["source_files"]
    files=rows(F0/"private/files.csv")
    raw={}
    for r in files:
        fid=r["file_id"]
        if fid not in approved:continue
        path=(ROOT/r["source"]).resolve()
        assert path.is_relative_to(ROOT)
        if path.suffix.lower()==".mat":
            digest=sha(path)
            assert digest==approved[fid],fid
            raw[fid]=digest
    assert set(raw)==set(approved)
    history={f"{root.name}/{p.relative_to(root).as_posix()}":sha(p) for root in (F0,F1,F2,F3) for p in root.rglob("*") if p.is_file()}
    def stamp(d):return hashlib.sha256(json.dumps(d,sort_keys=True).encode()).hexdigest()
    return dict(mat_files=len(raw),historical_files=len(history),raw_digest=stamp(raw),historical_digest=stamp(history))

def prepare():
    run=DEST/datetime.now(timezone(timedelta(hours=-5))).strftime("run_%Y%m%d_%H%M%S")
    run.mkdir(parents=True,exist_ok=False)
    save_json(run/"summary.json",dict(status="PHASE4_PARTIAL"))
    save_json(run/"plan.json",PLAN)
    before=fingerprint();save_json(run/"source_integrity.json",before)
    trials,windows,cov=load_data();pairs=pairs_from_design(trials,windows,cov)
    table(run/"longitudinal_pairs.csv",pairs)
    with threadpool_limits(limits=1):scores,pred,issues=evaluate(run,pairs,trials,windows)
    fs,sim,var,signal_issues=compare(run,pairs,trials,windows)
    table(run/"anomalies.csv",issues+signal_issues,("pair","check","detail","available"))
    print(run.name,"tablas longitudinales generadas",flush=True)
    return run

def finish(run):
    from publication import publish
    assert run.resolve().parent==DEST.resolve() and read_json(run/"summary.json")["status"]=="PHASE4_PARTIAL"
    assert read_json(run/"plan.json")==PLAN
    test=subprocess.run([sys.executable,"-B","-m","unittest","discover","-s",str(HERE),"-p","test_phase4.py","-v"],text=True,capture_output=True)
    assert test.returncode==0 and "Ran 0 tests" not in test.stderr,test.stderr
    (run/"tests.txt").write_text(test.stderr,encoding="utf8")
    summary=publish(run)
    assert fingerprint()==read_json(run/"source_integrity.json")
    save_json(run/"provenance.json",dict(code={p.name:sha(p) for p in HERE.glob("*") if p.is_file()},
        phase3=F3.name,git_head=subprocess.check_output(["git","rev-parse","HEAD"],text=True,cwd=HERE).strip(),
        python=sys.version.split()[0],packages={k:importlib.metadata.version(k) for k in ("numpy","scipy","scikit-learn","matplotlib","threadpoolctl")},
        plan_sha256=sha(run/"plan.json"),historical_and_raw_verified=True,
        tables={p.name:sha(p) for p in run.glob("*.csv")},partitions_sha256=sha(run/"partitions.json")))
    save_json(run/"summary.json",dict(status="PHASE4_COMPLETE",**summary))
    print(run.name,"PHASE4_COMPLETE",flush=True)

if __name__=="__main__":
    ap=argparse.ArgumentParser();g=ap.add_mutually_exclusive_group()
    g.add_argument("--tables-only",action="store_true");g.add_argument("--finish",type=Path)
    args=ap.parse_args();run=args.finish or prepare()
    if not args.tables_only:finish(run)
