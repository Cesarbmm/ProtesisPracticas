"""Cross-check R1-H v40 diagnostics and contrast already frozen windows, without relabeling."""
from pathlib import Path
import json
import sys
import numpy as np
from explore_review import CODE,F3,ROOT,V,inputs,rows,read_json,table,save_json,sha,repeatability,runs,check_bundle

def check(out):
    assert __debug__
    seals=read_json(out/'provenance.json')
    for k,h in seals['outputs'].items(): assert sha(out/k)==h
    verify,sources=inputs()
    assert sources['inputs']==seals['inputs']
    verify()
    assert runs(np.array([1,1,0,1,1,1],bool),np.arange(-39,62,20))==[(21,80)]
    assert repeatability(np.ones((3,2,8)))==1
    assert repeatability(np.eye(3)[:,None,:])==0
    assert repeatability(np.array([1,-1,0])[:,None,None])==-.5
    data=rows(out/'pilot_contrast.csv')
    human={r['case']:r for r in read_json(V/'state.json')['annotations']}
    raw={c['code']:c for c in check_bundle(ROOT)['cases']}
    cores=rows(out/'provisional_cores.csv')
    trials={r['file_id']:r for r in rows(F3/'trials.csv')}
    windows={(r['file_id'],r['window']):r for r in rows(F3/'features.csv')}
    assert len(trials)==1104
    overlay=[]; total=0; touched=set()
    for r in data:
        k=r['case']; n=int(r['rows']); f=r['file_id']; c=raw[k]
        x=np.fromfile(ROOT/'blind'/(k+'.bin'),'<f8').reshape(-1,11)
        y=x[1-c['first']:n+1-c['first'],:8]
        contrast=set()
        for i,j in json.loads(r['central']): contrast.update(range(max(1,i),min(n,j)+1))
        assert len(contrast)==int(r['active_rows'])
        selected=set()
        for v in cores:
            if v['case']!=k: continue
            h=human[k]
            assert h['status']=='HUMAN_CONFIRMED' and h['first_row']<=int(v['first'])<=int(v['last'])<=h['last_row']
            a=set(range(int(v['first']),int(v['last'])+1))
            assert len(a)==int(v['n'])>=60 and a<=contrast and not a&selected
            assert v['file_id']==f and v['sha256']==seals['mat'][f]
            selected.update(a)
        total+=len(selected)
        if f not in trials: continue
        for name in ['prepare0','move0','move1']:
            z=windows[f,name]
            i,j=int(z['first']),int(z['last'])
            ix=set(range(i,j+1))
            assert len(ix)==100 and 1<=i<=j<=n
            for ch in json.loads(z['allowed']):
                value=np.sqrt(np.mean(y[i-1:j,ch-1]**2))
                assert abs(value-float(z[f'ch{ch}_rms']))<1e-12
            touched.add(f)
            overlay.append(dict(case=k,window=name,first=i,last=j,contrast_rows=len(ix&contrast),
                                provisional_rows=len(ix&selected) if k in human else ''))
    assert total==read_json(out/'summary.json')['unique_overlap_rows']
    assert len(touched)==11 and len(overlay)==33
    # Exact within-session order check on all historical per-trial channel medians.
    for session in rows(out/'session_metrics.csv'):
        for d in ('opening','closing'):
            group=[windows[f,session['window']] for f,t in trials.items() if t['session']==session['session'] and t['direction']==d]
            assert len(group)==24
            def amp(g):
                return np.median([float(g[f'ch{j}_rms'])*128 for j in range(1,9)])
            values={g['file_id']:amp(g) for g in group}
            votes=[]
            for a,u in values.items():
                for b,v in values.items():
                    if trials[a]['block']==trials[b]['block'] and int(trials[b]['level'])-int(trials[a]['level'])==25:
                        votes.append(1 if v>u else .5 if v==u else 0)
            assert len(votes)==36 and abs(np.mean(votes)-float(session[d+'_adjacent_order']))<1e-12
    verify()
    assert not (out/'frozen_window_overlap.csv').exists()
    table(out/'frozen_window_overlap.csv',overlay)
    save_json(out/'checks.json',dict(check_code=sha(Path(__file__)),overlap_sha256=sha(out/'frozen_window_overlap.csv'),
        status='PASS',source_digest='unchanged',review_versions=40,matched_files=len(touched),
        historical_windows_checked=len(overlay),overlap_rows_verified=total,session_window_direction_checks=2*len(rows(out/'session_metrics.csv')),
        synthetic_checks=['isolated runs','identical contrasts','orthogonal contrasts','opposed contrasts']))
    print('PASS')
if __name__=='__main__':
    check(Path(sys.argv[1]))
