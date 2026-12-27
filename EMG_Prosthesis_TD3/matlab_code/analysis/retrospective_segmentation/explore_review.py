"""Exploratory R1-H snapshot. No writes to the viewer, RAW, labels or prior runs."""
from collections import Counter,defaultdict
from itertools import combinations
from datetime import datetime
from pathlib import Path
import sys
import numpy as np
from scipy.stats import spearmanr
from human_review import CODE, HERE, R1, TZ, read_json, rows, save_json, sha, table, require, check_bundle
from pilot_detection import row_sources
sys.path.insert(0,str(CODE/'analysis/phase1'))
from quality import channel_metrics,repeat_rate,welch

ROOT=R1.parent/'run_20261217_231101'
V=ROOT/'versions/v000040'
F0=CODE/'results/phase0_audit/run_20261122_000655'
F1=CODE/'results/phase1_signal_quality/run_20261122_012435'
F3=CODE/'results/phase3_separability/run_20261122_161348'
F5=CODE/'results/phase5_scientific_synthesis/run_20261125_012500'
LEVELS=[25,50,75,100]
DIRECTIONS=['opening','closing']
CHANNELS=[f'C{i}' for i in range(1,9)]

def inputs():
    require(sha(V/'state.json')=='dd36d451b1cce1efaeed92393178f9aa67408df12c7a202b6fc4b0a9d1e4cfc6','Snapshot')
    files={}
    for i in range(1,41):
        p=ROOT/f'versions/v{i:06}'
        files[p/'sha256.json']=sha(p/'sha256.json')
        files.update({p/k:v for k,v in read_json(p/'sha256.json').items()})
    for k,v in read_json(R1/'provenance.json')['files'].items():
        if k in ['annotations.csv','pilot_selection.csv','candidate_segments.csv','temporal_link_assessment.csv','blind_freeze.json']:
            files[R1/k]=v
    f5=read_json(F5/'provenance_manifest.json')['input_files']
    for k in ['features.csv','trials.csv','metrics.csv']:
        files[F3/k]=f5['3/'+k]
    files[F1/'channel_metrics.csv']=f5['1/channel_metrics.csv']
    check=read_json(ROOT/'technical_check.json')
    files[ROOT/'bundle.json']=check['bundle_sha256']
    for c in check_bundle(ROOT)['cases']:
        files[ROOT/'blind'/(c['code']+'.bin')]=c['sha256']
    for p in [Path(__file__),HERE/'PREREGISTRO_R1_H_EXPLORATION.md',HERE/'pilot_detection.py',CODE/'analysis/phase1/policy.json',
              CODE/'analysis/phase1/quality.py',ROOT/'technical_check.json',R1/'provenance.json',F5/'provenance_manifest.json']:
        files[p]=sha(p)
    original=read_json(R1/'blind_freeze.json')['original_mat_sha256']
    paths={r['file_id']:r['source'] for r in rows(F0/'private/files.csv')}
    mat={k:(CODE/'data_acquisition'/paths[k]).resolve() for k in original}
    def verify():
        for f,h in files.items():
            require(sha(f)==h,str(f.name))
        for k,p in mat.items():
            require(p.is_relative_to(CODE/'data_acquisition') and sha(p)==original[k],k)
    return verify,dict(inputs={p.relative_to(CODE).as_posix():h for p,h in files.items()},mat=original)

def runs(mask,starts,width=20,length=3):
    bounds=np.flatnonzero(np.diff(np.r_[0,mask,0]))
    return [(int(starts[a]),int(starts[b-1]+width-1)) for a,b in bounds.reshape(-1,2) if b-a>=length]

def support(x,c):
    left=c['first']
    starts=np.arange(1+20*int(np.ceil((left-1)/20)),c['last']-18,20)
    windows=x[starts[:,None]-left+np.arange(20)]
    sd=windows.std(axis=1)
    floor=np.percentile(sd,20,axis=0)
    ok=(np.ptp(x,axis=0)>1)&(np.mean((x<=-128)|(x>=127),axis=0)<=.01)
    flags={f:(sd>=np.maximum(f*floor,floor+1))&ok for f in [1.6,2.,2.4]}
    spans={f:[(a,b) for a,b in runs(m.sum(axis=1)>=3,starts) if a<=c['anchor_rows'] and b>=1] for f,m in flags.items()}
    return starts,sd,floor,flags,spans

