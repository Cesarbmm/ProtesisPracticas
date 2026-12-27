"""Conciliación, dictamen y publicación exclusivamente local de agregados."""
from collections import Counter
import hashlib
import re

import numpy as np

from figures import render
from sources import F0, read_json, rows, save_json, sha, table
from summarize import condition, groupby, paired_quality, quant, subset_stats, temporal_stats


def md(header, data):
    return "\n".join(["| "+" | ".join(header)+" |","|"+"|".join("---" for _ in header)+"|",
                      *["| "+" | ".join(str(c) for c in r)+" |" for r in data]])


def interval(vals):
    a=quant(vals)
    return "NE" if a[2] is None else f"{a[2]:.4g} [{a[1]:.4g}, {a[3]:.4g}]"


def publish(run,cfg,trials,phases,eligible,sensitivity,env):
    f0=read_json(F0/"08_summary.json")
    done=[r for r in trials if r["status"]=="COMPLETED"]
    outside=[r for r in done if r["samples"] and r["inside"]==0]
    release=[r for r in done if r["missing_phases"]=="RELEASE"]
    pri=[r for r in trials if r["cohort"]=="principal"]
    full=sum(r["status"]=="COMPLETED" and not r["missing_phases"] for r in pri)
    reconciliation={
        "trials":(len(trials),sum(f0["trial_statuses"].values())),
        "samples":(sum(r["samples"] for r in trials),f0["emg_samples"]),
        "outside":(sum(r["before"]+r["after"] for r in trials),f0["outside_emg_samples"]),
        "all_outside_completed":(len(outside),sum(f0["entirely_outside_completed"].values())),
        "only_release_missing":(len(release),f0["missing_phases"]["RELEASE"]),
        "primary_all_phases":(full,f0["phase1_all_phases_observed"]),
        "primary_completed":(sum(r["status"]=="COMPLETED" for r in pri),f0["phase1_structural_indices"]),
        "imu":(sum(r["imu_samples"] for r in trials),f0["imu_samples"])}
    assert all(x==y for x,y in reconciliation.values()),reconciliation
    subsets=subset_stats(run,eligible,cfg)
    patterns,trajectory=temporal_stats(run,trials)
    metrics=rows(run/"channel_metrics.csv")
    phase_quality=rows(run/"phase_channel_quality.csv")
    pairs,ps=paired_quality(run,metrics,phase_quality)
    render(run,trials,phases,pairs,subsets,patterns)
    captures=groupby(trials,lambda r:r["session"])
    pc={r["session"]:r for r in rows(run/"precheck_clock.csv")}
    clock=[]
    for s,g in sorted(captures.items()):
        g.sort(key=lambda r:int(r["trial_id"]))
        first,last=g[0],g[-1]
        clock.append(dict(session=s,cohort=first["cohort"],precheck_end_lag_s=float(pc[s]["last_end_lag_s"]),
                          first_trial_lag_s=first["batch_end_lag_first_s"],last_trial_lag_s=last["batch_end_lag_last_s"],
                          increment_s=last["batch_end_lag_last_s"]-first["batch_end_lag_first_s"],
                          host_precheck_end_to_first_start_s=first["trial_start_source_s"]-float(pc[s]["last_arrival_s"]),
                          completed_all_outside=sum(r in outside for r in g),
                          only_release_missing=sum(r["status"]=="COMPLETED" and r["missing_phases"]=="RELEASE" for r in g)))
    table(run/"clock_by_capture.csv",clock)
    severe=[r for r in clock if r["completed_all_outside"]]
    sums=md(["Conjunto","Subconjunto","Personas","Capturas","Mov.","REST","Muestras","Min equivalentes"],
            [[r["cohort"],r["subset"],r["participants"],r["sessions"],r["movement"],r["rest"],r["samples"],f"{r['seconds']/60:.2f}"] for r in subsets])
    sensitivity_table=md(["Cobertura mínima por fase","C principal","C secundaria"],
        [[v,next(r["trials"] for r in sensitivity if (r["cohort"],r["min_fraction"],r["min_channels"])==("principal",v,7)),
            next(r["trials"] for r in sensitivity if (r["cohort"],r["min_fraction"],r["min_channels"])==("secundaria",v,7))] for v in cfg["sensitivity_phase"]])
    conditions=groupby([r for r in eligible if r["cohort"]=="principal"],condition)
    cond_table=md(["Condición instruida","A","B","C","Participantes C","Capturas C"],
        [[k,sum(r["A"] for r in v),sum(r["B"] for r in v),sum(r["C"] for r in v),
          len({r["subject"] for r in v if r["C"]}),len({r["session"] for r in v if r["C"]})] for k,v in sorted(conditions.items())])
    allqc=[r for r in metrics if r["role"]=="trial"]
    primaryqc=[r for r in allqc if r["cohort"]=="principal"]
    clip=[r for r in metrics if float(r["clip_fraction"])>.01]
    channel_table=md(["Canal","RMS","MAV","DE","Rango máx.−mín.","Amplitud de RMS entre ventanas completas"],
        [[ch,*[interval(r[k] for r in g) for k in ("rms","mav","sd","dynamic_range","window_rms_span")]]
        for ch,g in sorted(groupby(primaryqc,lambda r:r["channel"]).items())])
    quality_by_phase=md(["Fase C","Mediana de RMS","Mediana de MAV"],
        [[k,interval(r["median_rms"] for r in v),interval(r["median_mav"] for r in v)]
         for k,v in groupby([r for r in ps if r["cohort"]=="principal"],lambda r:r["phase"]).items()])
    time_table=md(["Conjunto","Intentos","Antes","Dentro","Después","Dentro (%)","Completos fuera","Solo falta RELEASE"],
        [[r["cohort"],r["attempts"],r["before"],r["inside"],r["after"],f"{100*r['inside_fraction']:.2f}",r["entirely_outside_completed"],r["only_release_missing"]] for r in patterns if r["unit"]=="cohorte"])
    severe_table=md(["Captura","Completos fuera","Precheck final (s)","Primer lote (s)","Último lote (s)"],
        [[r["session"],r["completed_all_outside"],f"{r['precheck_end_lag_s']:.2f}",f"{r['first_trial_lag_s']:.2f}",f"{r['last_trial_lag_s']:.2f}"] for r in severe])
    mapped=sum(r["inside"] for r in trials)
    n_samples=sum(r["samples"] for r in trials)
    out_before=sum(r["before"]==r["samples"] for r in outside)
    no_events=sum(bool(r["missing_event_phases"]) for r in done)
    early=sum(r["end_minus_release_start_s"]<0 for r in release)
    bad_anchor=[r for r in trials if (r["event_anchor_error_s"] or 0)>1e-7]
    nominal_steps=sum(r["irregular_steps"] for r in trials)
    cpri=[r for r in eligible if r["C"] and r["cohort"]=="principal"]
    paired=groupby(cpri,lambda r:r["subject"])
    paired_count=sum(len({r["session"] for r in v})>=2 for v in paired.values())
    zero=[s for s,v in groupby([r for r in eligible if r["cohort"]=="principal"],lambda r:r["session"]).items() if not any(r["C"] for r in v)]
    order_groups=groupby([r for r in eligible if r["cohort"]=="principal"], lambda r:min(4,1+(int(r["trial_id"])-1)//25))
    order_table=md(["Orden del intento en captura","Intentos","Registros C"],[[k,len(v),sum(r["C"] for r in v)] for k,v in sorted(order_groups.items())])
    rate_summary=quant(float(r["repeated_rows"]) for r in allqc if r["channel"]=="1")
    primary_phase={k:quant(r["coverage"] for r in v) for k,v in groupby([p for p in phases if p["cohort"]=="principal" and p["status"]=="COMPLETED"],lambda r:r["phase"]).items()}
    fs=cfg["nominal_hz"]
    eligible_psd=len({r["file_id"] for r in allqc if r["welch_eligible"]=="True"})
    fq=rows(run/"welch_psd.csv")
    peaks=[]
    for _,vs in groupby([r for r in fq if r["role"]=="trial" and r["session"] in {p["session"] for p in pri}],lambda r:(r["session"],r["channel"])).items():
        peaks.append(float(max(vs,key=lambda r:float(r["median_psd"]))["hz"]))
    primarypairs=[p for p in pairs if p["cohort"]=="principal"]
    pcr=interval(float(p["precheck_rms"]) for p in primarypairs)
    capr=interval(p["rms_median"] for p in primarypairs)
    result=dict(status="PHASE1_COMPLETE",phase2_readiness="CONDICIONAL",subsets=subsets,reconciliation={k:{"observed":v[0],"phase0":v[1]} for k,v in reconciliation.items()},
        assignable_fraction=mapped/n_samples,by_cohort=[r for r in patterns if r["unit"]=="cohorte"],min_phase_policy=cfg["phase_coverage_min"],
        zero_C_complete_captures=zero,primary_C_subjects_with_two_or_more_captures=paired_count,
        fully_outside_before=out_before,only_release_last_sample_before_onset=early,completed_missing_event_phases=no_events,
        emg_irregular_steps=nominal_steps,nonzero_event_anchor_residuals=len(bad_anchor),severe_clock_captures=severe,
        qualified_welch_trials=eligible_psd,flat_trial_channel_records=sum(r["flat"]=="True" for r in allqc),
        clipping_over_1pct_trial_channel_records=sum(r["role"]=="trial" for r in clip),
        nonfinite_values=sum(int(r["nonfinite"]) for r in allqc),out_of_adc_values=sum(int(r["adc_outside"]) for r in allqc),
        primary_phase_coverage_quantiles_min_q25_median_q75_max=primary_phase,
        sensitivity=sensitivity,policy=cfg)
    temporal=f"""# Diagnóstico de los relojes de adquisición y estímulo

{time_table}

## Evidencia observada
En {out_before}/{len(outside)} archivos COMPLETED enteramente fuera de intervalo, la última muestra EMG precede al inicio del trial. Los {len(release)} movimientos adicionales sin RELEASE tienen {early} finales EMG anteriores al inicio previsto de RELEASE. El margen hasta ese inicio tiene mediana {abs(np.median([r['end_minus_release_start_s'] for r in release])):.3f} s. Se conservaron los signos originales en temporal_trials.csv. El máximo error entre time_emg y source_time_emg − trial_start_source_time es {max(r['source_anchor_error_s'] or 0 for r in trials):.5g} s.

{severe_table}

Los tiempos de la tabla son llegada del lote menos tiempo EMG reconstruido de su última muestra. El desfase ya está presente en el primer lote científico de las cuatro capturas. En las cuatro capturas, el precheck ya termina con un desfase comparable. Una escritura entre trials o el orden de movimientos no puede explicar por sí solo el desplazamiento inicial. Un desfase fijo idéntico para todas las capturas tampoco reproduce las observaciones. En las capturas completas el incremento entre el primer y último lote tiene mediana {np.median([r['increment_s'] for r in clock if r['cohort']=='principal']):.2f} s. La trayectoria por intento, incluidos los huecos entre trials, está en clock_trajectory.csv. Este cálculo describe dos relojes registrados; no mide latencia fisiológica.

## Hipótesis contrastadas

| Hipótesis | Contraste | Resultado |
|---|---|---|
| El programa omitió solicitar RELEASE o REST | Buscar las fases esperadas en target_events de cada COMPLETED | {no_events}/{len(done)} presentan alguna fase esperada ausente en los eventos. Los eventos registran solicitudes de la aplicación. |
| La fórmula de asignación produce OUTSIDE aunque el tiempo esté dentro | Aplicar independientemente los límites de inicio y duración, con la tolerancia de adquisición, y comparar muestra a muestra | Coincidencia exacta en los {len(trials)} intentos. |
| La anomalía procede de un reloj EMG desplazado respecto al reloj de la sesión | Comparar tiempos de fuente, llegada, inicio y final; ubicar el último EMG respecto al inicio de RELEASE | Todos los registros completamente fuera son anteriores. La mediana entre trials del desfase terminal por lote es {np.median([r['batch_end_lag_median_s'] for r in outside]):.2f} s en ese grupo y {np.median([r['batch_end_lag_median_s'] for r in release]):.2f} s en los movimientos sin RELEASE. |
| Saltos visibles en el reloj reconstruido explican el problema | Contar pasos EMG que se apartan más de 0,5 ms de los 5 ms nominales dentro de cada trial | {nominal_steps} saltos. La reconstrucción nominal puede ocultar irregularidad de entrega real. |
| Hubo pérdida de paquetes, bloqueo del host, suspensión o retraso de callbacks | Revisar los observables independientes disponibles | Las llegadas agrupan muestras; ninguna identifica por sí sola el evento físico que originó el desfase. |

MyoMex.currTime calcula tiempo de pared relativo mediante now. MyoData.addDataEMG ancla el primer lote a currTime y después avanza desde prevTimeEMG en pasos nominales de 5 ms. MyoMexDataSource.read conserva el reloj del proveedor y marca cada lote con una llegada compartida. MyoAcquisitionSession.beginTrial toma el tiempo de inicio del host; dentro de una secuencia conserva el material acumulado durante las escrituras entre registros. capture obtiene LastClock antes de leer el lote. Esto permite pequeñas llegadas posteriores al límite guardado. Se observaron {sum(r['arrival_after'] for r in trials)} muestras con esa marca de llegada. makeMyoTrial resta el ancla, preserva todos los datos y aplica OUTSIDE. myoProtocolTarget inicia RELEASE tras PREPARE + MOVE + HOLD. La copia de trabajo de MyoMex.m coincide con el SHA256 de captura. Para MyoData.m, el objeto Git coincide byte a byte con el SHA256 registrado en las 31 capturas. La copia de trabajo difiere por los finales de línea CRLF, verificados al compararla con ese objeto tras normalizar a LF en memoria. Los originales se conservaron intactos.

En {len(bad_anchor)} intentos, la diferencia entre source_time del evento menos el ancla y trial_time del evento superó 0,1 µs (máximo {max(r['event_anchor_error_s'] or 0 for r in trials):.5f} s). Los casos afectados se identifican por file_id en anomalies.csv. El tiempo relativo de presentación pasa por max(0, elapsed) en preview. El informe conserva este residuo como incidencia de evento. La constancia interna del reloj EMG no demuestra estabilidad física. No se realinearon datos, ni se tomó arrival_time como sustituto de tiempo de muestreo.

## Alcance causal
La causa inmediata de la pérdida de etiquetas está identificada en el dominio registrado: los relojes avanzan con mecanismos distintos y las muestras reconstruidas quedan por detrás de las ventanas del protocolo. Los offsets iniciales grandes y su evolución están medidos. La cronología exacta de hardware, el historial previo a la primera muestra disponible y el instante físico del estímulo requieren telemetría independiente. Las figuras 01–02 y temporal_patterns.csv documentan la distribución por participante, captura, bloque, dirección, nivel y orden.
"""
    policy=f"""# Política de calidad y sensibilidad

Se fijaron criterios operativos en policy.json antes del cálculo de los subconjuntos. Son decisiones de este estudio; el límite de clipping del 1 % y el umbral del 5 % para filas repetidas proceden del indicador de adquisición. Las decisiones temporales no se optimizaron con etiquetas predictivas.

**A · caracterización instrumental.** Todo MAT definitivo íntegro según Fase 0, con EMG finito y al menos una muestra. Incluye estados parciales y ambas cohortes.

**B · muestras asignables en el reloj guardado.** Intersección de A con time_emg entre −1 ns y duration +1 ns, en concordancia exacta con la máscara original. Un trial contribuye con sus muestras interiores aunque solo cubra una fase. Una ubicación interior no certifica sincronía física.

**C · aptitud operativa por fase.** Requiere COMPLETED y al menos {cfg['phase_coverage_min']:.0%} de la duración nominal de **cada** fase esperada. Una muestra aporta soporte desde su tiempo hasta el menor entre el siguiente tiempo y un paso nominal, recortado a la fase. La región C conserva únicamente muestras interiores etiquetadas y dentro de la ventana nominal de su propia fase. Se exigen ≥{cfg['usable_channels_min']} canales utilizables en esa región: finitos, dentro de la escala SDK, rango >1e−12 y clipping ≤1 %. El criterio de canal se evalúa por registro sobre la unión de las fases nominales. Las métricas por fase permiten examinar defectos más localizados. Se admiten ≤5 % de filas completas idénticas sucesivas entre muestras contiguas y ningún paso EMG irregular en el trial. Toda exclusión y la lista de canales utilizables se conservan en eligibility.csv. Los conjuntos secundarios jamás se suman al principal para construir pares de visitas.

{sums}

Duración equivalente = muestras/200. Describe volumen de señal por canal disponible. La duración de fase observada se calcula separadamente mediante soporte temporal. Los intervalos de muestras están indexados desde 1 e incluyen ambos extremos.

{sensitivity_table}

sensitivity.csv cruza cada umbral temporal con mínimos de 6, 7 y 8 canales e informa participantes, capturas, movimientos, REST y segundos. El porcentaje C de una condición se calcula sobre su propio A. El umbral puede favorecer REST, que exige una sola fase, y los primeros intentos de la captura. El conjunto C permite análisis exploratorio condicionado a cobertura; no recupera observaciones perdidas.
"""
    ready=f"""# Preparación para Fase 2

**Condicional para análisis descriptivos de señal y comparaciones exploratorias por fase.** Utilizar A para el comportamiento instrumental, B para la localización relativa a los eventos guardados y C con sus máscaras de muestras y canales para fases. La correspondencia física entre contracción y estímulo permanece incierta en los tres subconjuntos.

{sums}

{cond_table}

En el principal, {paired_count} participantes tienen registros C en al menos dos capturas. La cobertura de cada condición en ambas visitas debe verificarse por persona antes de cualquier comparación longitudinal. Las capturas completas sin registros C son {', '.join(zero)}. La tercera captura de la persona con tres capturas conserva su identidad propia. Las visitas experimentales requieren bitácora.

{order_table}

La selección está concentrada al inicio. En el principal, {sum(r["C"] for r in eligible if r["cohort"]=="principal" and int(r["trial_id"])>75)} de los intentos posteriores al número 75 satisfacen C. Para estudios posteriores, especificar condición, fase, canal, cohorte y denominador antes de comparar. Ventanas dentro de trials y trials de una misma captura comparten dependencia. El participante es la unidad independiente para evaluar generalización. La selección altera la distribución temporal y el balance movimiento/REST. La evidencia actual no valida clasificación, control proporcional, fuerza ni apertura física.
"""
    spec_range=quant(peaks)
    report=f"""# Fase 1 · Calidad de señal EMG y validez temporal

## Resultado principal
En {len(trials)} MAT definitivos, {mapped:,}/{n_samples:,} muestras ({100*mapped/n_samples:.2f} %) están dentro del intervalo registrado del estímulo. La mayor pérdida de información para análisis por fase es temporal. El conjunto principal separa 26 capturas completas de cinco abortadas en el secundario. Los {len(done)} archivos COMPLETED se distribuyen entre ambos.

{time_table}

{sums}

## Adquisición y métodos
La selección se heredó de {F0.name}; cada fila conserva file_id para enlazar el MAT con 11_provenance_manifest.csv de Fase 0. Se utilizaron ocho canales RAW en SDK_COUNTS_DIV_128. Se midieron RMS, MAV, desviación estándar poblacional, IQR, rango y clipping en cada archivo/canal. Las ventanas no solapadas de 200 muestras (1 s nominal) parten de la primera muestra guardada. Se conservan las colas incompletas identificadas. Los resúmenes de estabilidad usan únicamente ventanas completas. No se aplicaron filtros, imputación, realineación, entrenamiento ni pruebas inferenciales.

## Calidad instrumental
En los {len(allqc):,} pares trial–canal se observaron {result['flat_trial_channel_records']} rangos planos, {result['out_of_adc_values']} valores fuera de escala y {result['nonfinite_values']} valores no finitos. Superaron el 1 % de clipping {result['clipping_over_1pct_trial_channel_records']} pares trial–canal de {len({r['file_id'] for r in clip if r['role']=='trial'})} archivos; los detalles están en anomalies.csv. La fracción de filas RAW sucesivas idénticas por trial presentó mediana {rate_summary[2]:.5f} y máximo {rate_summary[4]:.5f}. Los excesos de clipping se concentraron en {", ".join(sorted({r["session"] for r in clip}))}. Los saltos máximos de amplitud por canal se guardan en channel_metrics.csv, sin etiquetar automáticamente transitorios musculares como artefactos.

**Conjunto principal.** Cada celda muestra mediana [P25, P75] entre intentos para ese canal, en unidades SDK_COUNTS_DIV_128. El rango de RMS entre ventanas describe variación dentro de cada trial. No se han agrupado ventanas como réplicas independientes.

{channel_table}

En {len(primarypairs)} parejas captura–canal del principal, el RMS del precheck fue {pcr}, frente a {capr} para las medianas de captura. El precheck y la captura pueden incluir tareas distintas; esta comparación caracteriza la escala registrada. Los valores emparejados de cada canal están en precheck_capture_pairs.csv.

## Fases, espectro e IMU
Dentro de C se calcularon RMS y MAV sobre las muestras nominales de cada fase, solo en los canales admitidos. La tabla resume las medianas por captura y canal del principal; cada resumen tiene un denominador disponible en phase_quality_by_capture.csv. La validez temporal queda condicionada a los relojes registrados.

{quality_by_phase}

Se estimó PSD unilateral de Welch en {eligible_psd}/{len(trials)} trials, con reloj reconstruido regular, al menos dos segmentos de 128 muestras, Hann periódica, paso 64, sustracción de media exclusivamente dentro del estimador y escalado de densidad por Hz. Resolución {fs/128:.4f} Hz; banda 0–100 Hz. El bin de máxima densidad de las PSD medianas por captura/canal en el principal tuvo mediana {spec_range[2]:.2f} Hz [P25 {spec_range[1]:.2f}, P75 {spec_range[3]:.2f}]. El espectro describe banda registrada a frecuencia nominal. No identifica por sí solo un artefacto ni actividad muscular específica.

La IMU aportó {sum(r['imu_samples'] for r in trials):,} muestras. En los trials principales, el RMS de la norma de velocidad angular fue {interval(r.get('gyro_rms_deg_s') for r in pri)} °/s; la máxima excursión angular respecto del primer cuaternión del trial fue {interval(r.get('max_orientation_from_first_deg') for r in pri)} °. Ambas son descripciones del movimiento del sensor. No se usaron para etiquetar apertura.

## Diagnóstico temporal y sesgos de disponibilidad
{out_before} COMPLETED se ubican enteramente antes del estímulo. En otros {len(release)} movimientos el último tiempo EMG queda antes de RELEASE aun cuando se solicitaron eventos de esa fase. El diagnóstico técnico completo está en TEMPORAL_ROOT_CAUSE_ASSESSMENT.md. La cobertura por fase, incluyendo ceros observados, está en phase_coverage.csv. Las diferencias entre bloques y orden de captura se pueden reconstruir en temporal_patterns.csv. Las sesiones y condiciones con pérdida de cobertura se detallan en PHASE2_READINESS.md.

{cond_table}

## Figuras
Las ocho figuras se entregan en figures/ como PDF vectorial y PNG. 01 ubica las muestras respecto al reloj; 02 muestra el soporte de fases; 03 y 04 resumen calidad y distribución por canal; 05 compara precheck y captura; 06 identifica trazas reales por file_id; 07 muestra subconjuntos y 08 caracteriza el espectro. Para 06 se tomaron tres ejemplos de movimientos COMPLETED principales: admisión en C según la política principal, ausencia exclusiva de RELEASE y todas las muestras fuera. Se eligió el archivo mediano por desfase terminal de lote dentro de cada estrato, con desempate por ID. El CSV conserva los ocho canales y la figura muestra los canales 1 y 8 en escala original. El manifiesto de figuras contiene el hash de las tablas fuente y de cada exportación.

## Reproducibilidad, alcance y límites
Ejecución local con MATLAB {env['matlab']}, Python {env['python']} y NumPy {env['numpy']}. Se verificaron las tres skills metodológicas instaladas mediante sus SKILL.md y las huellas de la revisión de Fase 0. Se usaron sus criterios de EDA acotado, visualización y evaluación de evidencia; ningún script de esas skills leyó datos humanos. Se verificaron contra el manifiesto histórico los SHA256 de los {env['raw_hashes_pre_post']} MAT de entrada antes y después, y el inventario de {env['source_inventory_files']} archivos de la raíz. Los conteos conciliados están en summary.json; los tests sintéticos en tests.txt.

**Dictamen operativo: PHASE1_COMPLETE.** La preparación científica para Fase 2 es condicional a las muestras, canales y sujetos disponibles por pregunta. Los niveles siguen siendo objetivos instruidos. El cierre valida cálculos y trazabilidad; la sincronía física y la calidad predictiva requieren evidencia independiente.
"""
    for name,body in (("PHASE1_REPORT.md",report),("TEMPORAL_ROOT_CAUSE_ASSESSMENT.md",temporal),
                      ("DATASET_QC_POLICY.md",policy),("PHASE2_READINESS.md",ready)):
        (run/name).write_text(body,encoding="utf-8")
    save_json(run/"summary.json",result)
