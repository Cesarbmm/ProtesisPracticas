"""Myo V1. Frozen human snapshot, unlabelled R2 references and paired historical experiments."""
import os
for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'): os.environ[name]='1'
import csv, json, sys, warnings, shutil
from collections import defaultdict, Counter
from pathlib import Path
from itertools import product, combinations
from datetime import datetime
import numpy as np
import scipy, sklearn
from scipy.stats import rankdata
from scipy.io import loadmat
from sklearn.exceptions import ConvergenceWarning
from human_review import CODE,HERE,TZ,R1,read_json,save_json,rows,table,sha,check_bundle
from human_comparison import compare
from explore_review import ROOT,F0,F1,F3,F5,V,inputs,cores,overlap
from pilot_detection import row_sources
sys.path.insert(0,str(CODE/'analysis/phase3'))
from modeling import pipeline,confusion,metrics,validate_fold
from features3 import mask,STATS
warnings.simplefilter('error',ConvergenceWarning)
F4=CODE/'results/phase4_longitudinal/run_20261123_013001'
PRIOR=R1.parent/'run_20261226_001654'
SNAP=ROOT/'versions/v000053'
PLAN=HERE/'PREREGISTRO_R2_ABCD.md'
TASKS=['direction','opening_level','closing_level']
AB=['C234','rest']+['drop'+str(i) for i in range(1,9)]

def protect():
    verify,manifest=inputs()
    f5=read_json(F5/'provenance_manifest.json')['input_files']
    extra={F0/'02_sessions.csv':f5['0/02_sessions.csv'],F1/'eligibility.csv':f5['1/eligibility.csv'],
           F3/'predictions.csv':f5['3/predictions.csv'],F4/'longitudinal_pairs.csv':f5['4/longitudinal_pairs.csv'],
           SNAP/'state.json':'bff6a76795b46d09c6b5c02edeeb9bd96ebee338a0318e10fb2fab1adbe074d2'}
    for i in range(41,54):
        d=ROOT/f'versions/v{i:06}'
        extra[d/'sha256.json']=sha(d/'sha256.json')
        extra.update({d/k:v for k,v in read_json(d/'sha256.json').items()})
    for k in ['pilot_contrast.csv','provisional_cores.csv','pilot_channels.csv']:
        extra[PRIOR/k]=read_json(PRIOR/'provenance.json')['outputs'][k]
    for f in [PLAN,Path(__file__),HERE/'human_comparison.py',HERE/'human_review.py',CODE/'analysis/phase3/modeling.py',
              CODE/'analysis/phase3/features3.py',CODE/'analysis/phase3/evaluation_plan.json']:
        extra[f]=sha(f)
    manifest['inputs'].update({k.relative_to(CODE).as_posix():v for k,v in extra.items()})
    manifest['runtime']=dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__,sklearn=sklearn.__version__)
    def check():
        verify()
        for p,h in extra.items(): assert sha(p)==h,p.name
    return check,manifest