def overlap(a,b,spans):
    return sum(max(0,min(b,y)-max(a,x)+1) for x,y in spans)

def pilot():
    state=read_json(V/'state.json')
    people=state['annotations']
    require(len({r['case'] for r in people})==len(people)==19 and not state['closed'],'snapshot schema')
    human={h['case']:h for h in people}
    pilot_rows=[]; channel_rows=[]; windows=[]; evidence=[]; plot=[]
    proposals=rows(R1/'candidate_segments.csv')
    provisional=rows(R1/'annotations.csv')
    for c in sorted(check_bundle(ROOT)['cases'],key=lambda r:r['code']):
        code=c['code']
        n=c['anchor_rows']
        origin=c['first']
        x=np.fromfile(ROOT/'blind'/(code+'.bin'),dtype='<f8').reshape(-1,11)[:,:8]*128
        assert len(x)==c['last']-origin+1 and np.array_equal(x,np.round(x))
        y=x[1-origin:1-origin+n]
        metrics=channel_metrics(y/128,{'flat_range':1/128})
        psd=welch(y,np.arange(n)/200,read_json(CODE/'analysis/phase1/policy.json'))
        assert psd.shape==(8,65)
        starts,sd,floor,flags,spans=support(x,c)
        active=spans[2.]
        inside=(starts>=1)&(starts+19<=n)
        med=np.median(sd[inside],axis=0)
        rms=np.array([r['rms']*128 for r in metrics])
        h=human.get(code)
        status=('CONFIRMED_INTERVAL' if h['status']=='HUMAN_CONFIRMED' else h['decision']) if h else 'PENDING'
        for j,r in enumerate(metrics):
            f=flags[2.][inside,j]
            channel_rows.append(dict(case=code,channel=j+1,rms_counts=rms[j],flat=r['flat'],clip_fraction=r['clip_fraction'],
                peak_hz=psd[j].argmax()*200/128,peak_power_share=psd[j].max()/psd[j].sum(),
                peak_row=int(np.argmax(abs(y[:,j])))+1,early_sd=y[:480,j].std(),late_sd=y[540:1000,j].std(),
                energy501_550=np.sum(y[500:550,j]**2)/np.sum(y[:,j]**2),
                identical_steps=r['identical_steps'],reference_p20=floor[j],median_sd=med[j],peak_sd=sd[inside,j].max(),
                active_bins=int(f.sum()),bins=len(f),sustained=bool(runs(f,starts[inside]))))
        for i,t in enumerate(starts):
            windows.append(dict(case=code,first=int(t),last=int(t+19),above=int(flags[2.][i].sum()),**dict(zip(CHANNELS,sd[i]))))
        agent=[(int(a['start']),int(a['end'])) for a in provisional if a['case']==code and a['decision']=='ACCEPT']
        r=dict(case=code,status=status,rows=n,zero_rows=int(np.all(y==0,axis=1).sum()),repeated=repeat_rate(y),
               simultaneous_high=(np.where((abs(y)>=100).sum(1)>=4)[0]+1).tolist(),
               simultaneous_rail=(np.where(((y==127)|(y==-128)).all(1))[0]+1).tolist(),
               flat_bins=int((np.ptp(x[starts[inside,None]-origin+np.arange(20)],axis=1)<=1).all(axis=1).sum()),
               min_max_sd=sd[inside].max(axis=1).min(),top2=list(map(int,np.argsort(-rms)[:2]+1)),
               ratio23_678=rms[1:3].mean()/rms[5:].mean(),loose=spans[1.6],central=active,strict=spans[2.4],
               agent=agent,active_rows=overlap(1,n,active))
        if h:
            a,b=h['first_row'],h['last_row']
            assert h['sources']==row_sources(c['layout'],a,b)
            r.update(first=a,last=b,context_rows=b-a+1-overlap(1,n,[(a,b)]),exposed=h['exposed'],
                     support_fraction=overlap(a,b,active)/(b-a+1),support_rows=overlap(a,b,active),
                     agent_fraction=overlap(a,b,agent)/(b-a+1))
            for m in 'AB':
                pairs=[(int(p['start']),int(p['end'])) for p in proposals if p['case']==code and p['method']==m and p['anchor_overlap']=='True']
                assert all(q[1]<v[0] for q,v in zip(sorted(pairs),sorted(pairs)[1:]))
                k=overlap(a,b,pairs)
                r['coverage_'+m]=k/(b-a+1)
                r['iou_union_'+m]=k/(b-a+1+sum(j-i+1 for i,j in pairs)-k)
        for a,b in active:
            evidence.append(dict(case=code,first=a,last=b,sources=row_sources(c['layout'],a,b),
                status='EXPLORATORY_SUPPORT_ONLY',inside_rows=overlap(1,n,[(a,b)]),
                inside_human=overlap(a,b,[(h['first_row'],h['last_row'])]) if h else ''))
        pilot_rows.append(r)
        plot.append((code,n,starts,sd,floor,active,h))
    # Attach clock and selection strata only after the signal analysis.
    times={a['case']:a for a in rows(R1/'temporal_link_assessment.csv') if a['kind']=='ANCHOR_REVIEW'}
    select={a['case']:a for a in rows(R1/'pilot_selection.csv')}
    for r in pilot_rows:
        k=r['case']
        r.update(stratum=select[k]['stratum'],cohort=select[k]['cohort'],file_id=select[k]['file_id'],anchor_end_rel_s=times[k]['anchor_last_rel_s'])
    return pilot_rows,channel_rows,windows,evidence,plot

