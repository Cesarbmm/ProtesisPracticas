"""Reportes reproducibles a partir de las mismas tablas entregadas al investigador."""
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

from scope import CAMPAIGN, save_json, sha

FIGS = ("01_capturas","02_completitud","03_condiciones","04_integridad")
STATUS = ("PASS","WARNING","FAIL","NOT_EVALUATED")


def figures(run, sessions, cov, checks):
    folder=run/"figures"
    folder.mkdir()
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"pdf.fonttype":42,"axes.spines.top":False,"axes.spines.right":False})
    manifest=[]
    def export(fig, stem, inputs):
        for ext in ("pdf","png"):
            file=folder/f"{stem}.{ext}"
            fig.savefig(file,dpi=180,facecolor="white")
            if ext=="png":
                with Image.open(file) as im:
                    im.verify()
            else:
                content=file.read_bytes()
                assert content.startswith(b"%PDF-") and b"%%EOF" in content[-100:]
            manifest.append(dict(figure=file.name,sha256=sha(file),inputs={key:sha(run/key) for key in inputs}))
        plt.close(fig)

    participants=sorted({s["subject"] for s in sessions})
    groups={p:[s for s in sessions if s["subject"]==p] for p in participants}
    n=max((len(v) for v in groups.values()),default=1)
    fig,ax=plt.subplots(figsize=(7, max(3,len(participants)*.36+1.8)),layout="constrained")
    colors=["#eeeeee","#e1a65d","#75acaa"]
    from matplotlib.colors import ListedColormap
    grid=np.zeros((max(1,len(participants)),n),int)
    for i,p in enumerate(participants):
        for j,s in enumerate(groups[p]):
            grid[i,j]=2 if s["verified_complete"] else 1
    ax.imshow(grid,aspect="auto",cmap=ListedColormap(colors),vmin=0,vmax=2)
    for (i,j),x in np.ndenumerate(grid):
        ax.text(j,i,("—","I","C")[x],ha="center",va="center")
    ax.set(xticks=range(n),xticklabels=[f"C{i+1:02d}" for i in range(n)],yticks=range(len(participants)),yticklabels=participants,
           title="Capturas inventariadas por participante",xlabel="C = completa · I = incompleta o no verificable · — = sin captura")
    export(fig,FIGS[0],["02_sessions.csv"])

    labels=[s["session"] for s in sessions]
    fig,ax=plt.subplots(figsize=(8,max(3,len(labels)*.23+1.5)),layout="constrained")
    y=np.arange(len(sessions))
    ax.barh(y,[s["expected"] for s in sessions],color="#ddd",label="Filas científicas planificadas")
    ax.barh(y,[s["valid_indices"] for s in sessions],color="#277c79",label="Filas válidas con un COMPLETED")
    for i,s in enumerate(sessions):
        ax.text(s["expected"]+1,i,f"{s['valid_indices']}/{s['expected']}",va="center",fontsize=7)
    ax.set(yticks=y,yticklabels=labels,xlim=(0,max([s["expected"] for s in sessions]+[1])*1.18),title="Completitud de cada captura",xlabel="Filas únicas del protocolo")
    ax.invert_yaxis(); ax.legend(loc="lower center",bbox_to_anchor=(.5,1.02),ncol=2,fontsize=8)
    export(fig,FIGS[1],["02_sessions.csv","05_protocol_coverage.csv"])

    keys=[(d,x) for d in ("opening","closing") for x in (.25,.5,.75,1.)]+[("rest",0.)]
    totals=defaultdict(Counter)
    for r in cov:
        key=r["session"],(r["direction"],float(r["level"] or 0))
        totals[key].update({k:r[k] for k in ("valid_indices","expected")})
    matrix=np.full((max(1,len(sessions)),9),np.nan)
    fig,ax=plt.subplots(figsize=(10,max(3,len(labels)*.26+1.6)),layout="constrained")
    for i,s in enumerate(sessions):
        for j,k in enumerate(keys):
            a=totals[s["session"],k]
            label="NE"
            if a["expected"]:
                matrix[i,j]=a["valid_indices"]/a["expected"]
                label=f"{a['valid_indices']}/{a['expected']}"
            ax.text(j,i,label,fontsize=7,va="center",ha="center")
    from matplotlib.colors import LinearSegmentedColormap
    cmap=LinearSegmentedColormap.from_list("cobertura",["#fff7e5","#74aba8"])
    cmap.set_bad("#d3d3d3")
    ax.imshow(matrix,vmin=0,vmax=1,cmap=cmap,aspect="auto")
    ax.set(xticks=range(9),xticklabels=[f"{'OPEN' if d=='opening' else 'CLOSE'}\n{int(x*100)} %" if x else "REST" for d,x in keys],
           yticks=y,yticklabels=labels,title="Cobertura por dirección y recorrido instruido",xlabel="Filas válidas / planificadas · NE = sin denominador evaluable")
    export(fig,FIGS[2],["05_protocol_coverage.csv"])

    fig,(a,b)=plt.subplots(1,2,figsize=(11,4.8),layout="constrained",gridspec_kw={"width_ratios":[1,1.9]})
    c=Counter(r["status"] for r in checks)
    a.barh(STATUS,[c[k] for k in STATUS],color=["#75acaa","#e1a65d","#985278","#aaa"])
    for i,k in enumerate(STATUS):
        a.text(c[k],i,f" {c[k]}",va="center",fontsize=8)
    a.set(title="Comprobaciones individuales",xlabel="Número de comprobaciones",xlim=(0,max([1,*c.values()])*1.32))
    anomalies=Counter(r["rule"] for r in checks if r["status"]!="PASS").most_common(8)
    if anomalies:
        names,values=zip(*anomalies)
        b.barh(names,values,color="#6e859d")
        for i,v in enumerate(values):
            b.text(v,i,f" {v}",va="center")
        b.invert_yaxis()
        b.set_xlim(0,max(values)*1.2)
    b.set(title="Hasta ocho reglas con más incidencias",xlabel="Comprobaciones con incidencia")
    export(fig,FIGS[3],["04_integrity_checks.csv","06_anomalies.csv"])
    save_json(folder/"manifest.json",manifest)


