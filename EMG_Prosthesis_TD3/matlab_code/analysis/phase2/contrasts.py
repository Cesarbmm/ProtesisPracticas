import numpy as np
from aggregate import med, qtiles, hierarchical
from characterize import CFG, COND, F1, groups, ratio, rows, table


def compare(run,profiles,spectra,trial_values):
    differences=[]
    for (sub,cap,mode),v in groups(profiles,lambda r:(r["subject"],r["session"],r["mode"])).items():
        a={r["condition"]:r for r in v}
        for lv in (.25,.5,.75,1.):
            o,c=f"opening_{lv:.2f}",f"closing_{lv:.2f}"
            if o in a and c in a:
                differences.append(dict(subject=sub,session=cap,mode=mode,contrast=f"opening-closing_{lv:.2f}",delta=a[o]["rms"]-a[c]["rms"],n_left=a[o]["n"],n_right=a[c]["n"]))
        for d in ("opening","closing"):
            cs=[f"{d}_{lv:.2f}" for lv in (.25,.5,.75,1.)]
            if all(k in a for k in cs):
                y=np.array([a[k]["rms"] for k in cs])
                differences.append(dict(subject=sub,session=cap,mode=mode,contrast=d+"_100-25",delta=y[-1]-y[0],n_left=a[cs[-1]]["n"],n_right=a[cs[0]]["n"]))
                differences.append(dict(subject=sub,session=cap,mode=mode,contrast=d+"_slope_per_25pct",delta=float(np.polyfit(np.arange(4),y,1)[0]),
                    n_left="",n_right=""))
    table(run/"matched_condition_contrasts.csv",differences)
    cg=[]
    for (mode,k),v in groups(differences,lambda r:(r["mode"],r["contrast"])).items():
        sub=[med(r["delta"] for r in g) for g in groups(v,lambda r:r["subject"]).values()]
        lo,mu,hi=qtiles(sub)
        cg.append(dict(mode=mode,contrast=k,subjects=len(sub),captures=len(v),delta=mu,q25=lo,q75=hi,positive=sum(x>0 for x in sub)))
    table(run/"condition_contrasts.csv",cg)
    spec=[]
    caps={r["session"]:r["subject"] for r in spectra}
    for (cap,ch),v in groups([r for r in rows(F1/"welch_psd.csv") if r["role"]=="trial" and r["session"] in caps],lambda r:(r["session"],int(r["channel"]))).items():
        v.sort(key=lambda r:float(r["hz"]))
        hz=np.array([float(r["hz"]) for r in v]);p=np.array([float(r["median_psd"]) for r in v])
        for center in (50,60):
            spec.append(dict(subject=caps[cap],session=cap,channel=ch,center=center,segment=128,closest_hz=hz[np.argmin(abs(hz-center))],
                             dB=float(ratio(hz,p,center)),trials=int(v[0]["files"])))
    for (cap,ch,center),v in groups(spectra,lambda r:(r["session"],r["channel"],r["center"])).items():
        spec.append(dict(subject=caps[cap],session=cap,channel=ch,center=center,segment=200,closest_hz=center,
                         dB=med(r["dB"] for r in v),trials=len(v)))
    table(run/"spectral_depressions.csv",spec)
    pc=[]
    for r in rows(F1/"precheck_capture_pairs.csv"):
        if r["cohort"]=="principal":
            pc.append(dict(subject=r["subject"],session=r["session"],channel=int(r["channel"]),precheck=float(r["precheck_rms"]),
                           capture=float(r["rms_median"]),difference=float(r["precheck_rms"])-float(r["rms_median"]),
                           ratio=float(r["precheck_rms"])/float(r["rms_median"])))
    table(run/"precheck_comparison.csv",pc)
    spatial=[]
    for fid,v in groups([r for r in trial_values if r["phase"]=="MOVE" and r["selected"]],lambda r:r["file_id"]).items():
        a=[r["rms"] for r in v if 2<=r["channel"]<=4];b=[r["rms"] for r in v if r["channel"]>=5]
        if len(a)==3 and len(b)==4:
            spatial.append(dict(subject=v[0]["subject"],session=v[0]["session"],file_id=fid,delta=med(a)-med(b)))
    _,_,sp=hierarchical(spatial,"delta")
    table(run/"spatial_subject_contrasts.csv",[dict(subject=k,channels_2_4_minus_5_8=v) for k,v in sorted(sp.items())])
    return cg,spec,pc,sp
