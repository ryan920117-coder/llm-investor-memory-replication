"""Read committed progress and independently replay the archived formal decision packets."""
from collections import Counter
from daily_v2 import *

def watch():
    cfg=read(ROOT/'01_Experiment_Config.json')
    m=read(ROOT/'frozen/market.json')
    ps=read(ROOT/'frozen/agents.json')
    assert sha((ROOT/'frozen/market.json').read_bytes())==cfg['market_sha256']
    sets=[(i,r,p) for i in range(60) for r in range(1,4) for p in ps]
    states={}; actions=Counter();statuses=Counter();odd=0;n=0
    path=ROOT/'execution_status.json'
    while True:
        progress=read(ROOT/'progress.json')
        stop=progress['completed']
        for i,r,p in sets[n:stop]:
            run=f'R{r}';aid=p['agent_id']; key=(run,aid)
            packet=read(result_path(run,aid,i))
            prior=states.get(key) or {**initial(p),'initial_cash':p['initial_cash']}
            assert packet['request']==make_request(p,prior,m,i,36+r)
            assert packet['model_digest']==cfg['digest']
            order,err=parse(packet['response_raw'])
            states[key],tx,val=settle(prior,order,err,m,i)
            reconciled=D(val['equity'])-p['initial_cash']-D(val['realized'])-D(val['unrealized'])-D(val['dividends_earned'])
            assert abs(reconciled)<D('0.000001')
            actions[order['action'] if order else 'INVALID']+=1
            statuses[tx['status']]+=1;odd+=tx['odd_shares']>0;n+=1
        save(path,{'experiment_id':EXP,'formal_committed':n,'target':len(sets),'pilot_separate':3,
            'actions':dict(actions),'execution_status':dict(statuses),'filled_orders_with_odd_lots':odd,
            'independently_replayed':n,'checkpoint_time_utc':progress['last_update'],'final_outputs_verified':(ROOT/'final_counts.json').exists() and (ROOT/'13_A_Execution_Report.md').exists()})
        if n==4500 and (ROOT/'13_A_Execution_Report.md').exists():break
        time.sleep(45)
if __name__=='__main__':watch()
