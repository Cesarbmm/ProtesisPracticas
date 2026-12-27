from collections import Counter,defaultdict
import numpy as np
from features3 import F0,PLAN,rows,table
from figures3 import CHANCE,TASKS,TITLES,figures
from modeling import clustered


def typed(run,name):
    ints={"n","subjects","captures","trials","predictions","n_predictions","folds","iteration","support","predicted_n","train_classes","supported_classes"}
    floats={"ba","macro_f1","ordinal_mae","precision","recall"}
    out=rows(run/name)
    for r in out:
        for k,v in list(r.items()):
            if k in ints:r[k]=int(v)
            elif k in floats or k.endswith(("_lo","_hi")):r[k]=float(v) if v else None
    return out


def pct(x):return f"{100*x:.1f}".replace(".",",")+" %"


def line(head,body):
    return "\n".join(["| "+" | ".join(head)+" |","|"+"---|"*len(head)]+["| "+" | ".join(map(str,r))+" |" for r in body])


def publish(run):
    rr=rows(run/"trials.csv")
    sums,ss,cm,classes,null,units,pred=[typed(run,n+".csv") for n in
        ("metrics","subject_metrics","confusion","class_metrics","permutations","fold_capture_metrics","predictions")]
    def filt(table_,task,variant="reference",scheme="LOSO",model="logistic"):
        return [r for r in table_ if (r["task"],r["variant"],r["scheme"],r["model"])==(task,variant,scheme,model)]
    def result(task,variant="reference",scheme="LOSO",model="logistic"):return filt(sums,task,variant,scheme,model)[0]
    def interval(r):return pct(r["ba"])+" ["+pct(r["ba_lo"])+", "+pct(r["ba_hi"])+"]"
    def report(name,title,*pars):
        (run/name).write_text("# "+title+"\n\n"+"\n\n".join(pars)+"\n",encoding="utf-8")
    sdir=result("direction");levels=[];primary_pred=filt(pred,"direction")
    for d in ("opening","closing"):
        for l in (25,50,75,100):
            grouped=defaultdict(list)
            for r in primary_pred:
                if r["condition"]==f"{d}_{l/100:.2f}":grouped[r["subject"]].append(r["true"]==r["predicted"])
            levels.append(dict(direction=d,level=l,subjects=len(grouped),trials=sum(map(len,grouped.values())),
                               recall=float(np.mean([np.mean(x) for x in grouped.values()]))))
    table(run/"direction_by_level.csv",levels)
    figures(run,sums,ss,cm,null,units,levels)
    strictids={p["file_id"] for p in filt(pred,"direction","strict_C")}
    c=[r for r in rr if r["file_id"] in strictids];assert {r["file_id"] for r in rr if r["strict"]=="True"}==strictids
    cohort=[]
    for name,data in (("MOVE",rr),("C",c)):
        cohort.append(dict(policy=name,subjects=len({r["subject"] for r in data}),captures=len({r["session"] for r in data}),
            trials=len(data),trial_min=min(int(r["trial"]) for r in data),trial_max=max(int(r["trial"]) for r in data),
            blocks=dict(Counter(r["block"] for r in data)),conditions=dict(sorted(Counter(r["condition"] for r in data).items()))))
    table(run/"cohort_comparison.csv",cohort)
    main={t:result(t) for t in TASKS}
    nil={};errs={}
    for t in TASKS:
        q=np.array([r["ba"] for r in null if r["task"]==t])
        nil[t]=dict(n=len(q),median=float(np.median(q)),low=float(np.quantile(q,.025)),high=float(np.quantile(q,.975)),at_or_above=int(sum(q>=main[t]["ba"])))
        if t.endswith("_level"):
            errors=sorted([r for r in filt(cm,t) if r["actual"]!=r["predicted"]],key=lambda r:(-r["n"],r["actual"],r["predicted"]))
            errs[t]=dict(most_frequent=[dict(actual=e["actual"],predicted=e["predicted"],n=e["n"]) for e in errors[:3]],
                         by_steps={str(k):sum(r["n"] for r in errors if abs(int(r["actual"])-int(r["predicted"]))==25*k) for k in (1,2,3)})
    block=result("direction",scheme="BLOCK");transfer=result("direction",scheme="TRANSFER")
    triple=[r for r in filt(units,"direction",scheme="TRIPLE") if r["unit"]=="fold"]
    individual=filt(ss,"direction")
    majority={r["subject"]:r["ba"] for r in filt(ss,"direction",model="majority")}
    gain=clustered([r["ba"]-majority[r["subject"]] for r in individual])
    performance=line(["Tarea","Personas","Trials","BA e intervalo 95 %","Macro-F1","MAE, pasos de nivel"],
        [[tt,r["subjects"],r["trials"],interval(r),pct(r["macro_f1"]),f'{r["ordinal_mae"]:.2f}' if r["ordinal_mae"] is not None else "—"]
         for tt,r in zip(TITLES,main.values())])
    grid=lambda opts:line(["Variante"]+TITLES,[[label]+[pct(result(t,v)["ba"]) for t in TASKS] for v,label in opts])
    gen=line(["Evaluación","Personas","Capturas de prueba","Trials de dirección únicos"]+TITLES,
        [[label,result("direction",scheme=scheme)["subjects"],result("direction",scheme=scheme)["captures"],result("direction",scheme=scheme)["trials"]]
         +[pct(result(t,scheme=scheme)["ba"]) for t in TASKS] for scheme,label in (("LOSO","Persona excluida"),("BLOCK","Bloque excluido de una captura"),("TRANSFER","Captura posterior"),("TRIPLE","Tres pares de la persona con tres capturas"))])
    control=grid([("reference","MOVE inicial"),("move_second500","MOVE 0,5–1 s"),("full_move","MOVE entero, WL acumulada"),
        ("full_move_mean_step","MOVE entero, WL por paso"),("prepare0","PREPARE"),("move_prepare_matched","MOVE pareado con PREPARE"),
        ("position_only","Bloque y tercio de posición"),("odd_channels","Canales impares"),("even_channels","Canales pares"),
        ("rms_only","Sólo RMS"),("strict_C","C estricto")])
    paired=result("direction","move_prepare_matched");prep=result("direction","prepare0")
    ids={r["file_id"] for r in rr}
    starts=Counter((r["direction"],float(r["target_start"])) for r in rows(F0/"03_trials.csv") if r["file_id"] in ids)
    assert starts=={("opening",0.):552,("closing",1.):552}
    initial_posture="En los 552 movimientos OPEN se instruyó partir de 0 % y en los 552 CLOSE de 100 %, según target_start de Fase 0. myoParticipantInstruction.m solicita cerrar o abrir la mano en PREPARE según esa posición inicial. La postura instruida ya distingue ambas clases antes de MOVE. El grado en que cada persona adoptó esa postura carece de verificación independiente. Este campo sólo se consultó para interpretar el control."
    main_text=f"El experimento fijado antes del ajuste obtuvo {interval(sdir)} de balanced accuracy (BA) en dirección. La referencia mayoritaria obtuvo {pct(result('direction',model='majority')['ba'])}. Sólo {sum(r['ba']>.5 for r in individual)} de 12 participantes superaron el 50 %. El intervalo resume variación entre las personas observadas. El promedio admite una ventaja modesta y un rendimiento heterogéneo."
    confound=f"En los mismos {paired['trials']} trials con ocho canales, PREPARE alcanzó {pct(prep['ba'])} frente a {pct(paired['ba'])} en el primer medio segundo de MOVE. Cuatro movimientos OPEN carecían de los ocho canales utilizables en el control. La dirección de la instrucción se puede predecir antes de MOVE nominal. La actividad asociada a la preparación o postura, el contexto del estímulo y el desfase entre relojes son compatibles con este patrón. Los datos carecen de una marca física independiente para distinguir esas explicaciones."
    duration=f"Con MOVE entero y WL acumulada, las BA de nivel alcanzaron {pct(result('opening_level','full_move')['ba'])} en OPEN y {pct(result('closing_level','full_move')['ba'])} en CLOSE. Al sustituir la suma por el incremento absoluto medio por paso, descendieron a {pct(result('opening_level','full_move_mean_step')['ba'])} y {pct(result('closing_level','full_move_mean_step')['ba'])}. La duración programada de 1, 2, 3 y 4 s introduce una vía de predicción en la suma. La comparación con ventanas de igual duración es la que sustenta las conclusiones sobre separabilidad."
    limitations="La evaluación es retrospectiva. El criterio de admisión de Fase 2 utilizó cobertura y calidad de la fase observada. La sincronización física y la correspondencia anatómica de canales entre personas son inciertas. Las etiquetas describen instrucciones visuales. Apertura, fuerza y rendimiento en control continuo carecen de medición de referencia."
    report("PHASE3_REPORT.md","Separabilidad de las condiciones instruidas mediante sEMG",main_text,
        "## Población y medición","Fase 2 aportó 1.104 movimientos con MOVE evaluable de 12 personas y 23 capturas completas. Cada combinación aportó 138 trials. La campaña tuvo 26 capturas completas y cinco abortadas. Tres capturas completas quedaron fuera por el reloj. Se conservó una ventana inicial por trial y una predicción fuera de entrenamiento por modelo y tarea LOSO.",
        "## Resultados de la regresión logística en personas no vistas",performance,
        confound,initial_posture,duration,"## Alcance de la transferencia",gen,
        "La transferencia cronológica entre capturas de una persona dispone de entrenamiento de esa misma persona. Las cuatro clases de nivel presentan confusiones frecuentes y sensibilidad al diseño temporal. La BA de ocho clases sobre ventana inicial queda lejos de identificar fiablemente las condiciones en la práctica.",
        "## Trazabilidad","El plan se conserva en evaluation_plan.json. metrics.csv y subject_metrics.csv sustentan los resúmenes y sus denominadores. predictions.csv conserva la predicción por file_id y fold. Los controles, matrices y errores por clase están en sensitivity_controls.csv, confusion.csv y class_metrics.csv. El manifiesto figures/manifest.json identifica las tablas y huellas de las nueve figuras.",limitations)
    report("GENERALIZATION_ASSESSMENT.md","Generalización entre personas, bloques y capturas",gen,
        "La unidad para generalización hacia nuevos usuarios es la persona. LOSO reserva todas sus capturas. BLOCK entrena únicamente con los otros bloques de la misma captura. TRANSFER entrena con una captura cronológicamente anterior de la misma persona. Los estimandos difieren y los conjuntos de prueba también.",
        line(["Participante excluido","Trials","BA de dirección","Macro-F1"],[[r["subject"],r["n_predictions"],pct(r["ba"]),pct(r["macro_f1"])] for r in individual]),
        f"Al reservar bloques, la BA de dirección fue {interval(block)}. La transferencia en nueve personas con pares evaluables fue {interval(transfer)}. Los participantes con una sola captura evaluable siguen incluidos en LOSO.",
        line(["la persona con tres capturas · entrenamiento → prueba","Trials de prueba","BA de dirección"],[[r["fold"].replace("__"," → "),r["n"],pct(r["ba"])] for r in triple]),
        "Los tres pares cronológicos de la persona con tres capturas reutilizan capturas. No se infieren visitas semanales ni se combinan esos pares con los nueve pares de interpretación inequívoca. fold_capture_metrics.csv documenta cada unidad, incluidas las capturas de prueba en LOSO. La transferibilidad observada es específica de la tarea y del protocolo.")
    report("LEAKAGE_AND_CONFOUNDERS.md","Filtraciones, controles y selección temporal",
        "Los 32 predictores primarios son RMS, MAV, desviación estándar poblacional y suma de diferencias absolutas consecutivas (waveform length, WL) por canal, en SDK_COUNTS_DIV_128. Provienen de 100 muestras contiguas a 200 Hz del primer bin nominal de MOVE sobre la máscara original. Los metadatos se guardan aparte. No se reconstruyen etiquetas de fase. Escalado y estimación se ajustan en el conjunto de entrenamiento de cada fold. Se fijaron canales e hiperparámetros antes de evaluar.",
        control,confound,initial_posture,duration,
        f"C estricto conserva {len(c)} trials, {cohort[1]['subjects']} personas y {cohort[1]['captures']} capturas, en posiciones de intento {cohort[1]['trial_min']}–{cohort[1]['trial_max']}. MOVE cubre {cohort[0]['trial_min']}–{cohort[0]['trial_max']}. cohort_comparison.csv documenta las ocho condiciones y los bloques. La BA de dirección en C fue {pct(result('direction','strict_C')['ba'])}; cambian tanto los ejemplos de entrenamiento como los de evaluación. Los folds estrictos con clases ausentes usan las clases verdaderas presentes.",
        "El diagnóstico de metadatos utiliza únicamente bloque y tercio de posición dentro de bloque. Un resultado próximo al azar en este control deja abiertas otras dependencias del protocolo, incluidas las diferencias de postura. Los canales alternos son configuraciones fijas. Los efectos de colocación y anatomía quedan sin identificar. La variante completa se evalúa retrospectivamente al terminar MOVE.",limitations)
    nul_table=line(["Tarea","Azar uniforme","BA observada","Nulo mediano","Percentiles 2,5–97,5 %","Nulos ≥ observado, de 99"],
        [[tt,pct(ch),pct(main[t]["ba"]),pct(nil[t]["median"]),pct(nil[t]["low"])+" – "+pct(nil[t]["high"]),nil[t]["at_or_above"]] for t,tt,ch in zip(TASKS,TITLES,CHANCE)])
    report("STATISTICAL_EVIDENCE.md","Magnitud, incertidumbre y controles nulos",performance,nul_table,
        f"La diferencia de BA logística menos mayoría por participante para dirección fue de {100*gain[0]:.2f} puntos porcentuales (intervalo {100*gain[1]:.2f} a {100*gain[2]:.2f}).",
        "Cada persona pesa lo mismo. Cuando aporta varios folds, se promedian primero sus métricas. La BA promedia recalls de clases verdaderas presentes. Macro-F1 usa ese mismo soporte. Una precisión sin predicciones se deja vacía. Los conteos por clase y las matrices suman trials, por lo que pueden ponderar más a personas con más capturas. El MAE ordinal asigna un paso a una diferencia de 25 puntos porcentuales de instrucción.",
        line(["Dirección","Confusiones más frecuentes (real → predicha, trials)","Errores de 1 / 2 / 3 pasos"],
            [[t.split("_")[0],", ".join(f"{int(e['actual'])} → {int(e['predicted'])} ({e['n']})" for e in errs[t]["most_frequent"])," / ".join(str(x) for x in errs[t]["by_steps"].values())] for t in errs]),
        "Se generaron 2.000 remuestras de personas con reemplazo y percentiles al 95 %. Los intervalos son condicionales a los ajustes y participantes disponibles. Con doce personas, las colas son imprecisas y los entrenamientos LOSO se solapan. Cada permutación reordena etiquetas dentro de persona, captura y bloque, conserva los márgenes por estrato y vuelve a ajustar las doce regresiones. La comparación nula es descriptiva, con resolución de 99 réplicas por tarea. Sin valores p ni afirmaciones confirmatorias sobre las múltiples comparaciones.",
        "Se mantuvieron hiperparámetros fijos. Mayoría usa la clase más frecuente del entrenamiento con desempate lexicográfico. LDA usa regularización automática de covarianza para estabilizar características correlacionadas. Los coeficientes de logística y SVM usan C=1. metrics.csv contiene los cuatro modelos y los intervalos de BA, macro-F1 y MAE cuando corresponde.")
    report("PHASE4_READINESS.md","Preparación independiente para Fase 4",
        "**Justificación condicionada para estudiar repetibilidad entre capturas.** Hay nueve participantes con dos capturas elegibles para transferencia cronológica, 432 trials en sus capturas de prueba para dirección. la persona con tres capturas aporta tres capturas que requieren contraste con la bitácora para asignar visitas. La evidencia permite estudiar la variación entre capturas usando comparaciones por participante y condiciones comunes.",
        main_text,confound,duration,
        "La evaluación formal entre semanas requiere confirmar las visitas y sus intervalos. Deben conservarse los mismos file_id, máscaras, ventanas de duración común y denominadores por participante. Una réplica con marca temporal independiente y sensor físico permitiría evaluar alineación y apertura. Con estos datos no queda validado un decodificador proporcional ni el uso en tiempo real.")
    return dict(primary=main["direction"],tasks=main,cohorts=cohort,null=nil,ordinal_errors=errs,
                above_direction_chance=sum(r["ba"]>.5 for r in individual),direction_gain_vs_majority=gain,
                phase4_readiness="CONDICIONAL_REPETIBILIDAD_ENTRE_CAPTURAS",
                paired_prepare_ba=prep["ba"],matched_move_ba=paired["ba"],transfer_direction=transfer,
                block_direction=block,strict_direction=result("direction","strict_C"),
                figures_pdf=9,figures_png=9)
