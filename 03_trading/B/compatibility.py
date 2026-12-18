import json
from pathlib import Path
import pandas as pd
from preflight import *
def run():
    cfg=read(HERE/'01_B_V4_Experiment_Config.json');a=cfg['A'];q=read(HERE/'configs/verified_model.json')
    people=read(HERE/'trading_input_from_workbook.json');rows=[]
    for p in read(A/'shared/personas/agents.json'):
        aid=p['agent_id'];assert p['agent_input']==people[aid]
        rows.append(dict(agent_id=aid,hash_A=p['input_sha256'],fields_17=len(people[aid]['人物與財務背景']),controls_8=len(people[aid][RISK]),A_initial_cash=p['initial_cash'],initial_holdings='empty per frozen engine',verified_A_persona=True))
    model=[('model',q['model'],a['model']),('digest',q['digest'],a['digest']),('market',sha(A/'shared/market_snapshot/market.json'),a['market_sha256']),('prompt_persona_count',cfg['A_verified_agent_days'],4500)]
    assert all(x==y for _,x,y in model)
    with pd.ExcelWriter(HERE/'03_A_B_Compatibility_Report.xlsx') as w:
        pd.DataFrame(rows).to_excel(w,sheet_name='人格與資金',index=False)
        pd.DataFrame(model,columns=['條件','V4實測','A組']).to_excel(w,sheet_name='模型與行情',index=False)
        pd.DataFrame([dict(condition=k,shared_value=enc(a[k])) for k in ('fees','params','seeds','symbols')]).to_excel(w,sheet_name='凍結設定',index=False)
if __name__=='__main__':run()

