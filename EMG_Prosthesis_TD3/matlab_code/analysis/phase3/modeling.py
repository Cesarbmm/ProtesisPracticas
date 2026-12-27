import hashlib
import json
from collections import defaultdict
from itertools import combinations
import numpy as np
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC
from features3 import F0,PLAN,dataset,rows,save_json,table


def pipeline(model):
    constructors={
        "majority":lambda:DummyClassifier(strategy="most_frequent"),
        "logistic":lambda:LogisticRegression(C=1.,solver="lbfgs",max_iter=2000,random_state=PLAN["seed"]),
        "lda":lambda:LinearDiscriminantAnalysis(solver="lsqr",shrinkage="auto"),
        "linear_svm":lambda:LinearSVC(C=1.,dual=False,max_iter=5000,random_state=PLAN["seed"])}
    return make_pipeline(StandardScaler(),constructors[model]())


def split(rr,scheme,chronology):
    subjects=np.array([r["subject"] for r in rr])
    sessions=np.array([r["session"] for r in rr])
    blocks=np.array([int(r["block"]) for r in rr])
    for sub in np.unique(subjects):
        if scheme=="LOSO":
            yield sub,np.flatnonzero(subjects!=sub),np.flatnonzero(subjects==sub)
        elif scheme=="BLOCK":
            for cap in np.unique(sessions[subjects==sub]):
                for b in np.unique(blocks[sessions==cap]):
                    yield cap+"_B"+str(b),np.flatnonzero((sessions==cap)&(blocks!=b)),np.flatnonzero((sessions==cap)&(blocks==b))
        else:
            caps=chronology[sub]
            if (scheme=="TRANSFER" and len(caps)==2) or (scheme=="TRIPLE" and len(caps)==3):
                for a,b in combinations(caps,2):
                    train=np.flatnonzero(sessions==a);test=np.flatnonzero(sessions==b)
                    if len(train) and len(test):yield a+"__"+b,train,test


def validate_fold(rr,train,test,scheme):
    def vals(ix,key):return {rr[i][key] for i in ix}
    assert len(train) and len(test) and not vals(train,"file_id")&vals(test,"file_id")
    if scheme=="LOSO":assert not vals(train,"subject")&vals(test,"subject")
    elif scheme=="BLOCK":
        assert vals(train,"session")==vals(test,"session") and not vals(train,"block")&vals(test,"block")
    else:
        assert vals(train,"subject")==vals(test,"subject") and not vals(train,"session")&vals(test,"session")


def confusion(y,p,classes):
    ids={c:i for i,c in enumerate(classes)}
    a=np.fromiter((ids[t] for t in y),int);b=np.fromiter((ids[t] for t in p),int)
    return np.bincount(a*len(classes)+b,minlength=len(classes)**2).reshape(len(classes),len(classes))


def metrics(cm,ordinal=False):
    support=cm.sum(axis=1);called=cm.sum(axis=0);tp=cm.diagonal()
    ok=support>0
    recall=np.divide(tp,support,out=np.zeros(len(tp)),where=ok)
    f1=np.divide(2*tp,support+called,out=np.zeros(len(tp)),where=(support+called)>0)
    index=np.arange(len(cm))
    return dict(ba=float(recall[ok].mean()),macro_f1=float(f1[ok].mean()),
                ordinal_mae=float((np.abs(index[:,None]-index[None,:])*cm).sum()/cm.sum()) if ordinal else None,
                supported_classes=int(ok.sum()),n=int(cm.sum()))


def scramble(y,groups,rng):
    out=y.copy()
    for ix in groups:out[ix]=rng.permutation(y[ix])
    return out


def strata(rr):
    grouped=defaultdict(list)
    for i,r in enumerate(rr):grouped[r["subject"],r["session"],r["block"]].append(i)
    return [np.array(v) for v in grouped.values()]


def permuted_scores(X,y,rr,folds,classes,task):
    rng=np.random.default_rng(PLAN["seed"]+PLAN["tasks"].index(task))
    groups=strata(rr);out=[]
    # El escalado es independiente de y; reutilizar el ajuste exclusivo de cada train.
    scaled=[]
    for _,a,b in folds:
        scaler=StandardScaler().fit(X[a])
        scaled.append((a,b,scaler.transform(X[a]),scaler.transform(X[b])))
    for iteration in range(PLAN["permutations"]):
        yp=scramble(y,groups,rng)
        vals=[]
        for a,b,xa,xb in scaled:
            clf=pipeline("logistic").steps[-1][1].fit(xa,yp[a])
            pred=clf.predict(xb)
            vals.append(metrics(confusion(yp[b],pred,classes))["ba"])
        out.append(dict(task=task,iteration=iteration+1,ba=float(np.mean(vals)),subjects=len(vals),n=len(y)))
    return out


def clustered(vals):
    vals=np.array(vals)
    rng=np.random.default_rng(PLAN["seed"])
    if len(vals)==1:return float(vals[0]),None,None
    boot=vals[rng.integers(0,len(vals),(PLAN["bootstrap"],len(vals)))].mean(axis=1)
    lo,hi=np.quantile(boot,[.025,.975])
    return float(vals.mean()),float(lo),float(hi)


