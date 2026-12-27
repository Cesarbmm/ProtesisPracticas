"""Portable figures generated from the released aggregate tables only."""
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from human_review import rows

NAVY='#153249'; TEAL='#007A76'; ORANGE='#C24C21'; BLUE='#4162AE'
COL=[TEAL,ORANGE,BLUE]
TASK=['direction','opening_level','closing_level']
TXT=['Dirección','Nivel de apertura','Nivel de cierre']

def graphics(out):
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,
        'axes.spines.right':False,'axes.edgecolor':'#c2d2db','axes.labelcolor':NAVY,'axes.titlecolor':NAVY,
        'xtick.color':NAVY,'ytick.color':NAVY,'text.color':NAVY,'axes.titleweight':'bold'})
    vals={(a['task'],a['design']):[100*float(a[k]) for k in ('mean','lo','hi')] for a in rows(out/'metrics.csv') if a['metric']=='ba'}
    ind={(a['task'],a['participant'],a['design']):100*float(a['ba']) for a in rows(out/'participants.csv')}
    people=sorted(set(k[1] for k in ind))
    def head(fig,title,desc):
        fig.text(.055,.937,title,weight='bold',fontsize=18)
        fig.text(.055,.885,desc,fontsize=10.5)
    def finish(fig,name,foot):
        fig.text(.055,.027,foot,fontsize=9)
        fig.savefig(out/(name+'.png'),dpi=145);plt.close(fig)
    def series(ax,t,keys,color,marker='o',band=True):
        v,l,h=np.array([vals[t,k] for k in keys]).T
        x=np.arange(len(keys))+1
        if band:ax.fill_between(x,l,h,color=color,alpha=.1)
        ax.plot(x,v,marker=marker,color=color,lw=2)
        return v
    fig,axs=plt.subplots(1,3,figsize=(13,6))
    fig.subplots_adjust(left=.08,right=.97,bottom=.2,top=.79,wspace=.25)
    head(fig,'Personalización en los primeros 500 ms','Exactitud equilibrada (%) por persona. Cada línea une evaluaciones sobre los mismos intentos.')
    for j,(t,ax) in enumerate(zip(TASK,axs)):
        x=np.array([[ind[t,s,k] for k in ('LOSO','BLOCK')] for s in people])
        ax.hlines(range(12),x[:,0],x[:,1],color='#9eb5bf',lw=2)
        for i,c in enumerate([ORANGE,TEAL]):ax.scatter(x[:,i],range(12),c=c,s=36,zorder=3)
        ax.set_yticks(range(12),[s[-3:] for s in people] if j==0 else ['']*12)
        ax.invert_yaxis();ax.set_title(TXT[j])
        ax.axvline(50 if j==0 else 25,color=NAVY,lw=.9,ls=':')
        ax.set_xlim((35,90) if j==0 else (10,55));ax.grid(axis='x',alpha=.2)
    fig.legend([Line2D([],[],marker='o',color=c,lw=0) for c in [ORANGE,TEAL]],['Persona excluida','Bloque excluido dentro de captura'],loc='lower center',ncol=2,frameon=False,bbox_to_anchor=(.5,.064))
    finish(fig,'A_participants','Las líneas de puntos indican la referencia constante. Los identificadores están seudonimizados.')
    fig,axs=plt.subplots(1,3,figsize=(13,5.6))
    fig.subplots_adjust(left=.065,right=.975,bottom=.23,top=.77,wspace=.21)
    head(fig,'Calibración individual por condición','Exactitud equilibrada (%) según repeticiones por cada una de las ocho condiciones. Cada curva conserva su prueba.')
    for j,(t,ax) in enumerate(zip(TASK,axs)):
        for k,base,count,color,m in [('cal','LOSO_B3',4,TEAL,'o'),('past','LOSO_later',6,BLUE,'s')]:
            series(ax,t,[k+str(i+1) for i in range(count)],color,m)
            ax.axhline(vals[t,base][0],color=color,ls='--',lw=1)
        ax.set_title(TXT[j]);ax.set_xticks(range(1,7))
        ax.set_ylim((25,95) if not j else (10,50));ax.grid(axis='y',alpha=.2)
    fig.legend([Line2D([],[],color=c,lw=2) for c in [TEAL,BLUE]],['Prueba en bloque 3 · 12 personas','Prueba en captura posterior · 9 personas'],loc='lower center',ncol=2,frameon=False,bbox_to_anchor=(.5,.08))
    finish(fig,'A_calibration','Bandas de percentiles 95 % por persona. Discontinuas = referencia sin datos de esa persona en la misma prueba. Una repetición por condición equivale a ocho intentos.')
    fig,axs=plt.subplots(1,3,figsize=(13.5,6))
    fig.subplots_adjust(left=.14,right=.97,bottom=.2,top=.78,wspace=.19)
    head(fig,'Qué añade el movimiento a la preparación','Exactitud equilibrada (%) en ensayos emparejados. P = PREPARE inicial, M0 = 0–500 ms, M1 = 500–1.000 ms.')
    for j,(t,ax) in enumerate(zip(TASK,axs)):
        for prefix,offset,color in [('B_',-.12,ORANGE),('personal_',.12,TEAL)]:
            v,l,h=np.array([vals[t,prefix+k] for k in ['P','M0','M1','M01','PM0','PM01','change']]).T
            ax.errorbar(v,np.arange(len(v))+offset,xerr=[v-l,h-v],fmt='o',color=color,capsize=2)
        ax.set_title(TXT[j]);ax.invert_yaxis()
        ax.set_yticks(range(7),['P','M0','M1','M0 + M1','P + M0','P + M0 + M1','Cambio desde P'] if j==0 else ['']*7)
        ax.axvline(25 if j else 50,color=NAVY,ls=':',lw=.9)
        ax.set_xlim((40,96) if not j else (17,47));ax.grid(axis='x',alpha=.2)
    fig.legend([Line2D([],[],color=c,marker='o') for c in [ORANGE,TEAL]],['Persona excluida','Bloque excluido dentro de captura'],loc='lower center',ncol=2,frameon=False,bbox_to_anchor=(.5,.07))
    finish(fig,'B_time','Intervalos de percentiles 95 % por persona. La postura de inicio instruida depende de la dirección y no se verificó mediante un sensor externo.')
    fig,axs=plt.subplots(1,3,figsize=(13.5,6.4))
    fig.subplots_adjust(left=.145,right=.965,bottom=.15,top=.78,wspace=.16)
    head(fig,'Cuánto cambia el rendimiento al retirar canales','Ocho canales menos subconjunto, en puntos de exactitud equilibrada. Los valores positivos favorecen conservar los canales retirados.')
    effects=rows(out/'effects.csv')
    for j,(t,ax) in enumerate(zip(TASK,axs)):
        q=[a for a in effects if a['task']==t and a['family']=='ablation']
        for i,r in enumerate(q):
            x,l,h=[100*float(r[k]) for k in ('mean','lo','hi')]
            ax.errorbar(x,i,xerr=[[x-l],[h-x]],fmt='o',color=TEAL if x>0 else ORANGE,capsize=2)
        ax.set_yticks(range(10),(['Solo C2–C4','Sin C2–C4']+['Sin C'+str(j+1) for j in range(8)]) if j==0 else ['']*10)
        ax.axvline(0,color=NAVY,lw=.9);ax.set_xlim(-10,12);ax.invert_yaxis();ax.set_title(TXT[j])
        ax.grid(axis='x',alpha=.2)
    finish(fig,'C_ablation','Log RMS de M0 y M1, persona excluida. Intervalos marginales del 95 %. Ningún contraste superó la corrección de Holm de las 30 ablaciones.')
    v=[a for a in rows(out/'spatial_profiles.csv') if a['block']=='0']
    pairs=[a for a in rows(out/'profile_pairs.csv') if a['pair_type']=='principal']
    fig,axs=plt.subplots(1,2,figsize=(12,8),gridspec_kw={'width_ratios':[1.16,1]})
    fig.subplots_adjust(top=.815,bottom=.12,left=.115,right=.97,wspace=.25)
    head(fig,'Estabilidad del perfil de ocho canales','Izquierda, mediana de RMS por captura normalizada a longitud uno. Derecha, similitud entre las dos capturas de la misma persona.')
    ax=axs[0]
    X=np.array([[float(a[f'C{c}']) for c in range(1,9)] for a in v])
    im=ax.imshow(X,aspect='auto',vmin=0,vmax=1,cmap='YlGnBu')
    ax.set_xticks(range(8),[f'C{i}' for i in range(1,9)])
    ax.set_yticks(range(len(v)),[a['session'][5:] for a in v],fontsize=8)
    for j in range(len(v)):
        ax.text(X[j].argmax(),j,'●',ha='center',va='center',color='white' if X[j].max()>.55 else NAVY,fontsize=9)
    fig.colorbar(im,ax=ax,fraction=.045,pad=.035)
    ax.set_title('Primeros 500 ms · 23 capturas',pad=11)
    ax=axs[1]
    for key,c,off,sym in [('cosine',TEAL,-.09,'o'),('rank_r',BLUE,.09,'s')]:
        ax.scatter([float(a[key]) for a in pairs],np.arange(9)+off,color=c,s=53,marker=sym,label='Coseno' if key=='cosine' else 'Rangos de Spearman')
    ax.set_xlim(.5,1.02);ax.set_yticks(range(9),[r['subject'][-3:] for r in pairs]);ax.invert_yaxis()
    ax.set_title('Pares principales · 9 personas',pad=11);ax.grid(axis='x',alpha=.2)
    ax.legend(loc='lower left',frameon=False)
    finish(fig,'D_profiles','Un punto en el mapa marca el canal dominante. En 4 de 9 pares se conserva el máximo. Todas las capturas registran P1, sin orientación física verificada.')
