from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np
from PIL import Image
from features3 import PLAN,sha,save_json

TASKS=PLAN["tasks"]
TITLES=["Dirección","Niveles OPEN","Niveles CLOSE","Ocho condiciones"]
MODELS={"majority":"Mayoría","logistic":"Logística","lda":"LDA","linear_svm":"SVM lineal"}
COLORS=["#0072B2","#D55E00","#009E73","#6E4C83","#454545"]
MARKERS=["o","s","D","^","v"]
CHANCE=[.5,.25,.25,.125]


def figures(run,summary,subjects,matrices,null,units,level_rows):
    directory=run/"figures"
    directory.mkdir(exist_ok=True)
    manifest=[]
    plt.rcParams.update({"font.size":9,"axes.spines.top":False,"axes.spines.right":False,
                         "pdf.fonttype":42,"savefig.dpi":220,"font.family":"DejaVu Sans"})
    def finish(fig,name,title,note,source):
        fig.suptitle(title,fontsize=13,fontweight="bold",y=.99)
        fig.text(.015,.014,note,ha="left",va="bottom",fontsize=8)
        fig.tight_layout(rect=(0,.105,1,.94))
        for ext in ("pdf","png"):
            path=directory/(name+"."+ext)
            fig.savefig(path,metadata={"CreationDate":None,"ModDate":None} if ext=="pdf" else {})
            if ext=="png":
                with Image.open(path) as im:im.verify()
            else:
                with path.open("rb") as f:assert f.read(5)==b"%PDF-"
            manifest.append(dict(file=path.name,sha256=sha(path),source_tables={s:sha(run/s) for s in source},
                                 inches=list(fig.get_size_inches()),denominator=note))
        plt.close(fig)

    def find(task,variant="reference",model="logistic",scheme="LOSO"):
        return next(r for r in summary if (r["task"],r["scheme"],r["model"],r["variant"])==(task,scheme,model,variant))
    def baseline(ax,p):
        ax.axhline(p,color=".45",lw=1,ls="--")
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.set_ylim(-.025,1.025)
        ax.grid(axis="y",alpha=.16)

    main=[r for r in subjects if (r["task"],r["variant"],r["scheme"],r["model"])==("direction","reference","LOSO","logistic")]
    fig,ax=plt.subplots(figsize=(9,4))
    ix=np.arange(len(main))
    ax.scatter(ix,[r["ba"] for r in main],color=COLORS[0],s=40,zorder=3)
    ax.set_xticks(ix,[r["subject"][-3:]+"\n"+str(r["n_predictions"]) for r in main])
    ax.set(xlabel="Participante (SUBJ_) y movimientos de prueba",ylabel="Balanced accuracy")
    baseline(ax,.5)
    finish(fig,"01_loso","OPEN y CLOSE en personas no vistas","Logística · MOVE inicial · LOSO · 12 personas, 23 capturas, 1.104 trials. Línea discontinua: azar uniforme.",["subject_metrics.csv"])

    def grid_variant(name,title,variants,labels,models=False):
        fig,axes=plt.subplots(1,4,figsize=(12,4.6),sharey=True)
        for i,(ax,task) in enumerate(zip(axes,TASKS)):
            for j,v in enumerate(variants):
                r=find(task,model=v) if models else find(task,v)
                m=r["ba"]
                ax.errorbar(j,m,yerr=[[m-r["ba_lo"]],[r["ba_hi"]-m]],fmt=MARKERS[j],color=COLORS[j],capsize=3)
                ax.text(j,.035,str(r["trials"]),ha="center",fontsize=7,rotation=90)
            ax.set_xticks(range(len(labels)),labels,rotation=40,ha="right")
            ax.set_title(TITLES[i]);baseline(ax,CHANCE[i])
        axes[0].set_ylabel("Balanced accuracy media por persona")
        finish(fig,name,title,("Modelos indicados" if models else "Regresión logística")+" · LOSO · cifra inferior: trials de prueba. Barras: percentiles 95 % por participante. Línea: azar uniforme.",["metrics.csv"])
    grid_variant("02_models","Modelos de referencia en cuatro tareas",list(MODELS),list(MODELS.values()),True)

    fig,axes=plt.subplots(2,2,figsize=(9.5,8))
    for i,(task,ax) in enumerate(zip(TASKS,axes.flat)):
        rs=[r for r in matrices if (r["task"],r["variant"],r["scheme"],r["model"])==(task,"reference","LOSO","logistic")]
        cs=sorted({r["actual"] for r in rs});ind={c:j for j,c in enumerate(cs)}
        cm=np.zeros((len(cs),len(cs)),int)
        for r in rs:cm[ind[r["actual"]],ind[r["predicted"]]]=r["n"]
        scaled=cm/cm.sum(axis=1)[:,None]
        # Rectángulos vectoriales para el mapa en PDF.
        ax.pcolormesh(np.arange(len(cs)+1)-.5,np.arange(len(cs)+1)-.5,scaled,vmin=0,vmax=1,cmap="Blues")
        ax.set_ylim(len(cs)-.5,-.5)
        for a,b in np.ndindex(cm.shape):
            ax.text(b,a,str(cm[a,b]),ha="center",va="center",fontsize=8,color="white" if scaled[a,b]>.55 else "#111111")
        def short(c):
            if "_" in c:
                d,l=c.split("_")
                return ("O" if d=="opening" else "C")+str(round(100*float(l)))
            return {"closing":"CLOSE","opening":"OPEN"}.get(c,c.lstrip("0"))
        ax.set_xticks(range(len(cs)),[short(c) for c in cs],rotation=30)
        ax.set_yticks(range(len(cs)),[short(c) for c in cs])
        ax.set(xlabel="Predicción",ylabel="Instrucción",title=TITLES[i]+f" · n={cm.sum()}")
    finish(fig,"03_confusion","Qué etiquetas se confunden en LOSO","Logística · 12 personas · cifras: trials; color: fracción por clase real. O = opening, C = closing.",["confusion.csv"])

    fig,ax=plt.subplots(figsize=(7.5,4))
    for j,d in enumerate(("opening","closing")):
        rs=sorted([r for r in level_rows if r["direction"]==d],key=lambda r:r["level"])
        ax.plot([r["level"] for r in rs],[r["recall"] for r in rs],marker=MARKERS[j],color=COLORS[j],ls=["-","--"][j],label=d)
    baseline(ax,.5);ax.set_xticks([25,50,75,100]);ax.set(xlabel="Nivel instruido (%)",ylabel="Recall de dirección, media por persona");ax.legend()
    finish(fig,"04_direction_levels","Reconocimiento de la dirección según nivel instruido","Logística · MOVE inicial · LOSO · 12 personas y 138 trials por punto. Línea horizontal: azar uniforme.",["direction_by_level.csv"])

    grid_variant("05_duration","Duración de MOVE y longitud de la forma de onda",
                 ["reference","move_second500","full_move","full_move_mean_step"],["0–0,5 s","0,5–1 s","WL suma","WL por paso"])
    grid_variant("06_prepare","Control temporal con PREPARE y MOVE de 500 ms",
                 ["reference","move_prepare_matched","prepare0"],["MOVE todos","MOVE pareado","PREPARE pareado"])

    fig,axes=plt.subplots(2,2,figsize=(9,6.6))
    for ax,task,title in zip(axes.flat,TASKS,TITLES):
        vals=[r["ba"] for r in null if r["task"]==task]
        ax.hist(vals,bins=12,color="#85BBD2",edgecolor="white")
        ax.axvline(find(task)["ba"],color=COLORS[1],ls="-",lw=2,label="Observado")
        ax.axvline(CHANCE[TASKS.index(task)],color=".3",ls=":",label="Azar uniforme")
        ax.set(xlabel="Balanced accuracy media por persona",ylabel="Permutaciones",title=title+f" · n={find(task)['trials']}")
        ax.xaxis.set_major_formatter(PercentFormatter(1));ax.legend(fontsize=8)
    finish(fig,"07_permutations","Distribuciones nulas con estructura de bloque conservada","Logística · LOSO · 12 personas · 99 reentrenamientos del diseño LOSO por tarea; se permuta la etiqueta dentro de cada captura y bloque.",["permutations.csv","metrics.csv"])

    fig,axes=plt.subplots(1,2,figsize=(11,5),gridspec_kw={"width_ratios":[2.4,1]})
    for i,(ax,scheme) in enumerate(zip(axes,["TRANSFER","TRIPLE"])):
        group=[r for r in units if r["scheme"]==scheme and r["unit"]=="fold" and r["task"]=="direction"]
        for j,r in enumerate(group):
            ax.plot(j,r["ba"],marker=MARKERS[i],color=COLORS[i])
        labs=[r["subject"][-3:]+"\n"+r["fold"].split("__")[0][-3:]+"→"+r["fold"].split("__")[1][-3:] for r in group]
        ax.set_xticks(range(len(group)),labs,rotation=30)
        baseline(ax,.5);ax.set_title(["Participantes con dos capturas","Tres capturas"][i])
        ax.set_xlabel("Participante y par cronológico");ax.set_ylabel("Balanced accuracy")
    finish(fig,"08_transfer","Transferencia de dirección de una captura a otra","Logística · anterior → posterior · 48 trials por captura de prueba. la persona con tres capturas aporta tres pares dependientes; la última captura aparece dos veces.",["fold_capture_metrics.csv"])

    grid_variant("09_sensitivity","Sensibilidad a canales, características y elegibilidad",
                 ["reference","odd_channels","even_channels","rms_only","strict_C"],["Ocho","Impares","Pares","Sólo RMS","C estricto"])
    save_json(directory/"manifest.json",manifest)
