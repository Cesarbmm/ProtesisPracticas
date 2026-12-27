import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime,timedelta,timezone
from pathlib import Path
import numpy as np
import matplotlib

from characterize import CODE,F0,F1,HERE,CFG,ROOT,characterize,listing,read_json,save_json,sha,sources
from aggregate import analyze
from contrasts import compare
from visuals import render


def main():
    tests=subprocess.run([sys.executable,"-B","-m","unittest","discover","-s",str(HERE),"-p","test_phase2.py","-v"],capture_output=True,text=True)
    if tests.returncode or "Ran 0 tests" in tests.stderr:
        raise RuntimeError(tests.stderr)
    run=CODE/"results/phase2_exploratory"/datetime.now(timezone(timedelta(hours=-5))).strftime("run_%Y%m%d_%H%M%S")
    run.mkdir(parents=True,exist_ok=False)
    save_json(run/"summary.json",{"status":"PHASE2_PARTIAL","stage":"iniciada"})
    histories={p:sha(p) for root in (F0,F1) for p in root.rglob("*") if p.is_file()}
    assert read_json(F1/"summary.json")["status"]=="PHASE1_COMPLETE"
    before=listing(ROOT)
    jobs,inputs=sources()
    primary=[j for j in jobs if inputs[j["id"]]["role"]=="trial" and inputs[j["id"]]["cohort"]=="principal"]
    print(run.name,len(primary),"MAT",flush=True)
    with tempfile.TemporaryDirectory(prefix="myo_f2_") as tmp:
        elig,v,w,spectra=characterize(Path(tmp),run,primary,inputs)
    ag=analyze(run,elig,v)
    ex=compare(run,ag[5],spectra,v)
    render(run,elig,v,w,ag,ex)
    from reporting2 import report
    result=report(run,elig,v,w,ag,ex)
    assert before==listing(ROOT)
    assert all(sha(Path(j["path"]))==inputs[j["id"]]["sha256"] for j in primary)
    assert all(sha(p)==val for p,val in histories.items())
    assert set(histories)=={p for root in (F0,F1) for p in root.rglob("*") if p.is_file()}
    assert len({(r["file_id"],r["phase"]) for r in elig})==len(elig)
    assert len({(r["file_id"],r["phase"],r["channel"]) for r in v})==len(v)
    assert len({(r["file_id"],r["phase"],r["channel"],r["bin"]) for r in w})==len(w)
    assert all(r["last"]-r["first"]+1==CFG["window_samples"] for r in w)
    for f in read_json(run/"figures/manifest.json"):
        assert sha(run/"figures"/f["file"])==f["sha256"]
        assert all(sha(run/k)==h for k,h in f["inputs"].items())
    skill=Path(os.environ["LOCALAPPDATA"])/"MyoPhase0/skills/ec59a29/scientific-visualization/SKILL.md"
    save_json(run/"provenance.json",dict(phase0=F0.name,phase1=F1.name,source_sha256_verified=len(primary),
        unchanged_historical_files=len(histories),phase1_inputs={p.name:h for p,h in histories.items() if p.parent==F1},
        git_head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=HERE,text=True).strip(),
        code={p.name:sha(p) for p in HERE.iterdir() if p.is_file()},python=sys.version.split()[0],numpy=np.__version__,matplotlib=matplotlib.__version__,
        visualization_skill_sha256=sha(skill) if skill.is_file() else None,scientific_agent_skills_commit=read_json(F1/"environment.json")["skills_commit"],config=CFG))
    (run/"tests.txt").write_text(tests.stderr,encoding="utf8")
    payload=json.dumps(dict(status="PHASE2_COMPLETE",**result),ensure_ascii=False,indent=2,
                       allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else NotImplemented)
    (run/"summary.json").write_text(payload,encoding="utf8")
    print(run.name,"PHASE2_COMPLETE",flush=True)


if __name__=="__main__":
    main()
