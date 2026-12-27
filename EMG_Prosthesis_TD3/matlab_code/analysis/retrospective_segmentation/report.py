"""Publish only pseudonymous R0 indices, evidence and denominators."""
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
import subprocess

import numpy as np

from chronology import COPY_ROWS
from sources import save_json, sha, table

FLAGS = ('any_outside','all_before','release_missing','completed_only_missing_release','partial_phase_coverage',
         'min_phase_below_75','partial_attempt','f1_control_C')


def counts(records):
    return {key:sum(int(r[key]) for r in records) for key in FLAGS}


def describe(values):
    if not len(values):
        return 'sin observaciones'
    return ' / '.join(f'{v:.6f}' for v in np.percentile(values,[0,50,100]))


def publish(folder, records, edges, spans, matches, sessions, evidence, tests):
    by_file = {r['file_id']:r for r in records}
    parts = defaultdict(list)
    captures = []
    for p in spans:
        parts[p['file_id']].append(p)
    for fid,record in by_file.items():
        saved = parts[fid]
        if (not saved or saved[0]['first_row']!=1 or saved[-1]['last_row']!=record['samples']
            or any(a['last_row']+1!=b['first_row'] for a,b in zip(saved,saved[1:]))
            or sum(p['samples'] for p in saved)!=record['samples']):
            raise ValueError('Cobertura de índices: '+fid)
    if len(edges)!=len(records)-len(sessions):
        raise ValueError('Denominador de fronteras')
    for session, group in groupby(records,key=lambda r:r['session']):
        group = list(group)
        es = [e for e in edges if e['session']==session]
        ps = [p for p in spans if p['session']==session]
        captures.append(dict(subject=group[0]['subject'],session=session,cohort=group[0]['cohort'],
                             status=sessions[session]['administrative_status'],files=len(group),
                             samples=sum(r['samples'] for r in group),**counts(group),
                             edges=len(es),joined=sum(e['compatible'] for e in es),
                             sequences=len({p['sequence'] for p in ps}),
                             **{f'class_{i}':sum(r['feasibility']==i for r in group) for i in range(1,5)}))
    table(folder/'records.csv',records)
    table(folder/'boundaries.csv',edges)
    table(folder/'spans.csv',spans)
    table(folder/'captures.csv',captures)
    if matches:
        table(folder/'cross_file_evidence.csv',matches)
    chk = {key:digest for key,(_,digest) in evidence.items()}
    save_json(folder/'provenance.json',dict(inputs_and_code_sha256=chk,original_inputs_verified_before_after=True,
              matlab='R2023b',numpy=np.__version__,git_head=subprocess.check_output(
                  ['git','rev-parse','HEAD'],cwd=Path(__file__).parent,text=True).strip(),
              output_csv_sha256={p.name:sha(p) for p in sorted(folder.glob('*.csv'))}))
    total = len(records)
    n = sum(r['samples'] for r in records)
    completed = [r for r in records if not r['partial_attempt']]
    flags = counts(records)
    classes = Counter(r['feasibility'] for r in records)
    compatible = sum(e['compatible'] for e in edges)
    boundary_flags = Counter(reason for e in edges for reason in e['reasons'].split('|') if reason)
    pilots = [r for r in completed if r['feasibility']<=2 and not r['possible_conflict']]
    candidates = [[r for r in pilots if r[k]] for k in ('f1_control_C','completed_only_missing_release','all_before')]
    if any(set(r['file_id'] for r in a) & set(r['file_id'] for r in b)
           for i,a in enumerate(candidates) for b in candidates[i+1:]):
        raise ValueError('Solapamiento entre estratos del piloto')
    go = bool(candidates[0] and (candidates[1] or candidates[2]))
    verdict = 'SIGUE' if go else 'PARA'
    lines = [f'# R0 · Factibilidad de la recuperación retrospectiva de EMG Myo',
             '', f'**{verdict}.** '+('Procede revisar el informe y pasar al piloto ciego R1.' if go else
                                         'Los datos no cumplen el criterio de avance registrado.'),
             f'Hay {len(candidates[0])} controles F1-C, {len(candidates[1])} movimientos completados sin RELEASE como única fase ausente y {len(candidates[2])} intentos completados totalmente anteriores aptos para inspección local. La elegibilidad describe índices y orden; la detección de actividad y la vinculación a instrucciones siguen pendientes.',
             '', '## Universo y cobertura', '',
             f'Se cotejaron {total} MAT definitivos, {n} filas de ocho canales, {len(sessions)} capturas y {len(set(r["subject"] for r in records))} participantes. Se verificaron {len(completed)} COMPLETED y {total-len(completed)} intentos administrativos parciales. Cada file_id enlaza el seudónimo y SHA256 de F0 con las tres tablas de F1. Los controles se toman del conjunto C histórico. Los intentos parciales se conservan en el inventario y quedan fuera de los tres estratos del piloto.',
             '', '| Indicador por intento | Todos | COMPLETED |',
             '|---|---:|---:|']
    names = ['Alguna muestra OUTSIDE_STIMULUS_CLOCK','Todas las muestras antes del estímulo',
             'RELEASE programada sin muestras','Falta exclusivamente RELEASE en movimiento COMPLETED',
             'Cobertura parcial de fases','Cobertura mínima por fase <75 %','Estado administrativo parcial','Control F1-C']
    for k,name in zip(FLAGS,names):
        lines.append(f'| {name} | {flags[k]} | {sum(r[k] for r in completed)} |')
    lines += ['', 'Las banderas se solapan. La cobertura parcial requiere soporte positivo y al menos una fase cuyo soporte observado queda por debajo de la duración nominal en más de 1 ns. El denominador de RELEASE son los intentos con esa fase prevista. Los controles pueden tener filas fuera del reloj en otras partes del archivo.',
              f'RELEASE prevista en {sum(bool(r["release_expected"]) for r in records)} intentos. Se contaron {sum(r["outside_rows"] for r in records)} filas fuera del reloj. El desglose con denominadores por captura está en [captures.csv](captures.csv).',
              '', '## Cronología conservada', '',
              f'En los {total} MAT se contrastaron la estructura trial, esquema ({", ".join(sorted(set(r["schema"] for r in records)))}), trial_id, protocol_index, ancla, tres vectores de tiempo, phase, target_events y el RAW double de ocho canales. Cada matriz extraída por el lector F1 coincidió byte a byte por SHA256 con el orden fila–canal leído directamente en MATLAB. Cada archivo coincidió con la fila de su manifiesto. Se reconstruyeron {len(spans)} tramos locales con {n} índices inclusivos desde 1. [Inventario](records.csv) · [Índices por tramo](spans.csv)',
              f'De {len(edges)} fronteras consecutivas dentro de captura, {compatible} admiten continuidad en el reloj nominal y {len(edges)-compatible} quedan cortadas. Resultan {sum(c["sequences"] for c in captures)} secuencias de filas conservadas. La clave de secuencia es el par captura–sequence. Se mantienen los índices del archivo de origen en cada extremo. [Fronteras individuales](boundaries.csv)',
              '', '| Motivo de corte (puede coexistir con otro) | Fronteras |','|---|---:|']
    for reason,count in sorted(boundary_flags.items()):
        lines.append(f'| {reason} | {count} |')
    lines += ['', f'Paso de fuente entre archivos en segundos (mínimo / mediana / máximo): {describe([e["source_step_s"] for e in edges])}. Separación entre llegadas de los lotes de frontera: {describe([e["arrival_step_s"] for e in edges])}. Intervalo del host entre final e inicio de intentos: {describe([e["host_step_s"] for e in edges])}. Un intervalo nominal sin filas limita la reconstrucción al material conservado.',
              f'Diferencia llegada menos fuente (mínimo / mediana / máximo de las medianas por archivo), segundos: {describe([r["median_arrival_minus_source_s"] for r in records])}. Se contaron {sum(r["arrival_batches"] for r in records)} lotes dentro de los MAT. En el interior de archivos hubo {sum(r["source_nonpositive_steps"] for r in records)} pasos de fuente no positivos y {sum(r["arrival_reversals"] for r in records)} retrocesos de llegada. El inventario contiene las horas de primera y última fuente y llegada por archivo.',
              f'Se observaron {sum(r["adjacent_equal_rows"] for r in records)} pares de filas RAW consecutivas idénticas dentro de archivos. Entre vecinos hubo {sum(e["suffix_prefix_rows"]==1 for e in edges)} coincidencias aisladas y {sum(e["suffix_prefix_rows"]>=2 for e in edges)} sufijos/prefijos de dos o más filas. La búsqueda exhaustiva en posiciones interiores y terminales de una misma captura encontró {sum(m["kind"]=="EXACT_WINDOW" for m in matches)} pares de archivos con al menos una ventana exacta de {COPY_ROWS} filas y {sum(m["kind"]=="NONADJACENT_TIME_OVERLAP" for m in matches)} pares no vecinos con intervalos de fuente solapados. Las copias interiores más cortas quedan fuera de esa búsqueda. Una fila repetida puede ser una coincidencia de amplitud cuantizada.',
              '', '## Clasificación y decisión', '',
              '| Clase del archivo | Intentos |','|---|---:|']
    descriptions = ['1 · Tramo local íntegro con alguna frontera compatible','2 · Tramo local ordenable aislado o parcial',
                    '3 · Señal variable sin tramo local de cronología suficiente','4 · Información insuficiente para inspeccionar actividad']
    lines.extend(f'| {description} | {classes[i]} |' for i,description in enumerate(descriptions,1))
    lines += ['', 'Las clases 1 y 2 requieren variación RAW en un tramo ordenable. La compatibilidad en clase 1 solo describe el registro guardado. La frontera inicial y final de la captura siguen abiertas. [Reglas y umbral previos](../../../analysis/retrospective_segmentation/PREREGISTRO_R0.md)',
              '', '| Estrato elegible para R1 | Intentos | Personas | Capturas |','|---|---:|---:|---:|']
    for name,group in zip(('F1-C','Solo falta RELEASE','Todo anterior'),candidates):
        lines.append(f'| {name} | {len(group)} | {len(set(r["subject"] for r in group))} | {len(set(r["session"] for r in group))} |')
    lines += ['', ('Los tres estratos permiten seleccionar nueve registros cada uno.' if min(map(len,candidates))>=9 else 'Al menos un estrato tiene menos de nueve registros.'),
              'R1 deberá ocultar dirección, nivel y eventos al localizar actividad. La cifra de registros adicionales utilizables con etiqueta sigue indeterminada. Un inicio reproducible, si se identifica, requerirá validación separada de su correspondencia con la instrucción.',
              '', '## Límites de la evidencia', '',
              'Medido: orden de filas, tiempos guardados, coincidencias de amplitudes, cortes y estados operativos. Inferido: continuidad nominal compatible bajo los criterios preregistrados. Supuesto instrumental: el paso nominal de 5 ms representa el orden reconstruido por MyoData. No hay prueba física de adquisición ininterrumpida, del instante de contracción ni del cumplimiento del porcentaje instruido.',
              'El adaptador asigna una llegada a todo un lote. La aplicación conserva backlog entre intentos consecutivos y descarta datos durante descansos de bloque. Las pausas y repeticiones se contrastaron con los estados y los índices del manifiesto. La latencia del host entre intentos puede coexistir con filas nominalmente adyacentes. Las filas proceden exclusivamente de los MAT definitivos; prechecks, instantáneas de recuperación y material ajeno a F0 quedan fuera del conjunto. [Lector del dispositivo](../../../acquisition/MyoMexDataSource.m#L79) · [Ciclo de captura](../../../acquisition/MyoAcquisitionSession.m#L127) · [Auditoría del reloj](../../../acquisition_v2/MYO_V1_CLOCK_AUDIT.md)',
              '', '## Reproducción y comprobaciones', '',
              'Desde la raíz del repositorio, en PowerShell:', '', '~~~powershell',
              "& (Join-Path $env:LOCALAPPDATA 'MyoPhase0/venv/Scripts/python.exe') -B EMG_Prosthesis_TD3/matlab_code/analysis/retrospective_segmentation/run_r0.py",
              '~~~', '', f'Se aprobaron {tests} pruebas sintéticas. Cubren desfase, huecos, inversiones, descanso y pausa, duplicación interna y entre archivos, coincidencia aislada, solapamientos no vecinos, señal plana, preservación exacta de filas e indicadores superpuestos. En datos históricos se conciliaron claves, muestras y eventos con F0/F1, índices por archivo y fronteras por captura. SHA256 verificados antes y después para todos los originales utilizados. La ejecución temporal de MATLAB se elimina al cerrar. [Huellas de entradas, código y tablas](provenance.json)']
    (folder/'R0_FEASIBILITY.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
