"""Read the closed V1 cohort locally. Run with the historical Python 3.11 environment."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from itertools import combinations
from pathlib import Path

import numpy as np

from chronology import COPY_ROWS, EPS, boundary, feasibility, local_spans, shared_windows, suffix_prefix

HERE = Path(__file__).resolve().parent
CODE = HERE.parents[1]
sys.path.insert(0, str(CODE / 'analysis/phase1'))
from sources import F0, ROOT, matrices, read_json, rows, save_json, sha, table
from quality import repeat_rate

F1 = CODE / 'results/phase1_signal_quality/run_20261122_012435'
KEY = 'file_id'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def keyed(records, key):
    mapped = {r[key]: r for r in records}
    require(len(mapped) == len(records), 'Clave repetida: ' + key)
    return mapped


def input_files():
    history = [F0 / n for n in ('02_sessions.csv', '03_trials.csv','08_summary.json',
                                 '11_provenance_manifest.csv', 'private/files.csv')]
    history += [F1 / n for n in ('eligibility.csv','temporal_trials.csv','phase_coverage.csv','summary.json')]
    code = [HERE / n for n in ('PREREGISTRO_R0.md','chronology.py','run_r0.py','read_r0.m','test_r0.py','report.py')]
    code += [CODE / 'analysis' / n for n in ('phase0/scope.py','phase1/read_phase1.m','phase1/sources.py','phase1/quality.py')]
    evidence = {str(p.relative_to(CODE)): (p, sha(p)) for p in history + code}
    require(read_json(F0/'08_summary.json')['verdict'] == 'PHASE0_COMPLETE' and
            read_json(F1/'summary.json')['status'] == 'PHASE1_COMPLETE', 'Requiere F0/F1 cerradas')
    lookup = keyed(rows(F0/'private/files.csv'), KEY)
    provenance = keyed(rows(F0/'11_provenance_manifest.csv'), KEY)
    trial_ids = set()
    auxiliary = defaultdict(dict)
    for fid, item in provenance.items():
        role = item['role']
        if role not in ('trial', 'trial_manifest','block_events'):
            continue
        path = (ROOT / lookup[fid]['source']).resolve()
        require(path.is_relative_to(ROOT) and sha(path) == item['sha256'], 'SHA inicial: ' + fid)
        evidence[fid] = (path, item['sha256'])
        if role == 'trial':
            trial_ids.add(fid)
        else:
            capture = auxiliary[item['session']]
            require(role not in capture, 'Fuente auxiliar repetida')
            capture[role] = rows(path)
    return evidence, provenance, trial_ids, auxiliary


def labels_from_history(t, e, phases):
    support = sum(float(p['observed_support_s']) for p in phases)
    short = any(float(p['nominal_s']) - float(p['observed_support_s']) > EPS for p in phases)
    missing = [p['phase'] for p in phases if not int(p['label_samples'])]
    release_missing = 'RELEASE' in missing
    completed = t['status'] == 'COMPLETED'
    return dict(outside_rows=int(t['before'])+int(t['after']), any_outside=int(t['before'])+int(t['after']) > 0,
                all_before=int(t['samples']) > 0 and int(t['before']) == int(t['samples']),
                release_expected=any(p['phase']=='RELEASE' for p in phases),
                release_missing=release_missing, completed_only_missing_release=completed and missing == ['RELEASE'],
                partial_phase_coverage=support > 0 and short, min_phase_below_75=float(e['min_phase_coverage']) < 0.75,
                partial_attempt=not completed, f1_control_C=e['C'] == 'True')


def read_record(stream, header, contract, prior, temporal, eligible, phases, manifest, proof):
    fid = prior[KEY]
    n = int(prior['sample_count'])
    tid, pi = int(prior['trial_id']), int(prior['protocol_index'])
    identity = (tid, pi, n, prior['status'])
    require(identity == (contract['trial_id'],contract['protocol_index'],contract['samples'],contract['status'])
            == (int(manifest['trial_id']),int(manifest['protocol_index']),int(manifest['sample_count']),manifest['status']),
            'Identidad del intento: ' + fid)
    require(proof['sha256'] == manifest['sha256'].lower() and contract['schema'] == prior['schema_version']
            and prior['structural'] == proof['manifest_sha_comparison'] == 'PASS', 'Contrato F0: ' + fid)
    m, _, events = matrices(stream, header)
    raw = np.ascontiguousarray(m[:,4:])
    row_digest = hashlib.sha256(raw.tobytes()).hexdigest()
    require(raw.shape == (n,8) and row_digest == contract['raw_sha256'], 'RAW de MATLAB: ' + fid)
    _, source, arrival, phase = m[:,:4].T
    require(header['matlab'] == '2023b' and len(events) == contract['events'] == int(temporal['events'])
            and int(temporal['samples']) == n and np.array_equal(source-header['start'],m[:,0])
            and int((phase==6).sum()) == int(temporal['before'])+int(temporal['after']), 'Relojes F1: ' + fid)
    for other in [eligible, temporal, *phases, proof]:
        require((other['subject'],other['session']) == (prior['subject'],prior['session']), 'Captura: ' + fid)
    require(bool(phases) and {p['phase'] for p in phases} ==
            ({'REST'} if prior['condition']=='REST' else {'PREPARE','MOVE','HOLD','RELEASE'}), 'Fases: '+fid)
    spans = local_spans(source, arrival, raw)
    repeated = repeat_rate(raw)
    row = dict(subject=prior['subject'], session=prior['session'], cohort=eligible['cohort'], file_id=fid,
               sha256=proof['sha256'], raw_sha256=row_digest, schema=contract['schema'], trial_id=tid,
               protocol_index=pi,status=prior['status'], samples=n, events=len(events),
               host_start=header['start'],duration=header['duration'],
               source_first=source[0],source_last=source[-1],arrival_first=arrival[0],arrival_last=arrival[-1],
               source_min=source.min(),source_max=source.max(), arrival_batches=int(1+np.count_nonzero(np.diff(arrival))),
               median_arrival_minus_source_s=float(np.median(arrival-source)),
               adjacent_equal_rows=int(round(repeated*(n-1))) if repeated is not None else 0,
               source_nonpositive_steps=int(np.sum(np.diff(source)<=0)),arrival_reversals=int(np.sum(np.diff(arrival)<0)),
               local_spans=len(spans), **labels_from_history(temporal,eligible,phases))
    require(int(eligible['A_samples']) == n and np.isfinite(raw).all() and
            np.isfinite(m[:,:3]).all() and row['arrival_batches']==int(temporal['arrival_batches']),
            'Contrato de la cohorte histórica: '+fid)
    return row, raw, spans


def inspect_capture(records, breaks):
    items = [rec[0] for rec in records]
    arrays = [rec[1] for rec in records]
    suspect = set()
    matches = []
    for (a,b), witness in shared_windows(arrays).items():
        f, g = items[a][KEY], items[b][KEY]
        suspect.update((f,g))
        i,j = witness['left_first']-1,witness['right_first']-1
        require(np.array_equal(arrays[a][i:i+COPY_ROWS],arrays[b][j:j+COPY_ROWS]), 'Testigo RAW')
        matches.append(dict(left=f,right=g,kind='EXACT_WINDOW',rows=COPY_ROWS,**witness))
    for (a, p), (b, q) in combinations(enumerate(items), 2):
        if b > a+1 and max(p['source_min'], q['source_min']) <= min(p['source_max'],q['source_max']):
            suspect.update((p[KEY],q[KEY]))
            matches.append(dict(left=p[KEY],right=q[KEY],kind='NONADJACENT_TIME_OVERLAP'))
    edge_counts = [suffix_prefix(a,b) for a,b in zip(arrays,arrays[1:])]
    for i,n in enumerate(edge_counts):
        if n>=2:
            suspect.update((items[i][KEY],items[i+1][KEY]))
    edges, spans_out = [], []
    joins = set()
    sequence = 0
    for i,(row,raw,spans) in enumerate(records):
        fid = row[KEY]
        linked = False
        if i:
            prev = items[i-1]
            edge = boundary(prev,row,breaks,suspect)
            # Both retained edge rows must belong to local spans.
            left_spans = records[i-1][2]
            if not (spans and spans[0][0]==1 and left_spans and left_spans[-1][1]==prev['samples']):
                edge.update(compatible=False,reasons='|'.join(filter(None,[edge['reasons'],'EDGE_ROW'])))
            linked = edge['compatible']
            if linked:
                joins.update((prev[KEY],fid))
            edges.append(dict(session=row['session'],left=prev[KEY],right=fid,suffix_prefix_rows=edge_counts[i-1],**edge))
        for j,(a,b) in enumerate(spans):
            if not (linked and j==0):
                sequence += 1
            spans_out.append(dict(subject=row['subject'],session=row['session'],sequence=sequence,
                                  file_id=fid,first_row=a,last_row=b,samples=b-a+1))
        row['possible_conflict'] = fid in suspect
    for row,raw,spans in records:
        row['feasibility'] = feasibility(raw, spans, row[KEY] in joins)
    return edges, spans_out, matches


def analyze(work, evidence, proof, trial_ids, aux):
    prior = keyed(rows(F0/'03_trials.csv'),KEY)
    temporal = keyed(rows(F1/'temporal_trials.csv'),KEY)
    eligible = keyed(rows(F1/'eligibility.csv'),KEY)
    phase = defaultdict(list)
    for p in rows(F1/'phase_coverage.csv'):
        phase[p[KEY]].append(p)
    require(trial_ids == prior.keys() == temporal.keys() == eligible.keys() == phase.keys(), 'Universo F0/F1')
    jobs = [dict(id=fid, role='trial',path=str(evidence[fid][0])) for fid in sorted(trial_ids)]
    save_json(work/'jobs.json',jobs)
    proc = subprocess.run(['matlab','-batch','read_r0'],cwd=HERE,env=dict(os.environ,MYO_F1_WORK=str(work)),
                          stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    require(proc.returncode==0,'Fallo de lectura MATLAB R0 (código %d)' % proc.returncode)
    index,contracts = [keyed([json.loads(line) for line in (work/name).read_text().splitlines()],'id')
                       for name in ('index.jsonl','contracts.jsonl')]
    require(index.keys()==contracts.keys()==trial_ids,'Cobertura de lectura MATLAB')
    groups = defaultdict(list)
    for fid,p in prior.items():
        groups[p['session']].append(fid)
    sessions = keyed(rows(F0/'02_sessions.csv'),'session')
    require(groups.keys()==sessions.keys()==aux.keys(),'Capturas del manifiesto')
    records,edges,spans,matches = [],[],[],[]
    with (work/'numeric.bin').open('rb') as stream:
        for session, ids in sorted(groups.items()):
            manifest = keyed(aux[session]['trial_manifest'],'trial_id')
            require({prior[f]['trial_id'] for f in ids} == manifest.keys() and len(ids)==len(manifest), 'Intentos del manifiesto')
            block_events = aux[session].get('block_events',[])
            breaks = {int(event['protocol_index']) for event in block_events}
            capture = []
            for fid in sorted(ids,key=lambda f:int(prior[f]['trial_id'])):
                capture.append(read_record(stream,index[fid],contracts[fid],prior[fid],temporal[fid],eligible[fid],
                                           phase[fid],manifest[prior[fid]['trial_id']],proof[fid]))
            e,s,m = inspect_capture(capture,breaks)
            records.extend(row for row,_,_ in capture)
            edges.extend(e)
            spans.extend(s)
            matches.extend(dict(session=session,**v) for v in m)
    return records,edges,spans,matches,sessions


def main():
    from report import publish
    branch = subprocess.check_output(['git','branch','--show-current'],cwd=CODE,text=True).strip()
    require(branch=='experiment/myo-continuous-calibration-dataset','Rama distinta de la campaña')
    suite = unittest.defaultTestLoader.discover(str(HERE),pattern='test_r0.py')
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    require(result.testsRun>0 and result.wasSuccessful(),'Pruebas sintéticas')
    stamp = datetime.now(timezone(timedelta(hours=-5))).strftime('%Y%m%d_%H%M%S')
    root = CODE/'results/myo_v1_recovery'
    root.mkdir(exist_ok=True)
    dest = root/('run_'+stamp)
    require(not dest.exists(), 'Directorio de ejecución existente')
    evidence,proof,ids,aux = input_files()
    try:
        with tempfile.TemporaryDirectory(prefix='myo_r0_') as temp:
            data = analyze(Path(temp),evidence,proof,ids,aux)
    finally:
        for key,(path,digest) in evidence.items():
            require(sha(path)==digest,'SHA final: '+key)
    # Publish the whole verified run together. The private RAW exchange has already closed.
    with tempfile.TemporaryDirectory(dir=root,prefix='.r0_') as tmp:
        staging = Path(tmp)/'result'
        staging.mkdir()
        publish(staging,*data,evidence=evidence,tests=result.testsRun)
        staging.rename(dest)
    print(dest.name)


if __name__ == '__main__':
    main()