def experiments(run,records,windows):
    chronology=defaultdict(list)
    for r in sorted(rows(F0/"02_sessions.csv"),key=lambda r:r["capture_utc"]):
        if r["verified_complete"]=="True":chronology[r["subject"]].append(r["session"])
    registry={};schedule=[];runs=[]
    # Diseños y folds se escriben antes del primer ajuste con datos de campaña.
    for task in PLAN["tasks"]:
        designs=[("LOSO","reference",list(PLAN["models"]))]
        designs += [("LOSO",v,["logistic"]) for v in [*PLAN["controls"],"move_prepare_matched"]]
        designs += [(s,"reference",["logistic"]) for s in ("BLOCK","TRANSFER","TRIPLE")]
        for scheme,variant,models in designs:
            X,y,rr,names=dataset(records,windows,variant,task)
            if variant=="move_prepare_matched":
                match={r["file_id"] for r in dataset(records,windows,"prepare0",task)[2]}
                keep=np.array([r["file_id"] in match for r in rr])
                X,y,rr=X[keep],y[keep],[r for r,k in zip(rr,keep) if k]
            assert np.isfinite(X).all() and len(rr)==len({r["file_id"] for r in rr})
            if variant!="position_only":assert all(n.startswith("ch") for n in names)
            folds=list(split(rr,scheme,chronology))
            keys=[]
            for fold,a,b in folds:
                validate_fold(rr,a,b,scheme)
                entry=dict(train=[rr[i]["file_id"] for i in a],test=[rr[i]["file_id"] for i in b])
                signature=hashlib.sha256(json.dumps(entry).encode()).hexdigest()[:20]
                registry[signature]=entry;keys.append(signature)
                schedule.append(dict(task=task,scheme=scheme,variant=variant,fold=fold,split=signature,models=models,features=names))
            runs.append((task,scheme,variant,models,X,y,rr,folds,keys))
    save_json(run/"fold_membership.json",registry);table(run/"designs.csv",schedule)
    predictions=[];units=[];subjects=[];summary=[];matrices=[];perclass=[];null=[];profiles=[]
    for task,scheme,variant,models,X,y,rr,folds,keys in runs:
        classes=sorted(set(y))
        ordinal=task.endswith("_level")
        for model in models:
            base=dict(task=task,scheme=scheme,variant=variant,model=model)
            if not folds:continue
            total=np.zeros((len(classes),len(classes)),int)
            by_sub=defaultdict(list);unique_files=set();caps=set()
            for (fold,a,b),signature in zip(folds,keys):
                # Clases ausentes en un train estricto se conservan como limitación.
                clf=pipeline(model).fit(X[a],y[a])
                pred=clf.predict(X[b])
                cm=confusion(y[b],pred,classes);total+=cm
                sub=rr[b[0]]["subject"]
                assert all(rr[j]["subject"]==sub for j in b)
                score=metrics(cm,ordinal)
                by_sub[sub].append(score)
                info=dict(**base,fold=fold,subject=sub,split=signature)
                units.append(dict(**info,unit="fold",session="",train_classes=len(set(y[a])),**score))
                sessions=sorted({rr[j]["session"] for j in b})
                for cap in sessions:
                    subset=np.array([rr[j]["session"]==cap for j in b])
                    units.append(dict(**info,unit="capture",session=cap,train_classes=len(set(y[a])),
                                      **metrics(confusion(y[b][subset],pred[subset],classes),ordinal)))
                unique_files.update(rr[j]["file_id"] for j in b);caps.update(sessions)
                for i,label in zip(b,pred):
                    record=rr[i]
                    predictions.append(dict(**info,file_id=record["file_id"],session=record["session"],
                                            true=y[i],predicted=label,condition=record["condition"],block=record["block"]))
            for sub,scores in by_sub.items():
                subjects.append(dict(**base,subject=sub,folds=len(scores),n_predictions=sum(s["n"] for s in scores),
                    **{k:float(np.mean([s[k] for s in scores])) if k!="ordinal_mae" or ordinal else None for k in ("ba","macro_f1","ordinal_mae")}))
            ss=subjects[-len(by_sub):]
            aggregate={}
            for k in ("ba","macro_f1","ordinal_mae"):
                val,lo,hi=clustered([s[k] for s in ss]) if k!="ordinal_mae" or ordinal else (None,None,None)
                aggregate.update({k:val,k+"_lo":lo,k+"_hi":hi})
            summary.append(dict(**base,subjects=len(by_sub),captures=len(caps),folds=len(folds),trials=len(unique_files),
                                predictions=int(total.sum()),**aggregate))
            for i,c in enumerate(classes):
                sup=int(total[i].sum());called=int(total[:,i].sum())
                perclass.append(dict(**base,label=c,support=sup,predicted_n=called,recall=float(total[i,i]/sup) if sup else None,
                                     precision=float(total[i,i]/called) if called else None))
                for j,d in enumerate(classes):
                    matrices.append(dict(**base,actual=c,predicted=d,n=int(total[i,j])))
        if scheme=="LOSO" and variant=="reference":
            print("Nulo agrupado",task,flush=True)
            null.extend(permuted_scores(X,y,rr,folds,classes,task))
    table(run/"predictions.csv",predictions);table(run/"fold_capture_metrics.csv",units)
    table(run/"subject_metrics.csv",subjects);table(run/"metrics.csv",summary)
    table(run/"confusion.csv",matrices);table(run/"class_metrics.csv",perclass)
    table(run/"permutations.csv",null)
    table(run/"sensitivity_controls.csv",[r for r in summary if r["variant"]!="reference"])
    return summary,subjects,matrices,perclass,null,units,predictions
