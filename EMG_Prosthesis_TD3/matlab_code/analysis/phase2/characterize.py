"""Segmentación por etiqueta persistida y QC local. Se reutiliza el lector nativo de Fase 1."""
import sys
from pathlib import Path
from collections import defaultdict
import numpy as np

HERE=Path(__file__).resolve().parent
F1CODE=HERE.parent/"phase1"
sys.path.insert(0,str(F1CODE))
from sources import CODE, F0, ROOT, extract, listing, matrices, read_json, rows, save_json, sha, sources, table
from quality import channel_mask, channel_metrics, repeat_rate, welch
from temporal import PHASE
from run_phase1 import spans

F1=CODE/"results/phase1_signal_quality/run_20261122_012435"
CFG=read_json(HERE/"config.json")
QC=read_json(F1CODE/"policy.json")
ORDER=["PREPARE","MOVE","HOLD","RELEASE","REST"]
COND=[f"{d}_{v:.2f}" for d in ("opening","closing") for v in (.25,.5,.75,1.)]+["REST"]


def groups(records,key):
    out=defaultdict(list)
    for r in records:
        out[key(r)].append(r)
    return out


def allowed(r,threshold,nch):
    return r["technical"] and r["coverage"]+1e-9>=threshold and len(r["channels"])>=nch


def cut(time,labels,phase,start,stop):
    return np.flatnonzero((labels==PHASE.index(phase)+1)&(time>=start-QC["time_tolerance_s"])&(time<stop))


def fixed_bins(time,idx,start,n):
    if not len(idx):
        return {}
    bin_id=np.floor((time[idx]-start)*QC["nominal_hz"]/n + 1e-9).astype(int)
    chunks=np.split(idx,np.flatnonzero(np.diff(bin_id))+1)
    return {int(np.floor((time[a[0]]-start)*QC["nominal_hz"]/n+1e-9)):a
            for a in chunks if len(a)==n and np.all(np.diff(a)==1)}


def amps(x):
    return np.sqrt(np.mean(x*x,axis=0)),np.mean(abs(x),axis=0)


def ratio(freq,power,center):
    near=int(np.argmin(abs(freq-center)))
    sep=abs(freq-center)
    ref=np.median(power[..., (sep>=3)&(sep<=5)],axis=-1)
    return 10*np.log10(power[...,near]/ref)