def mdtable(headers, data):
    return "\n".join(["| "+" | ".join(headers)+" |","|"+"|".join("---" for _ in headers)+"|",*["| "+" | ".join(str(v) for v in row)+" |" for row in data]])


def deliver(run,env,scope,sessions,trials,cov,checks,files,approved):
    figures(run,sessions,cov,checks)
    state=Counter(r["status"] for r in checks)
    failures=Counter(r["rule"] for r in checks if r["status"]=="FAIL")
    warnings=Counter(r["evidence"] for r in checks if r["rule"]=="stored_quality")
    roles=Counter(f["role"] for f in files)
    statuses=Counter(t.get("status","UNKNOWN") for t in trials)
    complete=[s for s in sessions if s["verified_complete"]]
    ready=[s for s in complete if s["integrity"]=="PASS" and env["source_unchanged"] and env["reader"]=="OK"]
    by_p=Counter(s["subject"] for s in ready)
    pending=scope["decisions"].get("PENDING_IDENTITY_REVIEW",0)
    file_ids={f["file_id"] for f in files}
    balanced=(len(sessions)==scope["capture_count"] and len(trials)==roles["trial"]==sum(s["final_mat"] for s in sessions)
              and sum(s["valid_indices"] for s in sessions)==sum(r["valid_indices"] for r in cov)
              and all(t["file_id"] in file_ids for t in trials))
    closed=balanced and env["source_unchanged"] and env["reader"]=="OK" and not pending and scope["approved_participants"]==scope["participants"]
    verdict="PHASE0_COMPLETE" if closed and sessions else "PHASE0_PARTIAL" if sessions else "PHASE0_BLOCKED"
    sha_checks=Counter(r["status"] for r in checks if r["rule"]=="manifest_mat_sha")
    by_subject=Counter(s["subject"] for s in complete)
    outside_by_condition=Counter(t.get("condition") for t in trials if t.get("status")=="COMPLETED" and t.get("sample_count",0)>0 and t.get("n_OUTSIDE_STIMULUS_CLOCK")==t["sample_count"])
    missing_phases=Counter(r["evidence"] for r in checks if r["rule"]=="phase_observation" and r["status"]=="WARNING")
    outside=sum(s["outside_samples"] for s in sessions)
    samples=sum(s["emg_samples"] for s in sessions)
    affected=len({r["session"] for r in checks if r["rule"]=="phase_observation" and r["status"]=="WARNING"})
    phase_text=(f"De {statuses['COMPLETED']} registros COMPLETED, {sum(outside_by_condition.values())} tienen todas sus muestras "
                f"fuera del reloj del estímulo ({outside_by_condition['MOVEMENT']} movimientos y {outside_by_condition['REST']} REST). "
                f"Otros {missing_phases['RELEASE']} movimientos carecen solo de RELEASE. En {affected} capturas se detectó al menos una fase esperada sin muestras. "
                f"En todos los intentos definitivos, {outside:,} de {samples:,} muestras EMG ({100*outside/samples if samples else 0:.2f} %) llevan OUTSIDE_STIMULUS_CLOCK.")
    ready_phase_slots=sum(s["all_phases_observed"] for s in ready)
    ready_slots=sum(s["valid_indices"] for s in ready)
    dates=defaultdict(list)
    for s in complete:
        try:
            dates[s["subject"]].append(datetime.strptime(s["capture_utc"],"%Y-%m-%d %H:%M:%S.%f %z"))
        except (ValueError,TypeError):
            continue
    gaps={p:[round((b-a).total_seconds()/86400,2) for a,b in zip(sorted(ts),sorted(ts)[1:])] for p,ts in dates.items()}
    pair_gaps=[v[0] for v in gaps.values() if len(v)==1]
    roll=dict(verdict=verdict,ready_for_phase1=bool(ready),phase1_sessions=[s["session"] for s in ready],
              participants=scope["participants"],captures=len(sessions),administrative_states=dict(Counter(s["administrative_status"] for s in sessions)),
              technical_complete=len(complete),ready_complete_sessions=len(ready),ready_participants=len(by_p),participants_with_at_least_two_ready=sum(n>=2 for n in by_p.values()),
              complete_per_participant={p:by_subject[p] for p in scope["captures_per_subject"]},file_roles=dict(roles),trial_statuses=dict(statuses),
              movements=sum(s["movement_attempts"] for s in sessions),rests=sum(s["rest_attempts"] for s in sessions),
              expected_indices=sum(s["expected"] for s in sessions),observed_completed_indices=sum(s["completed_indices"] for s in sessions),
              valid_movements=sum(s["movement_valid"] for s in sessions),valid_rests=sum(s["rest_valid"] for s in sessions),
              emg_samples=sum(s["emg_samples"] for s in sessions),imu_samples=sum(s["imu_samples"] for s in sessions),
              integrity_states=dict(state),failed_rules=dict(failures),manifest_mat_sha=dict(sha_checks),stored_warning_instances=dict(warnings),
              stored_capture_gaps_days=gaps,missing_phases=dict(missing_phases),entirely_outside_completed=dict(outside_by_condition),
              outside_emg_samples=outside,phase1_all_phases_observed=ready_phase_slots,phase1_structural_indices=ready_slots,
              source_unchanged=env["source_unchanged"],inventories_reconciled=balanced)
    save_json(run/"08_summary.json",roll)
    dictionary="""# Diccionario de Fase 0

## Unidades e identificadores

`subject` designa a una persona aprobada. `session` designa una captura persistida. El sufijo C indica el orden de inventario dentro del participante. La ubicación original, el UUID y la clave nominal están en el área privada. `file_id` une el manifiesto de procedencia con los checks y el inventario. Las filas de cobertura se remontan por captura y `protocol_index` al protocolo y los intentos correspondientes.

## Sesiones y archivos

`capture_utc` reproduce la hora de captura del backend. `schema`, `campaign`, `protocol`, `posture`, `posture_asset`, `arm`, `placement` y `seed` provienen de los MAT y metadatos. Las confirmaciones de colocación son observaciones del operador. `final_mat` incluye archivos definitivos con estado parcial. `recovery` cuenta prefijos activos y `temporaries` artefactos transitorios. `bytes` suma todos los archivos de la captura. `readable` en sesiones cuenta MAT definitivos cargables. `missing_files` enumera los archivos obligatorios ausentes.

`trial_id` identifica un intento dentro de la captura. `protocol_index` identifica la fila planificada. `block` o `block_id` identifica el bloque experimental. `repetition` numera la repetición por condición. `duration` usa segundos observados. `COMPLETED` y los estados parciales se conservan tal como se guardaron. `verified_complete` exige coincidencia del protocolo, filas científicas válidas, descansos registrados y bandera de finalización.

## Señales y etiquetas

`emg_raw` tiene N×8 muestras en unidades SDK/128. `sample_count` y `imu_samples` indican N y K. La IMU conserva quaternion K×4 (wxyz), giróscopo K×3 (°/s), acelerómetro K×3 (g) y pose auxiliar K×1. Los tiempos relativos, de proveedor y de llegada están en segundos. Las llegadas pueden repetirse dentro de un lote. Las frecuencias estimadas usan los timestamps reconstruidos del proveedor. Los campos de tasa de pared dependen de la duración observada.

`target_start`, `target_end` y `target_aperture` son objetivos visuales instruidos. En apertura se pasa de 0 al nivel y en cierre de 1 a 1 menos el nivel. PREPARE, MOVE, HOLD y RELEASE pertenecen al movimiento. REST es un registro independiente. RELEASE y REST admiten target NaN. OUTSIDE_STIMULUS_CLOCK preserva muestras fuera del intervalo asignable. Los campos `n_*` cuentan muestras por fase. `measured_aperture` vacío es parte del contrato.

## Calidad, cobertura y evidencia

`flat_channels` usa índices de canal MATLAB 1–8. `clipping_fraction` contiene fracciones por canal. `identical_consecutive_row_fraction` mide filas EMG sucesivas iguales. `warnings`, `warning_count` y las columnas precheck reproducen indicadores almacenados. `code_hashes` y `code_matches` cuentan referencias históricas y coincidencias con la copia local.

`expected` cuenta filas científicas planificadas. `attempts` incluye parciales. `completed_indices` cuenta filas únicas con COMPLETED. `valid_indices` requiere exactamente un COMPLETED con comprobaciones estructurales satisfactorias. `not_evaluable_indices` cuenta filas asociables con intento no evaluable. Un MAT ilegible puede carecer de índice asignable. Las columnas de muestras suman intentos definitivos y excluyen prefijos y prechecks. Los denominadores de captura incluyen abortos.

`structural` resume los checks del intento. `integrity` resume los fallos o la evidencia limitada de la captura. `status` en 04 y 06 indica PASS, WARNING, FAIL o NOT_EVALUATED. `rule` identifica la comparación implementada y `evidence` aporta la razón. Una referencia SHA256 ausente lleva NOT_AVAILABLE. Los hashes de 11 son de contenido de archivo. Una celda vacía indica dato no disponible o no aplicable. Los ceros representan conteos observados.
"""
    dictionary+="\nLas columnas all_phases_observed y all_phases_observed_indices cuentan completados válidos con al menos una muestra en cada fase esperada. entirely_outside y entirely_outside_indices cuentan los que tienen todas las muestras fuera del reloj del estímulo. Este recuento comprueba presencia y deja la duración aprovechable para Fase 1.\n"
    (run/"07_data_dictionary.md").write_text(dictionary,encoding="utf-8")
    sums=mdtable(["Medida","Resultado"],[
        ["Participantes elegibles",scope["participants"]],["Capturas elegibles",len(sessions)],["MAT definitivos",len(trials)],
        ["Intentos de movimiento / REST",f"{roll['movements']} / {roll['rests']}"],["Filas científicas planificadas",roll["expected_indices"]],
        ["Filas cumplidas únicas",roll["observed_completed_indices"]],["Movimientos / REST válidos",f"{roll['valid_movements']} / {roll['valid_rests']}"],
        ["Muestras EMG / IMU en intentos definitivos",f"{roll['emg_samples']} / {roll['imu_samples']}"],["Capturas técnicamente completas",len(complete)]])
    audit_states=mdtable(["Resultado","Comprobaciones"],[(k,state[k]) for k in STATUS])
    coverage_table=mdtable(["Captura","Admin.","MAT","Parciales","Movimiento válido","REST válido","Total válido/plan","Integridad"],[
        [s["session"],s["administrative_status"],s["final_mat"],s["partials"],s["movement_valid"],s["rest_valid"],f"{s['valid_indices']}/{s['expected']}",s["integrity"]] for s in sessions])
    warn_table=mdtable(["Aviso almacenado","Instancias (incluye precheck y recovery)"],warnings.most_common() or [["Ninguno",0]])
    anomaly_rules=Counter((r["status"],r["rule"]) for r in checks if r["status"]!="PASS")
    issues=mdtable(["Estado","Regla","Incidencias"],[(k[0],k[1],v) for k,v in anomaly_rules.most_common()] or [["PASS","Sin incidencias",0]])
    extra=[p for p,n in by_subject.items() if n>2]
    report=f"""# Auditoría estructural de la campaña Myo

## 1. Objetivo y alcance
Evaluar integridad, cobertura y procedencia de las capturas nominalmente confirmadas antes de estudiar calidad de señal. El universo se limita a la copia local inspeccionada.

## 2. Protocolo encontrado
La campaña seleccionada es {CAMPAIGN}. El plan oficial distribuye 48 movimientos entre ocho condiciones y tres bloques, 49 REST y tres descansos de bloque. Sus 100 filas representan 833 s nominales. Cada fila científica se verificó frente al protocolo persistido y su versión. El objetivo visual expresa recorrido instruido. La adquisición carece de medición continua de apertura y fuerza.

## 3. Selección
La confirmación del investigador sobre los alias se contrastó con el registro central, participant.json, IDs locales, UUID de reserva, campaña y origen declarado. Los artefactos de archivo comprimido se inventariaron a nivel físico. Las decisiones por carpeta constan en el área privada. Distribución de decisiones: {scope['decisions']}.

## 4. Organización real
Se encontraron {scope['participant_directories']} directorios de primer nivel y {scope['session_directories']} de captura. La identidad nominal reside en los registros privados. Las carpetas usan identificadores genéricos. Se contaron {scope['reservations']} reservas, {scope['reservations_without_directory']} sin directorio y {scope['archives_excluded']} ZIP auxiliares. El inventario de extensiones, profundidad y tamaños consta en 01_scope_summary.json.

## 5. Participantes y capturas
El ledger histórico tiene {scope["ledger_rows"]} anotaciones, de las cuales {scope["ledger_rows_matching_eligible_sources"]} enlazan con una captura elegible por la pareja de hashes de metadata y manifest. Las anotaciones se conservaron sin aplicarlas a la fuente.

La declaración inicial fue de 13 participantes y 25 sesiones, con 12 pares y una visita única. El disco contiene {len(sessions)} capturas elegibles y {sum(s['protocol_complete_flag'] is True for s in sessions)} banderas de protocolo completo. Estados administrativos: {roll['administrative_states']}. Los abortos son intentos de adquisición conservados. Participantes con más de dos capturas técnicamente completas: {', '.join(extra) or 'ninguno'}. La visita experimental y la razón de una captura adicional requieren bitácora. No se verificaron demografía ni la separación declarada de aproximadamente una semana como criterio de inclusión.

## 6. Registros y denominadores
{sums}

Estados de persistencia de los intentos definitivos: {dict(statuses)}. Archivos de las capturas por función: {dict(roles)}.

## 7. Método de validación
Selección previa a lectura MAT, hashes de bytes, conciliación bidireccional, lectura nativa de MATLAB, validateMyoTrial, validateMyoPilot2Protocol y reproducción del plan con la seed. Los checks independientes contrastan dimensiones, valores permitidos, relojes, ancla temporal, etiquetas por fase, copia de la fila experimental, referencias y unicidad. El hash de código compara los archivos de adquisición históricos con el checkout auditado. Las comparaciones SHA ausentes quedan sin evaluar.

## 8. Integridad
{audit_states}

MAT comparados con SHA256 de manifest por resultado: {dict(sha_checks)}. Los detalles por regla y archivo están en 04_integrity_checks.csv y 06_anomalies.csv.

## 9. Cobertura y desviaciones
{coverage_table}

{phase_text}

Entre los {len(pair_gaps)} participantes con exactamente dos capturas completas y tiempos disponibles, el intervalo observado abarca {min(pair_gaps,default=0):.2f}–{max(pair_gaps,default=0):.2f} días. Los intervalos consecutivos por participante se conservan en 08_summary.json. Fechas y UUID identifican capturas; la asignación a visitas requiere evidencia del investigador.

## 10. Incidencias y limitaciones
{issues}

{warn_table}

Los avisos de calidad preservan los umbrales del software de adquisición. La frecuencia estimada y las filas repetidas no certifican pérdida de paquetes. La fase de señal deberá evaluar el contenido fisiológico de cada canal.

## 11. Procedencia
La fuente declarada se verificó contra la metadata y cada trial legible. MyoData reconstruye sus tiempos. La postura, el ajuste y el brazo proceden de metadatos del operador. La identidad personal queda en private/. El manifiesto 11 enlaza archivos con sus huellas. El snapshot privado documenta {env['content_hashes_verified']} archivos con SHA256 y {env['source_files']} entradas físicas. Comparación de fuente inalterada: {env['source_unchanged']}.

## 12. Figuras y fuentes
"""
    captions=["Cobertura por participante y captura.","Completitud por captura.","Filas válidas y esperadas por dirección y recorrido.","Estados e incidencias individuales."]
    for stem,caption in zip(FIGS,captions):
        report+=f"\n![{caption}](figures/{stem}.png)\n\n{caption} [PDF vectorial](figures/{stem}.pdf).\n"
    report+=f"""
Las tablas de origen y las huellas de cada exportación están en figures/manifest.json.

## 13. Preparación para Fase 1
{len(ready)} capturas completas con integridad PASS corresponden a {len(by_p)} participantes. La lista explícita se encuentra en 08_summary.json y 10_next_phase_readiness.md. Las capturas incompletas siguen disponibles para analizar cobertura a nivel de registro.

Dentro de esas capturas, {ready_phase_slots}/{ready_slots} filas válidas contienen al menos una muestra en cada fase esperada. El primer análisis de calidad debe cuantificar duración y cobertura temporal aprovechable antes de usar las etiquetas como ventanas de actividad.

## 14. Reproducibilidad
Python {env['python']}, MATLAB {env['matlab_release']}, Matplotlib {env['matplotlib']}. Rama {env['branch']}, HEAD {env['git_head']}. El entorno y los hashes del auditor están en 00_environment.json. La lectura de MAT se hizo con MATLAB. Las tres skills locales aportan los criterios de exploración, visualización y evaluación de evidencia. La referencia estadística orienta el diseño posterior.

Pruebas de aceptación previas a la lectura humana: {(env.get('acceptance') or {}).get('outcome','ejecución de fixture')}. Los casos ejecutados y las versiones de dependencias constan en 00_environment.json. La suite incluye dos auditorías completas sobre una fuente sintética con errores conocidos.

## 15. Evidencia verificada e información declarada
Los estados, conteos, hashes y matrices anteriores provienen de la copia local. El plan inicial de 15 personas, la distribución demográfica y las condiciones de ejecución comunicadas por el investigador se conservan como declaración. La auditoría no mide apertura física, fuerza, validez fisiológica ni capacidad predictiva.

**Dictamen:** {verdict}. Conciliación de inventarios: {balanced}. Estado del lector: {env['reader']}.
"""
    (run/"09_PHASE0_REPORT.md").write_text(report,encoding="utf-8")
    (run/"10_next_phase_readiness.md").write_text(f"""# Preparación estructural para la Fase 1

**Capturas aptas para comenzar la revisión de calidad de señal:** {len(ready)} de {len(sessions)}, en {len(by_p)} participantes. Criterio conservador: protocolo completo verificado, integridad PASS y todos los índices científicos válidos. Los avisos almacenados se conservan. Las capturas abortadas tienen cobertura explícita en 05.

{', '.join(s['session'] for s in ready) or 'Ninguna captura cumple el criterio.'}

{phase_text}

Dentro de las capturas aptas para Fase 1, {ready_phase_slots} de {ready_slots} filas científicas válidas presentan muestras en todas las fases esperadas. El desglose por captura, bloque, nivel y dirección está en 05_protocol_coverage.csv. No se realinearon ni imputaron muestras.

Hay {sum(n>=2 for n in by_p.values())} participantes con al menos dos capturas aptas. Antes de comparaciones longitudinales se debe resolver la asignación a visitas, en particular para participantes con más de dos capturas. El participante es la unidad independiente. Capturas, condiciones y repeticiones están anidadas y las muestras de un trial comparten la misma ejecución. La siguiente fase deberá caracterizar los avisos de clipping, canales planos, tasas de pared y bordes temporales antes de escoger segmentos o exclusiones.

La Fase 0 deja documentados los objetivos visuales y sus límites. La separabilidad, generalización a participantes nuevos y control proporcional requieren evidencia posterior.
""",encoding="utf-8")
    needles={w.casefold() for r in approved for w in [r["alias"],*r["alias"].split()] if len(w)>=3}
    forbidden=re.compile(r"[a-z]:[\\/]|\\\\[^\\\s]+\\",re.I)
    for f in run.rglob("*"):
        if f.is_file() and "private" not in f.relative_to(run).parts and f.suffix in (".md",".json",".csv"):
            txt=f.read_text(encoding="utf-8")
            if forbidden.search(txt) or any(re.search(r"(?<!\w)"+re.escape(n)+r"(?!\w)",txt,re.I) for n in needles):
                raise ValueError("PUBLIC_PRIVACY_CHECK_FAILED: "+f.name)
    return verdict