def repeatability(d):
    """Block x contrast x feature. One for identical contrasts; zero for orthogonal."""
    energy=np.mean(np.sum(d*d,axis=(1,2)))
    return np.mean([np.sum(d[i]*d[j]) for i,j in combinations(range(3),2)])/energy if energy>0 else np.nan

def block_scores(x):
    # block, direction, level, repeat, channel
    log=np.log(x).mean(axis=3)
    out={}
    for name,z in [('global',log.mean(-1,keepdims=True)),('shape',log-log.mean(-1,keepdims=True)),
                   ('all',log),('C23',log[...,1:3]),('C678',log[...,5:]),
                   *[(ch,log[...,i:i+1]) for i,ch in enumerate(CHANNELS)]]:
        out[name+'_direction']=repeatability(z[:,0]-z[:,1])
        for idx,di in enumerate(DIRECTIONS):
            delta=np.stack([z[:,idx,j]-z[:,idx,i] for i,j in combinations(range(4),2)],axis=1)
            out[name+'_'+di]=repeatability(delta)
    return out

def describe(x):
    out=block_scores(x)
    out['group_direction_diff']=out['C678_direction']-out['C23_direction']
    med=np.median(x,axis=-1)
    for i,d in enumerate(DIRECTIONS):
        a=med[:,i]
        m=np.median(a,axis=(0,2))
        out[d+'_rho']=spearmanr(np.repeat(LEVELS,2).tolist()*3,a.ravel()).statistic
        out[d+'_rho_no25']=spearmanr(np.repeat(LEVELS[1:],2).tolist()*3,a[:,1:].ravel()).statistic
        out[d+'_adjacent_order']=np.mean((a[:,1:,:,None]>a[:,:-1,None,:])+0.5*(a[:,1:,:,None]==a[:,:-1,None,:]))
        diff=np.diff(np.log(x[:,i]).mean(axis=2),axis=1)
        out[d+'_shape_adjacent']=repeatability(diff-diff.mean(axis=-1,keepdims=True))
        out[d+'_increasing']=int(np.all(np.diff(m)>0))
        out[d+'_decreasing']=int(np.all(np.diff(m)<0))
        out[d+'_log_ratio']=np.log(m[-1]/m[0])
        for k,v in zip(LEVELS,m):
            out[d+'_'+str(k)]=v
        # Physical units are SDK counts. Compare typical relative spread to level differences.
        out[d+'_within_mad']=np.median(abs(np.log(a/m[None,:,None])))
        out[d+'_between_span']=np.log(m.max()/m.min())
    flat=x.reshape(-1,8)
    for ch,v in zip(CHANNELS,np.median(flat,axis=0)):
        out[ch+'_rms']=v
    out['ratio23_678']=np.median(flat[:,1:3].mean(axis=1)/flat[:,5:].mean(axis=1))
    return out

