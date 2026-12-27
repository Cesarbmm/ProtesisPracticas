from collections import Counter, defaultdict
import numpy as np

from sources import table


def groupby(data, key):
    groups=defaultdict(list)
    for r in data:
        groups[key(r)].append(r)
    return groups


def condition(r):
    return "REST" if r["condition"]=="REST" else f"{r['direction']}_{float(r['movement_level']):.2f}"


def quant(values):
    a=[float(v) for v in values if v not in ("",None)]
    return [float(x) for x in np.percentile(a,[0,25,50,75,100])] if a else [None]*5


def subset_stats(run, eligibility, cfg):
    result=[]
    for cohort,g in groupby(eligibility,lambda r:r["cohort"]).items():
        subgroups=[("total","todas",g)]
        for typ,fn in [("condición",condition),("captura",lambda r:r["session"]),("participante",lambda r:r["subject"])]:
            subgroups.extend((typ,k,v) for k,v in groupby(g,fn).items())
        for unit,key,cases in subgroups:
            for name in "ABC":
                take=[r for r in cases if r[name]]
                n=sum(r[name+"_samples"] for r in take)
                result.append(dict(cohort=cohort,unit=unit,key=key,subset=name,
                                   participants=len({r["subject"] for r in take}),sessions=len({r["session"] for r in take}),
                                   trials=len(take),movement=sum(r["condition"]=="MOVEMENT" for r in take),
                                   rest=sum(r["condition"]=="REST" for r in take),conditions=len({condition(r) for r in take}),
                                   samples=n,seconds=n/cfg["nominal_hz"]))
    table(run/"subset_coverage.csv",result)
    return [r for r in result if r["unit"]=="total"]


def temporal_stats(run, trials):
    patterns=[]
    keys=[("cohorte",lambda r:"todas"),("participante",lambda r:r["subject"]),("captura",lambda r:r["session"]),
          ("bloque",lambda r:r["block_id"]),("condición",condition),("orden_intento",lambda r:f"{1+25*((int(r['trial_id'])-1)//25)}–{25*(1+(int(r['trial_id'])-1)//25)}")]
    for cohort,g in groupby(trials,lambda r:r["cohort"]).items():
        for unit,fn in keys:
            for key,v in groupby(g,fn).items():
                comp=[r for r in v if r["status"]=="COMPLETED"]
                n=sum(r["samples"] for r in v)
                pre,inside,post=[sum(r[k] for r in v) for k in ("before","inside","after")]
                patterns.append(dict(cohort=cohort,unit=unit,key=key,attempts=len(v),completed=len(comp),samples=n,
                    before=pre,inside=inside,after=post,inside_fraction=inside/n if n else None,
                    entirely_outside_completed=sum(r["inside"]==0 and r["samples"]>0 for r in comp),
                    only_release_missing=sum(r["missing_phases"]=="RELEASE" for r in comp),
                    median_endpoint_lag_s=quant(r["batch_end_lag_median_s"] for r in v)[2]))
    table(run/"temporal_patterns.csv",patterns)
    trajectory=[]
    for session,v in groupby(trials,lambda r:r["session"]).items():
        v=sorted((r for r in v if r["samples"]),key=lambda r:int(r["trial_id"]))
        if not v:
            continue
        for i,r in enumerate(v):
            prev=v[i-1] if i else None
            trajectory.append(dict(session=session,cohort=r["cohort"],file_id=r["file_id"],trial_id=r["trial_id"],
                elapsed_capture_s=r["trial_start_source_s"]-v[0]["trial_start_source_s"],
                end_lag_s=r["batch_end_lag_last_s"],source_intertrial_gap_s=r["source_first_s"]-prev["source_last_s"] if prev else None,
                host_intertrial_gap_s=r["trial_start_source_s"]-prev["trial_start_source_s"]-prev["duration_s"] if prev else None,
                end_lag_change_s=r["batch_end_lag_last_s"]-prev["batch_end_lag_last_s"] if prev else None))
    table(run/"clock_trajectory.csv",trajectory)
    return patterns,trajectory


def paired_quality(run,metrics,phase_quality):
    metrics=[dict(r,channel=int(r["channel"])) for r in metrics]
    pairs=[]
    for (subject,session,cohort,ch),g in groupby(metrics,lambda r:(r["subject"],r["session"],r["cohort"],r["channel"])).items():
        trial=[r for r in g if r["role"]=="trial"]
        pre=[r for r in g if r["role"]=="precheck"]
        p=pre[0] if pre else {}
        rec=dict(subject=subject,session=session,cohort=cohort,channel=ch,attempts=len(trial),
                 flat_files=sum(r["flat"]=="True" for r in trial),
                 clip_over_one_percent=sum(float(r["clip_fraction"])>.01 for r in trial),
                 max_clip_fraction=max((float(r["clip_fraction"]) for r in trial),default=None))
        for name in ("rms","mav","sd","dynamic_range","window_rms_span"):
            q=quant(r[name] for r in trial)
            rec.update({name+"_q25":q[1], name+"_median":q[2],name+"_q75":q[3],"precheck_"+name:p.get(name)})
        pairs.append(rec)
    table(run/"precheck_capture_pairs.csv",pairs)
    phase_summary=[]
    for (s,session,cohort,phase,ch),g in groupby(phase_quality,lambda r:(r["subject"],r["session"],r["cohort"],r["phase"],r["channel"])).items():
        phase_summary.append(dict(subject=s,session=session,cohort=cohort,phase=phase,channel=ch,records=len(g),
                                  median_rms=quant(r["rms"] for r in g)[2],median_mav=quant(r["mav"] for r in g)[2]))
    table(run/"phase_quality_by_capture.csv",phase_summary)
    return pairs,phase_summary