def characterize(work,run,jobs,inputs):
    phase_index=groups(rows(F1/"phase_coverage.csv"),lambda r:r["file_id"])
    admission={r["file_id"]:r for r in rows(F1/"eligibility.csv")}
    diag={r["file_id"]:r for r in rows(F1/"temporal_trials.csv")}
    strict_ref={(r["file_id"],r["phase"],int(r["channel"])):r for r in rows(F1/"phase_channel_quality.csv") if r["cohort"]=="principal"}
    seen=set()
    index=extract(work,jobs)
    eligibility=[]; measurements=[]; windows_out=[]; spectra=[]; anomalies=[]
    with (work/"numeric.bin").open("rb") as stream:
        for h in index:
            fid=h["id"]; meta=inputs[fid]; prior=admission[fid]
            m,_,_=matrices(stream,h); time=m[:,0]; x=m[:,4:]
            cond="REST" if meta["condition"]=="REST" else f"{meta['direction']}_{float(meta['movement_level']):.2f}"
            trial=int(meta["trial_id"])
            base=dict(subject=meta["subject"],session=meta["session"],file_id=fid,condition=cond,
                      trial=trial,protocol_index=int(meta["protocol_index"]),block=int(meta["block_id"]),
                      order_bin=min(4,1+(trial-1)//25),repetition=meta["repetition"])
            assert len(x)==int(prior["A_samples"]) and sum(m[:,3]!=6)==int(prior["B_samples"])
            alt=welch(x,time,{**QC,"welch_segment_samples":CFG["spectral_alternative_segment"],"welch_hop_samples":CFG["spectral_alternative_hop"]})
            if alt is not None:
                for center in CFG["spectral_centers_hz"]:
                    for ch,r in enumerate(ratio(np.arange(alt.shape[1]),alt,center),1):
                        spectra.append(dict(**base,channel=ch,center=center,dB=float(r)))
            strict=prior["C"]=="True"
            cchannels=[int(s) for s in prior["C_channels"].split("|") if s]
            if int(diag[fid]["before"])+int(diag[fid]["after"]):
                anomalies.append(dict(file_id=fid,session=meta["session"],phase="ALL",reason="outside_stimulus_clock",n=int(diag[fid]["before"])+int(diag[fid]["after"])))
            for p in phase_index[fid]:
                ph=p["phase"]; start=float(p["begin_s"]); stop=float(p["end_s"])
                idx=cut(time,m[:,3],ph,start,stop)
                assert len(idx)==int(p["nominal_samples"]) and int((m[:,3]==PHASE.index(ph)+1).sum())==int(p["label_samples"])
                local=x[idx]; rep=repeat_rate(local,idx)
                channels=channel_mask(channel_metrics(local,QC),QC)
                technical=(prior["A"]=="True" and meta["status"]=="COMPLETED" and int(diag[fid]["irregular_steps"])==0
                           and rep is not None and rep<=QC["repeated_row_fraction_max"])
                win=fixed_bins(time,idx,start,CFG["window_samples"])
                onset=fixed_bins(time,idx,start,CFG["equal_onset_samples"]).get(0)
                r=dict(**base,phase=ph,coverage=float(p["coverage"]),support_s=float(p["observed_support_s"]),
                       nominal_s=stop-start,n=len(idx),rows_1based=spans(np.isin(np.arange(len(x)),idx)),
                       windows=len(win),complete_first500=onset is not None,technical=technical,repeat_fraction=rep,
                       channels=channels,strict=strict,strict_channels=cchannels)
                r["selected"]=allowed(r,CFG["phase_threshold"],CFG["minimum_channels"])
                eligibility.append(r)
                if not r["selected"]:
                    reasons=[]
                    if r["coverage"]+1e-9<CFG["phase_threshold"]:reasons.append("insufficient_support")
                    if not technical:reasons.append("technical_or_no_contiguous_samples")
                    if len(channels)<CFG["minimum_channels"]:reasons.append("channel_count")
                    anomalies.append(dict(file_id=fid,session=meta["session"],phase=ph,reason="|".join(reasons),n=len(idx)))
                if not len(idx):
                    continue
                rms,mav=amps(local)
                onset_amp=amps(x[onset]) if onset is not None else None
                series=defaultdict(list)
                for k,inds in win.items():
                    a,b=amps(x[inds])
                    assert np.all(m[inds,3]==PHASE.index(ph)+1) and np.all(np.diff(inds)==1)
                    for ch in range(1,9):
                        series[ch].append((k,a[ch-1],b[ch-1]))
                        if r["selected"] and ch in channels or strict and ch in cchannels:
                            windows_out.append(dict(file_id=fid,phase=ph,channel=ch,bin=k,first=int(inds[0]+1),last=int(inds[-1]+1),
                                selected=r["selected"] and ch in channels,strict=strict and ch in cchannels,rms=a[ch-1],mav=b[ch-1]))
                for ch in range(1,9):
                    vals=series[ch]
                    key=(fid,ph,ch)
                    if strict and ch in cchannels:
                        old=strict_ref[key];seen.add(key)
                        assert np.allclose([float(old["rms"]),float(old["mav"])],[rms[ch-1],mav[ch-1]],rtol=1e-12,atol=1e-14)
                    measurements.append(dict(**base,phase=ph,channel=ch,n=len(idx),windows=len(vals),
                        selected=r["selected"] and ch in channels,strict=strict and ch in cchannels,good=ch in channels,
                        rms=rms[ch-1],mav=mav[ch-1],
                        first500_rms=onset_amp[0][ch-1] if onset_amp else None,first500_mav=onset_amp[1][ch-1] if onset_amp else None,
                        win_iqr_rms=float(np.subtract(*np.percentile([v[1] for v in vals],[75,25]))) if len(vals)>=2 else None,
                        last_minus_first_rms=vals[-1][1]-vals[0][1] if len(vals)>=2 else None,
                        last_minus_first_mav=vals[-1][2]-vals[0][2] if len(vals)>=2 else None))
    assert seen==set(strict_ref)
    table(run/"phase_eligibility.csv",eligibility)
    table(run/"trial_phase_channels.csv",measurements)
    table(run/"phase_windows.csv",windows_out)
    table(run/"spectral_control_trials.csv",spectra)
    table(run/"anomalies.csv",anomalies)
    return eligibility,measurements,windows_out,spectra
