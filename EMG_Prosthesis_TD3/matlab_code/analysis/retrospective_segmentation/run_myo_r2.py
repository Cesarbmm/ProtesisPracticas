"""Run from this directory with MyoPhase3 Python, without -O. Never update the human viewer."""
from run_recovery_experiments import *
from spatial_followup import spatial
from recovery_graphics import graphics
from sklearn.metrics import balanced_accuracy_score

def secondary(out):
    extra=[]
    part=rows(out/'participants.csv')
    for task in TASKS:
        by={(v['participant'],v['design']):v for v in part if v['task']==task}
        for a,b in [('personal_M1','B_M1'),('personal_M0','B_M0'),('personal_M01','B_M01'),
                    ('personal_PM01','B_PM01'),('B_change','B_P'),('personal_M1','personal_P')]:
            for m in ['ba','ordinal_mae','order']:
                if task=='direction' and m!='ba': continue
                v=[float(by[s,a][m])-float(by[s,b][m]) for s in sorted({s for s,k in by})]
                extra.append(dict(task=task,comparison=a+' minus '+b,metric=m,people=len(v),**estimate(v)))
    sens=rows(out/'sensitivity_no25.csv')
    for task in ['opening','closing']:
        for mode in ['LOSO','BLOCK']:
            a={(r['subject'],r['design']):float(r['ba']) for r in sens if r['scheme']==mode and r['task']==task}
            for name in ['P','M1','PM01','PM01-P']:
                v=[a[s,name] if name!='PM01-P' else a[s,'PM01']-a[s,'P'] for s in sorted({s for s,k in a})]
                extra.append(dict(task=task,comparison='no25_'+mode+'_'+name,metric='ba',people=len(v),**estimate(v)))
    table(out/'supplementary.csv',extra)

