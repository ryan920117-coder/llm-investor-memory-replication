"""F R1 (E + persona-specific emotion sensitivity) vs E R1 and vs D3H R1 (same 25 personas, seed 37, market): outcomes pre-registered in emotion_spec.json.
Inference unit: the 25 personas (one run per group). Wilcoxon signed-rank (pratt); Holm over the primary outcomes within each comparison."""
import sys,json,sqlite3,collections,statistics as st
from pathlib import Path
import numpy as np,pandas as pd
from scipy.stats import wilcoxon,spearmanr
R=dict(D3H=Path(sys.argv[1]),E=Path(sys.argv[2]),F=Path(sys.argv[3])); mk=json.load(open(sys.argv[4],encoding='utf8')); OUT=Path(sys.argv[5]); OUT.mkdir(parents=True,exist_ok=True)
days,inst=mk['days'],mk['instruments']; H=json.loads((R['F']/'history_bars.json').read_bytes()); bars,cal=H['bars'],H['days']; AG=[f'A{i:02d}' for i in range(1,26)]; close=lambda d,s:float(bars[d][s]['close_price'])
def load(r):
    db=sqlite3.connect('file:'+str(r/'database/D2_V4.sqlite3').replace('\\','/')+'?mode=ro',uri=True); g=lambda t,c:{(a,i):json.loads(x) for a,i,x in db.execute(f"select agent_id,day_index,{c} from {t} where run_id='R1'")}
    return dict(dec=g('daily_decisions','decision'),tx=g('transactions','execution'),state=g('portfolio_daily','state'),val=g('portfolio_daily','valuation'),risk={(a,i):float(x) for a,i,x in db.execute("select agent_id,day_index,risk_annual_pct from portfolio_risk_exposure where run_id='R1'")})
G={g:load(r) for g,r in R.items()}; out=[]
for g,X in G.items():
    for a in AG:
        for i in range(60):
            d=X['dec'][a,i]
            if d['action'] not in('BUY','SELL'):continue
            s0=X['state'][a,i-1] if i else X['state'][a,0]; cash=float(s0['cash']) if i else float(s0['initial_cash']); s=d['symbol'];day=days[i];k=cal.index(day);c=close(day,s);t=X['tx'][a,i]
            out.append(dict(group=g,agent_id=a,day_index=i,trade_date=day,action=d['action'],symbol=s,type=inst[s],quantity=d['quantity'],intended_amount=d['quantity']*c,intended_pct_cash=100*d['quantity']*c/cash,status=t['status'],error=t.get('error'),filled_amount=float(t.get('gross') or 0),new_20d_high=c>=max(close(x,s) for x in cal[k-20:k]),reason=d['reason']))
B=pd.DataFrame(out)
def agent(g):
    X=G[g];rows=[]
    for a in AG:
        init=float(X['state'][a,0]['initial_cash']);peak=init;mdd=0
        for i in range(60): eq=float(X['val'][a,i]['equity']);peak=max(peak,eq);mdd=max(mdd,100*(1-eq/peak))
        q=B[(B.group==g)&(B.agent_id==a)];b=q[q.action=='BUY'];l=b[b.day_index>0]
        rows.append(dict(agent_id=a,buy_orders=len(b),buys_day1=len(b)-len(l),buys_day2_60=len(l),sell_orders=int((q.action=='SELL').sum()),mean_intended_pct_cash=b.intended_pct_cash.mean() if len(b) else np.nan,share_20d_high_pct=100*b.new_20d_high.mean() if len(b) else np.nan,
          filled_total_pct_initial=100*b.filled_amount.sum()/init,return_pct=100*(eq/init-1),max_drawdown_pct=mdd,final_cash_pct=100*float(X['val'][a,59]['cash'])/eq,mean_risk_annual_pct=st.mean(X['risk'][a,i] for i in range(60))))
    return pd.DataFrame(rows).set_index('agent_id')
P={g:agent(g) for g in G}; c=P['D3H'].mean(); print('check D3H published: return %.5f (0.03057) mdd %.5f (0.44753) buys %.2f (2.24) cash %.3f (92.750) risk %.4f (1.1761)'%(c.return_pct,c.max_drawdown_pct,c.buy_orders,c.final_cash_pct,c.mean_risk_annual_pct)); print('check E published: buys',int(P['E'].buy_orders.sum()),'(55) return %.2f (0.26)'%P['E'].return_pct.mean())
PRIM=['mean_intended_pct_cash','buy_orders','share_20d_high_pct','sell_orders']; T=[]
for o in ('E','D3H'):
    r=[]
    for m in P['F'].columns:
        x,y=P['F'][m],P[o][m];ok=x.notna()&y.notna();d=(x-y)[ok];p=wilcoxon(x[ok],y[ok],zero_method='pratt').pvalue if ok.sum() and (d.abs()>1e-12).any() else np.nan
        r.append(dict(comparison='F vs '+o,metric=m,primary=m in PRIM,F=x[ok].mean(),other=y[ok].mean(),diff=d.mean(),n=int(ok.sum()),F_higher=int((d>1e-12).sum()),equal=int((d.abs()<=1e-12).sum()),F_lower=int((d<-1e-12).sum()),wilcoxon_p=p))
    q=sorted([z for z in r if z['primary']],key=lambda z:1 if np.isnan(z['wilcoxon_p']) else z['wilcoxon_p']);h=0
    for k,z in enumerate(q): h=max(h,min(1,(4-k)*(1 if np.isnan(z['wilcoxon_p']) else z['wilcoxon_p'])));z['holm_p']=h
    T+=r