def historical():
    trials=rows(F3/'trials.csv')
    sessions=sorted(set(t['session'] for t in trials))
    assert len(trials)==len({t['file_id'] for t in trials})==1104 and len(sessions)==23
    feat={(r['window'],r['file_id']):r for r in rows(F3/'features.csv') if r['window']!='full'}
    assert len(feat)==3312
    captured=[]; paired=[]; stats=[]; by_subject=[]
    for s in sessions:
        tt=[t for t in trials if t['session']==s]
        assert len(set(t['subject'] for t in tt))==1
        complete=True
        for win in ['move0','move1','prepare0']:
            x=np.full((3,2,4,2,8),np.nan)
            for r in tt:
                f=feat[win,r['file_id']]
                assert int(f['n'])==100 and int(f['last'])-int(f['first'])==99
                if f['allowed']!='[1, 2, 3, 4, 5, 6, 7, 8]':
                    assert win=='prepare0'
                    complete=False
                    continue
                key=(int(r['block'])-1,DIRECTIONS.index(r['direction']),LEVELS.index(int(r['level'])),(int(r['repetition'])-1)%2)
                assert np.isnan(x[key]).all()
                x[key]=[128*float(f[f'ch{i}_rms']) for i in range(1,9)]
            if not complete: continue
            assert np.isfinite(x).all() and x.min()>0
            captured.append(dict(window=win,subject=tt[0]['subject'],session=s,**describe(x)))
        if complete: paired.append(s)
    for win in ['move0','move1','prepare0','move0_paired']:
        group=[r for r in captured if r['window']==win or (win=='move0_paired' and r['window']=='move0' and r['session'] in paired)]
        persons=sorted(set(r['subject'] for r in group))
        indices=np.random.default_rng(7250).integers(0,len(persons),(2000,len(persons)))
        subj=[dict(window=win,subject=p) for p in persons]
        for key in list(group[0])[3:]:
            vals=np.array([np.mean([t[key] for t in group if t['subject']==p]) for p in persons])
            for target,v in zip(subj,vals): target[key]=v
            lo,hi=np.percentile(vals[indices].mean(axis=1),[2.5,97.5])
            stats.append(dict(window=win,metric=key,sessions=len(group),people=len(persons),mean=vals.mean(),lo=lo,hi=hi,
                         positive_people=int((vals>0).sum()),positive_sessions=sum(int(t[key]>0) for t in group)))
        by_subject.extend(subj)
    qc=rows(F1/'channel_metrics.csv')
    ids={r['file_id'] for r in trials}
    qc=[r for r in qc if r['file_id'] in ids]
    assert len(qc)==len(set((r['file_id'],r['channel']) for r in qc))==1104*8
    quality=[]
    for j in range(1,9):
        a=[r for r in qc if int(r['channel'])==j]
        quality.append(dict(channel=j,full_files=len(a),flat=sum(r['flat']=='True' for r in a),
                           clipping_any=sum(float(r['clip_fraction'])>0 for r in a),
                           clipping_gt_1pct=sum(float(r['clip_fraction'])>.01 for r in a)))
    return captured,by_subject,stats,quality

