from itertools import combinations,product
import numpy as np
from cohort import table

def similarity(a,b):
    rmse=float(np.sqrt(np.mean((a-b)**2)))
    cosine=float(a@b/(np.linalg.norm(a)*np.linalg.norm(b))) if np.linalg.norm(a)*np.linalg.norm(b)>0 else None
    corr=float(np.corrcoef(a,b)[0,1]) if len(a)>1 and a.std()>0 and b.std()>0 else None
    return corr,cosine,rmse

def distances(a,b=None):
    pairs=combinations(a,2) if b is None else product(a,b)
    return [float(np.sqrt(np.mean((x-y)**2))) for x,y in pairs]

def compare(run,pairs,trials,windows):
    ww={w["file_id"]:w for w in windows if w["window"]=="move0"}
    fs=[];sim=[];vari=[];issues=[]
    for p in pairs:
        for cond in p["common_conditions"]:
            blocks=[]
            for session in (p["earlier"],p["later"]):
                subset=sorted([r for r in trials if r["session"]==session and r["condition"]==cond],key=lambda r:int(r["trial"]))
                blocks.append([ww[r["file_id"]] for r in subset])
            ch=sorted(set.intersection(*(set(w["allowed"]) for group in blocks for w in group)))
            base={k:p[k] for k in ("subject","cohort","pair","earlier","later")}
            base.update(condition=cond,n_channels=len(ch),channels=ch,n_earlier=len(blocks[0]),n_later=len(blocks[1]))
            if len(ch)<8:issues.append(dict(pair=p["pair"],check="channel_intersection",detail=cond,available=len(ch)))
            if not ch:continue
            for metric,suffix in (("rms","rms"),("mav","mav"),("wl_step","wl")):
                a,b=[np.array([[w[f"ch{i}_{suffix}"]/(w["n"]-1 if suffix=="wl" else 1) for i in ch] for w in records]) for records in blocks]
                x,y=np.median(a,axis=0),np.median(b,axis=0)
                for i,k in enumerate(ch):
                    fs.append(dict(**base,feature=metric,channel=k,earlier_value=x[i],later_value=y[i],delta=y[i]-x[i],
                        absolute_change=abs(y[i]-x[i]),relative_change=(y[i]/x[i]-1) if x[i]>0 else None))
                corr,cos,rmse=similarity(x,y)
                local=[similarity(np.median(v[::2],axis=0),np.median(v[1::2],axis=0)) for v in (a,b)]
                sim.append(dict(**base,feature=metric,pearson=corr,cosine=cos,rmse=rmse,
                    scale_change=(y.mean()/x.mean()-1) if x.mean()>0 else None,
                    within_earlier_r=local[0][0],within_later_r=local[1][0],within_earlier_cos=local[0][1],within_later_cos=local[1][1]))
                da,db=distances(a),distances(b)
                dab=distances(a,b);within=(np.median(da)+np.median(db))/2;between=np.median(dab)
                vari.append(dict(**base,feature=metric,within_earlier=np.median(da),within_later=np.median(db),within=within,
                    between=between,delta=between-within,ratio=between/within if within>0 else None,
                    pairs_earlier=len(da),pairs_later=len(db),pairs_between=len(dab)))
    table(run/"feature_stability.csv",fs);table(run/"channel_similarity.csv",sim);table(run/"within_between_variability.csv",vari)
    return fs,sim,vari,issues
