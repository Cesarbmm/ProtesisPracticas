"""Interactive, local-only blind viewer for the R1 pilot (Windows and MATLAB launcher)."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox,ttk

import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from human_review import FLAGS,TZ,check_bundle,latest,lock,rows,save,sha,sync_report
from datetime import datetime


class Viewer:
    def __init__(self,window,root):
        self.win=window
        self.root=Path(root)
        self.bundle=check_bundle(self.root)
        self.cases={r['code']:r for r in self.bundle['cases']}
        cp=self.root/'blind/candidates.csv'
        if sha(cp)!=self.bundle['candidates_sha256']:
            raise ValueError('Las propuestas congeladas cambiaron.')
        self.proposals=rows(cp)
        self.state=self.load_state()
        window.title('R1-H · Revisión humana ciega de EMG')
        window.geometry(f'{min(window.winfo_screenwidth()-35,1450)}x{min(window.winfo_screenheight()-75,900)}')
        self.case=tk.StringVar(value=self.next_pending())
        self.reviewer=tk.StringVar(value=self.state['reviewer'])
        self.first=tk.StringVar()
        self.last=tk.StringVar()
        self.cut=tk.StringVar()
        self.reason=tk.StringVar()
        self.info=tk.StringVar()
        self.footer=tk.StringVar()
        self.shown=tk.BooleanVar(value=False)
        self.flags={k:tk.BooleanVar(value=False) for k in sorted(FLAGS)}
        self.mode=tk.StringVar(value='Inicio')
        self.selection=[]
        self.entries=[]
        left=ttk.Frame(window,padding=5)
        left.pack(side='left',expand=True,fill='both')
        panel=ttk.Frame(window,padding=6)
        panel.pack(side='right',fill='y')
        header=ttk.Frame(left)
        header.pack(fill='x')
        ttk.Label(header,text='Ancla').pack(side='left')
        pick=ttk.Combobox(header,textvariable=self.case,values=list(self.cases),state='readonly',width=6)
        pick.pack(side='left',padx=5)
        pick.bind('<<ComboboxSelected>>',lambda _:self.open_case())
        ttk.Button(header,text='Siguiente pendiente',command=self.advance).pack(side='right')
        ttk.Label(header,textvariable=self.info).pack(side='left',padx=5)
        self.fig=Figure(figsize=(9,7),dpi=87)
        grid=self.fig.add_gridspec(11,1,height_ratios=[1]*8+[1.35,1.6,.9],hspace=.12)
        self.axes=[]
        for j in range(11):
            self.axes.append(self.fig.add_subplot(grid[j],sharex=self.axes[0] if j else None))
        self.fig.subplots_adjust(left=.105,right=.985,bottom=.075,top=.98)
        self.canvas=FigureCanvasTkAgg(self.fig,master=left)
        self.canvas.get_tk_widget().pack(fill='both',expand=True)
        self.canvas.mpl_connect('button_press_event',self.click)
        self.canvas.mpl_connect('scroll_event',self.wheel)
        ttk.Label(left,textvariable=self.footer,wraplength=740).pack(anchor='w')
        def line(label,var,width=17):
            row=ttk.Frame(panel)
            row.pack(fill='x',pady=2)
            ttk.Label(row,text=label,width=width).pack(side='left')
            ttk.Entry(row,textvariable=var,width=18).pack(side='left',fill='x',expand=True)
        line('Revisor (seudónimo)',self.reviewer)
        ttk.Label(panel,text='Próximo clic en la señal').pack(anchor='w')
        switches=ttk.Frame(panel)
        switches.pack(fill='x')
        for m in ('Inicio','Fin','Corte','Consultar'):
            ttk.Radiobutton(switches,text=m,variable=self.mode,value=m).pack(side='left')
        line('Inicio (fila)',self.first)
        line('Fin (fila)',self.last)
        line('Corte tras la fila',self.cut)
        def buttons(parent,items):
            row=ttk.Frame(parent)
            row.pack(fill='x',pady=2)
            for label,func in items:
                ttk.Button(row,text=label,command=func).pack(side='left',expand=True,fill='x')
        buttons(panel,[('Ampliar',self.zoom),('Vista completa',self.full)])
        ttk.Checkbutton(panel,text='Mostrar propuestas A/B',variable=self.shown,command=self.toggle).pack(anchor='w')
        ttk.Label(panel,text='Intervalos · Ctrl para selección múltiple').pack(anchor='w')
        listframe=ttk.Frame(panel)
        listframe.pack(fill='both',expand=True)
        self.list=tk.Listbox(listframe,selectmode='extended',exportselection=False,height=5,width=36)
        scroll=ttk.Scrollbar(listframe,command=self.list.yview)
        self.list.configure(yscrollcommand=scroll.set)
        self.list.pack(side='left',expand=True,fill='both')
        scroll.pack(side='left',fill='y')
        self.list.bind('<<ListboxSelect>>',self.select)
        block=ttk.Frame(panel)
        block.pack(fill='x')
        names={'CENSORED_LEFT':'Censura izq.','CENSORED_RIGHT':'Censura der.','TONIC':'Actividad tónica','POSSIBLE_ARTIFACT':'Posible artefacto'}
        for j,(key,flag) in enumerate(self.flags.items()):
            ttk.Checkbutton(block,text=names[key],variable=flag).grid(row=j//2,column=j%2,sticky='w')
        line('Motivo',self.reason,width=7)
        for items in [[('Marcar','ADD'),('Corregir','ADJUST')],[('Dividir','SPLIT'),('Unir','MERGE')],
                      [('Incierto','UNCERTAIN'),('Rechazar','REJECT')],[('Confirmar intervalo','CONFIRM'),('Cerrar ancla','CLOSE')]]:
            buttons(panel,[(label,lambda action=action:self.perform(action)) for label,action in items])
        buttons(panel,[('Limpiar selección',self.clear),('Recargar',self.reload)])
        self.resolve=ttk.Button(panel,text='Adjudicar discrepancia',command=lambda:self.perform('ADJUDICATE'))
        self.resolve.pack(fill='x')
        self.open_case()

    def next_pending(self):
        return next((code for code in self.cases if code not in self.state['closed']),next(iter(self.cases)))

    def advance(self):
        codes=list(self.cases)
        start=codes.index(self.case.get())+1
        for code in codes[start:]+codes[:start]:
            if code not in self.state['closed']:
                self.case.set(code)
                self.open_case()
                return
        self.footer.set('Las anclas están cerradas. Consulte el informe de adjudicación.')

    def toggle(self):
        if self.shown.get():
            marker=self.root/'versions'/('seen_'+self.case.get()+'.json')
            try:
                with marker.open('x',encoding='utf8') as stream:
                    stream.write('"'+datetime.now(TZ).isoformat()+'"')
            except FileExistsError:
                pass
            except OSError as exc:
                self.shown.set(False)
                messagebox.showerror('No se pudo registrar la exposición',str(exc))
                return
        self.refresh()

    def load_state(self):
        with lock(self.root):
            state=latest(self.root)
            sync_report(self.root,state)
            return state

    def reload(self):
        self.state=self.load_state()
        self.open_case()

    def clear(self):
        self.list.selection_clear(0,'end')
        self.selection=[]
        self.reason.set('')
        for flag in self.flags.values():
            flag.set(False)
        self.mode.set('Inicio')

    def open_case(self):
        code=self.case.get()
        self.loaded=None
        self.c=self.cases[code]
        file=self.root/'blind'/(code+'.bin')
        if sha(file)!=self.c['sha256']:
            raise ValueError('SHA incorrecto: '+code)
        self.x=np.arange(self.c['first'],self.c['last']+1)
        self.data=np.fromfile(file,dtype='<f8').reshape(len(self.x),11)
        self.loaded=code
        self.shown.set(False)
        self.clear()
        self.first.set('1')
        self.last.set(str(self.c['anchor_rows']))
        self.cut.set('')
        self.limits=(self.x[0]-.5,self.x[-1]+.5)
        self.footer.set('Rueda para ampliar sobre el cursor. La fila 1 inicia el ancla; gris indica contexto compatible.')
        self.refresh()

    def refresh(self):
        self.list.delete(0,'end')
        self.entries=[]
        self.selection=[]
        code=self.case.get()
        for r in self.state['annotations']:
            if r['case']==code and r['interval_id']:
                self.entries.append(('human',r))
                self.list.insert('end',f'{r["interval_id"][:7]}  {r["first_row"]}…{r["last_row"]}  {r["decision"]}'+
                                 (' ✓' if r['status']=='HUMAN_CONFIRMED' else ''))
        if self.shown.get():
            for r in self.proposals:
                if r['case']==code:
                    self.entries.append(('auto',r))
                    self.list.insert('end',f'{r["candidate_id"]}  {r["start"]}…{r["end"]}')
        closed='cerrada' if code in self.state['closed'] else 'abierta'
        self.resolve.configure(state='normal' if len(self.state['closed'])==len(self.cases) else 'disabled')
        self.info.set(f'1–{self.c["anchor_rows"]} · {closed} · {len(self.state["closed"])}/27 cerradas · v{self.state["version"]}')
        self.paint()

    def paint(self):
        for j,ax in enumerate(self.axes):
            ax.clear()
            ax.tick_params(labelsize=7,length=2,labelbottom=j==10)
            ax.spines[['top','right']].set_visible(False)
            ax.grid(axis='x',alpha=.16)
            for lo,hi in ((self.x[0]-.5,.5),(self.c['anchor_rows']+.5,self.x[-1]+.5)):
                if lo<hi:
                    ax.axvspan(lo,hi,color='#eceff2',zorder=-2)
            for pos in (.5,self.c['anchor_rows']+.5):
                ax.axvline(pos,color='#875a3d',lw=.7,ls='--')
            if j<8:
                ax.plot(self.x,self.data[:,j],lw=.52,color='#23435a')
                ax.set_ylabel(f'C{j+1}',rotation=0,fontsize=8,labelpad=10)
            elif j==8:
                ax.plot(self.x,self.data[:,8],color='#11645f',lw=.8)
                ax.set_ylabel('RMS',fontsize=8)
            elif j==9:
                ax.plot(self.x,self.data[:,9],lw=.7,color='#1b66a9',label='A (RMS)')
                ax.plot(self.x,self.data[:,10],lw=.7,color='#c45c18',label='B (MAV)')
                ax.set_yscale('symlog',linthresh=5)
                ax.legend(fontsize=6,loc='upper right',ncol=2)
                ax.set_ylabel('Puntaje',fontsize=8)
            else:
                for kind,r in self.entries:
                    if kind=='human':
                        y,lo,hi=2,r['first_row'],r['last_row']
                        color='#23816a' if r['status']=='HUMAN_CONFIRMED' else '#824e86'
                        ax.plot([lo,hi],[y,y],lw=4,color=color,alpha=.8,marker='|')
                    else:
                        y=1 if r['method']=='A' else 0
                        ax.plot([int(r['start']),int(r['end'])],[y,y],lw=3,color='#1b66a9' if y else '#c45c18')
                ax.set_ylim(-.55,2.55)
                ax.set_yticks([0,1,2] if self.shown.get() else [2],['B','A','Hum.'] if self.shown.get() else ['Hum.'])
                ax.set_xlabel('Fila relativa al ancla · 200 Hz nominales · RAW en SDK_COUNTS_DIV_128',fontsize=8)
        self.axes[0].set_xlim(*self.limits)
        self.canvas.draw_idle()

    def select(self,event=None):
        self.selection=[self.entries[i] for i in self.list.curselection()]
        if not self.selection:
            return
        kind,r=self.selection[0]
        self.first.set(str(r['first_row'] if kind=='human' else r['start']))
        self.last.set(str(r['last_row'] if kind=='human' else r['end']))
        self.reason.set('')
        for key,flag in self.flags.items():
            flag.set(kind=='human' and key in r['flags'].split('|'))

    def click(self,event):
        if event.inaxes not in self.axes or event.xdata is None or event.button!=1:
            return
        i=int(np.clip(round(event.xdata),self.x[0],self.x[-1]))
        j=self.axes.index(event.inaxes)
        label=f'Fila {i}'
        if j<8:
            label+=f' · C{j+1} = {self.data[i-self.x[0],j]:.8g} SDK_COUNTS_DIV_128'
        for _,a,b,first in self.c['layout']:
            if a<=i<=b:
                label+=f' · fila original {first+i-a}'
        self.footer.set(label)
        mode=self.mode.get()
        if mode=='Inicio':
            self.first.set(str(i))
            self.mode.set('Fin')
        elif mode=='Fin':
            self.last.set(str(i))
            self.mode.set('Consultar')
        elif mode=='Corte':
            self.cut.set(str(i))
            self.mode.set('Consultar')

    def zoom(self):
        try:
            a,b=int(self.first.get()),int(self.last.get())
            if not self.x[0]<=a<=b<=self.x[-1]:
                raise ValueError
            self.limits=(a-.5,b+.5)
            self.axes[0].set_xlim(*self.limits)
            self.canvas.draw_idle()
        except ValueError:
            messagebox.showwarning('Ampliar','Introduzca filas enteras dentro de la vista.')

    def full(self):
        self.limits=(self.x[0]-.5,self.x[-1]+.5)
        self.axes[0].set_xlim(*self.limits)
        self.canvas.draw_idle()

    def wheel(self,event):
        if event.xdata is None:
            return
        center=event.xdata
        k=.7 if event.step>0 else 1/.7
        a,b=self.limits
        lo=max(self.x[0]-.5,center+(a-center)*k)
        hi=min(self.x[-1]+.5,center+(b-center)*k)
        if hi-lo>=3:
            self.limits=(lo,hi)
            self.axes[0].set_xlim(lo,hi)
            self.canvas.draw_idle()

    def perform(self,op):
        try:
            if self.loaded!=self.case.get():
                raise ValueError('Recargue el ancla antes de guardar.')
            sel=self.selection
            ids=[r['interval_id'] for kind,r in sel if kind=='human']
            auto=[r['candidate_id'] for kind,r in sel if kind=='auto']
            if len(auto)>1 or (auto and ids):
                raise ValueError('Seleccione una propuesta o intervalos humanos.')
            q=dict(version=self.state['version'],case_code=self.case.get(),reviewer=self.reviewer.get(),
                   reason=self.reason.get(),op=op,flags=[k for k,v in self.flags.items() if v.get()],
                   ids=ids,proposal=auto[0] if auto else '',shown=self.shown.get())
            if op in ('ADD','ADJUST','UNCERTAIN','REJECT'):
                q.update(first=int(self.first.get()),last=int(self.last.get()))
            if op=='SPLIT':
                q['cut']=int(self.cut.get())
            if op in ('CLOSE','CONFIRM','ADJUDICATE'):
                text='Cerrar la lectura del ancla con las decisiones guardadas'
                if op=='ADJUDICATE':
                    text='Registrar la resolución motivada de las discrepancias y conservar las decisiones actuales'
                if op=='CLOSE' and not any(r['case']==self.case.get() and r['interval_id'] for r in self.state['annotations']):
                    text='Registrar explícitamente que no hay intervalo marcado (NO_CANDIDATE)'
                if op=='CONFIRM':
                    if len(ids)!=1:
                        raise ValueError('Seleccione exactamente un intervalo humano.')
                    r=sel[0][1]
                    if (int(self.first.get()),int(self.last.get()))!=(r['first_row'],r['last_row']) or set(q['flags'])!=set(filter(None,r['flags'].split('|'))):
                        raise ValueError('Los límites o las marcas cambiaron. Pulse Corregir y seleccione la versión guardada.')
                    text=f'Confirmar personalmente actividad en el intervalo guardado {r["first_row"]}…{r["last_row"]}'
                if not messagebox.askyesno('Decisión humana explícita',text+f' en {self.case.get()}?',default='no'):
                    return
                q['explicit']=True
            self.state=save(self.root,q)
            self.clear()
            self.refresh()
            self.footer.set(f'Guardada versión {self.state["version"]}. Las versiones anteriores se conservan.')
        except (ValueError,KeyError,OSError) as exc:
            messagebox.showerror('Revisión sin guardar',str(exc))


if __name__=='__main__':
    top=tk.Tk()
    try:
        viewer=Viewer(top,sys.argv[1])
        top.mainloop()
    except Exception as exc:
        messagebox.showerror('R1-H',str(exc))
        raise