def cores(pilot_rows):
    # Post hoc conservative overlap for inspection only. Never close or relabel an interval.
    out=[]
    selection={r['case']:r for r in rows(R1/'pilot_selection.csv')}
    for r in pilot_rows:
        if r['status']!='CONFIRMED_INTERVAL': continue
        for a,b in r['agent']:
            for l,u in r['central']:
                first=max(1,r['first'],l,a)
                last=min(r['rows'],r['last'],b,u)
                if last-first+1<60: continue
                source=selection[r['case']]
                out.append(dict(case=r['case'],status='PROVISIONAL_OVERLAP_ONLY',human_version=40,
                    file_id=r['file_id'],sha256=source['sha256'],first=first,last=last,n=last-first+1,
                    strict_rows=overlap(first,last,r['strict']),cohort=r['cohort'],stratum=r['stratum']))
    return out

def figures(out,plot,stats,subjects):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.lines import Line2D
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,
                         'axes.spines.right':False,'axes.edgecolor':'#9aaebe','text.color':'#163348'})
    with PdfPages(out/'review_evidence.pdf') as pdf:
        for pending in (False,True):
            data=[z for z in plot if (z[-1] is None)==pending]
            for start in range(0,len(data),4):
                fig,axes=plt.subplots(4,1,figsize=(11.7,10.5))
                fig.subplots_adjust(top=.88,bottom=.09,left=.07,right=.90,hspace=.65)
                fig.text(.055,.952,'R1-H    /    '+('Pendientes · consultar después de la lectura' if pending else 'Contraste de las anotaciones'),weight='bold',fontsize=17)
                fig.text(.055,.922,'Variabilidad por canal en 100 ms, relativa a su propio P20. Gris fuera del ancla. Índice 1 = inicio del archivo.')
                for ax,(code,n,t,sd,floor,spans,h) in zip(axes,data[start:start+4]):
                    scale=np.log2(sd.clip(.01)/floor.clip(.01))
                    im=ax.imshow(scale.T,extent=(t[0]-.5,t[-1]+19.5,8.5,.5),aspect='auto',vmin=0,vmax=4,cmap='viridis',interpolation='nearest')
                    ax.set_yticks(range(1,9),CHANNELS,fontsize=8)
                    ax.set_ylim(8.5,-.85)
                    for a,b in [(t[0]-.5,.5),(n+.5,t[-1]+19.5)]:
                        if a<b: ax.axvspan(a,b,color='white',alpha=.5)
                    ax.axvline(.5,color='black',lw=.8)
                    ax.axvline(n+.5,color='black',lw=.8)
                    for a,b in spans: ax.plot([a,b],[.19,.19],color='#008582',lw=4,solid_capstyle='butt')
                    title=code
                    if h:
                        title+='   ·   '+dict(ACCEPT='Confirmado',REJECT='Rechazado',UNCERTAIN='Incierto')[h['decision']]+f"   {h['first_row']}–{h['last_row']}"
                        ax.plot([h['first_row'],h['last_row']],[-.48,-.48],color='#d25a26',lw=4,solid_capstyle='butt')
                    ax.set_title(title,loc='left',fontsize=11,weight='bold')
                for ax in axes[len(data[start:start+4]):]: ax.axis('off')
                cb=fig.colorbar(im,cax=fig.add_axes([.925,.25,.014,.46]),ticks=[0,1,2,3,4])
                cb.ax.set_yticklabels(['≤1×','2×','4×','8×','≥16×'])
                fig.text(.07,.036,'Naranja = intervalo humano, incluso si se rechazó.   Verde = contraste sostenido.   El color no compara amplitud absoluta entre canales.')
                pdf.savefig(fig); plt.close(fig)
    fig,axes=plt.subplots(2,2,figsize=(12,8))
    fig.subplots_adjust(left=.08,right=.96,top=.855,bottom=.12,hspace=.48,wspace=.25)
    fig.text(.06,.945,'Myo V1    /    Amplitud y repetición entre bloques',fontsize=19,weight='bold')
    fig.text(.06,.9,'1.104 movimientos históricos   ·   23 capturas   ·   12 personas   ·   Ventanas nominales de 500 ms')
    idx={(a['window'],a['metric']):a for a in stats}
    for ax,(di,label) in zip(axes[0],[('opening','Apertura'),('closing','Cierre')]):
        for sub in subjects:
            if sub['window']=='move0':
                ax.plot(LEVELS,[sub[di+'_'+str(k)] for k in LEVELS],color='#bdccd6',lw=1)
        for window,color,marker in [('move0','#00756e','o'),('move1','#ce5322','s')]:
            ax.plot(LEVELS,[idx[window,di+'_'+str(k)]['mean'] for k in LEVELS],color=color,marker=marker,lw=2.5)
        ax.set_title(label+' · RMS por nivel instruido',loc='left',weight='bold')
        ax.set_xticks(LEVELS,[str(v)+' %' for v in LEVELS]); ax.set_ylabel('RMS (cuentas SDK)'); ax.set_ylim(bottom=0)
    a,b=axes[1]
    a.bar(CHANNELS,[idx['move0',c+'_rms']['mean'] for c in CHANNELS],color='#00756e')
    a.set_title('Amplitud típica por canal · 0–500 ms',loc='left',weight='bold'); a.set_ylabel('RMS (cuentas SDK)')
    for w,dx,color in [('move0',-.1,'#00756e'),('move1',.1,'#ce5322')]:
        for i,task in enumerate(['direction','opening','closing']):
            v=idx[w,'shape_'+task]
            b.plot([i+dx]*2,[v['lo'],v['hi']],color=color,lw=2)
            b.scatter(i+dx,v['mean'],color=color,s=42)
    b.axhline(0,color='#99aabb',lw=.8)
    b.set_xlim(-.55,2.55); b.set_xticks(range(3),['Dirección','Nivel apertura','Nivel cierre'])
    b.set_title('Repetibilidad del perfil espacial',loc='left',weight='bold')
    b.set_ylabel('Concordancia entre bloques')
    fig.legend([Line2D([],[],color=c,lw=3) for c in ['#bdccd6','#00756e','#ce5322']],
               ['Personas, 0–500 ms','Media, 0–500 ms','Media, 500–1.000 ms'],loc='lower center',bbox_to_anchor=(.5,.036),frameon=False,ncol=3)
    fig.text(.08,.017,'Barras verticales = percentiles bootstrap por persona. La concordancia describe contrastes repetidos. La apertura física no se midió.',fontsize=9)
    fig.savefig(out/'historical_patterns.png',dpi=150); plt.close(fig)

