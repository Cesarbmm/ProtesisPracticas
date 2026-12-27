import os
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
from sources import *

# Identificadores de panel estables; una sola copia de cada resultado histórico.
PANELS=[
 (1,"01_reloj","2A","Fracción fuera del reloj por captura","31 capturas; muestras de cada captura","Razón de muestras antes/después por captura","El tiempo reconstruido carece de marca física."),
 (2,"01_disponibilidad","2B","Disponibilidad de condiciones y fases","26 capturas completas; 1248 movimientos y 1274 REST previstos en la cohorte","Conteos por persona, fase y condición bajo elegibilidad específica de fase","Celdas del mismo trial no son observaciones independientes."),
 (4,"03_profiles","3","Forma y escala RMS por participante","9 pares completos, 8 condiciones comunes, 6 repeticiones por condición y captura","Mediana de repeticiones por canal y condición; luego mediana entre condiciones","Las posiciones del brazalete no garantizan homología anatómica."),
 (3,"01_loso","4A","Dirección en participantes excluidos","12 personas, 23 capturas, 1104 movimientos","BA por persona con logística sobre MOVE inicial","Los participantes se ponderan por igual en el resumen."),
 (3,"03_confusion","4B","Errores de dirección y niveles","1104 movimientos dirección/ocho clases; 552 por tarea dentro de dirección","Conteos de prueba LOSO acumulados; color relativo a clase verdadera","Las celdas ponderan por número de trials."),
 (3,"06_prepare","5A","La dirección es predecible durante PREPARE","1100 trials para comparación emparejada; 1104 para MOVE sin restricción","BA media entre personas por tarea; IC agrupado","La posición inicial estaba ligada a la dirección."),
 (3,"05_duration","5B","Dependencia de WL respecto de la duración de MOVE","12 personas; 1104 movimientos y 552 por dirección","Misma logística LOSO, media de BA por persona","Al cambiar la ventana también cambian los segmentos observados."),
 (4,"06_transfer","6A","Transferencia y referencia del mismo usuario","9 personas, 32 movimientos de prueba por persona","BA por persona sobre los mismos bloques posteriores","Cambia el tamaño y la procedencia de train."),
 (4,"07_calibration","6B","Respuesta individual a la recalibración","9 pares; 288 pruebas comunes; 0, 8 o 16 trials de calibración por persona","BA por persona; línea discontinua para la media","Los presupuestos son anidados y la prueba posterior permanece fija.")]
def diagram(run,L):
    fig,axes=plt.subplots(2,1,figsize=(10,6.5));fig.subplots_adjust(top=.89,bottom=.06,hspace=.48)
    fig.suptitle("De la instrucción visual a la cohorte longitudinal",fontsize=17)
    def box(ax,x,y,title,detail):
        ax.text(x,y,title+"\n"+detail,ha="center",va="center",fontsize=10,transform=ax.transAxes,
            bbox=dict(boxstyle="round,pad=.55",fc="#edf4f7",ec="#23738c",lw=1.3))
    def arrow(ax,x,y,a,b):
        ax.annotate("",xy=(a,b),xytext=(x,y),xycoords="axes fraction",arrowprops=dict(arrowstyle="->",lw=1.2,color="#45545b"))
    def count(k):return f"{int(L.value(k)):,}".replace(",",".")
    ax=axes[0];ax.set_title("A   Movimiento programado y medida disponible",loc="left")
    for x,t,d in zip([.12,.39,.64,.88],["PREPARE","MOVE","HOLD","RELEASE"],["Postura inicial","Recorrido instruido","Sostener","Soltar"]):box(ax,x,.67,t,d)
    for x,y in [(.22,.29),(.49,.56),(.72,.79)]:arrow(ax,x,.67,y,.67)
    ax.text(.5,.22,"OPEN parte de mano cerrada · CLOSE parte de mano abierta\nMOVE de 1, 2, 3 o 4 s según recorrido instruido (25, 50, 75 o 100 %) · REST en registro separado\nMyo: 8 canales EMG a 200 Hz nominales e IMU. La apertura física carece de sensor.",ha="center",va="center",transform=ax.transAxes,fontsize=9)
    ax=axes[1];ax.set_title("B   Selección del análisis principal",loc="left")
    for x,k,t,d in [(0.13,"captures"," elegibles","13 personas"),(.39,"technical_complete"," completas","2.522 registros RAW"),(.65,"MOVE_selected_captures"," con MOVE","1.104 movimientos"),(.89,"primary_pairs"," pares","864 movimientos")]:
        box(ax,x,.68,count(k)+t,d)
    for x,y in [(.22,.29),(.49,.55),(.75,.81)]:arrow(ax,x,.68,y,.68)
    ax.text(.5,.18,"9 carpetas sin asociación nominal se excluyeron antes de la selección. 5 capturas elegibles terminaron abortadas.\n3 completas quedaron sin muestras interiores. Los tres pares de la persona con tres capturas se estudian por separado.",ha="center",va="center",transform=ax.transAxes,fontsize=9)
    for ax in axes:ax.set_axis_off()
    folder=run/"figures";folder.mkdir()
    for ext in ("pdf","png"):
        fig.savefig(folder/("01_protocolo_seleccion."+ext),dpi=220,metadata={"CreationDate":None,"ModDate":None} if ext=="pdf" else {})
    plt.close(fig)

