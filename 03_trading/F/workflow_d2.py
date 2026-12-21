"""C2 / D3 V4 (full memory; D3 adds the no-filter group chat) workflow: GPU/model check -> unit tests -> real-model pilot (25 agents x 12 sessions, interrupted and resumed) -> gate -> freeze -> formal."""
import fcntl,json,os,sqlite3,sys,subprocess,shutil,hashlib
from pathlib import Path
from preflight import *
from setup_d2 import api
import chat
import history  # D3H
import emotion  # E
PILOT_ROOT=HERE/'tests/pilot_chat'
def check_endpoint(pin):
    """Raise RuntimeError('... occupied ...') when this GPU cannot take the whole model now; otherwise ensure it is resident."""
    if not (Path('/proc')/str(pin['pid'])).exists():raise RuntimeError('endpoint process missing '+str(pin['pid']))
    assert ('CUDA_VISIBLE_DEVICES='+pin['gpu_uuid']).encode() in (Path('/proc')/str(pin['pid'])/'environ').read_bytes().split(b'\0')
    tags=api(pin['endpoint'],'tags')['models']
    assert any(m['digest']==pin['digest'] and m['name']==pin['model'] for m in tags)
    from gpu_d import measure
    loaded=api(pin['endpoint'],'ps')['models'];params=read(HERE/'01_D2_V4_Experiment_Config.json')['inference_params']
    assert all(x['digest']==pin['digest'] for x in loaded)
    def bad(models):return not models or any(x.get('size_vram',0)<x.get('size',1) or x.get('context_length',params['num_ctx'])!=params['num_ctx'] for x in models)
    if loaded and bad(loaded):
        api(pin['endpoint'],'generate',dict(model=pin['model'],keep_alive=0),timeout=120)
        raise RuntimeError('GPU %d occupied: model partly on GPU or wrong context, unloaded'%pin['gpu_index'])
    if not loaded:
        gpu=measure()[pin['gpu_index']]
        if gpu.get('error') or gpu['free_MiB']<pin.get('min_free_MiB',0) or (not pin.get('min_free_MiB') and gpu['used_MiB']>2048):
            raise RuntimeError('GPU %d occupied by another workload'%pin['gpu_index'])
        # Warm load with the exact trading options so the runner is not rebuilt by the first decision request.
        api(pin['endpoint'],'generate',dict(model=pin['model'],prompt='',stream=False,options=dict(params)),timeout=900)
        loaded=api(pin['endpoint'],'ps')['models']
        if bad(loaded):
            api(pin['endpoint'],'generate',dict(model=pin['model'],keep_alive=0),timeout=120)
            raise RuntimeError('GPU %d occupied: model did not fit fully with num_ctx %d, unloaded'%(pin['gpu_index'],params['num_ctx']))
        print('MODEL RESIDENT',pin['gpu_name'],[(x['name'],x['size'],x['size_vram'],x.get('context_length')) for x in loaded],flush=True)
def verify_models():
    pin=read(HERE/'configs/pinned_endpoint.json');cfg=read(HERE/'01_D2_V4_Experiment_Config.json')
    assert pin.get('selected') and cfg['endpoint']==pin['endpoint'],'endpoint not selected or config not regenerated'
    check_endpoint(pin)
    emb=read(HERE/'configs/embedding.json')
    assert any(m['name']==emb['model'] and m['digest']==emb['digest'] for m in api(emb['endpoint'],'tags')['models'])
