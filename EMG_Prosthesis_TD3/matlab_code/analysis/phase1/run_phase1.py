import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from sources import CODE, F0, HERE, ROOT, extract, listing, matrices, read_json, rows, save_json, sha, sources, table
from quality import channel_mask, channel_metrics, imu_metrics, repeat_rate, select_c, welch, windows
from temporal import COMMON, timing

DEST=CODE/"results/phase1_signal_quality"


class Records:
    """Escritura incremental de tablas grandes sin retener ventanas en RAM."""
    def __init__(self, folder, stack):
        self.folder,self.stack,self.writers=folder,stack,{}

    def put(self, name, data):
        if name not in self.writers:
            stream=self.stack.enter_context((self.folder/(name+".csv")).open("x",newline="",encoding="utf-8"))
            self.writers[name]=csv.DictWriter(stream,data.keys())
            self.writers[name].writeheader()
        self.writers[name].writerow(data)


def spans(mask):
    edges=np.flatnonzero(np.diff(np.r_[False,mask,False].astype(int))).reshape(-1,2)
    return "|".join(f"{a+1}-{b}" for a,b in edges)


def examples(trials, eligible):
    chosen={}
    primary=[t for t in trials if t["cohort"]=="principal" and t["status"]=="COMPLETED" and t["condition"]=="MOVEMENT"]
    c_ids={r["file_id"] for r in eligible if r["C"]}
    for name,group in (("movimiento_C",[t for t in primary if t["file_id"] in c_ids]),
                       ("sin_release",[t for t in primary if t["missing_phases"]=="RELEASE"]),
                       ("fuera_del_reloj",[t for t in primary if t["inside"]==0])):
        if group:
            group.sort(key=lambda t:(t["batch_end_lag_median_s"],t["file_id"]))
            chosen[group[len(group)//2]["file_id"]]=name
    return chosen


def process(work, run, index, inputs, cfg):
    diagnostics,phase_rows,eligibility,anomalies=[],[],[],[]
    sensitivity=defaultdict(list)
    spectra=defaultdict(list)
    with ExitStack() as stack:
        writer=Records(run,stack)
        stream=stack.enter_context((work/"numeric.bin").open("rb"))
        for h in index:
            row=inputs[h["id"]]
            m,imu,events=matrices(stream,h)
            x=m[:,4:]
            base={k:row.get(k,"") for k in COMMON}
            meta={k:row[k] for k in ("file_id","subject","session","cohort","role")}
            metrics=channel_metrics(x,cfg)
            w=windows(x,m[:,0],cfg)
            full=defaultdict(list)
            for window in w:
                writer.put("channel_windows",{**meta,**window})
                if window["full"]:
                    full[window["channel"]].append(window["rms"])
            psd=welch(x,m[:,0],cfg)
            repeat=repeat_rate(x)
            for q in metrics:
                ch=q["channel"]
                st=full[ch]
                v=np.percentile(st,[25,75]) if st else [None,None]
                rec={**meta,**q,"repeated_rows":repeat,"full_windows":len(st),"window_rms_q25":v[0],
                     "window_rms_q75":v[1],"window_rms_span":max(st)-min(st) if st else None,
                     "welch_eligible":psd is not None}
                if psd is not None:
                    spectra[row["session"],row["role"],ch].append(psd[ch-1])
                writer.put("channel_metrics",rec)
                if row["role"]=="precheck":
                    writer.put("precheck",rec)
                if q["flat"] or q["clip_fraction"]>cfg["clip_fraction_max"] or q["adc_outside"] or q["nonfinite"]:
                    anomalies.append({**meta,"channel":ch,"rule":"channel_quality","evidence":f"flat={q['flat']}; clip={q['clip_fraction']:.6g}; outside_adc={q['adc_outside']}; nonfinite={q['nonfinite']}"})
            if row["role"]=="precheck":
                batch_ends=np.r_[m[1:,2]!=m[:-1,2],True][:len(m)]
                lags=(m[:,2]-m[:,1])[batch_ends]
                writer.put("precheck_clock",{**meta,"samples":len(m),"arrival_batches":len(lags),
                    "first_end_lag_s":float(lags[0]),"median_end_lag_s":float(np.median(lags)),
                    "last_end_lag_s":float(lags[-1]),"last_source_s":m[-1,1],"last_arrival_s":m[-1,2]})
                continue
            d,phases,inside,nom=timing(h,m,events,base,cfg)
            d.update(imu_metrics(imu))
            assert d["samples"]==int(row["sample_count"]) and d["before"]+d["after"]==int(row["outside_stimulus_clock_samples"]),h["id"]
            assert all(p["label_samples"]==int(row["n_"+p["phase"]]) for p in phases),h["id"]
            diagnostics.append(d)
            phase_rows.extend(phases)
            usable_channels=channel_mask(channel_metrics(x[nom],cfg),cfg)
            local_repeat=repeat_rate(x[nom],np.flatnonzero(nom))
            a=row["structural"]=="PASS" and len(x)>0 and np.isfinite(x).all()
            criteria=select_c(d,usable_channels,local_repeat,int(nom.sum()),cfg,cfg["phase_coverage_min"],cfg["usable_channels_min"])
            if not a:
                criteria.append("raw")
            c=not criteria
            eligibility.append({**base,"A":bool(a),"B":bool(a and inside.any()),"C":c,
                                "A_samples":len(x) if a else 0,"B_samples":int(inside.sum()) if a else 0,
                                "C_samples":int(nom.sum()) if c else 0,"B_rows_1based":spans(inside) if a else "",
                                "C_rows_1based":spans(nom) if c else "","C_channels":"|".join(map(str,usable_channels)) if c else "",
                                "candidate_channels":"|".join(map(str,usable_channels)),
                                "min_phase_coverage":d["min_phase_coverage"],"nominal_repeat_fraction":local_repeat,
                                "C_exclusion":"|".join(criteria)})
            for f in cfg["sensitivity_phase"]:
                for nc in cfg["sensitivity_channels"]:
                    if a and not select_c(d,usable_channels,local_repeat,int(nom.sum()),cfg,f,nc):
                        sensitivity[base["cohort"],f,nc].append((base,int(nom.sum())))
            if c:
                for p in phases:
                    mask=nom & (m[:,3]==("PREPARE","MOVE","HOLD","RELEASE","REST").index(p["phase"])+1)
                    for q in channel_metrics(x[mask],cfg):
                        if q["channel"] in usable_channels:
                            writer.put("phase_channel_quality",{**base,"phase":p["phase"],**q})
            for rule, evidence in (("missing_phase",d["missing_phases"]),("irregular_steps",d["irregular_steps"]),
                                   ("entirely_before_trial",d["before"] if d["before"]==len(x) else 0),
                                   ("event_anchor_residual_s",d["event_anchor_error_s"] if (d["event_anchor_error_s"] or 0)>1e-7 else 0),
                                   ("repeated_rows",repeat if repeat is not None and repeat>cfg["repeated_row_fraction_max"] else 0)):
                if evidence:
                    anomalies.append({**meta,"channel":"","rule":rule,"evidence":evidence})
        chosen=examples(diagnostics,eligibility)
        assert len(chosen)==3,"Faltan estratos de ejemplo en esta campaña"
        for h in index:
            if h["id"] in chosen:
                m,_,_=matrices(stream,h)
                for i,v in enumerate(m):
                    writer.put("trace_examples",dict(example=chosen[h["id"]],file_id=h["id"],sample=i+1,time_s=v[0],
                             phase_code=int(v[3]),**{f"ch{ch+1}":v[ch+4] for ch in range(8)}))
    table(run/"temporal_trials.csv",diagnostics)
    table(run/"phase_coverage.csv",phase_rows)
    table(run/"eligibility.csv",eligibility)
    table(run/"anomalies.csv",anomalies)
    sr=[]
    for cohort in ("principal","secundaria"):
        for f in cfg["sensitivity_phase"]:
            for nc in cfg["sensitivity_channels"]:
                group=sensitivity[cohort,f,nc]
                sr.append(dict(cohort=cohort,min_fraction=f,min_channels=nc,trials=len(group),
                               participants=len({b["subject"] for b,n in group}),captures=len({b["session"] for b,n in group}),
                               movements=sum(b["condition"]=="MOVEMENT" for b,n in group),rest=sum(b["condition"]=="REST" for b,n in group),
                               seconds=sum(n for b,n in group)/cfg["nominal_hz"]))
    table(run/"sensitivity.csv",sr)
    spec=[]
    for (s,role,ch),densities in spectra.items():
        median=np.median(densities,axis=0)
        for i,power in enumerate(median):
            spec.append(dict(session=s,role=role,channel=ch,files=len(densities),hz=i*cfg["nominal_hz"]/cfg["welch_segment_samples"],median_psd=power))
    table(run/"welch_psd.csv",spec)
    return diagnostics,phase_rows,eligibility,sr


def main():
    from publish import publish
    cfg=read_json(HERE/"policy.json")
    tests=subprocess.run([sys.executable,"-B","-m","unittest","discover","-s",str(HERE),"-p","test_phase1.py","-v"],capture_output=True,text=True)
    if tests.returncode or "Ran 0 tests" in tests.stderr:
        raise RuntimeError(tests.stderr)
    now=datetime.now(timezone(timedelta(hours=-5)))
    run=DEST/now.strftime("run_%Y%m%d_%H%M%S")
    run.mkdir(parents=True,exist_ok=False)
    save_json(run/"summary.json",dict(status="PHASE1_PARTIAL",stage="iniciada"))
    f0files=[F0/p for p in ("02_sessions.csv","03_trials.csv","08_summary.json","11_provenance_manifest.csv","09_PHASE0_REPORT.md","00_environment.json")]
    f0digests={f.name:sha(f) for f in f0files}
    before,dirs=listing(ROOT)
    jobs,inputs=sources()
    print(run.name,len(jobs),"MAT",flush=True)
    with tempfile.TemporaryDirectory(prefix="myo_f1_") as tmp:
        work=Path(tmp)
        idx=extract(work,jobs)
        result=process(work,run,idx,inputs,cfg)
    after,after_dirs=listing(ROOT)
    assert before==after and dirs==after_dirs
    assert all(sha(Path(j["path"]))==inputs[j["id"]]["sha256"] for j in jobs)
    assert all(sha(f)==f0digests[f.name] for f in f0files)
    (run/"tests.txt").write_text("\n".join(l for l in tests.stderr.splitlines() if l.startswith(("test_","Ran ","OK"))),encoding="utf8")
    skills={}
    base=Path(os.environ.get("LOCALAPPDATA","."))/"MyoPhase0/skills/ec59a29"
    for name,expected in read_json(F0/"00_environment.json")["skills"].items():
        local=base/name/"SKILL.md"
        skills[name]=dict(installed=local.is_file(),matches_verified_commit=local.is_file() and sha(local)==expected)
    code={p.name:sha(p) for p in HERE.iterdir() if p.is_file()}
    vendor=CODE/"lib/myo mex/MyoMex"
    sessions=rows(F0/"02_sessions.csv")
    wrappers={name:all(sha(vendor/name)==s[k] for s in sessions) for name,k in (("MyoMex.m","myomex_sha256"),("MyoData.m","myodata_sha256"))}
    git_data=subprocess.check_output(["git","show","HEAD:EMG_Prosthesis_TD3/matlab_code/lib/myo mex/MyoMex/MyoData.m"],cwd=HERE)
    normalized=(vendor/"MyoData.m").read_bytes().replace(b"\r\n",b"\n")
    data_blob_match=all(hashlib.sha256(git_data).hexdigest()==s["myodata_sha256"] for s in sessions)
    env=dict(phase0=F0.name,phase0_sha256=f0digests,phase1_code_sha256=code,matlab=idx[0]["matlab"],
             python=sys.version.split()[0],numpy=np.__version__,skills=skills,skills_commit=read_json(F0/"00_environment.json")["skills_commit"],
             wrappers_match_capture=wrappers,myodata_git_blob_matches_capture=data_blob_match,myodata_checkout_equals_blob_after_lf=(normalized==git_data),
             raw_hashes_pre_post=len(jobs),source_inventory_files=len(before),source_unchanged=True,
             source_git_head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=HERE,text=True).strip())
    save_json(run/"environment.json",env)
    publish(run,cfg,*result,env)
    print(run.name,read_json(run/"summary.json")["status"],flush=True)


if __name__=="__main__":
    main()