def make(run,L):
    diagram(run,L)
    picked={(i,stem):label for i,stem,label,*_ in PANELS};catalog=[];seen={}
    for i,p in enumerate(RUNS):
        for r in obj(p/"figures/manifest.json"):
            name=r.get("file",r.get("figure"));f=p/"figures"/name
            check(sha(f)==r["sha256"],"Figura "+name)
            sources=r.get("sources") or r.get("inputs") or r["source_tables"]
            for n,h in sources.items():
                seen.setdefault((i,n),None)
                if seen[i,n] is None:seen[i,n]=sha(p/n)
                check(seen[i,n]==h,"Fuente de figura "+n)
            if f.suffix==".png":
                with Image.open(f) as im:im.verify()
            if f.suffix==".pdf":
                catalog.append(dict(fase=i,figura=name,panel=picked.get((i,f.stem),"RESERVA"),tablas=", ".join(sources),huella=sha(f)))
    table(run/"FIGURE_INVENTORY.csv",catalog)
    lines=["# Selección editorial de figuras","Se proponen seis figuras. Las letras identifican paneles históricos que se mantienen como archivos vectoriales individuales para maquetación. Los enlaces son relativos a esta ejecución.",
           "## Figura 1 · Adquisición y selección","Esquema derivado del protocolo oficial y de los denominadores F0–F4. El panel A presenta las fases de una instrucción. El B cuenta capturas, movimientos y pares cronológicos. REST es un registro distinto. Las tres capturas de la persona con visita ambigua pertenecen a la cohorte MOVE; sus pares se separan al pasar al análisis longitudinal. [PDF](figures/01_protocolo_seleccion.pdf) · [PNG](figures/01_protocolo_seleccion.png) · [Tabla de origen](MASTER_RESULTS_TABLE.csv)."]
    for i,stem,label,title,den,agg,limit in PANELS:
        p=RUNS[i];ref=Path(os.path.relpath(p,run)).as_posix()
        row=next(r for r in catalog if r["fase"]==i and r["figura"]==stem+".pdf")
        links=" · ".join(f"[{n}]({ref}/{n})" for n in row["tablas"].split(", "))
        lines+=["## "+label+" · "+title,f"{den}. {agg}. {limit} [PDF]({ref}/figures/{stem}.pdf) · [PNG]({ref}/figures/{stem}.png) · {links}."]
    lines+=["## Material de reserva","El inventario incluye las 39 figuras históricas. Las matrices generales de completitud, gráficas de canales sin emparejamiento, comparación de todos los modelos y controles espectrales pueden consultarse en sus fuentes. El texto principal prioriza los resultados que distinguen sesgo temporal, información contextual y transferencia."]
    (run/"FIGURE_SELECTION.md").write_text("\n\n".join(lines)+"\n",encoding="utf8")
    return catalog