def main():
    verify,manifest=inputs()
    verify()
    out=R1.parent/datetime.now(TZ).strftime('run_%Y%m%d_%H%M%S')
    out.mkdir()
    print(out.name)
    try:
        pilot_rows,channels,windows,evidence,plot=pilot()
        core=cores(pilot_rows)
        selected={(a['file_id'],i) for a in core for i in range(a['first'],a['last']+1)}
        assert len(selected)==sum(r['n'] for r in core)
        captured,subjects,stats,quality=historical()
        ids={r['file_id'] for r in rows(F3/'trials.csv')}
        assert len({r['case'] for r in pilot_rows})==27
        for name,t in [('pilot_contrast',pilot_rows),('pilot_channels',channels),('local_windows',windows),
                       ('contrast_spans',evidence),('provisional_cores',core),('session_metrics',captured),
                       ('participant_metrics',subjects),('historical_summary',stats),('file_quality',quality)]:
            table(out/(name+'.csv'),t)
        figures(out,plot,stats,subjects)
        save_json(out/'summary.json',dict(review_version=40,closed=0,decisions=dict(Counter(r['status'] for r in pilot_rows)),
            with_support={k:sum(bool(a[k]) for a in pilot_rows) for k in ['loose','central','strict']},
            overlap_anchors=len({a['case'] for a in core}),unique_overlap_rows=len(selected),
            overlap_already_F3=len({a['case'] for a in core if a['file_id'] in ids}),
            historical_anchors=[a['case'] for a in pilot_rows if a['file_id'] in ids],new_verified_labels=0))
    finally:
        verify()
    manifest.update(input_check='SHA256 before and after',outputs={f.name:sha(f) for f in out.iterdir() if f.is_file()})
    save_json(out/'provenance.json',manifest)

if __name__=='__main__':
    main()
