import json
import sys
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase3"))
from features3 import F0,F1,F2,ROOT,CODE,dataset,rows,read_json,save_json,table,sha
from modeling import pipeline,confusion,metrics

PLAN=read_json(HERE/"plan.json")
F3=CODE/"results/phase3_separability"/PLAN["phase3"]
TASKS=PLAN["tasks"]

def load_data():
    assert read_json(F3/"summary.json")["status"]=="PHASE3_COMPLETE"
    frozen=read_json(F3/"inputs.json")["frozen"]
    assert all(sha(F3/name)==value for name,value in frozen.items())
    trials=rows(F3/"trials.csv")
    coverage={(r["file_id"],r["phase"]):r for r in rows(F2/"phase_eligibility.csv")}
    windows=[]
    for w in rows(F3/"features.csv"):
        if w["window"]=="full":continue
        r=coverage[w["file_id"],"PREPARE" if w["window"]=="prepare0" else "MOVE"]
        for k in ("first","last","n"):w[k]=int(w[k])
        assert w["last"]-w["first"]+1==w["n"]==100
        ranges=[tuple(map(int,x.split("-"))) for x in r["rows_1based"].split("|") if x]
        assert any(a<=w["first"]<=w["last"]<=b for a,b in ranges)
        for k in ("allowed","strict_channels"):w[k]=json.loads(w[k])
        assert w["allowed"]==(json.loads(r["channels"]) if r["selected"]=="True" else [])
        assert w["strict_channels"]==(json.loads(r["strict_channels"]) if r["strict"]=="True" else [])
        for k in list(w):
            if k.startswith("ch") and w[k]:w[k]=float(w[k])
        windows.append(w)
    assert len({r["file_id"] for r in trials})==len(trials)==1104
    return trials,windows,coverage

def pairs_from_design(trials,windows,cov):
    sessions={r["session"]:r for r in rows(F0/"02_sessions.csv")}
    move={w["file_id"]:w for w in windows if w["window"]=="move0"}
    folds=read_json(F3/"fold_membership.json")
    out=[]
    for d in rows(F3/"designs.csv"):
        if d["task"]!="direction" or d["variant"]!="reference" or d["scheme"] not in ("TRANSFER","TRIPLE"):continue
        a,b=d["fold"].split("__");sa,sb=sessions[a],sessions[b]
        assert sa["subject"]==sb["subject"] and sa["verified_complete"]==sb["verified_complete"]=="True"
        def instant(s):return datetime.strptime(s["capture_utc"],"%Y-%m-%d %H:%M:%S.%f %z")
        days=(instant(sb)-instant(sa)).total_seconds()/86400
        assert days>0
        pair=dict(subject=sa["subject"],pair=d["fold"],cohort="principal" if d["scheme"]=="TRANSFER" else "adicional",
                  earlier=a,later=b,elapsed_days=days,phase3_split=d["split"])
        for side,s,ids in (("earlier",sa,folds[d["split"]]["train"]),("later",sb,folds[d["split"]]["test"])):
            items=[t for t in trials if t["session"]==s["session"]]
            assert {t["file_id"] for t in items}==set(ids)
            counts=Counter(t["condition"] for t in items);assert sorted(counts.values())==[6]*8
            pair.update({side+"_utc":s["capture_utc"],side+"_status":s["administrative_status"],side+"_source":s["source"],
                side+"_trials":len(items),side+"_counts":dict(sorted(counts.items())),side+"_eligible_window_s":len(items)*.5,
                side+"_channels":sorted(set.intersection(*(set(move[t["file_id"]]["allowed"]) for t in items))),
                side+"_move_coverage_median":float(np.median([float(cov[t["file_id"],"MOVE"]["coverage"]) for t in items])),
                side+"_capture_outside_fraction":int(s["outside_samples"])/int(s["emg_samples"])})
        pair["common_conditions"]=sorted(set(pair["earlier_counts"])&set(pair["later_counts"]))
        out.append(pair)
    assert len({p["subject"] for p in out if p["cohort"]=="principal"})==9
    assert Counter(p["cohort"] for p in out)=={"principal":9,"adicional":3}
    return out

def stats(values):
    a=np.asarray(values,float)
    assert a.ndim==1 and len(a) and np.isfinite(a).all()
    rng=np.random.default_rng(PLAN["seed"])
    boot=a[rng.integers(0,len(a),(PLAN["bootstrap"],len(a)))].mean(axis=1)
    lo,hi=np.quantile(boot,[.025,.975])
    loo=[np.delete(a,i).mean() for i in range(len(a))] if len(a)>1 else [a[0]]
    return dict(persons=len(a),mean=float(a.mean()),median=float(np.median(a)),q1=float(np.quantile(a,.25)),
        q3=float(np.quantile(a,.75)),ci_lo=float(lo),ci_hi=float(hi),omit_min=float(min(loo)),omit_max=float(max(loo)))
