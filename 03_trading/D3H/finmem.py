"""FinMem memory isolation, scoring and transitions. Day indices are trading sessions."""
import math
import numpy as np
LAYERS=('Shallow','Intermediate','Deep')
Q=dict(zip(LAYERS,(14,90,365)))
ALPHA=dict(zip(LAYERS,(.900,.967,.988)))
def fresh(mid,kind,day,available,text,ret=0):
    layer='Deep' if kind=='reflection' else 'Shallow'
    return dict(id=mid,kind=kind,origin=day,available_at=available,layer=layer,entered=day,base_day=day,base=80. if kind=='reflection' else 40+40*min(abs(ret)/2,1),refs=0,mid_refs=0,active=True,text=text,ret=ret)
def score(m,day,vector,query):
    layer=m['layer'];age=day-m['entered'];elapsed=day-m['base_day']
    if min(age,elapsed)<0:raise ValueError('future memory')
    rec=math.exp(-age/Q[layer]);raw=m['base']*ALPHA[layer]**elapsed
    sim=float(np.clip(np.dot(vector,query),-1,1));rel=(1+sim)/2;imp=min(1.,max(0.,raw/100))
    return dict(recency=rec,similarity=sim,relevancy=rel,importance_raw=raw,importance=imp,total=rec+rel+imp,expired=rec<.05 or raw<5)
def retrieve(memories,day,date,query,vectors):
    rows=[]
    for m in memories:
        if not m['active'] or m['available_at']>date:continue
        s=score(m,day,vectors[m['id']],query)
        duplicate=m['kind']=='event' and m['origin']>=day-5
        rows.append(dict(id=m['id'],kind=m['kind'],layer=m['layer'],origin=m['origin'],original_age=day-m['origin'],available_at=m['available_at'],gain_loss='gain' if m['ret']>1e-6 else 'loss' if m['ret']< -1e-6 else 'flat',duplicate=duplicate,eligible=not (duplicate or s['expired']),selected=False,injected=False,cited=False,rank=None,**s))
    for layer in LAYERS:
        ranked=sorted((r for r in rows if r['eligible'] and r['layer']==layer),key=lambda r:(-r['total'],r['id']))
        for j,r in enumerate(ranked,1):r.update(rank=j,selected=j<=2)
    return rows
def transition(m,r,day):
    if r['expired']:m['active']=False;return 'inactive'
    if not r['cited']:return None
    if not r['injected']:raise ValueError('not injected')
    old=m['layer'];m['refs']+=1;m['mid_refs']+=old=='Intermediate'
    m.update(base=min(100,r['importance_raw']+5),base_day=day)
    if old=='Shallow' and m['refs']>=2:m.update(layer='Intermediate',entered=day)
    elif old=='Intermediate' and m['refs']>=4 and m['mid_refs']>=1:m.update(layer='Deep',entered=day)
    return 'promoted' if m['layer']!=old else 'cited'
def ids_valid(ids,offered):
    return isinstance(ids,list) and all(isinstance(x,str) for x in ids) and len(set(ids))==len(ids) and set(ids)<=set(offered)

