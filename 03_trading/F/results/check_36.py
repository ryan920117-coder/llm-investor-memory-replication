import sqlite3,json,sys,pathlib
R=pathlib.Path(sys.argv[1]); g={}
for G in ('D3H','E','F'):
    db=sqlite3.connect('file:'+str(R/G/'database/D2_V4.sqlite3').replace('\\','/')+'?mode=ro',uri=True)
    g[G]={(a,i):json.loads(x)['action'] for a,i,x in db.execute("select agent_id,day_index,decision from daily_decisions")}
import pandas as pd
em=pd.read_csv('F組正式成果/F_每日情緒狀態.csv'); ac=[c for c in em.columns if 'agent' in c.lower() or '代理' in c][0]
gv=em.groupby(ac).g_V.first(); low=set(gv[gv<.8].index); print('low',len(low),'g range',gv.min(),gv.max(),'next',sorted(gv)[8:11])
d0=min(i for _,i in g['F'])
for G,D in g.items():
    b=[k for k,v in D.items() if v=='BUY']; print(G,'n',len(D),'buys',len(b),'day1',sum(i==d0 for _,i in b),'low9',sum(a in low for a,_ in b),'sell',sum(v=='SELL' for v in D.values()),'last buy day',max(i for _,i in b)-d0+1)
