import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np
from PIL import Image
from cohort import rows,sha,save_json
from summarize4 import med

BLUE="#0072B2";RED="#C24713";GREEN="#007E69"

def figures(run,pairs,participants):
    folder=run/"figures";folder.mkdir(exist_ok=True)
    main=[r for r in participants if r["cohort"]=="principal"]
    labels=[p["subject"][-3:] for p in main];x=np.arange(len(main))
    feat=rows(run/"feature_stability.csv");scores=rows(run/"transfer_metrics.csv")
    plt.rcParams.update({"font.size":9,"figure.dpi":100,"savefig.dpi":220,"pdf.fonttype":42,"axes.spines.top":False,"axes.spines.right":False})
    manifest=[]
    def finish(fig,name,title,note,tables):
        fig.suptitle(title,fontsize=13,fontweight="bold",y=.99)
        fig.tight_layout(rect=(0,.09,1,.94))
        fig.text(.02,.015,note,fontsize=8,va="bottom")
        for ext in ("pdf","png"):
            p=folder/(name+"."+ext)
            fig.savefig(p,metadata={"CreationDate":None,"ModDate":None} if ext=="pdf" else {})
            if ext=="png":
                with Image.open(p) as im:im.verify()
            else:
                with p.open("rb") as stream:assert stream.read(5)==b"%PDF-"
            manifest.append(dict(file=p.name,sha256=sha(p),size_inches=list(fig.get_size_inches()),sources={t:sha(run/t) for t in tables}))
        plt.close(fig)
    def axes_person(ax):ax.set_xticks(x,labels);ax.set_xlabel("Participante (SUBJ_)");ax.grid(axis="y",alpha=.2)
    def scatter(ax,cols,keys):
        for idx,(k,l) in enumerate(zip(cols,keys)):
            ax.scatter(x+(idx-(len(cols)-1)/2)*.16,[p[k] for p in main],marker=["o","s","^"][idx],color=[BLUE,RED,GREEN][idx],label=l,s=32)
        axes_person(ax);ax.legend()
    fig,ax=plt.subplots(figsize=(8,4.8))
    for j,p in enumerate(pairs):
        ax.plot([0,float(p["elapsed_days"])],[j,j],color=BLUE if p["cohort"]=="principal" else RED)
        ax.scatter([0,float(p["elapsed_days"])],[j,j],marker="o" if p["cohort"]=="principal" else "s",s=18,color=BLUE if p["cohort"]=="principal" else RED)
    ax.set_yticks(range(len(pairs)),[p["subject"][-3:]+"   "+p["earlier"][-3:]+" → "+p["later"][-3:] for p in pairs])
    ax.invert_yaxis();ax.set_xlabel("Días desde la primera captura de cada par");ax.set_ylabel("Participante y capturas")
    finish(fig,"01_coverage","Intervalo observado y cobertura longitudinal","9 pares principales (círculos); 3 pares dependientes de la persona con tres capturas (cuadrados). Cada captura aporta 48 movimientos.",["longitudinal_pairs.csv"])
    fig,axes=plt.subplots(1,2,figsize=(9,4.2),sharey=True)
    for ax,f in zip(axes,("rms","mav")):
        for j,p in enumerate(main):
            vals=[med([r for r in feat if r["pair"]==p["pair"] and r["feature"]==f and int(r["channel"])==c],"relative_change") for c in range(1,9)]
            ax.plot(range(1,9),vals,marker=".",alpha=.75,linewidth=1,label=p["subject"][-3:])
        ax.axhline(0,lw=1,color="black",ls=":");ax.set_title(f.upper());ax.set_xticks(range(1,9));ax.set_xlabel("Canal Myo");ax.yaxis.set_major_formatter(PercentFormatter(1))
    axes[0].set_ylabel("Cambio relativo posterior / anterior − 1");axes[1].legend(ncol=3,fontsize=7,title="SUBJ_",loc="upper right")
    finish(fig,"02_amplitude","Cambio de amplitud por participante y canal","Mediana de 8 condiciones emparejadas; 6 trials por condición y captura. MOVE inicial de 500 ms.",["feature_stability.csv"])
    fig,axes=plt.subplots(3,3,figsize=(9,7),sharex=True,sharey=True)
    for ax,p in zip(axes.flat,main):
        for k,color,marker,label in [("earlier_value",BLUE,"o","Anterior"),("later_value",RED,"s","Posterior")]:
            ax.plot(range(1,9),[med([r for r in feat if r["pair"]==p["pair"] and r["feature"]=="rms" and int(r["channel"])==c],k) for c in range(1,9)],color=color,marker=marker,ms=3,label=label)
        ax.set_title(p["subject"]);ax.set_xticks(range(1,9));ax.grid(alpha=.2)
    axes[0,0].legend(fontsize=7);axes[1,0].set_ylabel("RMS (SDK_COUNTS_DIV_128)");axes[2,1].set_xlabel("Canal Myo")
    finish(fig,"03_profiles","Perfil espacial de RMS de las dos capturas","Cada punto resume 8 medianas de condición, con 6 movimientos por condición. Escala vertical común.",["feature_stability.csv"])
    fig,ax=plt.subplots(figsize=(8,4.1));scatter(ax,["within_rmse","between_rmse"],["Dentro de captura","Entre capturas"])
    ax.set_ylabel("Distancia RMS entre perfiles de amplitud")
    finish(fig,"04_distances","Variación de las repeticiones de una misma condición","Por persona: mediana de 8 condiciones; 15 pares internos por captura y 36 pares cruzados por condición.",["participant_results.csv","within_between_variability.csv"])
    fig,ax=plt.subplots(figsize=(8,4.1));scatter(ax,["rms_r","rms_cos","within_r"],["Pearson entre","Coseno entre","Pearson interno"])
    ax.set_ylim(-.02,1.08);ax.set_ylabel("Similitud espacial (adimensional)")
    finish(fig,"05_similarity","Similitud espacial de los perfiles de ocho canales","9 pares principales; comparación entre capturas por condición. Control interno: repeticiones alternas de cada captura.",["participant_results.csv","channel_similarity.csv"])
    fig,ax=plt.subplots(figsize=(8,4.1));scatter(ax,["A_within","B_transfer","LOSO_unseen"],["Intracaptura","Transferencia","Usuario excluido"])
    ax.axhline(.5,color=".45",ls=":");ax.set_ylim(0,1.05);ax.yaxis.set_major_formatter(PercentFormatter(1));ax.set_ylabel("Balanced accuracy de dirección")
    finish(fig,"06_transfer","Comparación sobre los mismos movimientos posteriores","Logística · 9 personas · 32 trials de prueba por persona en los bloques 2 y 3. Referencia horizontal: 50 %.",["participant_results.csv"])
    fig,ax=plt.subplots(figsize=(7.6,4.1))
    for p in main:ax.plot([0,1,2],[p[k] for k in ("B_transfer","C_1","C_2")],color=".55",alpha=.75,marker="o",ms=3)
    ax.plot([0,1,2],[np.mean([p[k] for p in main]) for k in ("B_transfer","C_1","C_2")],color=BLUE,ls="--",marker="D",label="Media de 9 personas");ax.legend()
    ax.set_xticks([0,1,2],["0","1 (8 trials)","2 (16 trials)"]);ax.set_xlabel("Trials etiquetados de calibración por condición");ax.set_ylabel("Balanced accuracy de dirección");ax.yaxis.set_major_formatter(PercentFormatter(1));ax.set_ylim(0,1.04)
    finish(fig,"07_calibration","Transferencia tras añadir movimientos de calibración","Logística · 48 trials anteriores en todos los ajustes. Prueba fija de 32 trials posteriores por persona.",["participant_results.csv","calibration_sensitivity.csv"])
    recalls=rows(run/"condition_recall.csv");conds=sorted({r["condition"] for r in recalls})
    fig,ax=plt.subplots(figsize=(8,4.8))
    image=np.array([[float(next(r["recall"] for r in recalls if r["pair"]==p["pair"] and r["condition"]==c and r["scenario"]=="B_transfer")) for c in conds] for p in main])
    ax.pcolormesh(np.arange(9)-.5,np.arange(10)-.5,image,cmap="Blues",vmin=0,vmax=1)
    for i,j in np.ndindex(image.shape):ax.text(j,i,str(round(4*image[i,j])),ha="center",va="center",color="white" if image[i,j]>.6 else "black")
    ax.set_xticks(range(8),[("O" if c.startswith("opening") else "C")+str(round(float(c.split("_")[1])*100)) for c in conds]);ax.set_yticks(range(9),labels);ax.invert_yaxis();ax.set_ylabel("Participante (SUBJ_)")
    finish(fig,"08_conditions","Aciertos de dirección por participante y condición instruida","Transferencia sin recalibración · cada celda indica aciertos sobre 4 trials. C = CLOSE, O = OPEN, número = nivel instruido (%).",["condition_recall.csv"])
    fig,ax=plt.subplots(figsize=(9,4.4))
    variants=["reference","move_second500","prepare0","odd_channels","even_channels","scale_free","strict_C"]
    for j,v in enumerate(variants):
        vals=[float(r["ba"]) for r in scores if r["variant"]==v and r["task"]=="direction" and r["cohort"]=="principal" and r["scenario"]=="B_transfer"]
        if vals:
            ax.scatter(j+np.linspace(-.14,.14,len(vals)),vals,s=18,color=BLUE,alpha=.75);ax.scatter(j,np.mean(vals),color=RED,marker="D")
        else:ax.text(j,.5,"Sin prueba",rotation=90,ha="center",va="center",color=".35")
    ax.set_xticks(range(7),["MOVE inicial","MOVE 0,5–1 s","PREPARE","Impares","Pares","Sin escala¹","C estricto"],rotation=20)
    ax.set_ylabel("Balanced accuracy de dirección");ax.yaxis.set_major_formatter(PercentFormatter(1));ax.set_ylim(0,1.06)
    finish(fig,"09_controls","Sensibilidad de la transferencia a ventana, canales y selección","Puntos: personas; rombo: media. ¹División por la norma RMS del trial. Denominadores por variante en model_summary.csv.",["transfer_metrics.csv","model_summary.csv","anomalies.csv"])
    save_json(folder/"manifest.json",manifest)
