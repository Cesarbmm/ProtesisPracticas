from collections import defaultdict
import numpy as np
from scipy.stats import spearmanr
from cohort import TASKS,rows,stats,table

def med(rs,key):
    a=[float(r[key]) for r in rs if r[key] not in ("",None)]
    return float(np.median(a)) if a else None

def summarize(run):
    pairs=rows(run/"longitudinal_pairs.csv");ss=rows(run/"channel_similarity.csv")
    vv=rows(run/"within_between_variability.csv");ff=rows(run/"feature_stability.csv")
    scores=rows(run/"transfer_metrics.csv");pred=rows(run/"prediction_by_trial.csv")
    index={(r["pair"],r["task"],r["variant"],r["scenario"]):r for r in scores}
    participants=[]
    for p in pairs:
        key=p["pair"]
        s=[r for r in ss if r["pair"]==key and r["feature"]=="rms"]
        v=[r for r in vv if r["pair"]==key and r["feature"]=="rms"]
        item={k:p[k] for k in ("pair","cohort","subject","earlier","later")}
        item.update(days=float(p["elapsed_days"]),outside_change=float(p["later_capture_outside_fraction"])-float(p["earlier_capture_outside_fraction"]),
            rms_r=med(s,"pearson"),rms_cos=med(s,"cosine"),rms_rmse=med(s,"rmse"),rms_scale=med(s,"scale_change"),
            within_r=float(np.median([float(r[k]) for r in s for k in ("within_earlier_r","within_later_r")])),
            within_rmse=med(v,"within"),between_rmse=med(v,"between"),between_within_ratio=med(v,"ratio"),conditions=len(s))
        for scenario in ("A_within","B_transfer","B_first_block","C_1","C_2","LOSO_unseen"):
            item[scenario]=float(index[key,"direction","reference",scenario]["ba"])
        participants.append(item)
    table(run/"participant_results.csv",participants)
    primary=[p for p in participants if p["cohort"]=="principal"]
    assert len(primary)==len({p["subject"] for p in primary})==9
    paired=[]
    for task in TASKS:
        for a,b in [("B_transfer","A_within"),("C_1","B_transfer"),("C_2","B_transfer"),("C_2","C_1"),("B_first_block","A_within")]+([("B_transfer","LOSO_unseen")] if task=="direction" else []):
            vals=[float(index[p["pair"],task,"reference",a]["ba"])-float(index[p["pair"],task,"reference",b]["ba"]) for p in primary]
            paired.append(dict(task=task,contrast=a+" − "+b,positive=sum(x>0 for x in vals),negative=sum(x<0 for x in vals),
                equal=sum(x==0 for x in vals),**stats(vals)))
    table(run/"paired_effects.csv",paired)
    models=[]
    for task,variant,scenario in sorted({(r["task"],r["variant"],r["scenario"]) for r in scores}):
        sub=[r for r in scores if r["cohort"]=="principal" and (r["task"],r["variant"],r["scenario"])==(task,variant,scenario)]
        if sub:models.append(dict(task=task,variant=variant,scenario=scenario,test_trials=sum(int(r["n"]) for r in sub),**stats([float(r["ba"]) for r in sub])))
    table(run/"model_summary.csv",models)
    recall=[]
    groups=defaultdict(list)
    for r in pred:
        if r["variant"]=="reference" and r["task"]=="direction":
            groups[r["cohort"],r["subject"],r["pair"],r["condition"],r["scenario"]].append(r["predicted"]==r["actual"])
    for (cohort,subject,pair,condition,scenario),hits in groups.items():
        recall.append(dict(cohort=cohort,subject=subject,pair=pair,condition=condition,scenario=scenario,n=len(hits),recall=np.mean(hits)))
    table(run/"condition_recall.csv",recall)
    signals=[]
    for f in ("rms","mav","wl_step"):
        for facet,keys in (("condition",sorted({r["condition"] for r in ss})),("overall",["all"])):
            for key in keys:
                unit=[]
                for p in primary:
                    sub=[r for r in ss if r["feature"]==f and r["pair"]==p["pair"] and (facet=="overall" or r["condition"]==key)]
                    unit.append([med(sub,k) for k in ("pearson","cosine","scale_change","rmse")])
                for j,m in enumerate(("pearson","cosine","scale_change","rmse")):
                    valid=[x[j] for x in unit if x[j] is not None]
                    if valid:signals.append(dict(feature=f,facet=facet,key=key,metric=m,**stats(valid)))
        for ch in range(1,9):
            sub=[r for r in ff if r["feature"]==f and int(r["channel"])==ch and r["cohort"]=="principal"]
            vals=[med([r for r in sub if r["pair"]==p["pair"]],"absolute_change") for p in primary]
            valid=[x for x in vals if x is not None]
            if valid:signals.append(dict(feature=f,facet="channel",key=str(ch),metric="absolute_change",**stats(valid)))
    table(run/"signal_summary.csv",signals)
    assoc=[]
    for x in ("days","outside_change","rms_r","rms_scale"):
        for y in ("rms_r","rms_scale","between_within_ratio","B_transfer"):
            if x==y:continue
            a=[p[x] for p in primary];b=[p[y] for p in primary]
            rho=float(spearmanr(a,b).statistic) if len(set(a))>1 and len(set(b))>1 else None
            assoc.append(dict(x=x,y=y,subjects=len(a),spearman=rho))
    table(run/"associations.csv",assoc)
    return pairs,participants,models,paired,signals,assoc
