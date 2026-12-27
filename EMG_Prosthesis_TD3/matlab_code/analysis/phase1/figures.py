from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from sources import rows,save_json,sha
from summarize import groupby

BLUE="#21678a"
ORANGE="#b35d28"
GREEN="#39816f"


def render(run,trials,phases,pairs,subsets,patterns):
    out=run/"figures";out.mkdir()
    plt.rcParams.update({"font.size":9,"pdf.fonttype":42,"font.family":"DejaVu Sans","axes.spines.top":False,"axes.spines.right":False})
    manifest=[]
    def export(fig,name,tables):
        for ext in ("png","pdf"):
            path=out/f"{name}.{ext}"
            fig.savefig(path,dpi=180,facecolor="white",metadata={"CreationDate":None,"ModDate":None} if ext=="pdf" else {})
            if ext=="png":
                with Image.open(path) as im:
                    im.verify()
            else:
                b=path.read_bytes()
                assert b.startswith(b"%PDF-") and b"%%EOF" in b[-128:]
            manifest.append(dict(file=path.name,sha256=sha(path),source_tables={t:sha(run/t) for t in tables},
                                 inches=list(fig.get_size_inches()),dpi_png=180))
        plt.close(fig)

    caps=sorted((r for r in patterns if r["unit"]=="captura"),key=lambda r:(r["cohort"],r["key"]))
    names=[c["key"] for c in caps]
    labels=[c["key"]+(" *" if c["cohort"]=="secundaria" else "") for c in caps]
    x=np.arange(len(caps))
    fig,ax=plt.subplots(figsize=(9,8),layout="constrained")
    start=np.zeros(len(caps))
    for field,label,color,hatch in [("before","Anterior",ORANGE,"//"),("inside","Interior",BLUE,""),("after","Posterior","#c6c6c6","xx")]:
        v=np.array([100*c[field]/c["samples"] for c in caps])
        ax.barh(x,v,left=start,label=label,color=color,hatch=hatch,edgecolor="white",linewidth=.35)
        start+=v
    ax.set(yticks=x,yticklabels=labels,xlim=(0,100),xlabel="Muestras EMG de todos los intentos (%) · * captura abortada",title="Ubicación de las muestras respecto al intervalo de cada trial")
    ax.invert_yaxis();ax.legend(loc="upper center",bbox_to_anchor=(.5,-.05),ncol=3)
    export(fig,"01_reloj",["temporal_patterns.csv"])

    fig,axes=plt.subplots(1,2,figsize=(10,4),layout="constrained",sharey=True)
    for ax,co in zip(axes,("principal","secundaria")):
        pp=[p for p in phases if p["cohort"]==co and p["status"]=="COMPLETED"]
        keys=["PREPARE","MOVE","HOLD","RELEASE","REST"]
        vals=[[100*r["coverage"] for r in pp if r["phase"]==p] for p in keys]
        ax.boxplot(vals,tick_labels=keys,showfliers=False,whis=(5,95))
        ax.scatter(range(1,6),[np.mean(v) if v else np.nan for v in vals],marker="D",s=22,color=ORANGE,label="Media")
        ax.set(title=f"Conjunto {co}",ylim=(-3,104));ax.tick_params(axis="x",rotation=25)
    axes[0].set_ylabel("Duración nominal cubierta por trial (%)");axes[1].legend()
    fig.suptitle("Cobertura por fase en intentos COMPLETED · caja P25–P75, bigotes P5–P95")
    export(fig,"02_fases",["phase_coverage.csv"])

    mat={(r["session"],r["channel"]):r for r in pairs}
    a=np.array([[mat[s,c]["rms_median"] for c in range(1,9)] for s in names],float)
    fig,ax=plt.subplots(figsize=(8,8),layout="constrained")
    im=ax.imshow(a,aspect="auto",cmap="cividis")
    for i,s in enumerate(names):
        for j in range(8):
            if mat[s,j+1]["clip_over_one_percent"] or mat[s,j+1]["flat_files"]:
                ax.scatter(j,i,marker="D",s=33,facecolor="none",edgecolor="red")
    ax.set(yticks=x,yticklabels=labels,xticks=range(8),xticklabels=range(1,9),xlabel="Canal · ◇ al menos un trial plano o con clipping >1 %",title="RMS mediano por captura y canal · todos los intentos")
    fig.colorbar(im,ax=ax,label="RMS (SDK_COUNTS_DIV_128)")
    export(fig,"03_canales",["precheck_capture_pairs.csv"])

    fig,axes=plt.subplots(2,4,figsize=(14,6),layout="constrained",sharex=True,sharey=True)
    for ch,ax in enumerate(axes.flat,1):
        for field,color,marker in [("rms",BLUE,"o"),("mav",ORANGE,"x")]:
            med=np.array([mat[s,ch][field+"_median"] for s in names])
            lo=np.array([mat[s,ch][field+"_q25"] for s in names]);hi=np.array([mat[s,ch][field+"_q75"] for s in names])
            ax.vlines(x,lo,hi,color=color,alpha=.48)
            ax.scatter(x,med,color=color,marker=marker,s=12,label=field.upper())
        ax.axvline(sum(c["cohort"]=="principal" for c in caps)-.5,color="grey",ls=":")
        ax.set(title=f"Canal {ch}",xticks=[0,10,20,30],xticklabels=[1,11,21,31])
    axes.flat[0].legend();fig.supxlabel("Captura en el orden de la figura 01 · línea vertical al inicio de las abortadas")
    fig.supylabel("SDK_COUNTS_DIV_128");fig.suptitle("RMS y MAV de los trials · mediana e intervalo intercuartílico por captura")
    export(fig,"04_distribuciones",["precheck_capture_pairs.csv","temporal_patterns.csv"])

    fig,axes=plt.subplots(1,2,figsize=(9,4.2),layout="constrained")
    for ax,field in zip(axes,("rms","mav")):
        for co,marker,color in [("principal","o",BLUE),("secundaria","x",ORANGE)]:
            vs=[p for p in pairs if p["cohort"]==co and p["precheck_"+field] not in ("",None)]
            ax.scatter([float(v["precheck_"+field]) for v in vs],[v[field+"_median"] for v in vs],s=17,color=color,marker=marker,alpha=.7,label=co)
        lim=max(ax.get_xlim()[1],ax.get_ylim()[1]);ax.plot([0,lim],[0,lim],"k:",lw=1)
        ax.set(xlim=(0,lim),ylim=(0,lim),xlabel="Precheck",ylabel="Mediana de trials",title=field.upper())
    axes[0].legend();fig.suptitle("Precheck y captura · un punto por canal y captura · SDK_COUNTS_DIV_128")
    export(fig,"05_precheck",["precheck_capture_pairs.csv"])

    traces=rows(run/"trace_examples.csv"); dg={r["file_id"]:r for r in trials}
    groups=groupby(traces,lambda r:r["example"])
    fig,axes=plt.subplots(len(groups),2,figsize=(12,7.6),layout="constrained",squeeze=False,
                          gridspec_kw={"width_ratios":[1,2]})
    for (clock,ax),(name,g) in zip(axes,sorted(groups.items())):
        fid=g[0]["file_id"];d=dg[fid];t=[float(r["time_s"]) for r in g]
        clock.plot([0,d["duration_s"]],[1,1],color=GREEN,lw=5,solid_capstyle="butt")
        clock.plot([t[0],t[-1]],[0,0],color=BLUE,lw=5,solid_capstyle="butt")
        clock.axvline(0,color="#555",lw=.7,ls=":")
        clock.set(yticks=[0,1],yticklabels=["EMG","Trial"],ylim=(-.6,1.6),
                  title=name.replace("_"," "),xlabel="Tiempo relativo (s)")
        if t[-1]>=0:
            ax.axvspan(max(0,t[0]),min(t[-1],d["duration_s"]),color="#d4e9d8")
        for ch,color in [(1,BLUE),(8,ORANGE)]:
            ax.plot(t,[float(r[f"ch{ch}"]) for r in g],lw=.55,color=color,label=f"Canal {ch}")
        ax.set(title=f"{d['session']} · {fid}",ylabel="SDK_COUNTS_DIV_128",xlabel="Tiempo EMG relativo (s)")
    axes[0,1].legend(ncol=2,fontsize=8)
    export(fig,"06_trazas",["trace_examples.csv","temporal_trials.csv"])

    fig,axes=plt.subplots(1,2,figsize=(9,4),layout="constrained")
    for co,ax in zip(("principal","secundaria"),axes):
        v=sorted([a for a in subsets if a["cohort"]==co],key=lambda a:a["subset"])
        ax.bar(["A · RAW","B · interior","C · por fase"],[r["seconds"]/60 for r in v],color=[BLUE,GREEN,ORANGE])
        for i,r in enumerate(v):
            ax.text(i,r["seconds"]/60,f"{r['seconds']/60:.1f} min",ha="center",va="bottom")
        ax.set(title=f"Conjunto {co}",ylabel="Minutos equivalentes a 200 Hz"); ax.margins(y=.12)
    export(fig,"07_subconjuntos",["subset_coverage.csv"])

    freq=rows(run/"welch_psd.csv")
    cohort_for={r["key"]:r["cohort"] for r in caps}
    fig,axes=plt.subplots(1,2,figsize=(10,4),layout="constrained",sharey=True)
    for ax,co in zip(axes,("principal","secundaria")):
        g=[r for r in freq if r["role"]=="trial" and cohort_for[r["session"]]==co]
        for ch,v in sorted(groupby(g,lambda r:r["channel"]).items()):
            bins=sorted(groupby(v,lambda r:float(r["hz"])).items())
            ax.semilogy([f for f,b in bins],[np.median([float(s["median_psd"]) for s in b]) for f,b in bins],lw=1.1,label=ch)
        ax.set(title=f"Conjunto {co}",xlabel="Frecuencia nominal (Hz)",xlim=(0,100))
    axes[0].set_ylabel("(SDK_COUNTS_DIV_128)²/Hz");axes[1].legend(title="Canal",ncol=2,fontsize=7)
    fig.suptitle("Welch · mediana entre capturas de las medianas de trials por canal")
    export(fig,"08_espectro",["welch_psd.csv","temporal_patterns.csv"])
    save_json(out/"manifest.json",manifest)
