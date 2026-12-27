import numpy as np

PHASE = ("PREPARE", "MOVE", "HOLD", "RELEASE", "REST", "OUTSIDE")
COMMON = ("subject", "session", "cohort", "file_id","trial_id","protocol_index","block_id","direction","movement_level","condition","status")


def timing(h, m, e, base, cfg):
    t, source, arrival, labels = m[:,:4].T
    n = len(t)
    tol = cfg["time_tolerance_s"]
    pre, post = t < -tol, t > h["duration"]+tol
    inside = ~(pre | post)
    assert np.isfinite(t).all() and np.array_equal(~inside, labels == 6)
    dt = 1 / cfg["nominal_hz"]
    step = np.diff(t)
    nominal = h["nominal"]
    if base["condition"] == "REST":
        intervals = [(5,0,nominal[-1])]
    else:
        edges = np.cumsum([0,*nominal[:4]])
        intervals = [(i+1,edges[i],edges[i+1]) for i in range(4)]
    phases, usable = [], np.zeros(n,bool)
    for code, a, b in intervals:
        mask = labels == code
        nominal_mask = mask & (t>=a-tol) & (t<b)
        usable |= nominal_mask
        # Soporte sólo hacia adelante hasta una muestra nominal o el vecino inmediato.
        ends = t + np.r_[np.minimum(np.maximum(step,0),dt),dt][:n]
        duration = float(np.maximum(0,np.minimum(ends[mask],b)-np.maximum(t[mask],a)).sum())
        phases.append({**base,"phase":PHASE[code-1],"begin_s":a,"end_s":b,"nominal_s":b-a,
                       "label_samples":int(mask.sum()),"nominal_samples":int(nominal_mask.sum()),
                       "observed_support_s":duration,"coverage":min(1.,duration/(b-a)),
                       "event_count":int((e[:,2]==code).sum())})
    def edge(v, i):
        return float(v[i]) if len(v) else None
    delay = arrival-source
    end_batch = np.r_[arrival[1:]!=arrival[:-1],True][:n]
    lag = delay[end_batch]
    d = {**base,"samples":n,"before":int(pre.sum()),"inside":int(inside.sum()),"after":int(post.sum()),
         "inside_fraction":float(inside.mean()) if n else None,"duration_s":h["duration"],"nominal_s":nominal[-1],
         "trial_start_source_s":h["start"],"source_first_s":edge(source,0),"source_last_s":edge(source,-1),
         "relative_first_s":edge(t,0),"relative_last_s":edge(t,-1),"arrival_first_rel_s":edge(arrival-h["start"],0),
         "arrival_last_rel_s":edge(arrival-h["start"],-1),
         "source_anchor_error_s":float(np.max(np.abs(source-h["start"]-t))) if n else None,
         "arrival_before":int(np.sum(arrival<h["start"]-tol)),"arrival_after":int(np.sum(arrival>h["start"]+h["duration"]+tol)),
         "arrival_source_median_s":float(np.median(delay)) if n else None,
         "batch_end_lag_first_s":edge(lag,0),"batch_end_lag_last_s":edge(lag,-1),
         "batch_end_lag_median_s":float(np.median(lag)) if len(lag) else None,"arrival_batches":len(lag),
         "irregular_steps":int((np.abs(step-dt)>cfg["irregular_step_tolerance_s"]).sum()),
         "max_step_s":float(step.max()) if len(step) else None,
         "events":len(e),"first_event_rel_s":edge(e[:,0],0),"last_event_rel_s":edge(e[:,0],-1),
         "event_anchor_error_s":float(np.max(np.abs(e[:,1]-h["start"]-e[:,0]))) if len(e) else None,
         "event_end_minus_duration_s":edge(e[:,0]-h["duration"],-1),
         "min_phase_coverage":min(r["coverage"] for r in phases),
         "missing_phases":"|".join(p["phase"] for p in phases if not p["label_samples"]),
         "missing_event_phases":"|".join(p["phase"] for p in phases if not p["event_count"]),
         "end_minus_release_start_s":edge(t-(nominal[0]+nominal[1]+nominal[2]),-1) if base["condition"]=="MOVEMENT" else None}
    return d, phases, inside, usable
