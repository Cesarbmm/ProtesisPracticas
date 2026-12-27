"""Freeze a blind structured visual review before running the temporal comparison."""
import argparse
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from run_r1 import HERE,TZ,read_json,rows,save_json,sha,table,row_sources


def verify(run,name):
    obj=read_json(run/name)
    for f,h in obj['outputs'].items():
        if sha(run/f)!=h:
            raise ValueError('Sello distinto: '+f)
    return obj


def freeze_review(run):
    blind=verify(run,'blind_freeze.json')
    dest=run/'review_freeze.json'
    if dest.exists() or (run/'annotations.csv').exists():
        raise ValueError('La revisión ya existe')
    cases={r['case']:r for r in read_json(run/'case_context.json')}
    groups={r['group_id']:r for r in rows(run/'blind_groups.csv') if r['anchor_overlap']=='True'}
    decisions=rows(run/'review_decisions.csv')
    used=set()
    seen=set()
    result=[]
    for d in decisions:
        case=d['case']
        c=cases[case]
        seen.add(case)
        source=[case+'-'+key for key in d['groups'].split('+') if key.startswith('G')]
        for gid in source:
            if gid not in groups:
                raise ValueError('Grupo ajeno al ancla: '+gid)
            used.add(gid)
        disposition=d['decision']
        if disposition not in ('ACCEPT','UNCERTAIN','REJECT','NO_CANDIDATE'):
            raise ValueError(disposition)
        a=b=None
        slices=[]
        if disposition!='NO_CANDIDATE':
            a=int(d['first']) if d['first'] else min(int(groups[g]['start']) for g in source)
            b=int(d['last']) if d['last'] else max(int(groups[g]['end']) for g in source)
            if a>c['anchor_rows'] or b<1:
                raise ValueError('Solo contexto')
            slices=row_sources(c['layout'],a,b)
        if not d['reason'].strip():
            raise ValueError('Falta motivo de revisión')
        result.append(dict(case=case,annotation_id=f'{case}-R{len(result)+1:03d}',group_ids='|'.join(source),
                           status='AGENT_REVIEWED_PROVISIONAL',decision=disposition,start=a,end=b,sources=slices,
                           reason=d['reason'],reviewer='Codex',date=datetime.now(TZ).date().isoformat(),version='R1-v1',
                           human_status='PENDING',edge_censored=bool(a is not None and
                           (a==c['layout'][0][1] or b==c['layout'][-1][2]))))
    if seen!=cases.keys() or used!=groups.keys():
        raise ValueError('Revisión incompleta: '+str((cases.keys()-seen,groups.keys()-used)))
    table(run/'annotations.csv',result)
    files=['blind_freeze.json','review_decisions.csv','annotations.csv']
    save_json(dest,dict(created=datetime.now(TZ).isoformat(),review_code_sha256=sha(Path(__file__)),
                        candidate_freeze=blind['created'],outputs={n:sha(run/n) for n in files}))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('run',type=Path)
    freeze_review(p.parse_args().run)
