"""Métricas instrumentales sobre muestras originales y resúmenes espectrales Welch."""
import numpy as np


def welch(x, time, cfg):
    seg, hop = cfg["welch_segment_samples"], cfg["welch_hop_samples"]
    fs = cfg["nominal_hz"]
    if len(x)<seg+(cfg["minimum_welch_segments"]-1)*hop or not np.isfinite(x).all():
        return None
    if np.any(np.abs(np.diff(time)-1/fs)>cfg["irregular_step_tolerance_s"]):
        return None
    blocks = np.lib.stride_tricks.sliding_window_view(x,seg,axis=0)[::hop]
    taper = np.hanning(seg+1)[:-1]
    spectra = np.fft.rfft((blocks-blocks.mean(axis=2,keepdims=True))*taper,axis=2)
    power = (np.abs(spectra)**2).mean(axis=0)/(fs*(taper@taper))
    power[:,1:-1] *= 2
    return power


def channel_metrics(x, cfg):
    if not len(x):
        return []
    rms = np.sqrt(np.mean(x*x,axis=0))
    mav = np.mean(np.abs(x),axis=0)
    lo, q1, q3, hi = np.percentile(x,[0,25,75,100],axis=0)
    clip = ((x<=-1)|(x>=127/128)).mean(axis=0)
    outside = ((x < -1)|(x > 127/128)).sum(axis=0)
    repeated = np.diff(x,axis=0)==0
    jumps = np.max(np.abs(np.diff(x,axis=0)),axis=0) if len(x)>1 else [None]*8
    return [dict(channel=i+1,n=len(x),rms=rms[i],mav=mav[i],sd=np.std(x[:,i]),
                 iqr=q3[i]-q1[i],minimum=lo[i],maximum=hi[i],dynamic_range=hi[i]-lo[i],
                 flat=bool(hi[i]-lo[i]<=cfg["flat_range"]),clip_fraction=clip[i],
                 adc_outside=int(outside[i]),nonfinite=int((~np.isfinite(x[:,i])).sum()),
                 max_abs_step=jumps[i],identical_steps=float(repeated[:,i].mean()) if len(repeated) else None)
            for i in range(x.shape[1])]


def repeat_rate(x, indices=None):
    if len(x)<2:
        return None
    adjacent = np.ones(len(x)-1,bool) if indices is None else np.diff(indices)==1
    if not adjacent.any():
        return None
    return float(np.all(np.diff(x,axis=0)==0,axis=1)[adjacent].mean())


def windows(x, time, cfg):
    size = cfg["window_samples"]
    output=[]
    for i in range(0,len(x),size):
        v=x[i:i+size]
        rms=np.sqrt(np.mean(v*v,axis=0))
        mav=np.mean(np.abs(v),axis=0)
        for ch in range(x.shape[1]):
            output.append(dict(channel=ch+1,first_sample=i+1,last_sample=i+len(v),
                               first_time_s=time[i],last_time_s=time[i+len(v)-1],
                               full=len(v)==size,rms=rms[ch],mav=mav[ch]))
    return output


def imu_metrics(imu):
    if not len(imu):
        return dict(imu_samples=0)
    q=imu[:,2:6]
    norm=np.linalg.norm(q,axis=1)
    valid=norm>0
    angle=None
    if valid.any():
        u=q[valid]/norm[valid,None]
        angle=float(np.max(2*np.rad2deg(np.arccos(np.clip(np.abs(u@u[0]),0,1)))))
    return dict(imu_samples=len(imu),gyro_rms_deg_s=float(np.sqrt(np.mean(np.sum(imu[:,6:9]**2,axis=1)))),
                accel_norm_sd_g=float(np.std(np.linalg.norm(imu[:,9:12],axis=1))),
                max_orientation_from_first_deg=angle,quat_zero_norm=int((~valid).sum()))


def channel_mask(metrics, cfg):
    return [r["channel"] for r in metrics if not r["flat"] and r["clip_fraction"]<=cfg["clip_fraction_max"]
            and not r["adc_outside"] and not r["nonfinite"]]


def select_c(d, q, repeat, inside_nominal, cfg, fraction, channels):
    reasons=[]
    if d["status"]!="COMPLETED":
        reasons.append("partial")
    if not inside_nominal:
        reasons.append("no_nominal_samples")
    if d["min_phase_coverage"]+1e-9<fraction:
        reasons.append("phase_support")
    if len(q)<channels:
        reasons.append("channels")
    if repeat is None or repeat>cfg["repeated_row_fraction_max"]:
        reasons.append("repeat_or_insufficient")
    if d["irregular_steps"]:
        reasons.append("irregular_clock")
    return reasons
