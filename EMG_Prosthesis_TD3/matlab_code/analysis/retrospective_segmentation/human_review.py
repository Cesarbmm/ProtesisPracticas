"""R1-H. Local blind bundle and append-only human review transactions."""
import argparse
import csv
import json
import os
import re
import shutil
from statistics import median
import sys
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from human_comparison import compare
from datetime import timedelta,timezone

HERE=Path(__file__).resolve().parent
CODE=HERE.parents[1]
sys.path.insert(0,str(CODE/'analysis/phase0'))
from scope import read_json,rows,save_json,sha,table
R0=CODE/'results/myo_v1_recovery/run_20261130_111025'
TZ=timezone(timedelta(hours=-5))
R1=R0.parent/'run_20261130_113159'
REPORT='R1_HUMAN_VALIDATION_REPORT.md'
FIELDS='case interval_id first_row last_row decision reason reviewer date version previous_annotation status'.split()
FLAGS={'CENSORED_LEFT','CENSORED_RIGHT','TONIC','POSSIBLE_ARTIFACT'}
# Keep review order private. Fall back to blind case order for a new workspace.
_ORDER = R1.parent / 'run_20261217_231101' / 'bundle.json'
PRIORITY = [r['code'] for r in read_json(_ORDER)['cases'][:6]] if _ORDER.exists() else []
EMPTY=dict(version=0,reviewer='',annotations=[],closed=[])


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def prepare():
    os.environ['OPENBLAS_NUM_THREADS']='1'
    import numpy as np
    from scipy.io import loadmat
    from run_r1 import F0,ROOT
    import hashlib
    from pilot_detection import moving_mean,detect
    frozen=read_json(R1/'blind_freeze.json')
    inputs=['candidate_segments.csv','case_context.json']
    for name in inputs:
        require(sha(R1/name)==frozen['outputs'][name],'Entrada R1 distinta: '+name)
    require(sha(R0/'records.csv')==read_json(R0/'provenance.json')['output_csv_sha256']['records.csv'],'Inventario R0 distinto')
    require(sha(HERE/'pilot_detection.py')==frozen['code_and_sources'][str((HERE/'pilot_detection.py').relative_to(CODE))],
            'El detector histórico ha cambiado')
    form=rows(R1/'human_review_form.csv')
    require(not any(r['reviewer'] or r['decision'] for r in form),'Hay decisiones en el formulario original; conciliar antes de iniciar.')
    ctx=read_json(R1/'case_context.json')
    records={r['file_id']:r for r in rows(R0/'records.csv')}
    ids={v[0] for c in ctx for v in c['layout']}
    require(ids==set(frozen['original_mat_sha256']),'Universo R1 distinto')
    for f in ids:
        require(records[f]['sha256']==frozen['original_mat_sha256'][f] and
                records[f]['raw_sha256']==frozen['raw_matrix_sha256'][f],'SHA R0/R1 distinto')
    lookup={r['file_id']:r['source'] for r in rows(F0/'private/files.csv')}
    raw={}
    for fid in sorted(ids):
        path=(ROOT/lookup[fid]).resolve()
        require(path.is_relative_to(ROOT) and sha(path)==records[fid]['sha256'],'SHA previo '+fid)
        # Read only the stored RAW field into the blind bundle. Its digest was sealed by MATLAB in R0.
        matrix=loadmat(path,variable_names=['trial'],struct_as_record=True)['trial']['emg_raw'][0,0]
        require(matrix.dtype==np.float64 and matrix.shape==(int(records[fid]['samples']),8)
                and hashlib.sha256(matrix.tobytes()).hexdigest()==records[fid]['raw_sha256'],'Matriz RAW distinta '+fid)
        raw[fid]=matrix
        require(sha(path)==records[fid]['sha256'],'SHA posterior '+fid)
    ordered=sorted(ctx,key=lambda c:(PRIORITY.index(c['case']) if c['case'] in PRIORITY else 6,c['case']))
    dest=R1.parent/('run_'+datetime.now(TZ).strftime('%Y%m%d_%H%M%S'))
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.human_') as tmp:
        p=Path(tmp)/'new'
        (p/'blind').mkdir(parents=True)
        (p/'versions').mkdir()
        bundle=[]
        for c in ordered:
            layout=c['layout']
            parts=[raw[f][first-1:first+b-a] for f,a,b,first in layout]
            x=np.vstack(parts)
            a,b,mask=detect(x)
            channels=(np.flatnonzero(mask)+1).tolist()
            require(channels==c['valid_channels'],'Máscara instrumental distinta')
            centered=x[:,mask]-np.median(x[:,mask],axis=0)
            rms=np.median(np.sqrt(np.maximum(0,moving_mean(centered**2,21))),axis=1) if channels else np.zeros(len(x))
            path=p/'blind'/(c['case']+'.bin')
            np.column_stack([x,rms,a,b]).astype('<f8').tofile(path)
            bundle.append(dict(code=c['case'],first=layout[0][1],last=layout[-1][2],anchor_rows=c['anchor_rows'],
                               layout=layout,sha256=sha(path)))
        shutil.copyfile(R1/'candidate_segments.csv',p/'blind/candidates.csv')
        save_json(p/'bundle.json',dict(source_run=R1.name,cases=bundle,original_mat_sha256=frozen['original_mat_sha256'],
                                      candidates_sha256=sha(p/'blind/candidates.csv'),review_form_sha256=sha(R1/'human_review_form.csv')))
        write_launchers(p)
        (p/REPORT).write_text(report(EMPTY,[]),encoding='utf8')
        p.rename(dest)
    print(dest)


