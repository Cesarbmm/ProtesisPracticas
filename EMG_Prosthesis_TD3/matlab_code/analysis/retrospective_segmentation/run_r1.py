"""Prepare a fresh, blinded pilot. Finalization consumes signed-off provisional review separately."""
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from collections import Counter,defaultdict
from datetime import datetime,timedelta,timezone
from pathlib import Path

import numpy as np

from pilot_detection import detect,groups,intervals,row_sources

HERE=Path(__file__).resolve().parent
CODE=HERE.parents[1]
sys.path.insert(0,str(CODE/'analysis/phase1'))
from sources import F0,ROOT,extract,matrices,read_json,rows,save_json,sha,table
R0=CODE/'results/myo_v1_recovery/run_20261130_111025'
F1=CODE/'results/phase1_signal_quality/run_20261122_012435'
SEED=20261130
TZ=timezone(timedelta(hours=-5))
STRATA=('control_C','missing_RELEASE','entirely_before')


def select(records,metrics):
    rng=np.random.default_rng(SEED)
    chosen=[]
    base=[r for r in records.values() if r['status']=='COMPLETED' and r['possible_conflict']=='False'
          and int(r['feasibility'])<=2]
    for k,stratum in enumerate(STRATA):
        pool=[r for r in base if (r['f1_control_C']=='True' and r['cohort']=='principal',
                                 r['completed_only_missing_release']=='True',r['all_before']=='True')[k]]
        pool=sorted(pool,key=lambda r:(metrics[r['file_id']][0],r['file_id']))
        tertile={r['file_id']:min(2,i*3//len(pool)) for i,r in enumerate(pool)}
        tie={r['file_id']:rng.random() for r in pool}
        subjects,captures=Counter(),Counter()
        for i in range(9):
            options=[r for r in pool if tertile[r['file_id']]==i%3 and all(
                r['session']!=p['session'] or abs(int(r['trial_id'])-p['trial_id'])>2 for p in chosen)]
            def rank(r):
                fid=r['file_id']
                amp,clip,flat=metrics[fid]
                sign=(-1 if i%2==0 else 1)
                return captures[r['session']],subjects[r['subject']],sign*flat,sign*clip,tie[fid]
            r=min(options,key=rank)
            fid=r['file_id']
            subjects[r['subject']]+=1
            captures[r['session']]+=1
            amp,clip,flat=metrics[fid]
            chosen.append(dict(file_id=fid,stratum=stratum,subject=r['subject'],session=r['session'],cohort=r['cohort'],
                               trial_id=int(r['trial_id']),stratum_pool=len(pool),tertile=i%3+1,median_rms=amp,
                               max_clip_fraction=clip,flat_channels=flat,seed=SEED))
        if k==2 and (len(subjects),len(captures))!=(3,4):
            raise ValueError('Cobertura de las cuatro capturas anteriores')
    rng.shuffle(chosen)
    for i,r in enumerate(chosen,1):
        r['case']=f'P{i:02d}'
    return chosen


def layout_for(fid,records,spans,edges):
    anchor=records[fid]
    n=int(anchor['samples'])
    s=spans[fid]
    result=[(fid,1,n,1)]
    for direction in ('left','right'):
        e=edges.get((fid,direction))
        if not e or e['compatible']!='True':
            continue
        neighbor=e[direction]
        t=spans[neighbor]
        if (s['subject'],s['session'],s['sequence'])!=(t['subject'],t['session'],t['sequence']):
            raise ValueError('Frontera incompatible')
        m=int(t['samples'])
        count=min(400,m)
        if direction=='left':
            result.insert(0,(neighbor,1-count,0,m-count+1))
        else:
            result.append((neighbor,n+1,n+count,1))
    return result


def selected_raw(ids,records):
    lookup={r['file_id']:r['source'] for r in rows(F0/'private/files.csv')}
    jobs=[]
    source_paths={}
    for fid in sorted(ids):
        p=(ROOT/lookup[fid]).resolve()
        if not p.is_relative_to(ROOT) or sha(p)!=records[fid]['sha256']:
            raise ValueError('SHA original '+fid)
        jobs.append(dict(id=fid,path=str(p),role='trial'))
        source_paths[fid]=p
    out={}
    try:
        with tempfile.TemporaryDirectory() as t:
            work=Path(t)
            headers=extract(work,jobs)
            with (work/'numeric.bin').open('rb') as stream:
                for h in headers:
                    fid=h['id']
                    m,_,_=matrices(stream,h)
                    raw=np.ascontiguousarray(m[:,4:])
                    if (h['matlab']!='2023b' or len(raw)!=int(records[fid]['samples'])
                        or hashlib.sha256(raw.tobytes()).hexdigest()!=records[fid]['raw_sha256']):
                        raise ValueError('RAW difiere de R0 '+fid)
                    out[fid]=raw
    finally:
        for fid,p in source_paths.items():
            if sha(p)!=records[fid]['sha256']:
                raise ValueError('SHA posterior '+fid)
    return out


def prepare():
    from pilot_figures import draw,review_book
    branch=subprocess.check_output(['git','branch','--show-current'],cwd=CODE,text=True).strip()
    if branch!='experiment/myo-continuous-calibration-dataset':
        raise ValueError('Rama de campaña requerida')
    import io
    log=io.StringIO()
    test=unittest.TextTestRunner(stream=log,verbosity=2).run(unittest.defaultTestLoader.discover(str(HERE),'test_r1.py'))
    if not test.wasSuccessful() or test.testsRun==0:
        raise RuntimeError(log.getvalue())
    r0hash=read_json(R0/'provenance.json')['output_csv_sha256']
    for name,expected in r0hash.items():
        if sha(R0/name)!=expected:
            raise ValueError('Inventario R0 '+name)
    files=[R0/n for n in (*r0hash,'provenance.json','R0_FEASIBILITY.md')]
    files += [F1/'channel_metrics.csv',F0/'private/files.csv',HERE/'PREREGISTRO_R0.md',HERE/'PREREGISTRO_R1.md',
              HERE/'pilot_detection.py',HERE/'run_r1.py',HERE/'pilot_figures.py',HERE/'test_r1.py',
              CODE/'analysis/phase1/read_phase1.m',CODE/'analysis/phase1/sources.py',CODE/'analysis/phase0/scope.py']
    previous={str(p.relative_to(CODE)):sha(p) for p in files}
    rec={r['file_id']:r for r in rows(R0/'records.csv')}
    spans={r['file_id']:r for r in rows(R0/'spans.csv')}
    edges={}
    for e in rows(R0/'boundaries.csv'):
        edges[e['left'],'right']=edges[e['right'],'left']=e
    qc=defaultdict(list)
    for m in rows(F1/'channel_metrics.csv'):
        if m['role']=='trial':
            qc[m['file_id']].append(m)
    metrics={f:(float(np.median([float(x['rms']) for x in v])),max(float(x['clip_fraction']) for x in v),
                sum(x['flat']=='True' for x in v)) for f,v in qc.items()}
    selected=select(rec,metrics)
    layouts={}
    for p in selected:
        fid=p['file_id']
        layouts[p['case']]=layout_for(fid,rec,spans,edges)
        p.update(sequence=spans[fid]['sequence'],sha256=rec[fid]['sha256'],anchor_rows=int(rec[fid]['samples']))
        p['context_files']=[v[0] for v in layouts[p['case']] if v[0]!=fid]
    raw=selected_raw({v[0] for layout in layouts.values() for v in layout},rec)
    run=R0.parent/('run_'+datetime.now(TZ).strftime('%Y%m%d_%H%M%S'))
    run.mkdir(exist_ok=False)
    figures=run/'figures'
    figures.mkdir()
    (run/'tests.txt').write_text(log.getvalue(),encoding='utf8')
    table(run/'pilot_selection.csv',selected)
    proposals,review_groups=[],[]
    qc_cases=[]
    for p in selected:
        case=p['case']
        layout=layouts[case]
        x=np.vstack([raw[f][first-1:first-1+right-left+1] for f,left,right,first in layout])
        origin=layout[0][1]
        n=p['anchor_rows']
        a,b,mask=detect(x)
        ranges=intervals(a,b)
        allgroups=groups(ranges)
        def anchored(i,j):
            return i+origin<=n and j+origin>=1
        counts={}
        for factor in (.8,1.,1.2):
            variants=intervals(a,b,factor)
            counts[str(factor)]=sum(anchored(g['start'],g['end']) for g in groups(variants))
        qc_cases.append(dict(case=case,valid_channels=[int(j+1) for j in np.flatnonzero(mask)],
                             sensitivity_groups=counts,layout=layout,anchor_rows=n))
        for i,g in enumerate(allgroups,1):
            gid=f'{case}-G{i:02d}'
            g['id']=gid
            left,right=g['start']+origin,g['end']+origin
            group=dict(case=case,group_id=gid,start=left,end=right,anchor_overlap=anchored(g['start'],g['end']),
                       agreement=g['agreement'],iou=g['iou'],onset_diff=g['onset_diff'],offset_diff=g['offset_diff'],
                       view_edge=left==origin or right==layout[-1][2],members=len(g['members']))
            review_groups.append(group)
            for j,(method,s,e) in enumerate(g['members'],1):
                lo,hi=s+origin,e+origin
                proposals.append(dict(case=case,candidate_id=f'{gid}-{method}{j}',group_id=gid,method=method,
                                      status='AUTO_CANDIDATE',start=lo,end=hi,samples=hi-lo+1,
                                      anchor_overlap=anchored(s,e),sources=row_sources(layout,lo,hi)))
        draw(figures,case,x,a,b,origin,n,mask,allgroups)
    table(run/'candidate_segments.csv',proposals)
    table(run/'blind_groups.csv',review_groups)
    save_json(run/'case_context.json',qc_cases)
    review_book(figures,selected)
    for p in files:
        if sha(p)!=previous[str(p.relative_to(CODE))]:
            raise ValueError('Fuente modificada')
    sealed=['pilot_selection.csv','candidate_segments.csv','blind_groups.csv','case_context.json','tests.txt']
    sealed += [str(p.relative_to(run)) for p in sorted(figures.iterdir())]
    save_json(run/'blind_freeze.json',dict(created=datetime.now(TZ).isoformat(),version='R1-v1',
        seed=SEED,code_and_sources=previous,original_mat_sha256={f:rec[f]['sha256'] for f in sorted(raw)},
        raw_matrix_sha256={f:rec[f]['raw_sha256'] for f in sorted(raw)},verified_before_after=True,
        outputs={n:sha(run/n) for n in sealed},tests=test.testsRun))
    print(run)


if __name__=='__main__':
    prepare()
