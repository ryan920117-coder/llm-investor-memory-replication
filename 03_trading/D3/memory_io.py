import datetime,hashlib,json,time
import numpy as np
from preflight import HERE,EXEC,enc,read,write
from setup_d2 import api
def stamp():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def tables(db):
    # One immutable record of each retrieval view; all inference state commits with the ledger.
    db.execute('create table if not exists memory_embeddings(hash text primary key,model_digest text,source_text text,embedding blob)')
    for name in ('long_memory','memory_retrieval_logs','memory_access_logs','memory_promotion_logs','memory_reflections','query_embeddings','embedding_usage'):
        db.execute(f'create table if not exists {name}(experiment_id text,execution_id text,agent_id text,run_id text,id text,record text,primary key(experiment_id,execution_id,agent_id,run_id,id))')
def scoped(db,table,group):
    return [json.loads(r[0]) for r in db.execute('select record from '+table+' where experiment_id=? and execution_id=? and agent_id=? and run_id=? order by id',group)]
def put(db,table,group,key,obj,update=False):
    sql=f'insert into {table} values(?,?,?,?,?,?)'
    if update:sql+=' on conflict(experiment_id,execution_id,agent_id,run_id,id) do update set record=excluded.record'
    db.execute(sql,(*group,key,enc(obj)))
def embed(db,root,text):
    conf=read(HERE/'configs/embedding.json');h=hashlib.sha256((conf['digest']+'\0'+text).encode()).hexdigest()
    row=db.execute('select embedding from memory_embeddings where hash=?',(h,)).fetchone()
    if row:return h,np.frombuffer(row[0],dtype='<f4'),True
    cache=root/'cache/embeddings'/h[:2]/(h+'.json')
    if cache.exists():data=read(cache)
    else:
        data=api(conf['endpoint'],'embed',dict(model=conf['model'],input=text,truncate=False,options={'num_gpu':0,'num_thread':4}),timeout=180)
        write(cache,data)
    v=np.asarray(data['embeddings'][0],dtype='<f4')
    assert v.shape==(conf['dimension'],) and np.isfinite(v).all() and np.linalg.norm(v)>0
    v/=np.linalg.norm(v)
    # Content cache is independent of the simulated account and may outlive an interrupted day.
    with db:db.execute('insert or ignore into memory_embeddings values(?,?,?,?)',(h,conf['digest'],text,v.tobytes()))
    return h,v,False
def packet(path,request):
    cfg=read(HERE/'01_D2_V4_Experiment_Config.json')
    if path.exists():
        pkt=read(path);assert pkt['request']==request and pkt['execution_id']==EXEC and pkt['digest']==cfg['A']['digest'];return pkt
    for retry in range(3):
        try:
            then=stamp();start=time.monotonic()
            body=api(cfg['endpoint'],'chat',request,timeout=600)
        except OSError as err:
            write(path.with_suffix(f'.{time.time_ns()}.error.json'),dict(error=str(err),utc=stamp()))
            if retry==2:raise
            time.sleep(3*(retry+1));continue
        pkt=dict(request=request,response_raw=enc(body),digest=cfg['A']['digest'],execution_id=EXEC,started=then,ended=stamp(),elapsed=time.monotonic()-start)
        write(path,pkt);return pkt

