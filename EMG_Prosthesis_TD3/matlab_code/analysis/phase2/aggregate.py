from itertools import combinations
from statistics import median
import numpy as np
from characterize import CFG, COND, ORDER, F0, F1, allowed, groups, ratio, rows, table


def med(x):
    v=[a for a in x if a is not None]
    return median(v) if v else None


def qtiles(v):
    return list(map(float,np.quantile(v,[.25,.5,.75]))) if v else [None]*3


def hierarchical(records,field):
    """Observaciones de un trial -> captura -> participante. Cada rama pesa una vez."""
    trial=[(v[0]["subject"],v[0]["session"],med(r[field] for r in v))
           for v in groups(records,lambda r:r["file_id"]).values()]
    caps={}
    for sub,cap,x in trial:
        if x is not None:
            caps.setdefault((sub,cap),[]).append(x)
    subjects={}
    for (sub,cap),v in caps.items():
        subjects.setdefault(sub,[]).append(median(v))
    subj={s:median(v) for s,v in subjects.items()}
    return trial,[median(v) for v in caps.values()],subj


def desc(v,field="rms"):
    trials,caps,people=hierarchical(v,field)
    a,b,c=qtiles(list(people.values()))
    return dict(subjects=len(people),captures=len(caps),trials=len(trials),q25=a,median=b,q75=c,
                trial_weighted=med(t[-1] for t in trials),capture_weighted=med(caps))


def volume(v):
    # Una sola fase en cada grupo; cada file_id cuenta una vez aunque haya ocho canales.
    uniq={r["file_id"]:r for r in v}.values()
    return dict(samples=sum(r["n"] for r in uniq),windows=sum(r["windows"] for r in uniq))


def availability(run,elig):
    out=[]
    caps=sorted(rows(F0/"02_sessions.csv"),key=lambda r:r["capture_utc"])
    order={}
    for sub,v in groups([r for r in caps if r["verified_complete"]=="True"],lambda r:r["subject"]).items():
        order.update({r["session"]:i for i,r in enumerate(v,1)})
    for typ,key in [("total",lambda r:"ALL"),("subject",lambda r:r["subject"]),("session",lambda r:r["session"]),
                    ("condition",lambda r:r["condition"]),("block",lambda r:r["block"]),("position",lambda r:r["order_bin"]),
                    ("capture_order",lambda r:order[r["session"]]),("subject_condition",lambda r:r["subject"]+"/"+r["condition"])]:
        for (unit,ph),v in groups(elig,lambda r:(key(r),r["phase"])).items():
            for policy in ["strict","selected"]:
                take=[r for r in v if r[policy]]
                out.append(dict(unit=typ,key=unit,phase=ph,policy=policy,expected=len(v),trials=len(take),
                    movements=sum(r["condition"]!="REST" for r in take),subjects=len({r["subject"] for r in take}),
                    captures=len({r["session"] for r in take}),samples=sum(r["n"] for r in take),
                    seconds=sum(r["support_s"] for r in take),windows=sum(r["windows"] for r in take)))
    for ph,v in groups(elig,lambda r:r["phase"]).items():
        for ch in range(1,9):
            for policy,mask in [("strict","strict_channels"),("selected","channels")]:
                take=[r for r in v if r[policy] and ch in r[mask]]
                out.append(dict(unit="channel",key=ch,phase=ph,policy=policy,expected=len(v),trials=len(take),
                    movements=sum(r["condition"]!="REST" for r in take),subjects=len({r["subject"] for r in take}),
                    captures=len({r["session"] for r in take}),samples=sum(r["n"] for r in take),
                    seconds=sum(r["support_s"] for r in take),windows=sum(r["windows"] for r in take)))
    table(run/"condition_coverage.csv",out)
    return out


def paired(run,v):
    both=groups([r for r in v if r["phase"] in ("PREPARE","MOVE")],lambda r:(r["file_id"],r["channel"]))
    data=[]
    for key,rr in both.items():
        if len(rr)!=2:continue
        p,m=sorted(rr,key=lambda r:ORDER.index(r["phase"]))
        for pol in ["strict","selected"]:
            if not (p[pol] and m[pol]):continue
            for mode,pre in [("phase",""),("onset500","first500_")]:
                if p[pre+"rms"] is None or m[pre+"rms"] is None:continue
                data.append(dict(subject=p["subject"],session=p["session"],file_id=key[0],channel=key[1],
                    condition=p["condition"],order_bin=p["order_bin"],policy=pol,mode=mode,
                    prepare=p[pre+"rms"],move=m[pre+"rms"],delta=p[pre+"rms"]-m[pre+"rms"],
                    prepare_mav=p[pre+"mav"],move_mav=m[pre+"mav"],delta_mav=p[pre+"mav"]-m[pre+"mav"]))
    table(run/"paired_prepare_move.csv",data)
    summary=[]
    for (pol,mode),g in groups(data,lambda r:(r["policy"],r["mode"])).items():
        d=desc(g,"delta")
        _,_,sub=hierarchical(g,"delta")
        jack=[med(x for s,x in sub.items() if s!=k) for k in sub]
        summary.append(dict(policy=pol,mode=mode,pairs=len(g),**d,positive_subjects=sum(x>0 for x in sub.values()),
                            delta_mav=desc(g,"delta_mav")["median"],prepare=desc(g,"prepare")["median"],move=desc(g,"move")["median"],
                            omit_one_subject_min=min(jack),omit_one_subject_max=max(jack)))
    table(run/"paired_summary.csv",summary)
    strict_keys={(r["file_id"],r["channel"]) for r in data if r["policy"]=="strict"}
    decomposition=[]
    for mode in ("phase","onset500"):
        selected=[r for r in data if r["policy"]=="selected" and r["mode"]==mode]
        for dimension,fn in [("composition",lambda r:"commun_C" if (r["file_id"],r["channel"]) in strict_keys else "addition"),
                              ("position",lambda r:r["order_bin"]),("channel",lambda r:r["channel"])]:
            for key,g in groups(selected,fn).items():
                decomposition.append(dict(mode=mode,dimension=dimension,key=key,**desc(g,"delta"),
                                          positive_pairs=sum(r["delta"]>0 for r in g),pairs=len(g)))
    table(run/"paired_composition.csv",decomposition)
    return data,summary


