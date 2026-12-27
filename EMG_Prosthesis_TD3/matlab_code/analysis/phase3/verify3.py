import json
from collections import Counter,defaultdict
import numpy as np
from modeling import confusion,metrics,validate_fold
from features3 import PLAN,rows,read_json,sha,save_json


def verify(run):
    info={r["file_id"]:r for r in rows(run/"trials.csv")}
    assert len(info)==1104 and len({r["subject"] for r in info.values()})==12
    assert len({r["session"] for r in info.values()})==23
    assert list(sorted(Counter(r["condition"] for r in info.values()).values()))==[138]*8
    splits=read_json(run/"fold_membership.json")
    designs={}
    for r in rows(run/"designs.csv"):
        a,b=[splits[r["split"]][k] for k in ("train","test")]
        assert len(set(a+b))==len(a)+len(b)
        validate_fold(info,a,b,r["scheme"])
        cols=json.loads(r["features"])
        if r["variant"]=="position_only":assert cols==["block","position_third"]
        else:assert all(c in {f"ch{i}_{s}" for i in range(1,9) for s in ("rms","sd","mav","wl")} for c in cols)
        for model in json.loads(r["models"]):
            designs[r["task"],r["scheme"],r["variant"],model,r["fold"]]=(r["split"],set(b))
    key=lambda r:(r["task"],r["scheme"],r["variant"],r["model"])
    grouped=defaultdict(list)
    for r in rows(run/"predictions.csv"):
        k=key(r)+(r["fold"],)
        fid=r["file_id"];meta=info[fid];sig,ids=designs[k]
        assert fid in ids and r["split"]==sig and (r["session"],r["subject"])==(meta["session"],meta["subject"])
        label=meta["condition"] if r["task"]=="eight" else meta["direction"] if r["task"]=="direction" else meta["level"].zfill(3)
        assert r["true"]==label
        grouped[k].append(r)
    assert set(grouped)==set(designs)
    by_subject=defaultdict(list)
    for k,pred in grouped.items():
        assert {p["file_id"] for p in pred}==designs[k][1] and len(pred)==len(designs[k][1])
        classes=sorted({p[c] for p in pred for c in ("true","predicted")})
        if k[0].endswith("_level"):classes=["025","050","075","100"]
        cm=confusion([p["true"] for p in pred],[p["predicted"] for p in pred],classes)
        by_subject[k[:4]+(pred[0]["subject"],)].append(metrics(cm,k[0].endswith("_level")))
    summary=defaultdict(list)
    for r in rows(run/"subject_metrics.csv"):
        k=key(r); scores=by_subject[k+(r["subject"],)]
        assert np.isclose(float(r["ba"]),np.mean([s["ba"] for s in scores]))
        assert np.isclose(float(r["macro_f1"]),np.mean([s["macro_f1"] for s in scores]))
        if r["ordinal_mae"]:assert np.isclose(float(r["ordinal_mae"]),np.mean([s["ordinal_mae"] for s in scores]))
        summary[k].append(float(r["ba"]))
    for r in rows(run/"metrics.csv"):assert np.isclose(float(r["ba"]),np.mean(summary[key(r)]))
    null=Counter(r["task"] for r in rows(run/"permutations.csv"))
    assert set(null)==set(PLAN["tasks"]) and set(null.values())=={PLAN["permutations"]}
    return dict(trials=len(info),unique_partitions=len(splits),model_folds=len(designs),
                verified_predictions=sum(map(len,grouped.values())),permutations_per_task=dict(null))