def recover(out):
    state=read_json(SNAP/'state.json')
    old=read_json(V/'state.json')['annotations']
    human=state['annotations']
    h={a['case']:a for a in human}
    assert len(h)==len(human)==27 and all(a in human for a in old)
    assert not state['closed'] and not state['adjudicated']
    sel={r['case']:r for r in rows(R1/'pilot_selection.csv')}
    views={r['code']:r for r in check_bundle(ROOT)['cases']}
    pairs=compare(human,sorted(h),rows(R1/'candidate_segments.csv'))
    table(out/'diagnostic_pairs.csv',[dict(x,preview_only=True) for x in pairs])
    support=[]; decisions=[]
    for r in rows(PRIOR/'pilot_contrast.csv'):
        k=r['case']; a=h[k]; lo=a['first_row']; hi=a['last_row']
        assert a['sources']==row_sources(views[k]['layout'],lo,hi)
        for j in ['central','agent','strict']: r[j]=json.loads(r[j])
        r.update(first=lo,last=hi,rows=int(r['rows']),status='CONFIRMED_INTERVAL' if a['status']=='HUMAN_CONFIRMED' else a['decision'])
        support.append(r)
        p=[u for u in pairs if u['case']==k]
        decisions.append(dict(case=k,stratum=r['stratum'],cohort=r['cohort'],changed_since_v40=a not in old,
               revision=a['version'],decision=a['decision'],status=a['status'],human_flags=a['flags'],exposed=a['exposed'],
               first=lo,last=hi,n=hi-lo+1,support_rows=overlap(lo,hi,r['central']),sources=a['sources'],
               closed=False,adjudicated=False,preview_flag=any(u['adjudicate'] for u in p),
               preview_outcomes=sorted({u['outcome'] for u in p}),anchor_end_rel_s=r['anchor_end_rel_s']))
    table(out/'human_snapshot.csv',decisions)
    table(out/'uncertain_intervals.csv',[r for r in decisions if r['decision']=='UNCERTAIN'])
    pieces=cores(support)
    key=lambda r:(r['file_id'],int(r['first']),int(r['last']))
    prior=set(map(key,rows(PRIOR/'provisional_cores.csv')))
    assert prior<=set(map(key,pieces))
    eligible={r['file_id']:r for r in rows(F1/'eligibility.csv')}
    windows={(r['file_id'],r['window']):r for r in rows(F3/'features.csv')}
    timing=rows(R1/'temporal_link_assessment.csv')
    paths={r['file_id']:r['source'] for r in rows(F0/'private/files.csv')}
    raw={}; labels=[]; unique=set()
    for i,r in enumerate(pieces):
        k=r['case']; f=r['file_id']; a=r['first']; b=r['last']; code=f'U{i+1:03}'
        ix=set(range(a,b+1))
        assert not {(f,j) for j in ix}&unique and len(ix)==r['n']
        unique.update((f,j) for j in ix)
        assert h[k]['status']=='HUMAN_CONFIRMED' and h[k]['first_row']<=a<=b<=h[k]['last_row']
        p=CODE/'data_acquisition'/paths[f]
        assert sha(p)==r['sha256']
        y=loadmat(p,variable_names=['trial'])['trial']['emg_raw'][0,0][a-1:b]
        v=views[k]; x=np.fromfile(ROOT/'blind'/(k+'.bin'),'<f8').reshape(-1,11)[a-v['first']:b-v['first']+1,:8]
        assert x.tobytes()==y.tobytes() and y.shape==(len(ix),8) and y.dtype==np.float64
        raw[code]=y
        r.update(segment_id=code,human_version=53,decision_revision=h[k]['version'],human_id=h[k]['interval_id'],
            subject=sel[k]['subject'],session=sel[k]['session'],sequence=sel[k]['sequence'],new_since_v40=key(r) not in prior,
            method='confirmed_intersection_R1_ACCEPT_localSD20',review='HUMAN_PARENT_ONLY',confidence='PROVISIONAL',
            label_verified=False,in_F3=(f,'move0') in windows,rail_rows=int(((y<=-1)|(y>=127/128)).any(1).sum()))
        for m in 'BC':
            s=eligible[f][m+'_rows_1based']
            r['rows_F1_'+m]=len(ix&set(mask(s)+1)) if s else 0
        for m in ('move0','move1','full'):
            w=windows.get((f,m))
            if w: assert int(w['last'])-int(w['first'])+1==int(w['n'])
            r['rows_F3_'+m]=len(ix&set(range(int(w['first']),int(w['last'])+1))) if w else 0
        ev,=[z for z in timing if z['kind']=='ANCHOR_REVIEW' and z['case']==k and z['decision']=='ACCEPT'
             and int(z['start'])<=a<=b<=int(z['end'])]
        assert ev['verified']=='False' and ev['independent_evidence']=='NONE_IDENTIFIED'
        labels.append(dict(segment_id=code,case=k,agent_parent=ev['item_id'],link=ev['link'],verified=False,
             evidence=ev['independent_evidence'],parent_in_event_window=ev['inside_logged_event_window'],
             alternative='PREPARE_OR_OTHER_ACTIVITY',assign_condition=False))
    np.savez_compressed(out/'unlabelled_segments.npz',**raw)
    with np.load(out/'unlabelled_segments.npz',allow_pickle=False) as archive:
        for name,y in raw.items(): assert archive[name].tobytes()==y.tobytes()
    table(out/'segments_manifest.csv',pieces); table(out/'label_evidence.csv',labels)
    summary=dict(snapshot=53,closed=0,adjudicated=0,preview_flags=sum(d['preview_flag'] for d in decisions),
        human=dict(Counter(a['decision'] for a in human)),support_confirmed=sum(d['support_rows']>0 and d['decision']=='ACCEPT' for d in decisions),
        segments=len(pieces),anchors=len(set(r['case'] for r in pieces)),unique_rows=len(unique),
        new_files=sorted({r['case'] for r in pieces if not r['in_F3']}),rows_outside_F3_files=sum(r['n'] for r in pieces if not r['in_F3']),
        overlap={m:sum(r[m] for r in pieces) for m in pieces[0] if m.startswith('rows_F')},
        links=dict(Counter(r['link'] for r in labels)),verified=0,supervised_added=0)
    save_json(out/'recovered_subset_summary.json',summary)
    return summary

