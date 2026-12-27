"""Blind R1 detection in native row order. Intervals are inclusive, zero-based internally."""
import numpy as np


def moving_mean(x, width):
    i = np.arange(len(x))
    a, b = np.maximum(0, i-width//2), np.minimum(len(x), i+width//2+1)
    total = np.vstack([np.zeros(x.shape[1]), np.cumsum(x, axis=0)])
    return (total[b]-total[a])/(b-a)[:,None]


def robust_score(envelope):
    ordered = np.sort(envelope, axis=0)[:max(1,int(np.ceil(.3*len(envelope))))]
    center = np.median(ordered, axis=0)
    scale = np.maximum(1.4826*np.median(np.abs(ordered-center), axis=0),1/256)
    return np.median((envelope-center)/scale, axis=1)


def runs(mask):
    changes = np.diff(np.r_[False,mask,False].astype(int))
    return list(zip(np.flatnonzero(changes==1).tolist(),(np.flatnonzero(changes==-1)-1).tolist()))


def hysteresis(score, high, low, keep=30, gap=10):
    result = []
    start = last = None
    for i,value in enumerate(score):
        if start is None:
            if value>=high:
                start = last = i
        elif value>=low:
            last=i
        elif i-last>gap:
            if last-start+1>=keep:
                result.append((start,last))
            start=last=None
    if start is not None and last-start+1>=keep:
        result.append((start,last))
    return result


def detect(raw):
    clip=np.mean((raw<=-1)|(raw>=127/128),axis=0)
    usable=np.isfinite(raw).all(axis=0)&(np.ptp(raw,axis=0)>1/128)&(clip<=.01)
    if usable.sum()<3:
        return np.zeros(len(raw)),np.zeros(len(raw)),usable
    centered=raw[:,usable]-np.median(raw[:,usable],axis=0)
    return (robust_score(np.sqrt(np.maximum(0,moving_mean(centered**2,21)))),
            robust_score(moving_mean(np.abs(centered),11)),usable)


def intervals(a,b,factor=1):
    return [('A',i,j) for i,j in runs(a>=4*factor) if j-i+1>=25]+[
        ('B',i,j) for i,j in hysteresis(b,4*factor,2*factor)]


def groups(candidates):
    groups_out=[]
    for method,a,b in sorted(candidates,key=lambda p:(p[1],p[2],p[0])):
        if not groups_out or a>groups_out[-1]['end']:
            groups_out.append(dict(start=a,end=b,members=[]))
        group=groups_out[-1]
        group['end']=max(b,group['end'])
        group['members'].append((method,a,b))
    for g in groups_out:
        m=g['members']
        g.update(agreement=False,iou=None,onset_diff=None,offset_diff=None)
        if len(m)==2 and m[0][0]!=m[1][0]:
            _,a,b=m[0]
            _,c,d=m[1]
            overlap=(min(b,d)-max(a,c)+1)/(max(b,d)-min(a,c)+1)
            g.update(iou=overlap,onset_diff=abs(a-c),offset_diff=abs(b-d),
                     agreement=overlap>=.5 and max(abs(a-c),abs(b-d))<=30)
    return groups_out


def row_sources(layout,a,b):
    """Map anchor-relative inclusive coordinates to original file rows; reject any escaped interval."""
    pieces=[]
    for fid,left,right,first in layout:
        lo,hi=max(a,left),min(b,right)
        if lo<=hi:
            pieces.append(dict(file_id=fid,first_row=first+lo-left,last_row=first+hi-left))
    if a>b or sum(v['last_row']-v['first_row']+1 for v in pieces)!=b-a+1:
        raise ValueError('Intervalo fuera de la vista continua')
    return pieces