T=pd.DataFrame(T); S=B[B.action=='BUY'].groupby('group').agg(buys=('symbol','size'),buyers=('agent_id','nunique'),day1=('day_index',lambda s:(s==0).sum()),rejected=('status',lambda s:(s!='FILLED').sum()),filled_sum=('filled_amount','sum'),mean_pct_cash=('intended_pct_cash','mean'),median_pct_cash=('intended_pct_cash','median'),high20=('new_20d_high',lambda s:100*s.mean())).reset_index()
Em=[]
for g in ('E','F'):
    for a in AG:
        for i in range(60):
            x=json.loads((R[g]/'emotion_states/R1'/a/(days[i]+'.json')).read_bytes()); Em.append(dict(group=g,agent_id=a,day_index=i,trade_date=days[i],V=x['V'],A=x['A'],V_int=x['V_int'],A_int=x['A_int'],g_V=x.get('g_V',1),g_A=x.get('g_A',1),action=G[g]['dec'][a,i]['action']))
Em=pd.DataFrame(Em); W=['情緒','心情','愉快','緊張','平靜','感受','焦慮']; Wc=pd.DataFrame([dict(group=g,**{q:sum(q in d['reason'] for d in G[g]['dec'].values()) for q in W}) for g in G])
rep=pd.DataFrame([dict(group=g,exact_repeat_reason=100*np.mean([G[g]['dec'][a,i]['reason']==G[g]['dec'][a,i-1]['reason'] for a in AG for i in range(1,60)])) for g in G])
pd.set_option('display.width',250);pd.set_option('display.max_columns',40)
print(T.round(3).to_string());print(S.round(2).to_string());print(rep.round(1).to_string());print(Wc.to_string())
for v in ('V_int','A_int'): print(Em[Em.day_index>0].groupby(['group',v]).size().unstack(0).fillna(0).astype(int).to_string())
print('last day V,A',Em[Em.day_index==59].groupby('group')[['V_int','A_int']].agg(lambda s:dict(collections.Counter(s))).to_string())
print('buys by day',{g:dict(collections.Counter(B[(B.group==g)&(B.action=="BUY")].day_index+1)) for g in G})
print(pd.DataFrame({g:P[g].buy_orders for g in P}).T.to_string()); print(B[B.group=='F'].drop(columns=['group']).to_string())
print('same action F-E %.4f F-D3H %.4f'%tuple(np.mean([G['F']['dec'][k]['action']==G[o]['dec'][k]['action'] for k in G['F']['dec']]) for o in ('E','D3H')))
with pd.ExcelWriter(OUT/'F_vs_E_vs_D延伸_R1配對比較.xlsx') as x:
    pd.DataFrame([dict(說明=t) for t in ['F R1 與 E R1、D延伸（D3H）R1：同一 25 位人格、同 seed 37、同市場。E＝D延伸＋情緒狀態；F＝E＋依人格調整的情緒敏感度。','推論單位為 25 位人格；每組只有一個 Run，Agent-Day 不是獨立樣本。Holm 校正只包含事前指定的 4 個主要指標。','F 在 GPU 1（RTX A6000）執行，D延伸與 E 在 GPU 0（RTX PRO 6000），硬體差異與組別差異無法分開。','情緒數值是研究者定義的帳戶函數，不代表模型真的有情緒。']]).to_excel(x,sheet_name='README',index=False)
    T.to_excel(x,sheet_name='Paired_Tests',index=False);S.to_excel(x,sheet_name='Buy_Summary',index=False);pd.concat([P[g].add_suffix('_'+g) for g in ('F','E','D3H')],axis=1).reset_index().to_excel(x,sheet_name='Agent_Pairs',index=False);B.sort_values(['group','day_index','agent_id']).to_excel(x,sheet_name='All_Buy_Sell',index=False);Em.to_excel(x,sheet_name='Emotion_Daily',index=False);rep.merge(Wc).to_excel(x,sheet_name='Reason_Text',index=False)
