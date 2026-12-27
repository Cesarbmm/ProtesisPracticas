"""Post-freeze evaluation of chronological evidence, with no protocol labels assigned."""
import argparse
import json
import os
import subprocess
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

from pilot_detection import row_sources
from pilot_review import verify
from run_r1 import CODE,F0,F1,HERE,R0,ROOT,SEED,STRATA,TZ,read_json,rows,save_json,sha,table


def read_timing(ids,records):
    lookup={r['file_id']:r['source'] for r in rows(F0/'private/files.csv')}
    paths={f:(ROOT/lookup[f]).resolve() for f in ids}
    def check():
        for f,p in paths.items():
            if not p.is_relative_to(ROOT) or sha(p)!=records[f]['sha256']:
                raise ValueError('Origen temporal: '+f)
    check()
    try:
        with tempfile.TemporaryDirectory() as temp:
            work=Path(temp)
            save_json(work/'jobs.json',[dict(id=f,path=str(p)) for f,p in sorted(paths.items())])
            process=subprocess.run(['matlab','-batch','read_r1_timing'],cwd=HERE,env=dict(os.environ,MYO_R1_TIMING=temp),
                                   stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            if process.returncode:
                message=process.stdout.decode(errors='replace')
                for fid,path in paths.items():
                    message=message.replace(str(path),fid)
                raise RuntimeError(message[-1800:])
            out={v['id']:v for v in map(json.loads,(work/'timing.jsonl').read_text().splitlines())}
            if set(out)!=set(ids):
                raise ValueError('Tiempos incompletos')
            return out
    finally:
        check()


def assess(run,selection,ann,group_rows,contexts,timing,records):
    results=[]
    for p in selection:
        case,fid=p['case'],p['file_id']
        h=timing[fid]
        start=h['host_start']
        ev=np.atleast_1d(h['event_time'])
        phases=np.atleast_1d(h['event_phase'])
        reversals=int(np.sum(np.diff(ev)<0))
        ordered=bool(np.all(np.isfinite(ev)) and not reversals)
        n=int(p['anchor_rows'])
        if h['physical_aperture']:
            raise ValueError('Requiere examinar referencia física disponible')
        def span(kind,identity,decision,a=None,b=None,pieces=None):
            row=dict(case=case,file_id=fid,stratum=p['stratum'],kind=kind,item_id=identity,decision=decision,
                     nominal_sequence=p['sequence'],reference=h['reference'],independent_evidence='NONE_IDENTIFIED',
                     physical_aperture=h['physical_aperture'],event_count=len(ev),event_reversals=reversals,
                     gui_chronology_usable=ordered,verified=False,
                     anchor_first_rel_s=h['source'][0]-start,anchor_last_rel_s=h['source'][-1]-start)
            if a is None:
                return dict(**row,link='NO_ACCEPTED_SEGMENT')
            f,l=pieces[0],pieces[-1]
            s=timing[f['file_id']]['source'][f['first_row']-1]
            e=timing[l['file_id']]['source'][l['last_row']-1]
            # GUI phase requests are piecewise constant between consecutive observed events only.
            active=(ev[:-1]<e)&(ev[1:]>s)
            touched=set(phases[:-1][active]) if ordered else set()
            inside=bool(ordered and ev[0]<=s and e<=ev[-1])
            compatible=inside and bool(touched & {'MOVE','HOLD'})
            if decision=='ACCEPT':
                link='HYPOTHETICAL' if compatible else 'UNLABELLED_ACTIVITY'
            elif kind=='CONTEXT_ONLY':
                link='CONTEXT_ONLY_UNASSIGNED'
            else:
                link='NO_ACCEPTED_SEGMENT'
            return dict(**row,start=a,end=b,source_start_rel_s=s-start,source_end_rel_s=e-start,
                        seconds_before_first_event=max(0.,float(ev[0]-e)),inside_logged_event_window=inside,
                        requested_phases_overlapped='|'.join(sorted(touched)),cross_file=len(pieces)>1,
                        context_side='left' if b<1 else 'right' if a>n else 'anchor',
                        sources=pieces,link=link)
        for v in ann:
            if v['case']!=case:
                continue
            coords=(int(v['start']),int(v['end']),json.loads(v['sources'])) if v['start'] else ()
            results.append(span('ANCHOR_REVIEW',v['annotation_id'],v['decision'],*coords))
        for g in group_rows:
            if g['case']==case and g['anchor_overlap']=='False':
                a,b=int(g['start']),int(g['end'])
                results.append(span('CONTEXT_ONLY',g['group_id'],'AUTO_CANDIDATE',a,b,
                                    row_sources(contexts[case]['layout'],a,b)))
    table(run/'temporal_link_assessment.csv',results)
    return results


def summarize(run,sel,ann,gs,candidates,ts,ctx):
    outcomes=[]
    for p in sel:
        c=p['case']
        aa=[x for x in ann if x['case']==c]
        gg=[x for x in gs if x['case']==c and x['anchor_overlap']=='True']
        cc=[x for x in candidates if x['case']==c and x['anchor_overlap']=='True']
        accepted=[x for x in aa if x['decision']=='ACCEPT']
        links=[x['link'] for x in ts if x['case']==c and x['decision']=='ACCEPT']
        n=int(p['anchor_rows'])
        coverage={m:np.zeros(n,bool) for m in 'AB'}
        for x in cc:
            coverage[x['method']][max(1,int(x['start']))-1:min(n,int(x['end']))]=True
        a,b=coverage.values()
        union=(a|b).sum()
        jac=float((a&b).sum()/union) if union else None
        label=('HYPOTHETICAL' if 'HYPOTHETICAL' in links else 'UNLABELLED_ACTIVITY' if accepted else 'NO_ACCEPTED_SEGMENT')
        outcomes.append(dict(case=c,stratum=p['stratum'],file_id=p['file_id'],sequence=p['sequence'],
             candidates_A=sum(x['method']=='A' for x in cc),candidates_B=sum(x['method']=='B' for x in cc),
             groups=len(gg),strict_groups=sum(x['agreement']=='True' for x in gg),
             both_methods=bool(a.any() and b.any()),strict_case=bool(gg and all(x['agreement']=='True' for x in gg)),
             sample_iou=jac,accepted=len(accepted),uncertain=sum(x['decision']=='UNCERTAIN' for x in aa),
             pending_intervals=sum(bool(x['start']) for x in aa),review_rows=len(aa),context_groups=sum(
                 x['case']==c and x['anchor_overlap']=='False' for x in gs),label=label))
    table(run/'case_outcomes.csv',outcomes)
    summaries={}
    for st in STRATA:
        rr=[r for r in outcomes if r['stratum']==st]
        pp=[p for p in sel if p['stratum']==st]
        t=[x for x in ts if x['stratum']==st and x['decision']=='ACCEPT']
        summaries[st]=dict(records=len(rr),persons=len({p['subject'] for p in pp}),sessions=len({p['session'] for p in pp}),
            identifiable=sum(r['accepted']>0 for r in rr),accepted=sum(r['accepted'] for r in rr),
            candidates_A=sum(r['candidates_A'] for r in rr),candidates_B=sum(r['candidates_B'] for r in rr),
            groups=sum(r['groups'] for r in rr),multiple_groups=sum(r['groups']>1 for r in rr),
            multiple_accepted=sum(r['accepted']>1 for r in rr),ambiguous=sum(r['uncertain']>0 for r in rr),
            uncertain_intervals=sum(r['uncertain'] for r in rr),strict=sum(r['strict_case'] for r in rr),
            strict_groups=sum(r['strict_groups'] for r in rr),both_methods=sum(r['both_methods'] for r in rr),
            double_silence=sum(r['groups']==0 for r in rr),pending_intervals=sum(r['pending_intervals'] for r in rr),
            review_rows=sum(r['review_rows'] for r in rr),context_only_groups=sum(r['context_groups'] for r in rr),
            median_sample_iou=float(np.median([r['sample_iou'] for r in rr if r['sample_iou'] is not None])),
            hypothetical_cases=sum(r['label']=='HYPOTHETICAL' for r in rr),
            unlabelled_cases=sum(r['label']=='UNLABELLED_ACTIVITY' for r in rr),
            no_accepted_segment=sum(r['label']=='NO_ACCEPTED_SEGMENT' for r in rr),
            hypothetical_segments=sum(x['link']=='HYPOTHETICAL' for x in t),verified=0,human_confirmed=0,
            sensitivity={k:sum(ctx[r['case']]['sensitivity_groups'][k] for r in rr) for k in ('0.8','1.0','1.2')})
    return summaries,outcomes


def finish(run):
    from pilot_report import write_reports
    blind=verify(run,'blind_freeze.json')
    review=verify(run,'review_freeze.json')
    if (run/'provenance.json').exists():
        raise ValueError('Ejecución cerrada')
    inputs=[R0/'records.csv',F0/'private/files.csv',HERE/'read_r1_timing.m',HERE/'finish_r1.py',HERE/'pilot_report.py',HERE/'pilot_review.py']
    historic={str(p.relative_to(CODE)):sha(p) for p in inputs}
    for k,h in blind['code_and_sources'].items():
        if sha(CODE/k)!=h:
            raise ValueError('Fuentes distintas desde el cegamiento: '+k)
    rec={r['file_id']:r for r in rows(R0/'records.csv')}
    sel=rows(run/'pilot_selection.csv')
    groups=rows(run/'blind_groups.csv')
    ann=rows(run/'annotations.csv')
    candidates=rows(run/'candidate_segments.csv')
    ctx={v['case']:v for v in read_json(run/'case_context.json')}
    timing=read_timing(blind['original_mat_sha256'],rec)
    ts=assess(run,sel,ann,groups,ctx,timing,rec)
    by_stratum,outcomes=summarize(run,sel,ann,groups,candidates,ts,ctx)
    summary=dict(status='COMPLETE',verdict='REVISIÓN_HUMANA_REQUERIDA',seed=SEED,by_stratum=by_stratum,
                 anchors=len(sel),unique_originals=len(timing),visual_reviewed=len(ctx),accepted=sum(r['accepted'] for r in outcomes),
                 identifiable_records=sum(r['accepted']>0 for r in outcomes),uncertain_intervals=sum(r['uncertain'] for r in outcomes),
                 independent_links=0,human_confirmed=0,tests=blind['tests'],candidate_frozen=blind['created'],
                 annotations_frozen=review['created'],temporal_assessed=datetime.now(TZ).isoformat(),
                 gui_reversal_files={f:int(np.sum(np.diff(np.atleast_1d(v['event_time']))<0)) for f,v in timing.items()
                                     if np.any(np.diff(np.atleast_1d(v['event_time']))<0)})
    save_json(run/'summary.json',summary)
    write_reports(run,summary,outcomes,ts,groups,ann,ctx,sel)
    for k,h in historic.items():
        if sha(CODE/k)!=h:
            raise ValueError('Fuente cambiada durante evaluación temporal: '+k)
    verify(run,'blind_freeze.json')
    verify(run,'review_freeze.json')
    save_json(run/'provenance.json',dict(blind_manifest_sha256=sha(run/'blind_freeze.json'),
               postfreeze_sources=historic,originals_checked_before_after_both_reads=True,
               runtime=dict(python=os.sys.version.split()[0],numpy=np.__version__,matlab='R2023b'),
               files={p.relative_to(run).as_posix():sha(p) for p in sorted(run.rglob('*')) if p.is_file()}))
    print(json.dumps(summary,ensure_ascii=True))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('run',type=Path)
    finish(parser.parse_args().run)