def wait_gpu():
    """Never stop another workload. Before the pilot, watch both candidate GPUs (GPU 1 = C card preferred, then GPU 0) every 5 minutes
    and fix the first one that can hold the whole model; once selected, pilot and formal stay on that GPU."""
    import time,datetime
    from gpu_d import measure
    while True:
        pin=read(HERE/'configs/pinned_endpoint.json')
        locked=pin.get('selected') and (PILOT_ROOT/'database/D2_V4.sqlite3').exists()
        cands=[pin] if locked else read(HERE/'configs/pinned_candidates.json')
        for c in cands:
            try:check_endpoint(c)
            except RuntimeError as err:
                if 'occupied' not in str(err) and 'missing' not in str(err):raise
                continue
            if not locked:
                c=dict(c,selected=True,selected_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
                for o in read(HERE/'configs/pinned_candidates.json'):
                    if o['endpoint']!=c['endpoint'] and api(o['endpoint'],'ps')['models']:api(o['endpoint'],'generate',dict(model=o['model'],keep_alive=0),timeout=120)
                write(HERE/'configs/pinned_endpoint.json',c)
                subprocess.run([sys.executable,'-B','setup_d2.py','check'],cwd=HERE,check=True)
                print('SELECTED GPU',c['gpu_index'],c['gpu_name'],c['endpoint'],flush=True)
            verify_models();return
        print('WAIT GPU occupied by another workload',time.strftime('%Y-%m-%dT%H:%M:%S%z'),measure(),flush=True);time.sleep(300)
def counts(path):
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        return {t:db.execute('select count(*) from '+t).fetchone()[0] for t in ('checkpoints','memory_reflections','chat_posts','chat_snapshots','chat_messages','chat_exposure','daily_decisions','transactions','long_memory','error_logs')}
def gate():
    """Read-only checks of the pilot database and files; returns the summary frozen with the formal configuration."""
    from frozen_engine import load_engine
    engine,c,m=load_engine(A);days=m['days'];agents=[f'A{i:02d}' for i in range(1,26)]
    members=read(HERE/'configs/chat_roster.json');ident=EXP+'_PILOT';n=12
    limit=read(HERE/'01_D2_V4_Experiment_Config.json')['inference_params'];limit=limit['num_ctx']-limit['num_predict']
    p=PILOT_ROOT/'database/D2_V4.sqlite3'
    with sqlite3.connect(p.as_uri()+'?mode=ro',uri=True) as db:
        db.execute('begin')
        cnt=lambda t:db.execute('select count(*) from '+t).fetchone()[0]
        from decision_d2 import CHAT,FULL_KEY,REFL_KEY
        assert cnt('checkpoints')==25*n and cnt('memory_reflections')==25
        assert (cnt('chat_posts'),cnt('chat_snapshots'),cnt('chat_messages'),cnt('chat_exposure'))==((25*n,n,25*n,25*n) if CHAT else (0,0,0,0))
        errs=db.execute("select type,count(*) from error_logs group by type").fetchall()
        assert not [t for t,_ in errs if t in ('INVALID','INVALID_CITATION','INVALID_CHAT_CITATION')],errs
        # Full memory: every decision prompt lists all earlier days of its own run in order and every reflection already available, nothing dropped.
        events={}
        for a,r in db.execute("select agent_id,event from memory_events where run_id='PILOT'"):e=json.loads(r);events[(a,e['day_index'])]=e
        refl={}
        for a,k,r in db.execute('select agent_id,id,record from long_memory'):
            r=json.loads(r)
            if r['kind']=='reflection':refl.setdefault(a,[]).append(r)
        full_tokens=[];longest=None
        for aid in agents:
            for i in range(n):
                prompt=read(PILOT_ROOT/'raw_prompts'/'PILOT'/aid/(days[i]+'.json'));obs=json.loads(prompt['messages'][1]['content'])
                assert obs[history.KEY]==history.block(days[i])[history.KEY] and history.window(days[i])[-1]==days[i]  # D3H: 60 days ending at the decision day, no later day
                assert obs[emotion.KEY]==emotion.block(read(PILOT_ROOT/'emotion_states'/'PILOT'/aid/(days[i]+'.json')))[emotion.KEY]  # E
                hist=obs[FULL_KEY];assert [h['decision_date'] for h in hist]==[events[(aid,j)]['decision_date'] for j in range(i)] and '最近五個交易日的個人經驗' not in obs
                assert all(h['reason']==events[(aid,j)]['reason'] and h['帳戶收盤價值']==events[(aid,j)]['equity_after'] for j,h in enumerate(hist))
                avail=sorted(x['id'] for x in refl.get(aid,[]) if x['available_at']<=days[i]);assert sorted(m['memory_id'] for m in obs[REFL_KEY])==avail
                assert ('投資人交流群組' in obs)==CHAT and ('used_chat_message_ids' in prompt['format']['properties'])==CHAT
                if i>=10:assert avail==['F10']
                full_tokens.append(len(enc(hist)))
                if longest is None or len(enc(hist))>longest[2]:longest=(aid,days[i],len(enc(hist)))
        qtok=[json.loads(r)['prompt_tokens'] for r, in db.execute('select record from query_embeddings')]
        assert len(qtok)==25*n and max(qtok)<limit
        if not CHAT:
            db.execute('rollback')
            rep=HERE/'reports';rep.mkdir(exist_ok=True)
            aid,day,_=longest;prompt=read(PILOT_ROOT/'raw_prompts'/'PILOT'/aid/(day+'.json'))
            row=db.execute("select response_raw from daily_decisions where agent_id=? and trade_date=? and run_id='PILOT'",(aid,day)).fetchone()[0]
            write(rep/'pilot_full_memory_example_last_day.json',dict(agent_id=aid,trade_date=day,prompt=prompt,response_raw=json.loads(row)))
            return dict(valid_pilot_days=25*n,reflections=25,chat=False,max_prompt_tokens=max(qtok),prompt_limit=limit,full_memory_chars_max=max(full_tokens),
                        example_last_day=[aid,day],orders={'day1':'forward','day2':'reversed','day3':'shuffled'})
        snaps={i:(json.loads(t),d) for i,t,d in db.execute('select day_index,snapshot,sha256 from chat_snapshots where run_id=? order by day_index',('PILOT',))}
        assert sorted(snaps)==list(range(n))
        for i,(snap,digest) in snaps.items():
            rebuilt=chat.build(db,ident,'PILOT',i,days,members,agents)
            assert rebuilt==snap and hashlib.sha256(enc(rebuilt).encode()).hexdigest()==digest and snap['trade_date']==days[i]
        orders={i:json.loads(o) for i,o in db.execute('select day_index,agent_order from execution_order where run_id=?',('PILOT',))}
        assert orders[0]==agents and orders[1]==agents[::-1] and orders[2]!=agents and sorted(orders[2])==agents
        posts={(a,d):json.loads(r) for a,d,r in db.execute('select agent_id,id,record from chat_posts')}
        status={k:sum(1 for r in posts.values() if r['status']==k) for k in ('valid','filtered','invalid')}
        post_tokens=[r['prompt_tokens'] for r in posts.values()];example_post=None
        for (aid,day),r in sorted(posts.items()):
            req=read(PILOT_ROOT/r['raw'])['request'];text=enc(req)
            assert chat.BLOCK not in text and chat.NEUTRAL not in text and req['messages'][0]['content']==chat.POST_SYSTEM
            # the post prompt is the decision context minus the chat block (memories may differ only by overflow pops)
            pobs=json.loads(req['messages'][1]['content']);dobs=json.loads(read(PILOT_ROOT/'raw_prompts'/'PILOT'/aid/(day+'.json'))['messages'][1]['content'])
            M=REFL_KEY
            assert {k:v for k,v in pobs.items() if k!=M}=={k:v for k,v in dobs.items() if k not in (M,chat.BLOCK)},'post context differs from decision context'
            if example_post is None and r['status']=='valid':example_post=(aid,day,req,read(PILOT_ROOT/r['raw'])['response_raw'])
        recs={(a,d):json.loads(r) for a,d,r in db.execute('select agent_id,id,record from chat_exposure')}
        assert len(recs)==25*n
        example=None;biggest=None;tokens=[];pops=0;cites=0;offered=0;chatmem=0;cite_days=0
        mems={(a,k):json.loads(r) for a,k,r in db.execute('select agent_id,id,record from long_memory')}
        promos={}
        for a,r in db.execute('select agent_id,record from memory_promotion_logs'):r=json.loads(r);promos.setdefault((a,r['id']),[]).append(r)
        for (aid,day),r in sorted(recs.items()):
            i=days.index(day);prompt=read(PILOT_ROOT/'raw_prompts'/'PILOT'/aid/(day+'.json'));obs=json.loads(prompt['messages'][1]['content'])
            tokens.append(r['prompt_tokens']);pops+=r['memory_pops'];cites+=len(r['valid_cited']);offered+=len(r['offered']);cite_days+=bool(r['valid_cited'])
            assert prompt['messages'][0]['content'].endswith(chat.SYSTEM_NOTE) and prompt['options']['num_ctx']==read(HERE/'configs/group.json')['num_ctx'] and prompt['options']['num_predict']==768
            rows,ids,others=chat.view(snaps[i][0],aid)
            assert obs[chat.BLOCK]==chat.block(rows)[chat.BLOCK] and r['offered']==ids and len(rows)==24 and aid not in [e['author_id'] for e in others]
            assert prompt['format']['properties']['used_chat_message_ids']['items'].get('enum',[])==ids
            mk=(aid,f'C{i+1:02d}')
            if r['valid_cited']:
                cm=mems[mk];chatmem+=1;txt=json.loads(cm['text'])
                # created Shallow on day i (FinMem fresh); a later Shallow->Intermediate(->Deep) promotion after repeated citation is normal FinMem
                # behaviour, so the current layer must be Shallow or reached through logged promotions that start at Shallow.
                promo=sorted((p['day'],p['old'],p['new']) for p in promos.get(mk,[]))
                assert r['chat_memory']==mk[1] and cm['kind']=='chat' and cm['origin']==i and cm['available_at']==day and len(txt['引用的群組訊息'])==len(r['valid_cited'])
                assert (cm['layer']=='Shallow' and not promo) or (promo and promo[0][1]=='Shallow' and promo[-1][2]==cm['layer'] and all(a[2]==b[1] for a,b in zip(promo,promo[1:])))
            else:assert mk not in mems and r['chat_memory'] is None
            row=db.execute('select response_raw from daily_decisions where agent_id=? and trade_date=? and run_id=?',(aid,day,'PILOT')).fetchone()[0]
            if example is None and len(ids)>=20:example=(aid,day,prompt,row)
            if biggest is None or r['prompt_tokens']>biggest[4]:biggest=(aid,day,prompt,row,r['prompt_tokens'])
        assert example is not None and max(tokens)<limit and max(post_tokens)<limit
        for q, in db.execute('select record from query_embeddings'):assert chat.BLOCK not in q and chat.NEUTRAL not in q
        mem_c=sum(len(json.loads(x)['offered']) for x, in db.execute('select record from query_embeddings'))
    rep=HERE/'reports';rep.mkdir(exist_ok=True)
    write(rep/'pilot_chat_example_decision_24_messages.json',dict(agent_id=example[0],trade_date=example[1],prompt=example[2],response_raw=json.loads(example[3])))
    write(rep/'pilot_chat_example_largest_prompt.json',dict(agent_id=biggest[0],trade_date=biggest[1],prompt_tokens=biggest[4],prompt=biggest[2],response_raw=json.loads(biggest[3])))
    if example_post:write(rep/'pilot_chat_example_post.json',dict(agent_id=example_post[0],trade_date=example_post[1],request=example_post[2],response_raw=json.loads(example_post[3])))
    return dict(valid_pilot_days=25*n,reflections=25,chat=True,full_memory_chars_max=max(full_tokens),posts=25*n,post_status=status,snapshots=n,messages_offered=offered,messages_cited=cites,agent_days_citing=cite_days,
                chat_memories=chatmem,memory_offered=mem_c,max_prompt_tokens=max(tokens),max_post_tokens=max(post_tokens),prompt_limit=limit,memory_pops=pops,
                example_decision=[example[0],example[1]],orders={'day1':'forward','day2':'reversed','day3':'shuffled'})
def probe():
    """Full memory must fit at day 60: measure the worst-case history built by setup with the pinned model's own tokenizer (num_predict 1)."""
    pr=read(HERE/'reports/full_memory_probe.json');pin=read(HERE/'configs/pinned_endpoint.json');params=read(HERE/'01_D2_V4_Experiment_Config.json')['inference_params']
    r=api(pin['endpoint'],'chat',dict(model=pin['model'],stream=False,think=False,messages=pr['messages'],options={**params,'num_predict':1}),timeout=1800)
    limit=params['num_ctx']-params['num_predict'];total=r['prompt_eval_count']+pr['overhead_tokens']
    write(HERE/'reports/full_memory_probe_result.json',dict(source=pr['source'],prompt_eval_count=r['prompt_eval_count'],overhead_tokens=pr['overhead_tokens'],total=total,limit=limit,fits=total<limit))
    print('FULL MEMORY PROBE',pr['source'],'tokens',r['prompt_eval_count'],'+',pr['overhead_tokens'],'limit',limit,flush=True)
    assert total<limit,('full memory does not fit',total,limit)
def main():
    with (HERE/'workflow.lock').open('a') as lk:
        fcntl.flock(lk,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(read(HERE/'configs/group.json')['group']+' workflow start',EXP,EXEC,os.getpid(),flush=True)
        wait_gpu();probe()
        with (HERE/'logs/tests.log').open('ab') as f:subprocess.run([sys.executable,'-Bm','pytest','-q','-p','no:cacheprovider','test_d2.py','test_finmem.py'],check=True,stdout=f,stderr=subprocess.STDOUT)
        print('TESTS PASSED',flush=True)
        from decision_d2 import run_sim
        pdb=PILOT_ROOT/'database/D2_V4.sqlite3'
        reuse=HERE/'configs/pilot_reuse.json'
        CTX_ONLY=('01_D2_V4_Experiment_Config.json','configs/group.json','workflow_d2.py')
        GRP=read(HERE/'configs/group.json')
        if GRP.get('pilot') is False:  # D3H: user 2026-12-18 「不用測試 直接做」 -> no pilot; unit tests and the context probe above still run
            result=dict(pilot='skipped',reason=GRP.get('pilot_reason'),num_ctx=GRP['num_ctx'],runs=GRP.get('runs'))
            print('PILOT SKIPPED (user decision)',json.dumps(result,ensure_ascii=False),flush=True)
        elif reuse.exists():
            # User decision 2026-12-14: no new pilot when only num_ctx changes. Every other frozen input must be byte-identical
            # to the source execution's freeze, whose pilot passed; its pilot summary is carried over and labelled as reused.
            r=read(reuse);src=read(Path(r['source'])/'configs/formal_freeze.json')
            diff=[f for f,h in src['files'].items() if f not in CTX_ONLY and sha(HERE/f)!=h]
            assert not diff,('pilot reuse refused, files differ from source freeze',diff)
            g_old=read(Path(r['source'])/'configs/group.json');g_new=read(HERE/'configs/group.json')
            assert {k:v for k,v in g_old.items() if k!='num_ctx'}=={k:v for k,v in g_new.items() if k!='num_ctx'},'group differs beyond num_ctx'
            result=dict(src['pilot'],pilot_reused_from=r['source'],pilot_reuse_reason=r['reason'],source_num_ctx=g_old['num_ctx'],num_ctx=g_new['num_ctx'])
            print('PILOT REUSED (no new pilot)',r['source'],'identical files',len(src['files'])-len(CTX_ONLY),flush=True)
        else:
            if not pdb.exists():
                run_sim(True,37);print('PILOT INTERRUPTED AT 37',counts(pdb),flush=True)
            run_sim(True);before=counts(pdb);run_sim(True);after=counts(pdb)
            assert before==after,('resume not idempotent',before,after)
            print('PILOT RESUME IDEMPOTENT',after,flush=True)
            result=gate();result['idempotent_counts']=after
        inputs=['01_D2_V4_Experiment_Config.json','06_Frozen_Risk_Coefficients.json','finmem_config.json','common.py','finmem.py','memory_io.py','decision_d2.py','chat.py',
                'adjusted_prices.csv','frozen_engine.py','analysis_protocol.json','requirements_d2.lock.txt','configs/embedding.json','configs/chat_spec.json',
                'configs/chat_roster.json','configs/reflection_addendum.json','chat_roster.csv','workflow_d2.py','preflight.py','configs/group.json','history.py','history_bars.json','emotion.py','emotion_spec.json']+(['configs/pilot_reuse.json'] if reuse.exists() else [])
        frozen=dict(files={p:sha(HERE/p) for p in inputs},pilot=result)
        dest=HERE/'configs/formal_freeze.json'
        if dest.exists():
            old=read(dest);assert old['files']==frozen['files'],'frozen files changed'
            assert {k:v for k,v in old['pilot'].items()}=={k:v for k,v in result.items()},'pilot gate differs'
        else:write(dest,frozen)
        wait_gpu();print('PILOT PASS',json.dumps(result,ensure_ascii=False),flush=True)
        run_sim(False)
        print('FORMAL COMPLETE',counts(DB),flush=True)
        pin=read(HERE/'configs/pinned_endpoint.json');api(pin['endpoint'],'generate',dict(model=pin['model'],keep_alive=0),timeout=120);print('MODEL UNLOADED',flush=True)
if __name__=='__main__':main()