def subset_metrics(rr,y,p,ix):
    pred=p[ix]; truth=y[ix]
    classes=np.unique(y)
    result=metrics(confusion(truth,pred,classes),len(classes)==4)
    assert result['supported_classes']==len(classes)
    out={k:result[k] for k in ('ba','ordinal_mae','macro_f1')}
    if len(classes)==4:
        blocks=defaultdict(list)
        for j,i in enumerate(ix): blocks[rr[i]['session'],rr[i]['block']].append(j)
        orders=[]
        for g in blocks.values():
            a=truth[g].astype(int); b=pred[g].astype(int)
            delta=(b[:,None]-b)[a[:,None]>a]
            if len(delta): orders.append(float(np.mean((delta>0)+.5*(delta==0))))
        out['order']=np.mean(orders)
    return out

def estimate(vals):
    v=np.array(vals,float)
    assert np.isfinite(v).all()
    ix=np.random.default_rng(7250).integers(len(v),size=(5000,len(v)))
    l,h=np.percentile(v[ix].mean(axis=1),[2.5,97.5])
    return dict(mean=v.mean(),lo=l,hi=h)

SIGNS={}
def pvalue(v):
    if len(v) not in SIGNS: SIGNS[len(v)]=np.array(list(product([-1.,1.],repeat=len(v))))
    return np.mean(abs(SIGNS[len(v)]@v)>=abs(sum(v))-1e-10)

def holm(records):
    ordered=sorted(records,key=lambda r:r['p'])
    mx=0
    for j,r in enumerate(ordered):
        mx=max(mx,min(1.,r['p']*(len(records)-j)))
        r['holm_p']=mx

