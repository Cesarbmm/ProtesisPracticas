from statistics import median
from sources import RUNS,SUMMARY,records,obj,check
class Ledger:
    def __init__(self):self.data={}
    def add(self,key,value,phase,file,locator,denominator,unit,method,lo=None,hi=None,interval="",status="VERIFICADO_EN_FUENTE"):
        check(key not in self.data and denominator and method,key)
        self.data[key]=dict(id=key,valor=float(value),unidad=unit,denominador=denominator,
            definicion=locator,fase=phase,archivo=file,agregacion=method,inferior=lo,superior=hi,intervalo=interval,estado=status)
    def value(self,key):return self.data[key]["valor"]

def compile_ledger():
    L=Ledger();add=L.add
    a,b,c,d,e=[obj(p/n) for p,n in zip(RUNS,SUMMARY)]
    scope=obj(RUNS[0]/"01_scope_summary.json")
    for k,v,unit in (("plan_participantes",15,"personas previstas"),("declaracion_participantes",13,"personas declaradas"),("declaracion_visitas",25,"sesiones declaradas")):
        add(k,v,0,"09_PHASE0_REPORT.md","declaración del investigador, apartados 5 y 15","campaña declarada, sin equivalencia automática con capturas",unit,"declaración histórica",status="DECLARADO_NO_MEDIDO")
    add("f2_profile_similarity",c["example_profile_stability"],2,"summary.json","example_profile_stability; SIGNAL_CHARACTERIZATION.md","12 pares de 10 personas, incluidos pares de la persona con tres capturas","Pearson","perfiles de fase por condición y canales comunes; resumir primero dentro de persona")
    for key in ("session_directories","participant_directories"):
        add(key,scope[key],0,"01_scope_summary.json",key,"árbol de adquisición inspeccionado","directorios","recuento físico")
    for key,v in scope["decisions"].items():add(key,v,0,"01_scope_summary.json","decisions."+key,"40 carpetas de captura","capturas","decisión nominal por carpeta")
    for key in ("participants","captures","technical_complete","movements","rests","emg_samples","imu_samples","phase1_all_phases_observed","phase1_structural_indices","valid_movements","valid_rests","outside_emg_samples"):
        den="26 capturas completas" if key.startswith("phase1_") else "31 capturas nominalmente elegibles"
        unit="personas" if key=="participants" else "capturas" if key in ("captures","technical_complete") else "muestras" if "samples" in key else "registros"
        add(key,a[key],0,SUMMARY[0],key,den,unit,"recuento del inventario")
    for k,v in {**a["administrative_states"],**a["trial_statuses"]}.items():
        add(k,v,0,SUMMARY[0],k,"31 capturas" if k in a["administrative_states"] else "2700 intentos definitivos","capturas" if k in a["administrative_states"] else "trials","recuento por estado")
    add("sha_mat",a["manifest_mat_sha"]["PASS"],0,SUMMARY[0],"manifest_mat_sha.PASS","2700 MAT definitivos","MAT","comparación SHA256 con manifest")
    add("out_pct",100*a["outside_emg_samples"]/a["emg_samples"],0,SUMMARY[0],"100 × outside_emg_samples / emg_samples","3679634 muestras EMG en 2700 intentos","%","razón de sumas")
    for key in ("fully_outside_before","only_release_last_sample_before_onset","clipping_over_1pct_trial_channel_records","flat_trial_channel_records","nonfinite_values","out_of_adc_values"):
        temporal=key in ("fully_outside_before","only_release_last_sample_before_onset")
        add(key,b[key],1,"summary.json",key,"2691 COMPLETED" if temporal else "21600 pares trial–canal","trials" if temporal else "pares" if key.endswith("records") else "valores","recuento instrumental")
    for r in b["by_cohort"]:
        for k in ("attempts","samples","before","inside","after","entirely_outside_completed","only_release_missing"):
            add(r["cohort"]+"_"+k,r[k],1,"summary.json","by_cohort."+r["cohort"]+"."+k,f"{r['attempts']} intentos; {r['completed']} COMPLETED","muestras" if k in ("samples","before","inside","after") else "trials","suma dentro de cohorte")
    for r in records(1,"subset_coverage.csv"):
        if r["unit"]!="total":continue
        for k in ("participants","sessions","trials","movement","rest","samples"):
            add("_".join((r["cohort"],r["subset"],k)),r[k],1,"subset_coverage.csv",f"total {r['cohort']} {r['subset']} {k}",f"{r['participants']} personas, {r['sessions']} capturas, {r['trials']} trials",k,"recuento del subconjunto; A/B/C se superponen")
    for r in records(2,"condition_coverage.csv"):
        if r["unit"]=="total" and r["policy"] in ("selected","strict"):
            for k in ("trials","samples","windows","subjects","captures"):
                add("_".join((r["phase"],r["policy"],k)),r[k],2,"condition_coverage.csv",f"total {r['policy']} {r['phase']} {k}",f"{r['expected']} registros con fase esperada",k,"recuento específico de fase; denominadores de movimiento y REST separados")
    for r in records(2,"phase_descriptives.csv"):
        if r["policy"]=="selected" and r["channel"]=="ALL":
            for k in ("median","mav"):
                add(r["phase"]+"_"+k,r[k],2,"phase_descriptives.csv",f"selected, ALL, {r['phase']}, {k}",f"{r['subjects']} personas/{r['captures']} capturas/{r['trials']} trials","SDK_COUNTS_DIV_128","medianas por canal dentro de trial y luego por captura y persona",r["q25" if k=="median" else "mav_q25"],r["q75" if k=="median" else "mav_q75"],"RIC entre personas")
    for r in records(2,"paired_summary.csv"):
        add("paired_"+r["policy"]+"_"+r["mode"],r["median"],2,"paired_summary.csv",f"PREPARE−MOVE, {r['policy']}, {r['mode']}",f"{r['pairs']} pares canal–trial; {r['trials']} trials; {r['subjects']} personas","SDK_COUNTS_DIV_128","diferencia emparejada; mediana jerárquica por persona",r["q25"],r["q75"],"RIC")
    for r in c["matched_direction_level"]:
        add(r["contrast"]+"_"+r["mode"],r["delta"],2,"summary.json",f"matched_direction_level {r['contrast']} {r['mode']}",f"{r['captures']} capturas; {r['subjects']} personas","SDK_COUNTS_DIV_128","contraste por captura, resumen por persona",r["q25"],r["q75"],"RIC")
    spatial=list(c["spatial_subject_delta"].values())
    add("channel_positive",sum(x>0 for x in spatial),2,"spatial_subject_contrasts.csv","channels_2_4_minus_5_8 > 0",f"{len(spatial)} personas MOVE","personas","conteo de contrastes individuales positivos")
    for r in records(3,"metrics.csv"):
        key=".".join(r[k] for k in ("task","scheme","variant","model"))
        for metric in ("ba","macro_f1","ordinal_mae"):
            if r[metric]:
                add(key+"."+metric,r[metric],3,"metrics.csv",key+"."+metric,f"{r['subjects']} personas/{r['captures']} capturas prueba/{r['trials']} trials únicos/{r['folds']} folds","proporción" if metric!="ordinal_mae" else "pasos de nivel","media de métricas por persona; igual peso por fold dentro de persona",r[metric+"_lo"],r[metric+"_hi"],"IC bootstrap 95 % por persona cuando hay >1 persona")
    for t,r in d["null"].items():
        add("null_"+t,r["at_or_above"],3,"summary.json",f"null.{t}.at_or_above",f"{r['n']} permutaciones, 12 personas","permutaciones","BA nula ≥ observada; reentrenamientos históricos por sujeto/captura/bloque")
    for r in records(4,"model_summary.csv"):
        key=".".join(r[k] for k in ("task","variant","scenario"))
        add("f4."+key,r["mean"],4,"model_summary.csv",key+".mean",f"{r['persons']} personas/{r['test_trials']} trials prueba","proporción","media de BA por persona, 9 pares principales",r["ci_lo"],r["ci_hi"],"IC bootstrap 95 % por persona")
    for r in records(4,"paired_effects.csv"):
        add(r["task"]+"."+r["contrast"],r["mean"],4,"paired_effects.csv",r["task"]+" "+r["contrast"],f"{r['persons']} pares personales, bloques posteriores 2 y 3","diferencia de BA","diferencia por persona en idénticos trials, media",r["ci_lo"],r["ci_hi"],"IC bootstrap 95 % por persona")
    for r in records(4,"signal_summary.csv"):
        key=".".join(r[k] for k in ("feature","facet","key","metric"))
        add(key,r["median"],4,"signal_summary.csv",key+".median",f"{r['persons']} pares personales; seis repeticiones por condición y captura","coeficiente" if r["metric"] in ("pearson","cosine") else "razón" if r["metric"]=="scale_change" else "SDK_COUNTS_DIV_128","mediana entre personas después de emparejar condiciones",r["q1"],r["q3"],"RIC")
    for k in ("primary_pairs","additional_pairs","primary_unique_trials","ratio_above_one"):
        add(k,e[k],4,"summary.json",k,"la persona con tres capturas" if k=="additional_pairs" else "cohorte principal longitudinal","trials" if k.endswith("trials") else "personas" if k=="ratio_above_one" else "pares cronológicos","recuento")
    for i,k in enumerate(("min_days","max_days")):add(k,e["observed_days"][i],4,"summary.json","observed_days["+str(i)+"]","9 intervalos principales","días",k)
    for k in ("min","max"):
        vs=[float(r["rms_scale"]) for r in records(4,"participant_results.csv") if r["cohort"]=="principal"]
        add(k+"_scale",min(vs) if k=="min" else max(vs),4,"participant_results.csv","principal, rms_scale","9 pares personales","razón","extremo individual "+k)
    for k in ("trial_min","trial_max","subjects","captures","trials"):
        for r in records(3,"cohort_comparison.csv"):
            add(r["policy"]+"_"+k,r[k],3,"cohort_comparison.csv",r["policy"]+" "+k,r["trials"]+" movimientos","intentos" if k.startswith("trial") else k,"recuento o extremo observado")
    for key in ("min","max"):
        vals=[float(r["B_transfer"]) for r in records(4,"participant_results.csv") if r["cohort"]=="principal"]
        add(key+"_transfer",min(vals) if key=="min" else max(vals),4,"participant_results.csv","B_transfer, principal","9 personas; 32 pruebas por persona","proporción",key+" BA individual")
    for k,v in (("paired_trials",1100),("n_channel_pairs",21600),("common_test",288),("baseline_test",432),("balanced_condition",138)):
        from collections import Counter
        verified={"paired_trials":next(int(r["trials"]) for r in records(3,"metrics.csv") if r["variant"]=="prepare0" and r["task"]=="direction"),
            "n_channel_pairs":sum(r["role"]=="trial" for r in records(1,"channel_metrics.csv")),
            "common_test":e["common_test_direction"]["B_transfer"]["test_trials"],"baseline_test":e["baseline_direction"]["test_trials"],
            "balanced_condition":min(Counter(r["condition"] for r in records(3,"trials.csv")).values())}
        check(verified[k]==v,k)
        i,file,den={"paired_trials":(3,"metrics.csv","dirección LOSO, PREPARE con ocho canales"),"n_channel_pairs":(1,"channel_metrics.csv","todas las capturas elegibles"),
        "common_test":(4,"summary.json","9 pares, bloques posteriores 2–3"),"baseline_test":(4,"summary.json","9 capturas posteriores enteras"),"balanced_condition":(3,"trials.csv","cada una de las ocho condiciones MOVE")}[k]
        add(k,v,i,file,k,den,"pares trial–canal" if k=="n_channel_pairs" else "trials","recuento")
    return L