def write_launchers(root):
    shutil.copyfile(HERE/'R1_H_REVIEW_GUIDE.md',root/'R1_H_REVIEW_GUIDE.md')
    (root/'open_r1_human_review.m').write_text(
        "reviewFolder = fileparts(mfilename('fullpath'));\n"
        "winopen(fullfile(reviewFolder,'open_review.cmd'));\n",encoding='utf8')
    (root/'open_review.cmd').write_text(
        '@echo off\nstart "" "%LOCALAPPDATA%\\MyoPhase0\\venv\\Scripts\\pythonw.exe" -B '
        '"%~dp0..\\..\\..\\analysis\\retrospective_segmentation\\r1_human_viewer.py" "%~dp0."\n',encoding='ascii')
    save_json(root/'viewer_provenance.json',dict(bundle_sha256=sha(root/'bundle.json'),
              r1_blind_manifest_sha256=sha(R1/'blind_freeze.json'),tool_sha256={n:sha(HERE/n) for n in
              ('human_review.py','r1_human_viewer.py','human_comparison.py','pilot_detection.py','R1_H_REVIEW_GUIDE.md')}))


def latest(root):
    items=sorted((root/'versions').glob('v[0-9][0-9][0-9][0-9][0-9][0-9]'))
    if not items:
        return {**EMPTY,'annotations':[],'closed':[]}
    current=items[-1]
    require(current.name==f'v{len(items):06d}','Historial incompleto. Revise las versiones.')
    for name,digest in read_json(current/'sha256.json').items():
        require(sha(current/name)==digest,'Versión alterada: '+name)
    state=read_json(current/'state.json')
    require(state['version']==len(items),'Número de revisión inconsistente')
    return state


def check_bundle(root):
    manifest=root/'viewer_provenance.json'
    if manifest.exists():
        require(sha(root/'bundle.json')==read_json(manifest)['bundle_sha256'],'Cambió el mapa de filas.')
    return read_json(root/'bundle.json')


@contextmanager
def lock(root):
    # OS-level lock releases even when a process exits unexpectedly.
    import msvcrt
    with (root/'.review.lock').open('a+b') as f:
        if f.tell()==0:
            f.write(b'0')
            f.flush()
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as exc:
            raise ValueError('Otro visor está guardando. Recargue la revisión.') from exc
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)


