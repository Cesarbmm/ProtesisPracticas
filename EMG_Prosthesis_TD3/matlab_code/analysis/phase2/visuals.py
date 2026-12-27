import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from aggregate import hierarchical,med
from characterize import F0,COND,ORDER,groups,rows,save_json,sha

BLUE="#24668b"; ORANGE="#ac5529"; GREEN="#347768"


def render(run,elig,v,w,ag,extra):
    coverage,sens,ps,cs,sv,profiles,pairs,pairs_s,stability=ag
    contrast,spectral,precheck,spatial=extra
    folder=run/"figures";folder.mkdir()
    files=[]
    plt.rcParams.update({"font.size":9,"pdf.fonttype":42,"font.family":"DejaVu Sans","axes.spines.right":False,"axes.spines.top":False})
    def save(fig,name,*tables):
        for ext in ("pdf","png"):
            p=folder/(name+"."+ext)
            fig.savefig(p,dpi=180,metadata={"CreationDate":None,"ModDate":None} if ext=="pdf" else {},facecolor="white")
            if ext=="png":
                with Image.open(p) as im:im.verify()
            else:assert p.read_bytes().startswith(b"%PDF-")
            files.append(dict(file=p.name,sha256=sha(p),inputs={k:sha(run/k) for k in tables},inches=list(fig.get_size_inches())))
        plt.close(fig)
    subjects=sorted({r["subject"] for r in elig})
    caps=sorted([r for r in rows(F0/"02_sessions.csv") if r["verified_complete"]=="True"],key=lambda r:r["session"])
    fig,axs=plt.subplots(1,5,figsize=(15,5.7),layout="constrained",sharey=True)
    for ax,ph in zip(axs,ORDER):
        conds=COND[:-1] if ph!="REST" else ["REST"]
        grid=np.array([[next(r["trials"] for r in coverage if r["unit"]=="subject_condition" and r["key"]==sub+"/"+c and r["phase"]==ph and r["policy"]=="selected") for c in conds] for sub in subjects])
        im=ax.imshow(grid,aspect="auto",cmap="Blues",vmin=0)
        for (i,j),n in np.ndenumerate(grid):
            ax.text(j,i,str(n),ha="center",va="center",fontsize=6,color="white" if n>.55*grid.max() else "#222")
        ax.set(title=ph,xticks=range(len(conds)),xticklabels=[("O" if c.startswith("opening") else "C")+c[-2:] if c!="REST" and not c.endswith("1.00") else c[0].upper()+"100" if c!="REST" else "REST" for c in conds],yticks=range(len(subjects)),yticklabels=subjects)
        ax.tick_params(axis="x",rotation=90)
    fig.suptitle("Registros evaluables por participante, condición y fase");fig.supxlabel("O = opening · C = closing · recorrido instruido en % · escala de color por panel")
    save(fig,"01_disponibilidad","condition_coverage.csv")
    fig,axs=plt.subplots(2,2,figsize=(8,6.5),layout="constrained",sharey="row")
    for j,pol in enumerate(["strict","selected"]):
        g=[r for r in pairs if r["policy"]==pol and r["mode"]=="phase"]
        for i,field in enumerate(["rms","mav"]):
            ax=axs[i,j]
            pre=hierarchical(g,"prepare" if i==0 else "prepare_mav")[2]
            move=hierarchical(g,"move" if i==0 else "move_mav")[2]
            for s in pre:ax.plot([0,1],[pre[s],move[s]],"o-",ms=3,color="#718f9a",alpha=.65,lw=.9)
            ax.plot([0,1],[med(pre.values()),med(move.values())],"D-",color=ORANGE)
            ax.set(xticks=[0,1],xticklabels=["PREPARE","MOVE"],xlim=(-.25,1.25),ylabel=field.upper()+" (SDK/128)",title=f"{'C estricto' if j==0 else 'Por fase'} · {len(pre)} personas")
    fig.suptitle("Mismos trials y canales · líneas por participante y mediana entre participantes")
    save(fig,"02_emparejado","paired_prepare_move.csv")
    # Ejemplos estrictos de ambas direcciones con el mismo nivel y captura.
    options=groups([r for r in elig if r["phase"]=="MOVE" and r["strict"] and r["condition"].endswith("0.50")],lambda r:r["session"])
    cap=next(k for k in sorted(options) if len({r["condition"] for r in options[k]})==2)
    fig,axs=plt.subplots(1,2,figsize=(10,4.5),layout="constrained",sharey=True)
    for ax,cond in zip(axs,["opening_0.50","closing_0.50"]):
        rr=sorted([r for r in options[cap] if r["condition"]==cond],key=lambda r:r["trial"])[0]
        g=[r for r in w if r["file_id"]==rr["file_id"] and r["phase"]=="MOVE" and r["strict"]]
        for ch,vals in sorted(groups(g,lambda r:r["channel"]).items()):
            vals.sort(key=lambda a:a["bin"])
            ax.plot([(a["bin"]+.5)*.25 for a in vals],[a["rms"] for a in vals],marker="o",ms=3,label=str(ch))
        ax.set(title=f"{cond} · {rr['file_id']}",xlabel="Segundos desde inicio nominal de MOVE",ylabel="RMS (SDK/128)")
    axs[1].legend(title="Canal",ncol=2,fontsize=7);fig.suptitle(f"Perfiles de ocho canales · ventanas completas de 250 ms · {cap}")
    save(fig,"03_perfiles","phase_windows.csv","phase_eligibility.csv")
    fig,axs=plt.subplots(1,2,figsize=(10,4.4),layout="constrained",sharey=True)
    for ax,d in zip(axs,["opening","closing"]):
        for i,c in enumerate([k for k in COND if k.startswith(d)]):
            g=[r for r in v if r["selected"] and r["phase"]=="MOVE" and r["condition"]==c]
            ppl=hierarchical(g,"rms")[2]
            arr=list(ppl.values())
            ax.boxplot([arr],positions=[i],widths=.55,showfliers=False)
            ax.scatter(np.linspace(i-.16,i+.16,len(arr)),arr,s=14,color=BLUE,zorder=3)
        ax.set(title=d,xticks=range(4),xticklabels=["25","50","75","100"],xlabel="Recorrido instruido (%)",ylabel="RMS por participante (SDK/128)")
    fig.suptitle("Distribución en MOVE · un punto por persona y condición")
    save(fig,"04_distribuciones","trial_phase_channels.csv")
    fig,axs=plt.subplots(1,2,figsize=(10,4.3),layout="constrained",sharey=True)
    for ax,d in zip(axs,["opening","closing"]):
        for mode,mark,col,offset in [("phase","o",BLUE,-.05),("onset500","s",ORANGE,.05)]:
            rr=sorted([r for r in cs if r["policy"]=="selected" and r["channel"]=="ALL" and r["phase"]=="MOVE" and r["condition"].startswith(d) and r["mode"]==mode],key=lambda r:r["condition"])
            x=np.arange(4)+offset
            ax.plot(x,[r["median"] for r in rr],marker=mark,color=col,label="Fase" if mode=="phase" else "Primeros 500 ms")
            ax.vlines(x,[r["q25"] for r in rr],[r["q75"] for r in rr],color=col)
        ax.set(title=d,xticks=range(4),xticklabels=[f"{n}%\n{r['trials']}t/{r['subjects']}p" for n,r in zip([25,50,75,100],rr)],ylabel="RMS (SDK/128)")
    axs[0].legend();fig.suptitle("MOVE completo y ventana común · mediana y P25–P75 entre personas")
    fig.supxlabel("t = trials · p = participantes de la ventana común")
    save(fig,"05_tendencias","condition_descriptives.csv")
    fig,ax=plt.subplots(figsize=(10,4.5),layout="constrained")
    capvals={r["session"]:r["rms"] for r in profiles if r["condition"]=="opening_0.50" and r["mode"]=="phase"}
    for i,s in enumerate(subjects):
        cg=[c for c in caps if c["subject"]==s]
        for j,c in enumerate(cg):
            x=i+(j-(len(cg)-1)/2)*.21
            if c["session"] in capvals:
                ax.scatter(x,capvals[c["session"]],marker=["o","s","D"][j],color=BLUE)
            else:ax.scatter(x,-.004,marker="x",color=ORANGE)
    ax.set(xticks=range(len(subjects)),xticklabels=[s[-3:] for s in subjects],ylabel="RMS (SDK/128)",xlabel="Participante · ○ □ ◇ capturas disponibles por orden de ID · × ausente",title="Comparación intracaso · opening 50 %, MOVE · sin asignar visitas")
    save(fig,"06_capturas","capture_condition_move.csv","phase_eligibility.csv")
    fig,ax=plt.subplots(figsize=(8,5),layout="constrained")
    move=[r for r in v if r["phase"]=="MOVE" and r["selected"]]
    individual={c:hierarchical(g,"rms")[2] for c,g in groups(move,lambda r:r["channel"]).items()}
    mat=np.array([[individual[c].get(s,np.nan) for c in range(1,9)] for s in subjects])
    cmap=plt.colormaps["cividis"].copy();cmap.set_bad("#dcdcdc")
    im=ax.imshow(mat,aspect="auto",cmap=cmap)
    for i,j in zip(*np.where(~np.isfinite(mat))):ax.text(j,i,"—",ha="center",va="center")
    ax.set(xticks=range(8),xticklabels=range(1,9),yticks=range(len(subjects)),yticklabels=subjects,xlabel="Canal del dispositivo",title="Perfil interparticipante en MOVE · — sin datos evaluables")
    fig.colorbar(im,label="RMS (SDK/128)",ax=ax)
    save(fig,"07_interparticipante","trial_phase_channels.csv")
    fig,axs=plt.subplots(2,1,figsize=(10,6),layout="constrained",sharex=True)
    keys=["strict"]+[f"f{f}_c{n}" for f in (50,75,90) for n in (6,7,8)]
    for ph,mk in zip(ORDER,"osD^x"):
        rr=[next(r for r in sens if r["phase"]==ph and r["policy"]==k and r["order_bin"]=="all") for k in keys]
        for ax,f in zip(axs,["trials","median"]):ax.plot(range(len(keys)),[r[f] for r in rr],marker=mk,label=ph)
    axs[0].set_ylabel("Registros");axs[1].set_ylabel("RMS (SDK/128)")
    axs[0].legend(ncol=5,fontsize=8);axs[1].set(xticks=range(len(keys)),xticklabels=["C"]+[k[1:].replace("_c","%/") for k in keys[1:]],xlabel="Soporte temporal mínimo / número mínimo de canales")
    fig.suptitle("Sensibilidad del denominador y de la amplitud")
    save(fig,"08_sensibilidad","sensitivity_analysis.csv")
    fig,axs=plt.subplots(1,2,figsize=(10,4.4),layout="constrained",sharey=True)
    for ax,pol in zip(axs,["strict","selected"]):
        for ph,mk in zip(ORDER,"osD^x"):
            rr=sorted([r for r in coverage if r["unit"]=="position" and r["phase"]==ph and r["policy"]==pol],key=lambda r:r["key"])
            ax.plot(range(4),[100*r["trials"]/r["expected"] for r in rr],marker=mk,label=ph)
        ax.set(title="C estricto" if pol=="strict" else "Por fase",xticks=range(4),xticklabels=["1–25","26–50","51–75",">75"],ylabel="Fases evaluables / esperadas (%)",xlabel="Posición del intento en la captura")
    axs[1].legend(fontsize=8);fig.suptitle("Disponibilidad según orden de adquisición")
    save(fig,"09_posicion","condition_coverage.csv")
    save_json(folder/"manifest.json",files)
