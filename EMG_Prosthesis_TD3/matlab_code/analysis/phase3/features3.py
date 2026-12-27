import json
import sys
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase2"))
from characterize import CODE,F0,F1,ROOT,extract,fixed_bins,listing,matrices,read_json,rows,save_json,sha,sources,table

PLAN=read_json(HERE/"evaluation_plan.json")
F2=CODE/"results/phase2_exploratory"/PLAN["phase2_run"]
STATS=("rms","mav","sd","wl")
CHANNELS=tuple(range(1,9))


def mask(text):
    parts=[tuple(map(int,p.split("-"))) for p in text.split("|") if p]
    return np.concatenate([np.arange(a-1,b) for a,b in parts]) if parts else np.array([],int)


def feature_vector(x):
    return np.column_stack((np.sqrt(np.mean(x*x,axis=0)),np.mean(abs(x),axis=0),x.std(axis=0),np.sum(np.abs(np.diff(x,axis=0)),axis=0)))


def derive(tmp,run):
    assert read_json(F2/"summary.json")["status"]=="PHASE2_COMPLETE"
    phase=rows(F2/"phase_eligibility.csv")
    want={r["file_id"] for r in phase if r["phase"]=="MOVE" and r["selected"]=="True"}
    lookup={(r["file_id"],r["phase"]):r for r in phase if r["file_id"] in want}
    intervals={(r["file_id"],r["phase"]):float(r["begin_s"]) for r in rows(F1/"phase_coverage.csv") if r["file_id"] in want}
    jobs,metadata=sources()
    jobs=[j for j in jobs if j["id"] in want]
    ids=extract(tmp,jobs); records=[]; windows=[]
    f2r={(r["file_id"],int(r["channel"])):r for r in rows(F2/"trial_phase_channels.csv") if r["phase"]=="MOVE" and r["selected"]=="True"}
    with (tmp/"numeric.bin").open("rb") as stream:
        for h in ids:
            fid=h["id"]; m,_,_=matrices(stream,h); base=lookup[fid,"MOVE"]
            cond=base["condition"]; direction,level=cond.split("_")
            assert metadata[fid]["direction"]==direction and float(metadata[fid]["movement_level"])==float(level)
            info={k:base[k] for k in ("subject","session","file_id","trial","block","protocol_index","order_bin","repetition","condition")}
            info.update(direction=direction,level=int(100*float(level)),strict=base["strict"]=="True")
            records.append(info)
            for ph,code in [("MOVE",2),("PREPARE",1)]:
                r=lookup[fid,ph];idx=mask(r["rows_1based"])
                assert np.all(m[idx,3]==code) and len(idx)==int(r["n"])
                bins=fixed_bins(m[:,0],idx,intervals[fid,ph],100)
                segments={"move0":bins.get(0),"move1":bins.get(1),"full":idx} if ph=="MOVE" else {"prepare0":bins.get(0)}
                for label,ii in segments.items():
                    if ii is None or not len(ii):continue
                    if label!="full":
                        assert len(ii)==100 and np.all(np.diff(ii)==1)
                    feats=feature_vector(m[ii,4:])
                    channels=json.loads(r["channels"]) if r["selected"]=="True" else []
                    strict=json.loads(r["strict_channels"]) if r["strict"]=="True" else []
                    rec=dict(file_id=fid,window=label,first=int(ii[0]+1),last=int(ii[-1]+1),n=len(ii),
                             allowed=channels,strict_channels=strict)
                    for ch in CHANNELS:
                        if ch not in channels and ch not in strict:continue
                        for k,val in zip(STATS,feats[ch-1]):rec[f"ch{ch}_{k}"]=float(val)
                        if label=="move0" and ch in channels:
                            old=f2r[fid,ch]
                            assert np.allclose(feats[ch-1,:2],[float(old["first500_rms"]),float(old["first500_mav"])],rtol=1e-12,atol=1e-14)
                    windows.append(rec)
    assert len(records)==len(want)==1104 and len({r["file_id"] for r in records})==1104
    # Posición relativa agrupada; ningún índice exacto se entrega al clasificador diagnóstico.
    for session in sorted({r["session"] for r in records}):
        for block in (1,2,3):
            g=sorted([r for r in records if r["session"]==session and int(r["block"])==block],key=lambda r:int(r["trial"]))
            assert len(g)==16
            for i,r in enumerate(g):r["position_third"]=int(3*i/16)
    table(run/"trials.csv",records);table(run/"features.csv",windows)
    return records,windows,jobs,metadata


def dataset(records,windows,variant,task):
    win={"prepare0":"prepare0","move_second500":"move1","full_move":"full","full_move_mean_step":"full"}.get(variant,"move0")
    ww={w["file_id"]:w for w in windows if w["window"]==win}
    channels={"odd_channels":(1,3,5,7),"even_channels":(2,4,6,8)}.get(variant,CHANNELS)
    stats=("rms",) if variant=="rms_only" else STATS
    names=["block","position_third"] if variant=="position_only" else [f"ch{c}_{k}" for c in channels for k in stats]
    X=[];y=[];rr=[]
    for r in records:
        if task.endswith("_level") and r["direction"]!=task.split("_")[0]:continue
        w=ww.get(r["file_id"])
        if not w:continue
        good=w["strict_channels"] if variant=="strict_C" else w["allowed"]
        if not set(channels).issubset(good):continue
        values=[float(r[k]) for k in names] if variant=="position_only" else [w[k] for k in names]
        if variant=="full_move_mean_step":
            values=[val/(w["n"]-1) if k.endswith("_wl") else val for k,val in zip(names,values)]
        X.append(values);rr.append(r)
        y.append(r["direction"] if task=="direction" else str(r["level"]).zfill(3) if task.endswith("_level") else r["condition"])
    return np.asarray(X),np.asarray(y),rr,names