def report(state,pairs,archived=False):
    closed=state['closed']
    version=state['version']
    active=state['annotations']
    pending={r['case'] for r in active if r['decision'] in ('ADD','ADJUST','ACCEPT','SPLIT','MERGE')
             and r['status']!='HUMAN_CONFIRMED'}
    adjudicated=state.get('adjudicated',{})
    flagged=sorted({r['case'] for r in pairs if r['adjudicate']} - set(adjudicated))
    stage='HUMAN_REVIEW_PARTIAL' if version else 'HUMAN_REVIEW_PENDING'
    if len(closed)==27:
        stage='ADJUDICATION_REQUIRED' if pending or flagged else 'HUMAN_REVIEW_COMPLETE'
    prefix='../../' if archived else ''
    lines=['# R1-H · Validación humana de límites de actividad','',f'**{stage}**','',
           f'Anclas cerradas explícitamente: {len(closed)}/27. Versión de revisión: {version}.',
           f'Intervalos documentados: {sum(bool(x["interval_id"]) for x in active)}. Confirmaciones humanas explícitas vigentes: {sum(x["status"]=="HUMAN_CONFIRMED" for x in active)}.',
           'La lectura previa de láminas no aporta por sí sola límites ni decisiones firmadas. Las anotaciones del agente permanecen en R1.',
           'Anclas con intervalos positivos pendientes de confirmación: '+(', '.join(sorted(pending)) or 'ninguna')+'.',
           '', '## Comparación con A y B', '']
    if version:
        folder='' if archived else f'versions/v{version:06d}/'
        lines += [f'Revisor seudónimo: {state["reviewer"]}.',
                  f'[Formulario versionado]({folder}human_review_form.csv) · [Comparación por intervalo]({folder}comparison.csv).','']
    if not closed:
        lines.append('Pendiente del cierre humano de la primera ancla. Los borradores no se puntúan.')
    else:
        lines+=['| Método | Acuerdos | Desacuerdos de límites | Pares con división/fusión | Solo humano | Solo automático | Ambos vacíos |',
                '|---|---:|---:|---:|---:|---:|']
        for m in 'AB':
            counts=[sum(r['method']==m and r['outcome']==o for r in pairs) for o in
                    ('AGREE','BOUNDARY_DISAGREEMENT','SPLIT_OR_MERGE','HUMAN_ONLY','AUTO_ONLY','BOTH_EMPTY')]
            lines.append('| '+m+' | '+' | '.join(map(str,counts))+' |')
        lines+=['','Diferencias en parejas confirmadas uno a uno sin marcas, en filas nominales (mediana firmada):']
        for m in 'AB':
            singles=[r for r in pairs if r['method']==m and r['outcome'] in ('AGREE','BOUNDARY_DISAGREEMENT')]
            if singles:
                lines.append(f'- {m}, n={len(singles)}: inicio {median(r["onset_rows"] for r in singles):g}, fin {median(r["offset_rows"] for r in singles):g}.')
            else:
                lines.append(f'- {m}: sin parejas evaluables.')
        exposed=sorted({r['case'] for r in active if r.get('exposed',r.get('proposals_visible'))})
        lines+=['','El visor registró exposición a propuestas antes de guardar decisiones en '+str(len(exposed))+
                ' anclas. Las láminas originales de R1 también incluían propuestas. El acuerdo es descriptivo.',
                'Los extremos censurados quedan sin delta. Rechazos, incertidumbre, marcas y borradores se excluyen del recuento de acuerdos.']
        lines+=['', 'Anclas para adjudicación: '+(', '.join(flagged) or 'ninguna')+'.',
                'Adjudicaciones humanas documentadas: '+str(len(adjudicated))+'. Una discrepancia resuelta conserva su resultado original en la comparación.',
                'Rechazos e intervalos inciertos figuran individualmente en el CSV. Se enumeran todos los solapamientos positivos por método, sin forzar parejas en divisiones o fusiones.']
        for code,entry in sorted(adjudicated.items()):
            lines.append(f'- {code} · v{entry["version"]} · {entry["reason"]}')
    lines+=['','Coordenadas inclusivas, incluido el contexto compatible. IoU ≥0,50 y diferencias de ambos límites ≤30 filas definen acuerdo uno a uno según R1. Los deltas son humano menos detector; 1 fila equivale a 5 ms nominales. Una confirmación se limita a actividad. La correspondencia con instrucciones queda pendiente.',
            '', f'[Abrir en Windows]({prefix}open_review.cmd) · [Guía breve]({prefix}R1_H_REVIEW_GUIDE.md)']
    return '\n'.join(lines)+'\n'


