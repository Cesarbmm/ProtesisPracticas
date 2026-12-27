import argparse
import importlib.metadata
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime,timedelta,timezone
from pathlib import Path
from threadpoolctl import threadpool_limits
from features3 import CODE,F0,F1,F2,HERE,ROOT,PLAN,derive,read_json,rows,save_json,sha

DEST=CODE/"results/phase3_separability"


def snapshot():
    return {f"{root.name}/{p.relative_to(root).as_posix()}":sha(p)
            for root in (F0,F1,F2) for p in root.rglob("*") if p.is_file()}


def prepare():
    run=DEST/datetime.now(timezone(timedelta(hours=-5))).strftime("run_%Y%m%d_%H%M%S")
    run.mkdir(parents=True,exist_ok=False)
    save_json(run/"summary.json",dict(status="PHASE3_PARTIAL",stage="preparación"))
    save_json(run/"evaluation_plan.json",PLAN)
    hist=snapshot()
    with tempfile.TemporaryDirectory(prefix="myo_f3_") as t:
        rr,ww,jobs,meta=derive(Path(t),run)
    assert all(sha(Path(j["path"]))==meta[j["id"]]["sha256"] for j in jobs)
    (run/"private").mkdir()
    save_json(run/"private/history.json",hist)
    save_json(run/"inputs.json",dict(phase2=F2.name,source_files={j["id"]:meta[j["id"]]["sha256"] for j in jobs},
              frozen={name:sha(run/name) for name in ("trials.csv","features.csv","evaluation_plan.json")}))
    print(run.name,"extracción verificada",len(rr),flush=True)
    return run


def evaluate(run):
    from modeling import experiments
    inp=read_json(run/"inputs.json")
    assert run.resolve().parent==DEST.resolve() and not (run/"predictions.csv").exists()
    assert all(sha(run/n)==h for n,h in inp["frozen"].items()) and read_json(run/"evaluation_plan.json")==PLAN
    tests=subprocess.run([sys.executable,"-B","-m","unittest","discover","-s",str(HERE),"-p","test_phase3.py","-v"],capture_output=True,text=True)
    assert tests.returncode==0 and "Ran 0 tests" not in tests.stderr,tests.stderr
    (run/"tests.txt").write_text(tests.stderr,encoding="utf8")
    rr=rows(run/"trials.csv");ww=rows(run/"features.csv")
    for r in rr:
        r["strict"]=r["strict"]=="True"
    for w in ww:
        for k in ("allowed","strict_channels"):w[k]=json.loads(w[k])
        for k in ("first","last","n"):w[k]=int(w[k])
        for k in list(w):
            if k.startswith("ch"):
                if w[k]:w[k]=float(w[k])
                else:del w[k]
    with threadpool_limits(limits=1):
        experiments(run,rr,ww)
    finalize(run)


def finalize(run):
    from outputs import publish
    from verify3 import verify
    assert run.resolve().parent==DEST.resolve() and read_json(run/"summary.json")["status"]=="PHASE3_PARTIAL"
    inp=read_json(run/"inputs.json")
    assert read_json(run/"evaluation_plan.json")==PLAN and all(sha(run/n)==h for n,h in inp["frozen"].items())
    validation=verify(run)
    summary=publish(run)
    history=read_json(run/"private/history.json")
    assert history==snapshot()
    links={r["file_id"]:ROOT/r["source"] for r in rows(F0/"private/files.csv")}
    assert all(sha(links[fid])==h for fid,h in inp["source_files"].items())
    save_json(run/"provenance.json",dict(code={p.name:sha(p) for p in HERE.iterdir() if p.is_file()},
        python=sys.version.split()[0],versions={k:importlib.metadata.version(k) for k in ("scikit-learn","numpy","matplotlib","scipy","threadpoolctl")},
        git_head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=HERE,text=True).strip(),
        unchanged_historical_files=len(history),unchanged_mat=len(inp["source_files"]),plan_sha256=sha(run/"evaluation_plan.json"),
        figures={p.name:sha(p) for p in (run/"figures").iterdir()}))
    save_json(run/"validation.json",validation)
    save_json(run/"summary.json",dict(status="PHASE3_COMPLETE",**summary))
    print(run.name,"PHASE3_COMPLETE",flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    g=ap.add_mutually_exclusive_group()
    g.add_argument("--extract-only",action="store_true")
    g.add_argument("--evaluate",type=Path)
    g.add_argument("--finalize",type=Path)
    args=ap.parse_args()
    if args.finalize:finalize(args.finalize)
    else:
        run=args.evaluate or prepare()
        if not args.extract_only:evaluate(run)