def validate(out):
    assert __debug__
    check,manifest=protect()
    check()
    assert sha(out/PLAN.name)==sha(PLAN)
    h=rows(out/'human_snapshot.csv')
    assert len(h)==27 and sum(v['changed_since_v40']=='True' for v in h)==8
    assert all(v['closed']=='False' and v['adjudicated']=='False' for v in h)
    ann={r['case']:r for r in read_json(SNAP/'state.json')['annotations']}
    paths={r['file_id']:r['source'] for r in rows(F0/'private/files.csv')}
    occupied=set()
    records=rows(out/'segments_manifest.csv')
    with np.load(out/'unlabelled_segments.npz',allow_pickle=False) as data:
        assert len(data.files)==len(records)
        for r in records:
            a=ann[r['case']];f=r['file_id']
            assert a['status']=='HUMAN_CONFIRMED' and r['label_verified']=='False'
            i,j=int(r['first']),int(r['last'])
            assert i>=max(a['first_row'],1) and j<=a['last_row'] and j-i+1==int(r['n'])>=60
            p=CODE/'data_acquisition'/paths[f]
            y=loadmat(p,variable_names=['trial'])['trial']['emg_raw'][0,0][i-1:j]
            assert sha(p)==r['sha256'] and data[r['segment_id']].tobytes()==y.tobytes()
            for k in range(i,j+1):
                assert (f,k) not in occupied
                occupied.add((f,k))
    assert len(occupied)==read_json(out/'recovered_subset_summary.json')['unique_rows']
    trials={r['file_id']:r for r in rows(F3/'trials.csv')}
    assert len(trials)==1104
    by=defaultdict(list)
    for f,r in trials.items(): by[r['session'],r['condition']].append((int(r['trial']),int(r['repetition'])))
    assert len(by)==184 and all([k for i,k in sorted(z)]==list(range(1,7)) for z in by.values())
    fold_count=0
    for k,splits in read_json(out/'folds.json').items():
        task,mode,size,rep=k.rsplit('_',3)
        used=set()
        for part in splits:
            fold_count+=1
            tr=set(part['train']);te=set(part['test'])
            assert not tr&te and not used&te
            used.update(te)
            def levels(ix,key): return {trials[i][key] for i in ix}
            if mode=='LOSO':assert not levels(tr,'subject')&levels(te,'subject')
            if mode in ('BLOCK','CAL'):
                assert not levels(tr,'block')&levels(te,'block') and levels(tr,'session')==levels(te,'session')
            if mode=='PAST':
                assert levels(te,'subject')==levels(tr,'subject') and not levels(tr,'session')&levels(te,'session')
                assert any(levels(tr,'session')=={x['earlier']} and levels(te,'session')=={x['later']} for x in rows(F4/'longitudinal_pairs.csv'))
            if mode in ('CAL','PAST'):
                assert set(Counter(trials[f]['condition'] for f in tr).values())=={int(rep)}
        assert len(used)==int(size)
    truth=defaultdict(dict)
    for r in rows(out/'predictions.csv'):
        f=r['file_id']; t=trials[f];task=r['task']
        assert r['actual']==(t['direction'] if task=='direction' else t['level'].zfill(3))
        dest=truth[task,r['design'],t['subject']]
        assert f not in dest
        dest[f]=(r['actual'],r['predicted'])
    lookup={(r['task'],r['design'],r['participant']):r for r in rows(out/'participants.csv')}
    for key,z in truth.items():
        y,p=zip(*z.values())
        a=lookup[key]
        assert int(a['n'])==len(z) and abs(float(a['ba'])-balanced_accuracy_score(y,p))<1e-12
        if key[0]!='direction':
            assert abs(float(a['ordinal_mae'])-np.mean([abs(int(i)-int(j))/25 for i,j in z.values()]))<1e-12
    summary={(r['task'],r['design']):float(r['mean']) for r in rows(out/'metrics.csv') if r['metric']=='ba'}
    checked=0
    for a in rows(F3/'metrics.csv'):
        if a['task'] in TASKS and a['model']=='logistic' and a['variant']=='reference' and a['scheme']!='TRIPLE':
            assert abs(summary[a['task'],{'TRANSFER':'past6'}.get(a['scheme'],a['scheme'])]-float(a['ba']))<1e-12
            checked+=1
    effects=rows(out/'effects.csv')
    for family,n in [('primary',9),('ablation',30)]:
        group=[r for r in effects if r['family']==family]
        assert len(group)==n
        for r in group:
            assert float(r['p'])<=float(r['holm_p'])<=1
    assert pvalue([1.]*3)==.25 and pvalue([0.]*4)==1
    assert len(rows(out/'profile_pairs.csv'))>0 and len(list(out.glob('*.png')))==5
    check()
    save_json(out/'validation.json',dict(status='PASS',checked_revisions=53,original_mat_sha256=80,
        exported_segments=len(records),unique_rows=len(occupied),fold_checks=fold_count,archived_BA_checks=checked,
        new_participant_metrics=len(truth),new_out_of_sample_predictions=sum(map(len,truth.values())),
        descriptive_no25_predictions=len(rows(out/'no25_predictions.csv')),multiple_testing_families=[9,30],
        snapshots_unchanged=True))
    for f in [Path(__file__),HERE/'spatial_followup.py',HERE/'recovery_graphics.py']:
        manifest['inputs'][f.relative_to(CODE).as_posix()]=sha(f)
    manifest['outputs']={p.name:sha(p) for p in out.iterdir() if p.is_file() and p.name!='provenance.json'}
    save_json(out/'provenance.json',manifest)

def main():
    if not __debug__:raise RuntimeError('Run without -O')
    check,_=protect()
    check()
    out=R1.parent/datetime.now(TZ).strftime('run_%Y%m%d_%H%M%S')
    out.mkdir()
    shutil.copy2(PLAN,out/PLAN.name)
    try:
        recover(out)
        evaluate(out)
        spatial(out)
        secondary(out)
        graphics(out)
        validate(out)
    finally:
        check()
    print(out.name)
if __name__=='__main__':main()
