"""Spanish report and independent human review materials for R1."""
import numpy as np
from run_r1 import SEED,STRATA,table


NAMES={'control_C':'Control F1-C principal','missing_RELEASE':'Movimiento sin RELEASE','entirely_before':'Todo anterior'}


def write_reports(run,s,outcomes,ts,groups,ann,ctx,selection):
    results=s['by_stratum']
    t=[x for x in ts if x['kind']=='ANCHOR_REVIEW' and x['decision']=='ACCEPT' and x['stratum']=='entirely_before']
    before=[x['seconds_before_first_event'] for x in t]
    contexts=[x for x in ts if x['kind']=='CONTEXT_ONLY' and x['stratum']=='entirely_before']
    n_context=len({x['case'] for x in contexts})
    comparable=[r for r in groups if r['anchor_overlap']=='True' and r['iou']!='']
    def quantile(field):
        vals=[int(r[field]) for r in comparable]
        return f'{min(vals)} / {np.median(vals):g} / {max(vals)}' if vals else 'sin pares'
    lines=['# R1 · Piloto de segmentación ciega de EMG Myo','',
        f'**REVISIÓN_HUMANA_REQUERIDA.** En 27 anclas se delimitaron provisionalmente {s["accepted"]} episodios en {s["identifiable_records"]} registros. Se conservaron {s["uncertain_intervals"]} intervalos inciertos. No hubo confirmación humana ni evidencia independiente suficiente para asignar una instrucción a un segmento.',
        '', '## Resultados por estrato','',
        '| Estrato | Anclas | Personas / capturas | Anclas con episodio | Episodios provisionales | Propuestas A / B | Grupos | Anclas con incertidumbre | Intervalos pendientes¹ |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for st,r in results.items():
        lines.append(f'| {NAMES[st]} | {r["records"]} | {r["persons"]} / {r["sessions"]} | {r["identifiable"]} | {r["accepted"]} | {r["candidates_A"]} / {r["candidates_B"]} | {r["groups"]} | {r["ambiguous"]} | {r["pending_intervals"]} |')
    lines+=['','¹ Incluye intervalos aceptados provisionalmente e inciertos. Las fichas sin intervalo también precisan lectura independiente. Una ancla puede contener un episodio y otro intervalo incierto. Las propuestas se cuentan por método cuando tocan al menos una fila del ancla. Los grupos unen propuestas con filas en común. Los vecinos aportan contexto sin ampliar el denominador.',
            '', '| Estrato | Ambos detectan | Acuerdo estricto de ancla | Doble silencio | Grupos múltiples / anclas con varios episodios aceptados | IoU mediana² | Grupos solo en contexto |',
            '|---|---:|---:|---:|---:|---:|---:|']
    for st,r in results.items():
        lines.append(f'| {NAMES[st]} | {r["both_methods"]} | {r["strict"]} | {r["double_silence"]} | {r["multiple_groups"]} / {r["multiple_accepted"]} | {r["median_sample_iou"]:.3f} | {r["context_only_groups"]} |')
    lines+=['','² Intersección/unión de filas del ancla marcadas por A y B. Excluye el doble silencio. Acuerdo estricto requiere exactamente un intervalo de cada método en cada grupo del ancla, IoU ≥0,50 y diferencias de ambos límites ≤30 filas. La fragmentación de A frente a la continuidad de B afecta a este resultado. Los métodos comparten el RAW, la combinación por mediana y la normalización local; sus errores pueden estar correlacionados.',
            f'En {len(comparable)} grupos con correspondencia uno a uno, diferencias absolutas de inicio (mínimo / mediana / máximo), en filas: {quantile("onset_diff")}. Para el final: {quantile("offset_diff")}. Cada fila equivale a 5 ms nominales. Las ventanas centradas suavizan las transiciones. Estos valores describen desacuerdo instrumental; la exactitud de los límites físicos queda sin estimar.',
            '', '## Selección, parámetros y sensibilidad','',
            f'Se usaron los inventarios y las secuencias de R0 run_20261130_111025 y las métricas por canal de F1. Semilla PCG64 {SEED}. Se alternaron tres terciles de RMS, con prioridad por diversidad de captura y participante y alternancia del riesgo de clipping/canal plano. Los anclajes se separaron al menos tres intentos en una misma captura. Los controles provienen del conjunto C principal. En el estrato anterior están representadas las cuatro capturas de tres personas. [Selección con denominadores, métricas y hashes](pilot_selection.csv)',
            f'Se leyeron {s["unique_originals"]} MAT distintos, incluidos vecinos, mediante el lector nativo F1 de MATLAB R2023b. Se conservaron hasta 400 filas por lado dentro de una secuencia R0. Cada valor de ocho canales coincidió por SHA256 con la matriz de R0 y cada MAT conservó su SHA256 antes y después de las lecturas. En la revisión solo figuraron código aleatorio, RAW, puntajes, candidatos e índices. Los anchos de archivo podían ofrecer pistas sobre la estructura del protocolo. La ceguera cubrió las etiquetas explícitas.',
            'A usa RMS centrado de 21 filas, B usa MAV de 11 filas. Ambos avanzan una fila. Cada canal se centra por su mediana y su envolvente se estandariza respecto a su 30 % inferior, con MAD escalada y suelo de 0,5 cuentas. El basal es relativo a la vista y puede incluir actividad sostenida. Se combinan los canales utilizables por mediana; al menos tres son necesarios. Se excluyen canales no finitos, con rango ≤1 cuenta o clipping >1 %. La figura conserva los ocho. El escalado por canal y la inspección de los transitorios limitan el efecto de señales débiles o impulsivas.',
            'A exige ≥25 filas sobre 4. B entra a 4, sigue a 2, admite interrupciones de hasta 10 filas y exige ≥30 filas. Los límites de borde usan solo filas presentes. No se ajustaron los criterios primarios después de ver los resultados. La sensibilidad predefinida cambia simultáneamente los umbrales, sin alterar ventanas o persistencia. [Preregistro](../../../analysis/retrospective_segmentation/PREREGISTRO_R1.md)',
            '', '| Estrato | Grupos a 0,8× | Primario 1,0× | Grupos a 1,2× |','|---|---:|---:|---:|']
    for st,r in results.items():
        v=r['sensitivity']
        lines.append(f'| {NAMES[st]} | {v["0.8"]} | {v["1.0"]} | {v["1.2"]} |')
    lines+=['', '## Revisión ciega y correspondencia posterior','',
            'Se inspeccionaron individualmente las 27 láminas. Los grupos automáticos se congelaron antes de la revisión. Cada decisión visual conserva el motivo y el intervalo original, y cada corrección se expresa en filas inclusivas referidas al ancla y a los MAT de procedencia. Se conservaron candidatos múltiples, correcciones, posibles artefactos y censura en las tablas privadas. [Decisiones por grupo](review_decisions.csv) · [Anotaciones](annotations.csv)',
            f'Sello de candidatos: {s["candidate_frozen"]}. Sello de anotaciones: {s["annotations_frozen"]}. Evaluación temporal: {s["temporal_assessed"]}. Se consultaron después de la congelación el ancla, los tiempos de fuente y los eventos GUI originales. Cada intervalo se ubicó desde su primera hasta su última fila usando sus tiempos persistidos. Para una hipótesis contextual se exigió que el intervalo aceptado cupiera entre los eventos inicial y final del ancla y se solapara con MOVE o HOLD solicitados. Las filas de contexto se evaluaron respecto al mismo ancla. Los MAT consultados declaran objetivo visual y carecen de apertura física medida; las llegadas por lote y los eventos del host no suministran sincronización física. No se asignó dirección ni porcentaje.',
            f'Al comprobar los eventos originales aparecieron retrocesos de hora GUI en {len(s["gui_reversal_files"])} de los {s["unique_originals"]} archivos leídos, incluidos {sum(p["file_id"] in s["gui_reversal_files"] for p in selection)} anclas. Se conservó el orden guardado. La evaluación temporal excluyó las cronologías GUI con retrocesos como fundamento de hipótesis. Esta decisión conservadora posterior al sello solo afecta la evaluación temporal. El resumen conserva los file_id y el número de retrocesos.',
            '', '| Estrato | Continuidad nominal | Verificada | Hipotética³ | Actividad sin etiqueta³ | Sin segmento aceptado |','|---|---:|---:|---:|---:|---:|']
    for st,r in results.items():
        lines.append(f'| {NAMES[st]} | {r["records"]} | 0 | {r["hypothetical_cases"]} | {r["unlabelled_cases"]} | {r["no_accepted_segment"]} |')
    lines+=['','³ Unidad: ancla. Si hay varios episodios, la categoría hipotética indica al menos uno que satisface el contraste temporal. En el CSV se conserva una fila por anotación y por grupo exclusivo del contexto. Un intervalo sin solapamiento defendible queda sin etiqueta. Ninguna hipótesis habilita reutilización supervisada.',
            f'En los completamente anteriores, el final de los {len(t)} episodios provisionales precedió al primer evento del ancla entre {min(before):.2f} y {max(before):.2f} s.' if before else 'Ningún episodio aceptado en el estrato anterior.',
            f'En ese estrato se encontraron {len(contexts)} grupos exclusivamente vecinos en {n_context}/9 vistas. De ellos, {sum(x["source_end_rel_s"]<0 for x in contexts)} terminan antes del inicio registrado del ancla. Se inspeccionó el vecino inmediato hasta dos segundos nominales por lado. Más allá de esa vista la recuperación permanece indeterminada. [Evaluación temporal](temporal_link_assessment.csv)',
            '', '## Límites y cierre','',
            'Medido: número de propuestas, intersecciones, diferencias de bordes, distribución instrumental y ubicación en los relojes almacenados. Inferido: episodios compatibles con actividad muscular por contraste visual multicanal. Supuesto: la secuencia R0 representa filas conservadas a paso nominal. Una actividad tónica, focal o débil puede quedar por debajo de los umbrales. El muestreo intencional y la concentración de capturas impiden extrapolar el rendimiento a toda la campaña.',
            f'Pasaron {s["tests"]} pruebas sintéticas sobre ráfagas únicas y múltiples, baja amplitud, canales planos y clipping, impulsos, histéresis e interrupciones, sensibilidad, paso por fronteras compatibles, corte de discontinuidades y conservación de amplitudes e índices corregidos. [Resultados de pruebas](tests.txt) · [Manifiesto](provenance.json)',
            'Primera lectura humana pendiente en las 27 anclas. Con dos revisores, obtener dictámenes independientes y comparar sus límites sobre intervalos emparejados. Con un revisor, repetir seis láminas reordenadas y con los dictámenes previos ocultos. El resultado del piloto justifica esa revisión. R2 requiere validar al menos un episodio afectado y evaluar por separado la evidencia de vinculación.',
            '', '## Reproducción','',
            'En el entorno histórico MyoPhase0/venv, ejecutar run_r1.py con python -B desde analysis/retrospective_segmentation. Se creará una carpeta nueva con las propuestas y figuras. Para reproducir la lectura registrada, vincular review_decisions.csv a una ejecución con idéntica selección y candidatos. Ejecutar pilot_review.py RUTA_RUN para congelar las decisiones y finish_r1.py RUTA_RUN para el contraste posterior. Toda nueva revisión humana se conserva como versión separada. [Resultados por caso](case_outcomes.csv) · [Resumen estructurado](summary.json)']
    (run/'R1_PILOT_REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    # Blank, independent first read; any human confirmation requires an actual reviewer.
    table(run/'human_review_form.csv',[dict(case=p['case'],interval_id='',first_row='',last_row='',
          decision='',reason='',reviewer='',date='',version='',previous_annotation='',status='PENDING') for p in selection])
    rng=np.random.default_rng(SEED+1)
    repeat=[c for st in STRATA for c in rng.choice([p['case'] for p in selection if p['stratum']==st],2,replace=False)]
    rng.shuffle(repeat)
    guide=['# Guía de revisión humana ciega','',
           '1. Abra únicamente [cuaderno ciego, 27 páginas](figures/blind_review.pdf) y una copia de [formulario humano](human_review_form.csv). Conserve en reserva selección, anotaciones del agente e informe temporal hasta congelar la lectura. Los PDF individuales son vectoriales y permiten ampliar los extremos.',
           '2. Revise primero los ocho canales RAW. El rango ± junto a cada canal es su escala en SDK_COUNTS_DIV_128. La zona blanca corresponde al ancla. El gris muestra un máximo de 400 filas vecinas por lado; la nota inferior identifica los límites de secuencia. Los puntajes y los grupos G muestran las dos propuestas automáticas. Busque tanto omisiones como detecciones espurias.',
           '3. Añada una fila por intervalo; use índices inclusivos relativos al ancla. Se admiten índices ≤0 o superiores al tamaño del ancla solo dentro del contexto mostrado. La fila 1 es la primera del MAT ancla. Registre ACCEPT, ADJUST, SPLIT, MERGE, REJECT, UNCERTAIN o NO_CANDIDATE y justifique cada límite o cambio. Para dividir duplique la fila y asigne un ID distinto a cada intervalo; para unir enumere los grupos de origen. Documente artefactos tentativos y censura en los extremos. Un vecino por sí solo no entra en el denominador.',
           '4. Anote identificador seudónimo de revisor, fecha y versión. AUTO_CANDIDATE corresponde al detector. AGENT_REVIEWED_PROVISIONAL corresponde a esta revisión técnica. HUMAN_CONFIRMED requiere revisión humana efectivamente realizada y aceptación explícita de ese intervalo. Una decisión dudosa sigue siendo incierta. La aceptación humana de una ráfaga no verifica su condición. Guarde una copia versionada del formulario y registre su SHA256 antes de abrir los metadatos.',
           '5. Con dos revisores, comparar omisiones, divisiones/fusiones, IoU y diferencias absolutas de inicio/final en filas y ms nominales. Con un solo revisor, programar una segunda lectura tras al menos siete días, sin las decisiones anteriores; reidentificar las siguientes seis láminas y presentarlas en este orden: '+', '.join(repeat)+'. La repetición propuesta no se ha realizado.',
           '6. Después de ambas lecturas, resolver discrepancias manteniendo las versiones. Para trazar una corrección al MAT, utilizar case_context.json y row_sources() de pilot_detection.py. La función devuelve file_id e índices inclusivos, y rechaza intervalos fuera de la vista. [Anotaciones técnicas para conciliación posterior](annotations.csv)']
    (run/'R1_REVIEW_GUIDE.md').write_text('\n\n'.join(guide)+'\n',encoding='utf8')