def analyze(run,elig,v):
    availability_rows=availability(run,elig)
    lookup={(r["file_id"],r["phase"]):r for r in elig}
    srows=[]
    for pol in ["strict","selected"]+[f"f{int(f*100)}_c{n}" for f in CFG["sensitivity_coverage"] for n in CFG["sensitivity_channels"]]:
        if pol in ("strict","selected"):
            rs=[r for r in v if r[pol]]
        else:
            f,n=pol.split("_");f=int(f[1:])/100;n=int(n[1:])
            rs=[r for r in v if r["good"] and allowed(lookup[r["file_id"],r["phase"]],f,n)]
        split=groups(rs,lambda r:(r["phase"],r["order_bin"]))
        for ph in ORDER:
            for pos in range(1,5):
                g=split.get((ph,pos),[])
                srows.append(dict(policy=pol,phase=ph,order_bin=pos,**desc(g),mav=desc(g,"mav")["median"]))
        for ph in ORDER:
            g=[r for r in rs if r["phase"]==ph]
            srows.append(dict(policy=pol,phase=ph,order_bin="all",**desc(g),mav=desc(g,"mav")["median"]))
    table(run/"sensitivity_analysis.csv",srows)
    ps=[];cs=[];sv=[]; profiles=[]
    for policy in ["strict","selected"]:
        rr=[r for r in v if r[policy]]
        for ph,g in groups(rr,lambda r:r["phase"]).items():
            for ch,cases in [("ALL",g),*groups(g,lambda r:r["channel"]).items()]:
                ps.append(dict(policy=policy,phase=ph,channel=ch,**desc(cases),**volume(cases),mav=desc(cases,"mav")["median"],
                    mav_q25=desc(cases,"mav")["q25"],mav_q75=desc(cases,"mav")["q75"],
                    win_rms_iqr=desc(cases,"win_iqr_rms")["median"],last_first_rms=desc(cases,"last_minus_first_rms")["median"],
                    last_first_mav=desc(cases,"last_minus_first_mav")["median"]))
        for (cond,ph),g in groups(rr,lambda r:(r["condition"],r["phase"])).items():
            for mode,field in [("phase","rms")]+([("onset500","first500_rms")] if ph=="MOVE" else []):
                valid=[r for r in g if r[field] is not None]
                for ch,cases in [("ALL",valid),*groups(valid,lambda r:r["channel"]).items()]:
                    cs.append(dict(policy=policy,condition=cond,phase=ph,mode=mode,channel=ch,**desc(cases,field),
                        mav=desc(cases,field.replace("rms","mav"))["median"]))
                if policy=="selected" and ph=="MOVE":
                    for (sub,cap),cases in groups(valid,lambda r:(r["subject"],r["session"])).items():
                        trials,caps,_=hierarchical(cases,field)
                        profiles.append(dict(subject=sub,session=cap,condition=cond,mode=mode,n=len(trials),rms=caps[0],
                                              mav=desc(cases,field.replace("rms","mav"))["median"]))
        if policy=="selected":
            for (sub,cap,cond,ph,ch),g in groups(rr,lambda r:(r["subject"],r["session"],r["condition"],r["phase"],r["channel"])).items():
                lo,me,hi=qtiles([r["rms"] for r in g])
                sv.append(dict(subject=sub,session=cap,condition=cond,phase=ph,channel=ch,trials=len(g),
                    repetitions="|".join(str(r["repetition"]) for r in g),rms=me,mav=med(r["mav"] for r in g),
                    repetition_iqr=hi-lo if len(g)>=2 else None,windows=sum(r["windows"] for r in g),samples=sum(r["n"] for r in g)))
    table(run/"phase_descriptives.csv",ps);table(run/"condition_descriptives.csv",cs)
    table(run/"subject_session_variability.csv",sv);table(run/"capture_condition_move.csv",profiles)
    paired_data,pair_summary=paired(run,v)
    # Perfiles de las capturas que comparten sujeto, condición y fase.
    stability=[]
    for (sub,cond,ph),g in groups(sv,lambda r:(r["subject"],r["condition"],r["phase"])).items():
        caps=groups(g,lambda r:r["session"])
        for a,b in combinations(sorted(caps),2):
            av={r["channel"]:r["rms"] for r in caps[a]};bv={r["channel"]:r["rms"] for r in caps[b]}
            ch=sorted(av.keys()&bv.keys())
            xx=np.array([av[c] for c in ch]);yy=np.array([bv[c] for c in ch])
            stability.append(dict(subject=sub,session_a=a,session_b=b,condition=cond,phase=ph,channels=len(ch),
                median_abs_difference=med(abs(xx-yy).tolist()),spatial_r=float(np.corrcoef(xx,yy)[0,1]) if len(ch)>=3 and xx.std()>0 and yy.std()>0 else None))
    table(run/"capture_profile_pairs.csv",stability)
    return availability_rows,srows,ps,cs,sv,profiles,paired_data,pair_summary,stability