def apply_action(state,q,cases,candidates):
    os.environ['OPENBLAS_NUM_THREADS']='1'
    from pilot_detection import row_sources
    require(q['version']==state['version'],'Versión desactualizada. Recargue el visor.')
    reviewer=q['reviewer'].strip()
    require(re.fullmatch(r'[\w-]{1,40}',reviewer) and reviewer not in ('PENDING','Codex'),'Use un seudónimo de revisor válido.')
    require(not state['reviewer'] or state['reviewer']==reviewer,'Esta revisión pertenece a otro revisor.')
    case=q['case_code']
    c=cases[case]
    rows_out=list(state['annotations'])
    closed=set(state['closed'])
    op=q['op']
    ids=q.get('ids') or []
    if isinstance(ids,str):
        ids=[ids]
    selected=[r for r in rows_out if r['case']==case and r['interval_id'] and r['interval_id'] in ids]
    require(len(selected)==len(ids),'Selección humana obsoleta')
    reason=q['reason'].strip()
    require(bool(reason),'Escriba el fundamento de la decisión.')
    flags=q.get('flags') or []
    if isinstance(flags,str):
        flags=[flags]
    require(set(flags)<=FLAGS,'Marca desconocida')
    version=state['version']+1
    stamp=datetime.now(TZ).isoformat()
    prev='|'.join(ids)
    source=q.get('proposal','')
    if source:
        require(any(a['case']==case and a['candidate_id']==source for a in candidates),'Propuesta ajena')
        prev='|'.join(filter(None,(prev,source)))
    def entry(a,b,decision,key=None,status='HUMAN_REVIEWED'):
        require(isinstance(a,int) and isinstance(b,int) and c['first']<=a<=b<=c['last'] and a<=c['anchor_rows'] and b>=1,
                'Cada intervalo debe tocar el ancla y quedar dentro de su vista.')
        return dict(case=case,interval_id=key or ('H'+uuid.uuid4().hex[:12]),first_row=a,last_row=b,
                    decision=decision,reason=reason,reviewer=reviewer,date=stamp,version=version,previous_annotation=prev,
                    status=status,flags='|'.join(flags),sources=row_sources(c['layout'],a,b),proposals_visible=bool(q.get('shown')))
    adjudicated=dict(state.get('adjudicated',{}))
    if op=='ADJUDICATE':
        require(closed==set(cases) and q.get('explicit') is True,'Complete la lectura de todas las anclas antes de adjudicar.')
        require(case not in adjudicated and any(p['adjudicate'] for p in compare(rows_out,[case],candidates)),
                'El ancla no tiene discrepancias pendientes.')
        adjudicated[case]=dict(reason=reason,reviewer=reviewer,version=version,date=stamp)
    elif op=='CLOSE':
        require(case not in closed and q.get('explicit') is True,'Cierre de ancla no confirmado.')
        require(not any(r['case']==case and r['interval_id'] and r['decision'] not in ('UNCERTAIN','REJECT')
                        and r['status']!='HUMAN_CONFIRMED' for r in rows_out),
                'Confirme cada intervalo positivo o márquelo incierto o rechazado antes de cerrar.')
        closed.add(case)
        if not any(r['case']==case for r in rows_out):
            rows_out.append(dict(case=case,interval_id='',first_row='',last_row='',decision='NO_CANDIDATE',
                                 reason=reason,reviewer=reviewer,date=stamp,version=version,previous_annotation='',
                                 status='HUMAN_REVIEWED',flags='',sources=[],proposals_visible=bool(q.get('shown'))))
    else:
        closed.discard(case)
        adjudicated.pop(case,None)
        rows_out=[r for r in rows_out if r['case']!=case or (r['interval_id'] and r not in selected)]
        if op=='SPLIT':
            require(len(selected)==1,'Seleccione un intervalo humano.')
            h=selected[0]
            cut=q['cut']
            require(isinstance(cut,int) and h['first_row']<=cut<h['last_row'],'El corte es la última fila del primer tramo.')
            left=entry(h['first_row'],cut,op)
            right=entry(cut+1,h['last_row'],op)
            left['flags']='|'.join(k for k in flags if k!='CENSORED_RIGHT')
            right['flags']='|'.join(k for k in flags if k!='CENSORED_LEFT')
            rows_out.extend([left,right])
        elif op=='MERGE':
            require(len(selected)>=2,'Seleccione dos o más intervalos humanos.')
            merged=entry(min(h['first_row'] for h in selected),max(h['last_row'] for h in selected),op)
            inherited=set(flags)-{'CENSORED_LEFT','CENSORED_RIGHT'}
            for part in selected:
                prior=set(part['flags'].split('|'))-{''}
                if part['first_row']!=merged['first_row']:
                    prior.discard('CENSORED_LEFT')
                if part['last_row']!=merged['last_row']:
                    prior.discard('CENSORED_RIGHT')
                inherited.update(prior)
            merged['flags']='|'.join(sorted(inherited))
            rows_out.append(merged)
        elif op=='CONFIRM':
            require(len(selected)==1 and q.get('explicit') is True,'La confirmación exige una decisión humana explícita.')
            h=selected[0]
            require(h['decision'] not in ('REJECT','UNCERTAIN'),'Reevalúe primero el intervalo incierto o rechazado.')
            require(h['status']!='HUMAN_CONFIRMED','El intervalo ya está confirmado.')
            record=entry(h['first_row'],h['last_row'],'ACCEPT',h['interval_id'],'HUMAN_CONFIRMED')
            record['flags']=h['flags']
            rows_out.append(record)
        else:
            require(op in ('ADD','ADJUST','UNCERTAIN','REJECT') and len(selected)<=1,'Operación inválida')
            require((op!='ADD' or not ids) and (op!='ADJUST' or len(ids)==1),'Selección incompatible.')
            rows_out.append(entry(q['first'],q['last'],'ACCEPT' if op=='ADD' else op,ids[0] if ids else None))
    for row in rows_out:
        if row['version']==version:
            row['exposed']=bool(q.get('exposed') or q.get('shown') or source or
                                any(r.get('exposed',r.get('proposals_visible')) for r in selected))
    positives=sorted((r['first_row'],r['last_row']) for r in rows_out if r['case']==case and
                     r['status']=='HUMAN_CONFIRMED')
    require(all(end<start for (_,end),(start,_) in zip(positives,positives[1:])),
            'Dos episodios confirmados comparten filas. Ajuste los límites o únalos.')
    return dict(version=version,reviewer=reviewer,annotations=rows_out,closed=sorted(closed),adjudicated=adjudicated)


