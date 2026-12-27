"""Read-only audit of the frozen EMG pilot. Never issue or infer a human decision."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.io import loadmat

from human_review import CODE, HERE, PRIORITY, R0, R1, check_bundle, read_json, require, rows, save_json, sha, table

F0=CODE/'results/phase0_audit/run_20261122_000655'


def independent_scores(x):
    """Recompute the R1 scores with direct convolution, independent of the rolling accumulator."""
    ok=(np.ptp(x,axis=0)>1/128) & (np.mean((x<=-1)|(x>=127/128),axis=0)<=.01)
    z=x[:,ok]-np.median(x[:,ok],axis=0)
    require(z.shape[1]>=3 and np.isfinite(z).all(),'Canales insuficientes')
    outputs=[]
    for width in (21,11):
        kernel=np.ones(width)
        support=np.convolve(np.ones(len(z)),kernel,'same')
        values=z*z if width==21 else abs(z)
        envelope=np.column_stack([np.convolve(v,kernel,'same')/support for v in values.T])
        if width==21:
            envelope=np.sqrt(envelope)
            outputs.append(np.median(envelope,axis=1))
        count=int(np.ceil(.3*len(z)))
        baseline=np.partition(envelope,count-1,axis=0)[:count]
        center=np.median(baseline,axis=0)
        scale=np.maximum(1/256,1.4826*np.median(abs(baseline-center),axis=0))
        outputs.append(np.median((envelope-center)/scale,axis=1))
    return np.column_stack(outputs)


def independent_intervals(scores,origin):
    detected=[]
    for method,column,low,gap,persistence in [('A',1,4,0,25),('B',2,2,10,30)]:
        s=scores[:,column]
        support=np.flatnonzero(s>=low)
        for block in np.split(support,np.flatnonzero(np.diff(support)>gap+1)+1):
            starts=block[s[block]>=4]
            if len(starts) and block[-1]-starts[0]+1>=persistence:
                detected.append((method,int(starts[0])+origin,int(block[-1])+origin))
    return sorted(detected)


def validate(root):
    bundle=check_bundle(root)
    reference=read_json(R1/'blind_freeze.json')
    review=read_json(R1/'review_freeze.json')
    for manifest in (reference,review):
        for name,digest in manifest['outputs'].items():
            require(sha(R1/name)==digest,'Sello R1 alterado: '+name)
    require(not PRIORITY or [c['code'] for c in bundle['cases'][:6]]==PRIORITY,'Prioridad incorrecta')
    require(len(bundle['cases'])==27 and {c['code'] for c in bundle['cases']}=={f'P{i:02}' for i in range(1,28)},'Anclas')
    require(sha(root/'blind/candidates.csv')==sha(R1/'candidate_segments.csv'),'Candidatos cambiados')
    proposals=rows(root/'blind/candidates.csv')
    annotations=rows(R1/'annotations.csv')
    require(all(a['status']=='AGENT_REVIEWED_PROVISIONAL' and a['human_status']=='PENDING'
                for a in annotations),'Estatus de anotaciones R1')
    layout_ref={v['case']:v['layout'] for v in read_json(R1/'case_context.json')}
    for name in ('spans.csv','boundaries.csv','records.csv'):
        require(sha(R0/name)==reference['code_and_sources'][str((R0/name).relative_to(CODE))],'Inventario R0 modificado')
    allowed={(v['left'],v['right']) for v in rows(R0/'boundaries.csv') if v['compatible']=='True'}
    sequences={v['file_id']:(v['subject'],v['session'],v['sequence']) for v in rows(R0/'spans.csv')}
    paths={r['file_id']:r['source'] for r in rows(F0/'private/files.csv')}
    raw_root=CODE/'data_acquisition'
    mats={}
    for fid,h in reference['original_mat_sha256'].items():
        path=(raw_root/paths[fid]).resolve()
        require(path.is_relative_to(raw_root) and sha(path)==h,'SHA inicial '+fid)
        mats[fid]=path
    checked=[]
    try:
        raw={}
        for f,path in mats.items():
            raw[f]=loadmat(path,variable_names=['trial'])['trial']['emg_raw'][0,0]
            require(hashlib.sha256(raw[f].tobytes()).hexdigest()==reference['raw_matrix_sha256'][f],'Matriz '+f)
        for c in bundle['cases']:
            code=c['code']
            layout=c['layout']
            require(layout==layout_ref[code] and len({sequences[v[0]] for v in layout})==1,code+' secuencia')
            for a,b in zip(layout,layout[1:]):
                require((a[0],b[0]) in allowed and a[2]+1==b[1],code+' salto R0')
            origin=c['first']
            n=c['anchor_rows']
            path=root/'blind'/(code+'.bin')
            require(sha(path)==c['sha256'],code+' vista')
            data=np.fromfile(path,dtype='<f8').reshape(-1,11)
            expected=np.vstack([raw[f][start-1:start+hi-lo] for f,lo,hi,start in layout])
            require(expected.tobytes()==data[:,:8].tobytes(),code+' filas RAW')
            scores=independent_scores(expected)
            require(np.allclose(scores,data[:,8:],rtol=1e-10,atol=1e-10),code+' envolventes')
            auto=[a for a in proposals if a['case']==code]
            observed=sorted((a['method'],int(a['start']),int(a['end'])) for a in auto)
            require(independent_intervals(scores,origin)==observed,code+' detectores')
            agent=[a for a in annotations if a['case']==code]
            require(bool(agent),code+' revisión vacía')
            for r in auto+agent:
                if not r['start']:
                    require(r['decision']=='NO_CANDIDATE',code+' caso vacío')
                    continue
                lo,hi=int(r['start']),int(r['end'])
                require(origin<=lo<=hi<=c['last'],code+' límites')
                require((lo<=n and hi>=1)==(r.get('anchor_overlap','True')=='True'),code+' contexto')
                pieces=json.loads(r['sources'])
                mapped=[(f,start+max(lo,a)-a,start+min(hi,b)-a) for f,a,b,start in layout if lo<=b and hi>=a]
                require(mapped==[(v['file_id'],v['first_row'],v['last_row']) for v in pieces],code+' procedencia')
                actual=np.vstack([raw[f][a-1:b] for f,a,b in mapped])
                require(actual.tobytes()==data[lo-origin:hi-origin+1,:8].tobytes(),code+' segmento')
            check=Counter(x['decision'] for x in agent)
            inside=[a for a in auto if a['anchor_overlap']=='True']
            checked.append(dict(case=code,anchor_rows=n,context_rows=len(data)-n,
                                A=sum(a['method']=='A' for a in inside),B=sum(a['method']=='B' for a in inside),
                                context_only=len(auto)-len(inside),provisional=check['ACCEPT'],uncertain=check['UNCERTAIN'],
                                no_candidate=check['NO_CANDIDATE'],max_score_error=float(abs(data[:,8:]-scores).max())))
    finally:
        for fid,path in mats.items():
            require(sha(path)==reference['original_mat_sha256'][fid],'SHA final '+fid)
    return checked,len(mats)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    args=parser.parse_args()
    checked,n=validate(args.root)
    target=args.root/'technical_check.csv'
    require(not target.exists(),'Ya hay una verificación publicada para esta ejecución.')
    table(target,checked)
    totals={k:sum(r[k] for r in checked) for k in ('anchor_rows','context_rows','A','B','context_only','provisional','uncertain','no_candidate')}
    save_json(args.root/'technical_check.json',dict(automated_only=True,anchors=len(checked),originals=n,
              totals=totals,max_score_error=max(r['max_score_error'] for r in checked),
              verifier_sha256=sha(Path(__file__)),checks_sha256=sha(target),bundle_sha256=sha(args.root/'bundle.json')))
    print(n,totals)
