from collections import Counter,defaultdict
from itertools import groupby
import re
import numpy as np
from sources import *

def same_ids(first,second):
    return len(first)==len(set(first)) and len(second)==len(set(second)) and set(first)==set(second)

def interval(values,plan):
    v=np.asarray(values)
    ix=np.random.default_rng(plan["seed"]).integers(0,len(v),(plan["bootstrap"],len(v)))
    return np.quantile(v[ix].mean(axis=1),[.025,.975])

def reconcile(run,L):
    checks=[]
    def verify(description,sources,truth):
        check(truth,description)
        checks.append(dict(verificacion=description,fuentes=sources,estado="CONCILIA"))
    a,b,c,d,e=[obj(p/n) for p,n in zip(RUNS,SUMMARY)]
    t=records(0,"03_trials.csv");q=records(1,"temporal_trials.csv");elig=records(1,"eligibility.csv")
    verify("Intentos definitivos, incluido cada parcial","F0 03_trials; F1 temporal_trials y eligibility",same_ids([r["file_id"] for r in t],[r["file_id"] for r in q]) and same_ids([r["file_id"] for r in t],[r["file_id"] for r in elig]))
    verify("Suma EMG, IMU y fuera de reloj","F0 03_trials/08_summary; F1 temporal_trials",all(sum(int(r[x]) for r in t)==sum(int(r[y]) for r in q)==a[z] for x,y,z in [("sample_count","samples","emg_samples"),("imu_samples","imu_samples","imu_samples"),("outside_stimulus_clock_samples","before","outside_emg_samples")]) and sum(int(r["after"]) for r in q)==0)
    verify("Completos sin soporte y movimientos sin RELEASE por cohorte","F0 08_summary; F1 summary.by_cohort/temporal_trials",sum(v["entirely_outside_completed"] for v in b["by_cohort"])==sum(a["entirely_outside_completed"].values())==sum(r["status"]=="COMPLETED" and int(r["inside"])==0 for r in q) and sum(v["only_release_missing"] for v in b["by_cohort"])==a["missing_phases"]["RELEASE"]==sum(r["status"]=="COMPLETED" and r["missing_phases"]=="RELEASE" for r in q))
    qc=[r for r in records(1,"channel_metrics.csv") if r["role"]=="trial"]
    byid={r["file_id"]:r for r in q}
    verify("Concordancia por archivo de cohortes, estado, tamaño y máscara fuera de reloj","F0 03_trials; F1 temporal_trials",
        all((r["subject"],r["session"],r["status"],int(r["sample_count"]),int(r["imu_samples"]),int(r["outside_stimulus_clock_samples"]))==
            (v["subject"],v["session"],v["status"],int(v["samples"]),int(v["imu_samples"]),int(v["before"])+int(v["after"])) for r in t for v in [byid[r["file_id"]]]))
    verify("Canales planos, clipping y valores fuera de escala","F1 channel_metrics/summary",len(qc)==8*len(t) and sum(r["flat"]=="True" for r in qc)==b["flat_trial_channel_records"] and sum(float(r["clip_fraction"])>.01 for r in qc)==b["clipping_over_1pct_trial_channel_records"] and sum(int(r["nonfinite"]) for r in qc)==b["nonfinite_values"] and sum(int(r["adc_outside"]) for r in qc)==b["out_of_adc_values"])
    for r in b["subsets"]:
        s=[v for v in elig if v["cohort"]==r["cohort"] and v[r["subset"]]=="True"]
        verify("Subconjunto "+r["cohort"]+" "+r["subset"],"F1 eligibility/subset_coverage/summary",len(s)==int(r["trials"]) and sum(int(v[r["subset"]+"_samples"]) for v in s)==int(r["samples"]) and len({v["subject"] for v in s})==int(r["participants"]) and len({v["session"] for v in s})==int(r["sessions"]))
    ph=records(2,"phase_eligibility.csv");mv=records(3,"trials.csv")
    for phase,r in c["phase_counts"].items():
        s=[v for v in ph if v["phase"]==phase and v["selected"]=="True"]
        verify("Cobertura de "+phase,"F2 phase_eligibility/condition_coverage/summary",r["trials"]==len(s)==L.value(phase+"_selected_trials") and r["samples"]==sum(int(v["n"]) for v in s))
    verify("MOVE se conserva por identidad de trial","F2 phase_eligibility; F3 trials",same_ids([r["file_id"] for r in ph if r["phase"]=="MOVE" and r["selected"]=="True"],[r["file_id"] for r in mv]))
    verify("C estricto conserva registros; denominador por fase","F1 eligibility; F2 phase_eligibility; F3 trials",set(r["file_id"] for r in elig if r["cohort"]=="principal" and r["C"]=="True" and r["direction"]!="rest")==set(r["file_id"] for r in mv if r["strict"]=="True") and a["phase1_structural_indices"]==c["primary_trials"] and c["strict_trials"]==L.value("principal_C_trials"))
    for r in c["matched_direction_level"]:
        cmp=next(v for v in records(2,"condition_contrasts.csv") if (v["mode"],v["contrast"])==(r["mode"],r["contrast"]))
        verify("Contraste "+r["mode"]+" "+r["contrast"],"F2 summary/condition_contrasts",np.isclose(float(cmp["delta"]),r["delta"]))
    for r in c["paired"]:
        v=next(z for z in records(2,"paired_summary.csv") if (z["policy"],z["mode"])==(r["policy"],r["mode"]))
        verify("Emparejamiento PREPARE−MOVE "+r["policy"]+"/"+r["mode"],"F2 summary/paired_summary",
            all(np.isclose(float(v[k]),r[k]) for k in ("trials","pairs","subjects","median","q25","q75","delta_mav","positive_subjects")))
    meta={r["file_id"]:r for r in mv}
    splits=obj(RUNS[3]/"fold_membership.json");ds=records(3,"designs.csv")
    for r in ds:
        fold=splits[r["split"]];tr,te=fold["train"],fold["test"]
        check(not set(tr)&set(te),"Solapamiento F3")
        if r["scheme"]=="LOSO":check({meta[i]["subject"] for i in tr}.isdisjoint(meta[i]["subject"] for i in te),"F3 LOSO")
    verify("Folds LOSO y exclusión de trials","F3 designs/fold_membership/trials",True)
    subj=records(3,"subject_metrics.csv");plan=obj(RUNS[3]/"evaluation_plan.json")
    for r in records(3,"metrics.csv"):
        s=[v for v in subj if all(v[k]==r[k] for k in ("task","scheme","model","variant"))]
        for k in ("ba","macro_f1","ordinal_mae"):
            if not r[k]:continue
            v=[float(x[k]) for x in s]
            check(len(v)==int(r["subjects"])==len({x["subject"] for x in s}) and np.isclose(np.mean(v),float(r[k])),"F3 media por persona")
            if len(v)>1:check(np.allclose(interval(v,plan),[float(r[k+"_lo"]),float(r[k+"_hi"])]),"F3 bootstrap")
    verify("Medias e intervalos por persona de todos los escenarios F3","F3 subject_metrics/metrics/evaluation_plan",True)
    pred3={(r["file_id"],r["task"],r["fold"]):r["predicted"] for r in records(3,"predictions.csv") if r["model"]=="logistic" and r["scheme"] in ("TRIPLE","TRANSFER") and r["variant"]=="reference"}
    pred4={(r["file_id"],r["task"],r["pair"]):r["predicted"] for r in records(4,"prediction_by_trial.csv") if r["scenario"]=="baseline" and r["variant"]=="reference"}
    verify("Transferencia idéntica por trial, par y tarea","F3 predictions; F4 prediction_by_trial",pred3==pred4 and all(np.isclose(L.value(t+".TRANSFER.reference.logistic.ba"),L.value("f4."+t+".reference.baseline")) for t in d["tasks"]))
    f4=obj(RUNS[4]/"partitions.json");parts={(r["pair"],r["task"],r["scenario"]):r for r in f4 if r["variant"]=="reference"}
    for (pair,task,sc),r in parts.items():
        if sc=="baseline":continue
        check(r["test"]==parts[pair,task,"B_transfer"]["test"] and not set(r["test"])&set(r["train"]),"Prueba común")
        check(set(r["calibration"])<=set(r["train"]) and all(meta[i]["block"]=="1" for i in r["calibration"]),"Calibración")
        if sc=="B_transfer":check(all(meta[i]["session"]==pair.split("__")[0] for i in r["train"]),"Captura previa")
        if sc=="A_within":check(all(meta[i]["session"]==pair.split("__")[1] and meta[i]["block"]=="1" for i in r["train"]),"Intracaptura")
        if sc in ("C_1","C_2"):
            cal=set(r["calibration"]);early=set(parts[pair,task,"B_transfer"]["train"])
            check(set(r["train"])==early|cal and early.isdisjoint(cal) and all(meta[i]["session"]==pair.split("__")[1] for i in cal),"Presupuesto capturas")
    verify("Separación A/B/C y cronología","F4 partitions; F3 trials",True)
    ind=records(4,"transfer_metrics.csv");plan=obj(RUNS[4]/"plan.json")
    for r in records(4,"paired_effects.csv"):
        x,y=r["contrast"].split(" − ")
        sub={ (v["subject"],v["scenario"]):float(v["ba"]) for v in ind if v["cohort"]=="principal" and v["variant"]=="reference" and v["task"]==r["task"]}
        dif=[sub[s,x]-sub[s,y] for s in sorted({k[0] for k in sub})]
        check(len(dif)==int(r["persons"]) and np.isclose(np.mean(dif),float(r["mean"])) and np.allclose(interval(dif,plan),[float(r["ci_lo"]),float(r["ci_hi"])]),"F4 bootstrap emparejado")
    verify("Contrastes e intervalos emparejados por persona de F4","F4 transfer_metrics/paired_effects/plan",True)
    table(run/"RECONCILIATION_CHECKS.csv",checks)
    return len(checks)

def repeated_tables(run):
    found=defaultdict(list)
    for i,p in enumerate(RUNS):
        for doc in sorted(p.glob("*.md")):
            lines=doc.read_text(encoding="utf8").splitlines()
            for inside,g in groupby(enumerate(lines,1),lambda v:v[1].strip().startswith("|")):
                group=list(g)
                if not inside or len(group)<3:continue
                def cells(line):return tuple(x.strip() for x in line.strip().strip("|").split("|"))
                header=cells(group[0][1]);body=tuple(cells(row) for _,row in group[2:])
                found[header,tuple(x[0] for x in body)].append((f"F{i}/{doc.name}#L{group[0][0]}",body))
    audit=[]
    for key,items in found.items():
        if len(items)<2:continue
        for label,b in items[1:]:
            audit.append(dict(primera=items[0][0],repeticion=label,encabezado=" / ".join(key[0]),filas=len(b),estado="IDENTICA" if b==items[0][1] else "REVISAR_CONTEXTO"))
    table(run/"REPEATED_REPORT_TABLES.csv",audit)
    return audit
