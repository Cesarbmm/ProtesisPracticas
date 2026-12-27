"""Myo V1. Placement diagnostics, temporal dynamics and supplementary sensitivity checks."""
from run_recovery_experiments import (CODE,F3,F4,F0,rows,table,estimate,pipeline,subset_metrics,validate_fold,STATS)
from itertools import combinations
from collections import Counter
import numpy as np
from scipy.stats import rankdata
import json

def norm(v):return v/np.linalg.norm(v)
def similarity(a,b):
    return dict(rank_r=np.corrcoef(rankdata(a),rankdata(b))[0,1],cosine=norm(a)@norm(b),
                same_max=int(np.argmax(a)==np.argmax(b)),top3_common=len(set(np.argsort(a)[-3:])&set(np.argsort(b)[-3:])),
                rank_change=np.mean(abs(rankdata(a)-rankdata(b))))

def spatial(out):
    trials=rows(F3/'trials.csv')
    wins={(r['file_id'],r['window']):r for r in rows(F3/'features.csv') if r['window']!='full'}
    meta={r['session']:r for r in rows(F0/'02_sessions.csv')}
    matched=np.array([len(json.loads(wins[t['file_id'],'prepare0']['allowed']))==8 for t in trials])
    ids=np.array([r['file_id'] for r in trials])
    subject=np.array([r['subject'] for r in trials])
    session=np.array([r['session'] for r in trials])
    block=np.array([int(r['block']) for r in trials])
    captures=sorted(set(session))
    pp=sorted(set(subject))
    persons={c:subject[session==c][0] for c in captures}
    def extract(w):
        return np.array([[float(wins[f,w][f'ch{i}_{k}'] or 'nan') for i in range(1,9) for k in STATS] for f in ids])
    p,m,n=[extract(w) for w in ['prepare0','move0','move1']]
    x=m[:,::4]
    profiles={}; desc=[]; pairs=[]; dyn=[]; redund=[]
    for c in captures:
        sel=session==c
        profiles[c]=np.median(x[sel],axis=0)
        separate=[np.median(x[sel&(block==k)],axis=0) for k in [1,2,3]]
        for j,v in enumerate([profiles[c]]+separate):
            desc.append(dict(subject=persons[c],session=c,placement=meta[c]['placement'],arm=meta[c]['arm'],block=j,
                     dominant=int(v.argmax()+1),ranking=(np.argsort(-v)+1).tolist(),**dict(zip([f'C{i}' for i in range(1,9)],norm(v)))))
        for a,b in combinations(range(3),2):
            pairs.append(dict(subject=persons[c],earlier=c,later=c,pair_type='within',blocks=[a+1,b+1],**similarity(separate[a],separate[b])))
        cr=np.corrcoef(rankdata(x[sel],axis=0).T)
        for i,j in combinations(range(8),2):
            redund.append(dict(subject=persons[c],session=c,a=i+1,b=j+1,spearman=cr[i,j]))
        for di in ['opening','closing']:
            q=sel&matched&np.array([r['direction']==di for r in trials])
            rms=[v[q,::4]*128 for v in [p,m,n]]
            row=dict(subject=persons[c],session=c,direction=di,trials=int(q.sum()))
            for key,v in zip(['P','M0','M1'],rms):
                row[key+'_amplitude']=np.median(np.median(v,axis=1))
                for j,a in enumerate(norm(np.median(v,axis=0))):row[key+'_C'+str(j+1)]=a
            for tag,i,j in [('P_M0',0,1),('P_M1',0,2),('M0_M1',1,2)]:
                row[tag+'_cosine']=np.median([norm(a)@norm(b) for a,b in zip(rms[i],rms[j])])
            dyn.append(row)
    principal=[]
    for pair in rows(F4/'longitudinal_pairs.csv'):
        a,b=pair['earlier'],pair['later']
        if pair['cohort']=='principal':principal.append(pair['subject'])
        pairs.append(dict(subject=persons[a],earlier=a,later=b,days=float(pair['elapsed_days']),
                          pair_type=pair['cohort'],**similarity(profiles[a],profiles[b])))
    for a in captures:
        for b in captures:
            if persons[a]!=persons[b]:
                pairs.append(dict(subject=persons[a],earlier=a,later=b,pair_type='other',other=persons[b],
                                  **similarity(profiles[a],profiles[b])))
    aggregates=[]
    for key in similarity(profiles[captures[0]],profiles[captures[1]]):
        groups={}
        for kind in ['within','principal','other']:
            values=[]
            for person in principal:
                cells=[a for a in pairs if a['subject']==person and a['pair_type']==kind]
                if kind=='other':
                    peers=[np.mean([a[key] for a in cells if a['other']==p2]) for p2 in pp if p2!=person]
                    values.append(np.mean(peers))
                else:values.append(np.mean([a[key] for a in cells]))
            groups[kind]=np.array(values)
        groups['paired_minus_other']=groups['principal']-groups['other']
        for k,v in groups.items():aggregates.append(dict(metric=key,comparison=k,people=len(v),**estimate(v)))
    for di in ['opening','closing']:
        for key in list(dyn[0])[4:]:
            v=[np.mean([r[key] for r in dyn if r['subject']==s and r['direction']==di]) for s in pp]
            aggregates.append(dict(metric=key,comparison=di,people=len(v),**estimate(v)))
    table(out/'spatial_profiles.csv',desc);table(out/'profile_pairs.csv',pairs)
    table(out/'channel_redundancy.csv',redund);table(out/'dynamics.csv',dyn)
    table(out/'spatial_summary.csv',aggregates)
    # Post hoc control: keep only 50/75/100% to avoid the edge of the shortest movement.
    robust=[];preds=[]
    y=np.array([r['level'].zfill(3) for r in trials])
    for di in ['opening','closing']:
        ix=np.flatnonzero(matched&(y!='025')&np.array([r['direction']==di for r in trials]))
        for mode in ['LOSO','BLOCK']:
            groups=[(ix[subject[ix]!=s],ix[subject[ix]==s]) for s in pp] if mode=='LOSO' else [
                    (ix[(session[ix]==c)&(block[ix]!=b)],ix[(session[ix]==c)&(block[ix]==b)]) for c in captures for b in [1,2,3]]
            for name,X in [('P',p),('M1',n),('PM01',np.c_[p,m,n])]:
                pred=np.full(len(y),'',dtype='<U3')
                for tr,te in groups:
                    validate_fold(trials,tr,te,mode)
                    assert (pred[te]=='').all() and len(np.unique(y[tr]))==3
                    pred[te]=pipeline('logistic').fit(X[tr],y[tr]).predict(X[te])
                assert np.array_equal(np.flatnonzero(pred!=''),ix)
                for j in ix:preds.append(dict(task=di,scheme=mode,design=name,file_id=ids[j],actual=y[j],predicted=pred[j]))
                for s in pp:
                    ii=ix[subject[ix]==s]
                    assert len(np.unique(y[ii]))==3
                    ba=np.mean([np.mean(pred[j]==y[j]) for j in (ii[y[ii]==lev] for lev in ('050','075','100'))])
                    robust.append(dict(task=di,scheme=mode,design=name,subject=s,n=len(ii),ba=ba))
    table(out/'sensitivity_no25.csv',robust);table(out/'no25_predictions.csv',preds)