def save(root,q):
    bundle=check_bundle(root)
    candidate_path=root/'blind/candidates.csv'
    require(sha(candidate_path)==bundle['candidates_sha256'],'Las propuestas R1 cambiaron.')
    candidates=rows(candidate_path)
    with lock(root):
        case=q['case_code']
        q=dict(q,exposed=bool(q.get('exposed') or (root/'versions'/('seen_'+case+'.json')).exists()))
        view=next(c for c in bundle['cases'] if c['code']==case)
        require(sha(root/'blind'/(case+'.bin'))==view['sha256'],'La señal cambió desde su apertura.')
        state=apply_action(latest(root),q,{c['code']:c for c in bundle['cases']},candidates)
        v=state['version']
        pairs=compare(state['annotations'],state['closed'],candidates)
        for pair in pairs:
            pair['resolution_version']=state['adjudicated'].get(pair['case'],{}).get('version','')
        with tempfile.TemporaryDirectory(dir=root/'versions',prefix='.write_') as tmp:
            stage=Path(tmp)/'revision'
            stage.mkdir()
            save_json(stage/'state.json',state)
            save_json(stage/'change.json',q)
            form=[]
            for c in bundle['cases']:
                values=[r for r in state['annotations'] if r['case']==c['code']]
                form.extend(values or [dict(case=c['code'],status='PENDING')])
            table_form(stage/'human_review_form.csv',form)
            with (stage/'comparison.csv').open('w',encoding='utf8',newline='') as out:
                writer=csv.DictWriter(out,fieldnames='case method interval_id candidate_id human_status decision flags exposed iou onset_rows offset_rows onset_ms offset_ms outcome adjudicate resolution_version'.split())
                writer.writeheader()
                writer.writerows(pairs)
            (stage/REPORT).write_text(report(state,pairs,archived=True),encoding='utf8')
            save_json(stage/'sha256.json',{p.name:sha(p) for p in stage.iterdir()})
            stage.rename(root/'versions'/f'v{v:06d}')
        sync_report(root,state)
    return state


def table_form(path,data):
    with path.open('w',encoding='utf-8',newline='') as f:
        fields=FIELDS+['flags','sources','proposals_visible','exposed']
        writer=csv.DictWriter(f,fieldnames=fields)
        writer.writeheader()
        for r in data:
            writer.writerow({**r,'sources':json.dumps(r.get('sources',[]))})


def sync_report(root,state):
    pairs=compare(state['annotations'],state['closed'],rows(root/'blind/candidates.csv'))
    content=report(state,pairs)
    if (root/'technical_check.json').exists():
        check=read_json(root/'technical_check.json')
        totals=check['totals']
        content+=('\n## Verificación automática de R1\n\n'
                  f'Se verificaron {check["originals"]} MAT y {check["anchors"]} anclas. La reproducción independiente '
                  f'coincidió en los límites de {totals["A"]+totals["B"]} propuestas sobre anclas y '
                  f'{totals["context_only"]} de contexto exclusivo. Las propuestas pueden solaparse. '
                  'Esta comprobación mide reproducibilidad informática. La revisión de los límites musculares requiere el dictamen humano.\n\n'
                  '[Resumen técnico](technical_check.json) · [Verificación por ancla para después de la revisión](technical_check.csv)\n')
    tmp=root/('.report_'+uuid.uuid4().hex+'.tmp')
    tmp.write_text(content,encoding='utf8')
    os.replace(tmp,root/REPORT)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['prepare','save','state'])
    parser.add_argument('root',type=Path,nargs='?')
    parser.add_argument('request',type=Path,nargs='?')
    args=parser.parse_args()
    if args.mode=='prepare':
        prepare()
    elif args.mode=='save':
        save(args.root,read_json(args.request))
    else:
        with lock(args.root):
            state=latest(args.root)
            sync_report(args.root,state)
        view={**state,'annotations':[{**r,'case_code':r['case']} for r in state['annotations']]}
        print(json.dumps(view,ensure_ascii=True))
