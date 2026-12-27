"""Blind case sheets. Only raw arrays, detector scores and file boundaries reach this module."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image


def draw(folder,case,raw,a,b,origin,n,mask,groups):
    fig,axes=plt.subplots(11,1,figsize=(12,8),sharex=True,
                          gridspec_kw=dict(height_ratios=[1]*8+[1.8,.72,.85],hspace=.12))
    fig.subplots_adjust(left=.095,right=.98,top=.89,bottom=.10)
    x=np.arange(len(raw))+origin
    for j,ax in enumerate(axes):
        ax.spines[['top','right']].set_visible(False)
        ax.grid(axis='x',color='#d9dfe5',linewidth=.45)
        for lo,hi in ((x[0],.5),(n+.5,x[-1])):
            if hi>lo:
                ax.axvspan(lo,hi,color='#e2e8ee',zorder=-2)
        for k in (.5,n+.5):
            ax.axvline(k,color='#783f2b',lw=.8,ls='--')
        if j<8:
            ax.plot(x,raw[:,j],color='#243e54' if mask[j] else '#9d795d',lw=.50)
            peak=max(.015625,float(np.abs(raw[:,j]).max()))
            ax.set_ylim(-peak*1.06,peak*1.06)
            ax.set_yticks([0],['0'],fontsize=6)
            ax.set_ylabel(f'C{j+1}  ±{peak:.2f}',rotation=0,ha='right',va='center',fontsize=7)
            ax.tick_params(axis='both',length=0)
    for signal,color,name in ((a,'#145da0','A · RMS'),(b,'#c25617','B · MAV')):
        axes[8].plot(x,signal,color=color,lw=.8,label=name)
    axes[8].axhline(4,lw=.7,ls=':',color='#444')
    axes[8].axhline(2,lw=.7,ls='--',color='#aaa')
    axes[8].legend(loc='upper left',fontsize=6,ncol=2,framealpha=.75)
    axes[8].set_ylabel('Puntaje',fontsize=8)
    # Keep threshold and high-amplitude events simultaneously visible.
    axes[8].set_yscale('symlog',linthresh=5)
    axes[9].set_ylim(0,2)
    axes[9].set_yticks([1.45,.45],['A','B'],fontsize=8)
    axes[10].set_yticks([])
    axes[10].set_ylim(0,1)
    for i,g in enumerate(groups):
        for method,s,e in g['members']:
            y,col=(1.45,'#145da0') if method=='A' else (.45,'#c25617')
            axes[9].plot([s+origin,e+origin],[y,y],lw=4,color=col,solid_capstyle='butt')
        middle=(g['start']+g['end'])/2+origin
        axes[10].text(middle,.2 if i%2 else .72,g['id'].split('-')[-1],fontsize=7,ha='center',va='center')
    axes[10].set_xlim(x[0]-.5,x[-1]+.5)
    axes[10].set_xlabel('Fila relativa al ancla (1 = primera fila; 200 filas/s nominales)',fontsize=9)
    fig.suptitle(f'{case}   |   Inspección ciega de EMG',x=.095,y=.975,ha='left',fontsize=16)
    fig.text(.095,.925,f'Ocho canales RAW en SDK_COUNTS_DIV_128 · escalas simétricas por canal · ancla 1–{n} · gris: contexto compatible',fontsize=9)
    ends=['contexto acotado' if x[0]<1 else 'límite de secuencia R0',
          'contexto acotado' if x[-1]>n else 'límite de secuencia R0']
    fig.text(.095,.025,'Extremos de la vista (izq. / der.): '+' / '.join(ends)+
             '    ·    Puntajes en escala simétrica logarítmica fuera de ±5.',fontsize=8)
    fig.savefig(folder/(case+'.png'),dpi=115)
    fig.savefig(folder/(case+'.pdf'))
    plt.close(fig)


def review_book(folder,selected):
    pages=[]
    try:
        for p in selected:
            with Image.open(folder/(p['case']+'.png')) as im:
                pages.append(im.convert('RGB'))
        pages[0].save(folder/'blind_review.pdf',save_all=True,append_images=pages[1:],resolution=115)
    finally:
        for im in pages:
            im.close()
