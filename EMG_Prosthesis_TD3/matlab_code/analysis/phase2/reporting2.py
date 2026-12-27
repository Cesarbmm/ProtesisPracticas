from collections import Counter
import numpy as np
from aggregate import desc,hierarchical,med,qtiles
from characterize import CFG,COND,F1,ORDER,groups,read_json,rows,table


def grid(header,body):
    return "\n".join(["| "+" | ".join(header)+" |","|"+"|".join("---" for _ in header)+"|",
                      *["| "+" | ".join(str(x) for x in row)+" |" for row in body]])


def fmt(x):
    return "NE" if x is None else f"{x:.5f}"


def report(run,elig,v,w,ag,extra):
    cov,sens,ps,cs,sv,profiles,pairs,paired,stability=ag
    diffs,spec,pc,sp=extra
    baseline=read_json(F1/"summary.json")
    records={r["file_id"]:r for r in elig}
    totals={p:{r["phase"]:r for r in cov if r["unit"]=="total" and r["policy"]==p} for p in ("strict","selected")}
    c=totals["strict"];e=totals["selected"]
    assert len(records)==2522 and len({r["session"] for r in elig})==26 and len({r["subject"] for r in elig})==13
    f1rows=[r for r in rows(F1/"eligibility.csv") if r["cohort"]=="principal"]
    assert set(records)=={r["file_id"] for r in f1rows}
    assert len({r["file_id"] for r in elig if r["strict"]})==637
    assert all(c[ph]["trials"]==(507 if ph=="REST" else 130) for ph in ORDER)
    assert sum(r["n"] for r in elig if r["strict"])==next(r["samples"] for r in baseline["subsets"] if r["cohort"]=="principal" and r["subset"]=="C")
    assignment=sum(int(r["B_samples"]) for r in f1rows)
    outside=sum(int(r["A_samples"])-int(r["B_samples"]) for r in f1rows)
    byphase=grid(["Fase","Esperados","C estricto","Por fase","Personas","Capturas","s de soporte","Ventanas 250 ms"],
          [[p,e[p]["expected"],c[p]["trials"],e[p]["trials"],e[p]["subjects"],e[p]["captures"],f"{e[p]['seconds']:.2f}",e[p]["windows"]] for p in ORDER])
    main=[r for r in ps if r["policy"]=="selected" and r["channel"]=="ALL"]
    ph_table=grid(["Fase","RMS P25","RMS mediana","RMS P75","MAV mediana","IQR de RMS entre ventanas¹","Última − primera RMS¹"],
        [[r["phase"],fmt(r["q25"]),fmt(r["median"]),fmt(r["q75"]),fmt(r["mav"]),fmt(r["win_rms_iqr"]),fmt(r["last_first_rms"])] for r in main])
    pair_table=grid(["Política","Segmento","Trials","Pares trial–canal","Personas con Δ>0 / total","Δ RMS","Δ MAV","Rango Δ omitiendo una persona"],
        [[r["policy"],r["mode"],r["trials"],r["pairs"],f"{r['positive_subjects']}/{r['subjects']}",fmt(r["median"]),fmt(r["delta_mav"]),f"{fmt(r['omit_one_subject_min'])} a {fmt(r['omit_one_subject_max'])}"] for r in paired])
    pairmap={(r["policy"],r["mode"]):r for r in paired}
    comp=rows(run/"paired_composition.csv")
    added=next(float(r["median"]) for r in comp if r["mode"]=="onset500" and r["dimension"]=="composition" and r["key"]=="addition")
    pair_interpret=(f"En las fases completas, Δ es positivo en {pairmap['strict','phase']['positive_subjects']}/12 personas con C "
                    f"y {pairmap['selected','phase']['positive_subjects']}/12 por fase. En los primeros 500 ms cambia el resultado: "
                    f"C da Δ={fmt(pairmap['strict','onset500']['median'])} y la política por fase Δ={fmt(pairmap['selected','onset500']['median'])}. "
                    f"Restringida a los pares añadidos, esta última da Δ={fmt(added)}. El signo depende del tramo analizado y de los pares incluidos. "
                    "El desglose por posición y canal está en paired_composition.csv.")
    f1phase=rows(F1/"phase_quality_by_capture.csv")
    original={ph:med(float(r["median_rms"]) for r in f1phase if r["cohort"]=="principal" and r["phase"]==ph) for ph in ("PREPARE","MOVE")}
    positions=[]
    for (unit,pol,ph),g in groups([r for r in cov if r["unit"]=="position"],lambda r:(r["key"],r["policy"],r["phase"])).items():
        positions.append((unit,pol,ph,g[0]["trials"],g[0]["expected"]))
    post={p:next((n,den) for k,pol,ph,n,den in positions if k==4 and pol=="selected" and ph==p) for p in ORDER}
    pt=grid(["Posición","MOVE C","MOVE por fase","HOLD por fase","RELEASE por fase","REST por fase"],
          [[key,*[next(f"{n}/{den}" for k,pol,ph,n,den in positions if k==i and pol==policy and ph==phase)
            for policy,phase in (("strict","MOVE"),("selected","MOVE"),("selected","HOLD"),("selected","RELEASE"),("selected","REST"))]]
            for i,key in enumerate(("1–25","26–50","51–75",">75"),1)])
    movec=[r for r in cs if r["policy"]=="selected" and r["phase"]=="MOVE" and r["channel"]=="ALL"]
    levels=grid(["Dirección / nivel","Trials fase / 500 ms","Personas","RMS fase","RMS 500 ms","MAV fase","MAV 500 ms"],
        [[cond,f"{a['trials']} / {b['trials']}",b["subjects"],fmt(a["median"]),fmt(b["median"]),fmt(a["mav"]),fmt(b["mav"])]
         for cond in COND[:-1] for a in movec if a["condition"]==cond and a["mode"]=="phase"
         for b in movec if b["condition"]==cond and b["mode"]=="onset500"])
    diff_table=grid(["Contraste","Segmento","Capturas","Personas","Δ RMS mediano","P25–P75","Personas con Δ>0"],
        [[r["contrast"],r["mode"],r["captures"],r["subjects"],fmt(r["delta"]),f"{fmt(r['q25'])} a {fmt(r['q75'])}",r["positive"]] for r in diffs])
    specsum=[]
    for (n,hz),g in sorted(groups(spec,lambda r:(r["segment"],r["center"])).items()):
        a=[]
        for sub,sg in groups(g,lambda r:r["subject"]).items():
            a.append(med(med(x["dB"] for x in cg) for cg in groups(sg,lambda r:r["session"]).values()))
        specsum.append(dict(segment=n,hz=hz,bin=g[0]["closest_hz"],subjects=len(a),negative=sum(x<0 for x in a),median=med(a)))
    sp_table=grid(["Segmento Welch","Centro (Hz)","Bin (Hz)","Nivel relativo (dB)","Personas con depresión"],[[r["segment"],r["hz"],r["bin"],f"{r['median']:.2f}",f"{r['negative']}/{r['subjects']}"] for r in specsum])
    sens_summary=grid(["Soporte mínimo (≥7 canales)",*ORDER],[[f"{f} %",*[next(r["trials"] for r in sens if r["policy"]==f"f{f}_c7" and r["phase"]==ph and r["order_bin"]=="all") for ph in ORDER]] for f in (50,75,90)])
    pcd=med(med(med(r["difference"] for r in cg) for cg in groups(g,lambda r:r["session"]).values()) for g in groups(pc,lambda r:r["subject"]).values())
    matched=groups([r for r in v if r["phase"]=="MOVE" and r["selected"]],lambda r:r["channel"])
    chmed={ch:desc(cases)["median"] for ch,cases in sorted(matched.items())}
    capset=sorted({r["session"] for g in groups(elig,lambda r:r["subject"]).values() if len({v["session"] for v in g})==3 for r in g})
    measure=[r for r in sv if r["phase"]=="MOVE" and r["condition"]=="opening_0.50" and r["channel"]==3]
    between=qtiles([med(r["rms"] for r in g) for g in groups(measure,lambda r:r["subject"]).values()])
    repeat=med(med(r["repetition_iqr"] for r in g) for g in groups(measure,lambda r:r["subject"]).values())
    example=[r for r in stability if r["condition"]=="opening_0.50" and r["phase"]=="MOVE"]
    stab=med(med(r["spatial_r"] for r in g) for g in groups(example,lambda r:r["subject"]).values())
    sessiondiff=med(med(r["median_abs_difference"] for r in g) for g in groups(example,lambda r:r["subject"]).values())
    common="""Las unidades son SDK_COUNTS_DIV_128. El análisis principal incluye solo las capturas completas heredadas de Fase 1. Cada trial aporta una medición por canal y fase. En el resumen multicanal se toma primero la mediana entre canales admitidos del trial, luego entre trials de la captura, entre capturas de una persona y finalmente entre personas. P25–P75 describe heterogeneidad entre personas. Los intervalos no son de confianza."""
    selection=f"""# Disponibilidad, representatividad y selección temporal

## Universo y soporte

{byphase}

Denominadores de movimiento y REST independientes. Los recuentos de fases del mismo trial no se suman como movimientos distintos. De 2.522 registros instrumentales, 2.231 contienen muestras interiores; {assignment:,} muestras caen dentro y {outside:,} fuera del reloj del estímulo. El conjunto C contiene 130 movimientos y 507 REST. Tres capturas completas carecen de soporte interior y se preservan para preguntas instrumentales. Las cinco abortadas de Fase 1 quedan fuera de la cohorte principal.

{pt}

Al pasar de C a elegibilidad por fase, MOVE incorpora {e['MOVE']['trials']-c['MOVE']['trials']} segmentos adicionales ya etiquetados. Después de la posición 75, conserva {post['MOVE'][0]}/{post['MOVE'][1]} MOVE y {post['RELEASE'][0]}/{post['RELEASE'][1]} RELEASE. Los canales y fases pueden diferir en un mismo trial. condition_coverage.csv detalla participante, captura, condición, fase, bloque, posición, orden cronológico de captura dentro de persona y canal, incluidos ceros sobre fases esperadas. En el mapa, las combinaciones movimiento–REST y REST–MOVE no forman parte del diseño.

## Decisiones y sensibilidad

{sens_summary}

MOVE conserva el mismo denominador en los tres umbrales a siete canales. RELEASE cambia de 375 a 13 observaciones y REST de 1.106 a 142. Los 130 movimientos de C se concentran en las primeras 25 posiciones; el subconjunto emparejado C tiene por ello una composición temporal diferente del conjunto MOVE.

C se importa con sus índices y canales congelados y se comprueban sus métricas frente a Fase 1. Por fase se requieren COMPLETED, pertenencia a A, pasos temporales regulares en el trial, ≥75 % de soporte nominal de **esa fase**, ≤5 % de filas idénticas consecutivas y ≥7 canales que cumplen los criterios dentro de esa fase (finitos, en escala, rango >1e−12 y clipping ≤1 %). Sólo se usan muestras con la etiqueta original de la fase y tiempo en su intervalo nominal. Los límites y el soporte en segundos proceden de Fase 1. Un canal puede superar el control del trial completo y fallar el local o viceversa. La tabla de elegibilidad conserva ambas máscaras.

sensitivity_analysis.csv cruza 50, 75 y 90 % con 6, 7 y 8 canales. Presenta RMS ponderando por trial, captura y participante, más MAV y cobertura para cada política y posición observada. Las filas totales y condition_coverage.csv distinguen los ceros de una amplitud no estimable. Las variaciones entre políticas incluyen cambios en la composición de los datos; el contraste emparejado sobre las mismas observaciones mantiene fija esa composición dentro de cada par.

El reloj EMG nominal se retrasó respecto al reloj de sesión. Por ello, ni los nuevos segmentos ni los 500 ms comunes validan el instante físico del estímulo. La desaparición de RELEASE o de observaciones tardías limita cualquier generalización. En particular, los registros completamente exteriores contienen actividad instrumental, pero quedan sin asignación experimental en este análisis.
"""
    character=f"""# Caracterización de la señal

{common}

## Fases y evolución dentro del trial

{ph_table}

¹ Sólo segmentos con al menos dos ventanas completas. Ventanas de 50 muestras contiguas (250 ms), sin solapamiento, ancladas al inicio nominal de cada fase. Se conserva la posición de cada ventana. La diferencia última menos primera compara las ventanas observadas y puede abarcar distinta fracción de fase. La mediana por fase depende del número de segmentos y de las personas presentes. PREPARE tiene una consigna distinta de reposo; RELEASE y REST tienen etiquetas y ventanas separadas.

## PREPARE y MOVE emparejados

El cálculo original de Fase 1 daba {fmt(original['PREPARE'])} en PREPARE y {fmt(original['MOVE'])} en MOVE (medianas entre capturas y canales). Aquí Δ = RMS(PREPARE) − RMS(MOVE) dentro del mismo file_id y canal, antes de cualquier agregación.

{pair_table}

{pair_interpret}

La diferencia conserva su signo central bajo el emparejamiento de fases completas. La composición desigual entre personas o canales no basta para explicarlo dentro de esos pares. El contraste de inicio usa 100 muestras nominales en cada una de las dos fases. La duración observada, la posición del segmento dentro de la fase, la heterogeneidad de amplitudes y el desfase entre relojes pueden influir. Las amplitudes individuales y la sensibilidad al retirar una persona se conservan; el registro no identifica anticipación muscular.

## Canales y variabilidad

En MOVE, las medianas jerárquicas por canal 1–8 son {', '.join(fmt(x) for x in chmed.values())}. Comparando dentro de los mismos trials la mediana de canales 2–4 frente a la de 5–8, {sum(x>0 for x in sp.values())}/{len(sp)} participantes presentan un contraste positivo; mediana entre participantes {fmt(med(sp.values()))}. La numeración corresponde al dispositivo y no asegura equivalencia anatómica entre personas.

Ejemplo comparable: opening 50 %, MOVE, canal 3. La mediana por participante del IQR entre repeticiones dentro de captura fue {fmt(repeat)}. Los RMS medianos por participante tuvieron P25–P75 {fmt(between[0])}–{fmt(between[2])}. Para la misma condición y fase, los pares de capturas con canales comunes dieron diferencia absoluta mediana entre perfiles {fmt(sessiondiff)} y correlación espacial descriptiva {fmt(stab)} ({len(example)} pares de {len(set(r['subject'] for r in example))} personas; primero se resume dentro de persona). Una correlación alta puede coexistir con un cambio de escala. Se conservan las tres capturas de la persona con tres capturas ({', '.join(capset)}) y todos los pares disponibles sin asignar semanas.

## Precheck y espectro

La mediana jerárquica de RMS de precheck menos mediana de captura fue {fmt(pcd)} en las {len(pc)} parejas captura–canal de las 26 capturas. La tarea y la mezcla de fases son distintas; el contraste no establece deterioro instrumental.

{sp_table}

Se cuantificó el bin más cercano a 50 y 60 Hz respecto a la mediana de los bins situados a 3–5 Hz del centro, en dB de potencia. Para 128 muestras se reutilizó la PSD mediana por captura/canal de Fase 1. La comprobación con 200 muestras calcula primero el contraste en cada trial y luego la mediana por captura/canal. Los dos estimadores cambian tanto resolución como orden de agregación. Ambos usan Hann periódica, 50 % de solapamiento y centrado de cada segmento. El control sintético de ruido blanco comprueba que el estimador no genera sistemáticamente depresiones en esos centros. En el camino RAW inspeccionado, MyoData.addDataEMG divide por 128 y conserva los valores en emg_log; MyoMexDataSource los copia y makeMyoTrial los persiste. No se identificó un filtro de rechazo en ese camino MATLAB. El firmware, la electrónica, el proveedor anterior a emg_log y las condiciones de adquisición no se midieron por separado. La causa física de las depresiones sigue abierta.
"""
    readiness=f"""# Preparación para Fase 3

**Justificación condicional.** Los datos permiten formular comparaciones exploratorias de actividad bajo las etiquetas guardadas, especialmente MOVE y HOLD. El subconjunto por fase aporta {e['MOVE']['trials']} movimientos MOVE de {e['MOVE']['subjects']} participantes y {e['MOVE']['captures']} capturas. Para cada observación deben conservarse file_id, fase, máscara de canal, cobertura, posición y captura. C sigue siendo la referencia restrictiva para preguntas que requieren todo el movimiento. RELEASE conserva {e['RELEASE']['trials']} observaciones y pierde las tardías. No hay respaldo para generalizar sus resultados al final de la captura.

{levels}

Para comparar niveles, la ventana inicial de 500 ms controla el tiempo nominal observado, con 100 muestras consecutivas de la misma fase en cada trial. Los niveles son instrucciones y la duración de MOVE está ligada por diseño al nivel. Duración, posición y target no son variables de actividad EMG. Toda evaluación futura de separabilidad deberá distinguir participantes y capturas, controlar desequilibrios y evitar que ventanas del mismo trial aparezcan en conjuntos independientes. La factibilidad de formular esa pregunta no constituye evidencia predictiva. La sincronía física y la apertura real siguen sin referencia externa. Los resultados descriptivos no justifican una conclusión sobre fuerza, intención proporcional o control.
"""
    report_text=f"""# Fase 2 · Caracterización exploratoria de la actividad EMG

## Disponibilidad antes de amplitudes

{byphase}

Se reutilizó la cohorte principal y el manifiesto de Fase 1. Los primeros resultados son de disponibilidad, no de fisiología. En MOVE se pasa de {c['MOVE']['trials']} a {e['MOVE']['trials']} registros. En RELEASE persiste la pérdida de cobertura. Las cinco capturas abortadas mantienen su función secundaria en Fase 1. SELECTION_BIAS_ASSESSMENT.md especifica el universo, las máscaras y el efecto del orden.

## Actividad registrada y comparaciones emparejadas

{common}

{ph_table}

{pair_table}

{pair_interpret}

El resultado emparejado describe diferencias dentro de las señales registradas con el reloj del software. SIGNAL_CHARACTERIZATION.md desarrolla las explicaciones compatibles, los perfiles individuales, el precheck y el contraste espectral.

## Direcciones y niveles instruidos

{levels}

{diff_table}

En MOVE entero, el contraste mediano opening menos closing es negativo a 25, 50 y 75 % y cercano a cero al 100 %. En los primeros 500 ms es negativo en los cuatro niveles, con variación entre sujetos. El contraste 100 menos 25 % se reduce de 0,01212 a 0,00552 en opening y de 0,00910 a 0,00370 en closing al fijar la duración. Hay una tendencia descriptiva en los extremos. Los cuatro puntos no forman una progresión uniforme entre participantes y segmentos; el caso de closing en MOVE entero incluye un descenso de la mediana agregada de 25 a 50 %.

Los contrastes opening−closing comparan el mismo nivel en la misma captura antes de resumir dentro de persona. Los contrastes 100−25 y la pendiente descriptiva por incremento de 25 puntos se calculan en capturas con los cuatro niveles de esa dirección. Los cambios de mediana al pasar de MOVE completo a los primeros 500 ms muestran la dependencia respecto al segmento elegido. Ni la pendiente ni la diferencia entre direcciones prueban separabilidad.

## Figuras y trazabilidad

Las nueve figuras se entregan como PDF y PNG. El manifiesto de figures/ vincula cada exportación con su tabla de origen y SHA256. La figura 03 muestra ejemplos de opening y closing al 50 % en la primera captura, ordenada por ID, que contiene ambos en C; se eligió el primer intento admisible de cada dirección. Las demás figuras resumen el universo indicado en sus ejes y tablas. Los datos ausentes no se imputaron.

## Dictamen

**PHASE2_COMPLETE.** Se conciliaron los registros con Fase 1, se verificaron las etiquetas observadas y la reproducción de las métricas C, y se comprobaron las ventanas dentro de trial y fase. La preparación científica para Fase 3 es condicional a la pregunta, la unidad independiente, la cobertura y el reloj registrado. No se entrenaron modelos ni se realizaron contrastes de significancia. PHASE3_READINESS.md identifica comparaciones defendibles y límites.
"""
    for name,text in [("SELECTION_BIAS_ASSESSMENT.md",selection),("SIGNAL_CHARACTERIZATION.md",character),("PHASE3_READINESS.md",readiness),("PHASE2_REPORT.md",report_text)]:
        (run/name).write_text(text,encoding="utf8")
    return dict(phase3_readiness="CONDICIONAL",primary_trials=len(records),strict_trials=637,inside_samples=assignment,outside_samples=outside,
                phase_counts={p:e[p] for p in ORDER},strict_counts={p:c[p]["trials"] for p in ORDER},late_phase_counts=post,
                paired=paired,matched_direction_level=diffs,spatial_subject_delta=sp,spectral=specsum,precheck_minus_capture=pcd,
                primary_move_profile=chmed,example_profile_stability=stab,example_profile_abs_delta=sessiondiff)