def evaluate(out):
    trials=rows(F3/'trials.csv')
    wins={(r['file_id'],r['window']):r for r in rows(F3/'features.csv') if r['window']!='full'}
    assert len(trials)==len(set(t['file_id'] for t in trials))==1104 and len(wins)==3312
    assert all(int(w['n'])==100 and int(w['last'])-int(w['first'])==99 for w in wins.values())
    assert all(int(t['repetition']) in (int(t['block'])*2-1,int(t['block'])*2) for t in trials)
    pairs=rows(F4/'longitudinal_pairs.csv')
    principal=[v for v in pairs if v['cohort']=='principal']
    legacy=defaultdict(dict)
    with (F3/'predictions.csv').open(encoding='utf-8-sig') as stream:
        for r in csv.DictReader(stream):
            if r['model']=='logistic' and r['task'] in TASKS:
                key=(r['task'],r['scheme'],r['variant'])
                if r['scheme']=='TRIPLE': key+=(r['fold'],)
                assert r['file_id'] not in legacy[key]
                legacy[key][r['file_id']]=(r['true'],r['predicted'])
    scores=[]; details=[]; effects=[]; predictions=[]; folds={}; triple=[]
    for task in TASKS:
        rr=[r for r in trials if task=='direction' or task.startswith(r['direction'])]
        y=np.array([r['direction'] if task=='direction' else r['level'].zfill(3) for r in rr])
        ids=np.array([r['file_id'] for r in rr])
        sub=np.array([r['subject'] for r in rr]); cap=np.array([r['session'] for r in rr])
        block=np.array([int(r['block']) for r in rr]); rep=np.array([int(r['repetition']) for r in rr])
        all_ix=np.arange(len(rr)); b3=all_ix[block==3]
        after=all_ix[np.isin(cap,[r['later'] for r in principal])]
        assert len(after)==len(rr)*9//23
        def allowed(w):
            return np.array([len(json.loads(wins[i,w]['allowed']))==8 for i in ids])
        assert allowed('move0').all() and allowed('move1').all()
        matched=all_ix[allowed('prepare0')]
        def feats(w):
            return np.array([[float(wins[f,w][f'ch{c}_{s}'] or 'nan') for c in range(1,9) for s in STATS] for f in ids])
        p,m,n=map(feats,['prepare0','move0','move1'])
        assert np.isfinite(p[matched]).all() and np.isfinite(m).all() and np.isfinite(n).all()
        assert (m[:,::4]>0).all() and (n[:,::4]>0).all() and (p[matched,::4]>0).all()
        x=m[:,::4]; log=np.log(x)
        z=np.column_stack([log,np.log(n[:,::4])])
        delta=z.copy()
        delta[matched]-=np.tile(np.log(p[matched,::4]),(1,2))
        temporal={'P':p,'M0':m,'M1':n,'PM0':np.c_[p,m],'PM01':np.c_[p,m,n],
                  'M01':np.c_[m,n],'change':delta}
        space={'global':np.sqrt(np.mean(x*x,axis=1,keepdims=True)),'RMS':x,
               'norm':x/np.linalg.norm(x,axis=1,keepdims=True),'clr':log-log.mean(axis=1,keepdims=True),
               'log_pair':z}
        for k,channels in [('C234',[1,2,3]),('rest',[0,4,5,6,7])]+[('drop'+str(j+1),[a for a in range(8) if a!=j]) for j in range(8)]:
            space[k]=z[:,channels+[j+8 for j in channels]]
        registry={}
        def record(name,pred,ix,source='new'):
            assert name not in registry and len(ix)==len(set(ix)) and np.isin(pred[ix],np.unique(y)).all()
            by={}
            for s in sorted(set(sub[ix])):
                j=ix[sub[ix]==s]
                vals=subset_metrics(rr,y,pred,j)
                by[s]=vals
                details.append(dict(task=task,design=name,participant=s,n=len(j),**vals))
            registry[name]=(ix,by,pred)
            for key in by[s]:
                vals=[v[key] for v in by.values() if v[key] is not None]
                if vals: scores.append(dict(task=task,design=name,source=source,n=len(ix),people=len(by),metric=key,**estimate(vals)))
            if source=='new':
                predictions.extend(dict(task=task,design=name,file_id=ids[j],actual=y[j],predicted=pred[j]) for j in ix)
        def reuse(name,scheme='LOSO',variant='reference',ix=all_ix):
            src=legacy[task,scheme,variant]
            pred=np.full(len(y),'',dtype='<U10')
            for j in ix:
                truth,pred[j]=src[ids[j]]
                assert truth==y[j]
            record(name,pred,ix,'F3')
        def splits(mode,ix,k=None):
            if mode=='LOSO':
                for s in np.unique(sub[ix]): yield ix[sub[ix]!=s],ix[sub[ix]==s]
            elif mode=='BLOCK':
                for c in np.unique(cap[ix]):
                    pool=ix[cap[ix]==c]
                    for b in [1,2,3]: yield pool[block[pool]!=b],pool[block[pool]==b]
            elif mode=='CAL':
                for c in np.unique(cap):
                    yield all_ix[(cap==c)&(rep<=k)],all_ix[(cap==c)&(block==3)]
            elif mode=='PAST':
                for pair in principal:
                    yield all_ix[(cap==pair['earlier'])&(rep<=k)],all_ix[cap==pair['later']]
        def fit(name,X,mode='LOSO',ix=all_ix,k=None,stress=False):
            results=np.full((8 if stress else 1,len(rr)),'',dtype='<U10')
            key=task+'_'+mode+'_'+str(len(ix))+'_'+str(k)
            parts=[]
            for tr,te in splits(mode,ix,k):
                validate_fold(rr,tr,te,'BLOCK' if mode=='CAL' else mode)
                assert not np.any(results[:,te]!='') and set(y[tr])==set(np.unique(y))
                if k: assert len(tr)==k*(8 if task=='direction' else 4)
                parts.append(dict(train=ids[tr].tolist(),test=ids[te].tolist()))
                model=pipeline('logistic').fit(X[tr],y[tr])
                results[0,te]=model.predict(X[te])
                if stress:
                    for shift in range(1,8):
                        results[shift,te]=model.predict(np.roll(X[te].reshape(len(te),8,4),shift,axis=1).reshape(len(te),32))
            if key in folds: assert parts==folds[key]
            else: folds[key]=parts
            test=b3 if mode=='CAL' else after if mode=='PAST' else ix
            assert set(np.flatnonzero(results[0]!=''))==set(test)
            if stress:
                assert np.array_equal(results[0,test],registry['past6'][2][test])
                for shift in range(1,8):record('index_shift'+str(shift),results[shift],test)
            else: record(name,results[0],test)
        def diff(left,right,family='descriptive'):
            ia,a,_=registry[left]; ib,b,_=registry[right]
            assert np.array_equal(ia,ib) and a.keys()==b.keys()
            for key in next(iter(a.values())):
                if next(iter(a.values()))[key] is None:continue
                d=np.array([a[s][key]-b[s][key] for s in a])
                row=dict(task=task,left=left,right=right,metric=key,n=len(ia),people=len(a),positive=int((d>1e-10).sum()),
                         negative=int((d< -1e-10).sum()),**estimate(d))
                row['family']=family if key=='ba' else 'descriptive'
                if row['family']!='descriptive': row['p']=pvalue(d)
                effects.append(row)
        reuse('LOSO'); reuse('BLOCK','BLOCK'); diff('BLOCK','LOSO','primary')
        reuse('LOSO_later',ix=after); reuse('past6','TRANSFER',ix=after); diff('past6','LOSO_later')
        reuse('LOSO_B3',ix=b3)
        for k in range(1,5):
            if k==4:reuse('cal4','BLOCK',ix=b3)
            else:fit('cal'+str(k),m,'CAL',b3,k)
            diff('cal'+str(k),'LOSO_B3')
            if k>1:diff('cal'+str(k),'cal'+str(k-1))
        for k in range(1,6):
            fit('past'+str(k),m,'PAST',after,k)
            diff('past'+str(k),'LOSO_later')
        fit('shift',m,'PAST',after,6,True)
        for k in range(1,8):diff('index_shift'+str(k),'past6')
        for pair in pairs:
            if pair['cohort']=='principal':continue
            te=all_ix[cap==pair['later']]
            src=legacy[task,'TRIPLE','reference',pair['pair']]
            assert set(src)==set(ids[te])
            pred=y.copy()
            for j in te:pred[j]=src[ids[j]][1]
            triple.append(dict(task=task,pair=pair['pair'],**subset_metrics(rr,y,pred,te)))
        fit('BLOCK_M01',temporal['M01'],'BLOCK')
        fit('LOSO_M01',temporal['M01'])
        diff('BLOCK_M01','LOSO_M01');diff('BLOCK_M01','BLOCK')
        for mode,prefix in [('LOSO','B_'),('BLOCK','personal_')]:
            for key,X in temporal.items():
                name=prefix+key
                if mode=='LOSO' and key in ('P','M0'):
                    reuse(name,variant='prepare0' if key=='P' else 'move_prepare_matched',ix=matched)
                elif len(matched)==len(rr) and key in ('M0','M01'):
                    record(name,registry[mode+('_M01' if key=='M01' else '')][2],matched,'paired reuse')
                elif mode=='LOSO' and key=='M1' and len(matched)==len(rr):
                    reuse(name,variant='move_second500')
                else:fit(name,X,mode,matched)
            for left,right in [('PM01','P'),('PM0','P'),('PM01','PM0'),('M0','P'),('M1','M0'),('M1','P'),('M01','M0'),('change','M01')]:
                diff(prefix+left,prefix+right,'primary' if mode=='LOSO' and (left,right)==('PM01','P') else 'descriptive')
        for key,X in space.items():
            if key=='RMS': reuse(key,variant='rms_only')
            else:fit(key,X)
        for key in ['RMS','norm','clr','log_pair']:diff(key,'global','primary' if key=='clr' else 'descriptive')
        diff('clr','RMS');diff('norm','RMS')
        for key in AB:diff('log_pair',key,'ablation')
    for fam,n in [('primary',9),('ablation',30)]:
        group=[r for r in effects if r['family']==fam]
        assert len(group)==n
        holm(group)
    for name,values in [('metrics',scores),('participants',details),('effects',effects),('predictions',predictions),('additional_pairs',triple)]:
        table(out/(name+'.csv'),values)
    save_json(out/'folds.json',folds)
    return trials,wins,principal
