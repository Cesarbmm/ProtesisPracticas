from collections import Counter,defaultdict
import numpy as np
from cohort import F3,PLAN,TASKS,confusion,dataset,metrics,pipeline,read_json,rows,save_json,table

def calibration(rows_by_id,ids,budget):
    by=defaultdict(list)
    for fid in ids:by[rows_by_id[fid]["condition"]].append(fid)
    if not by or any(len(v)<budget for v in by.values()):return []
    return [fid for cond in sorted(by) for fid in sorted(by[cond],key=lambda i:int(rows_by_id[i]["trial"]))[:budget]]

def validate(train,test,cal,meta,pair,scenario):
    assert len(set(train))==len(train) and len(set(test))==len(test) and not set(train)&set(test)
    assert set(cal)<=set(train) and not set(cal)&set(test)
    assert all(meta[i]["subject"]==pair["subject"] for i in train+test)
    assert all(meta[i]["session"]==pair["later"] for i in test)
    if scenario.startswith("A_"):
        assert all(meta[i]["session"]==pair["later"] and int(meta[i]["block"])==1 for i in train)
    else:
        assert all(meta[i]["session"]==pair["earlier"] for i in train if i not in cal)
    if cal:assert all(meta[i]["session"]==pair["later"] and int(meta[i]["block"])==1 for i in cal)
    if scenario!="baseline":assert all(int(meta[i]["block"]) in (2,3) for i in test)

def evaluate(run,pairs,trials,windows):
    splits=read_json(F3/"fold_membership.json")
    designs={(r["task"],r["fold"]):splits[r["split"]] for r in rows(F3/"designs.csv") if r["variant"]=="reference" and r["scheme"] in ("TRANSFER","TRIPLE")}
    hist={(r["scheme"],r["task"],r["fold"],r["file_id"]):r for r in rows(F3/"predictions.csv") if r["variant"]=="reference" and r["model"]=="logistic" and r["scheme"] in ("TRANSFER","TRIPLE","LOSO")}
    meta={r["file_id"]:r for r in trials};pred=[];scores=[];folds=[];issues=[]
    def record(p,t,variant,scenario,test,yhat,train,cal):
        base=dict(subject=p["subject"],cohort=p["cohort"],pair=p["pair"],task=t,variant=variant,scenario=scenario)
        ytrue=[label(t,meta[i]) for i in test]
        classes=sorted({label(t,r) for r in trials if not t.endswith("level") or r["direction"]==t.split("_")[0]})
        scores.append(dict(**base,n_train=len(train),n_cal=len(cal),**metrics(confusion(ytrue,yhat,classes),t.endswith("_level"))))
        for fid,y,guess in zip(test,ytrue,yhat):
            pred.append(dict(**base,file_id=fid,condition=meta[fid]["condition"],block=meta[fid]["block"],actual=y,predicted=guess))
        folds.append(dict(**base,train=train,test=test,calibration=cal))
    def arrays(t,v):
        X,y,rr,_=dataset(trials,windows,"reference" if v=="scale_free" else v,t)
        if v=="scale_free":
            denom=np.linalg.norm(X[:,::4],axis=1)
            assert np.all(denom>0)
            X=X/denom[:,None]
        return X,y,{r["file_id"]:i for i,r in enumerate(rr)}
    def fit(p,t,v,s,train,test,cal,data):
        validate(train,test,cal,meta,p,s)
        X,y,ix=data
        a=[ix[i] for i in train];b=[ix[i] for i in test]
        guess=pipeline("logistic").fit(X[a],y[a]).predict(X[b]).tolist()
        record(p,t,v,s,test,guess,train,cal)
        return guess
    # Reproducción exacta con el orden de las filas persistido por Fase 3.
    for t in TASKS:
        data=arrays(t,"reference")
        for p in pairs:
            d=designs[t,p["pair"]];a,b=d["train"],d["test"]
            guess=fit(p,t,"reference","baseline",a,b,[],data)
            scheme="TRANSFER" if p["cohort"]=="principal" else "TRIPLE"
            assert guess==[hist[scheme,t,p["pair"],fid]["predicted"] for fid in b]
    loso={r["fold"]:splits[r["split"]] for r in rows(F3/"designs.csv") if r["task"]=="direction" and r["variant"]=="reference" and r["scheme"]=="LOSO"}
    for t in TASKS:
        for v in ["reference","move_second500","prepare0","odd_channels","even_channels","scale_free","strict_C"]:
            data=arrays(t,v);ix=data[2]
            for p in pairs:
                d=designs[t,p["pair"]]
                a=[i for i in d["train"] if i in ix];late=[i for i in d["test"] if i in ix]
                first=[i for i in late if int(meta[i]["block"])==1]
                test=[i for i in late if int(meta[i]["block"])>1]
                expected={meta[i]["condition"] for i in d["test"]}
                if {meta[i]["condition"] for i in a}!=expected or {meta[i]["condition"] for i in test}!=expected:
                    issues.append(dict(pair=p["pair"],check="support_"+t+"_"+v,detail="Sin representación de todas las condiciones en train o bloques finales",available=len(test)))
                    continue
                fit(p,t,v,"B_transfer",a,test,[],data)
                if v!="reference":
                    matched=[hist["TRANSFER" if p["cohort"]=="principal" else "TRIPLE",t,p["pair"],i]["predicted"] for i in test]
                    record(p,t,v,"B_reference_matched",test,matched,d["train"],[])
                    continue
                fit(p,t,v,"A_within",first,test,[],data)
                fit(p,t,v,"B_first_block",[i for i in a if int(meta[i]["block"])==1],test,[],data)
                for k in PLAN["calibration"]:
                    cal=calibration(meta,first,k)
                    if len(cal)!=k*len(expected):
                        issues.append(dict(pair=p["pair"],check=f"budget_{t}_{k}",detail="Soporte insuficiente",available=len(cal)));continue
                    fit(p,t,v,"C_"+str(k),a+cal,test,cal,data)
                if t=="direction":
                    prior=loso[p["subject"]]["train"]
                    assert all(meta[i]["subject"]!=p["subject"] for i in prior)
                    record(p,t,v,"LOSO_unseen",test,[hist["LOSO",t,p["subject"],i]["predicted"] for i in test],prior,[])
    table(run/"transfer_metrics.csv",scores);table(run/"prediction_by_trial.csv",pred);save_json(run/"partitions.json",folds)
    table(run/"calibration_sensitivity.csv",[s for s in scores if s["variant"]=="reference" and s["scenario"] in ("B_transfer","C_1","C_2")])
    return scores,pred,issues

def label(task,r):
    if task=="direction":return r["direction"]
    if task=="eight":return r["condition"]
    return str(r["level"]).zfill(3)
