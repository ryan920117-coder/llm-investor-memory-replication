"""Read-only post hoc analysis. Run with --archive, --output and optional --db or --daily-csv."""
import argparse,csv,hashlib,json,sqlite3,sys,os
from pathlib import Path
from contextlib import closing
from importlib.metadata import version
import numpy as np
import pandas as pd
from openpyxl.styles import Alignment,Font,PatternFill
from openpyxl.utils import get_column_letter
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from analyze_rpi import ROOT,PROTOCOL,TARGET,KEY,RUNS,DIMS,baseline,daily,statistics,directions,consistency
from analyze_risk_exposure import load_accounts,exposure
from analyze_behavior_change import summary,combined,paired

def digest(f):
    h=hashlib.sha256()
    with f.open('rb') as stream:
        for block in iter(lambda:stream.read(1048576),b''):h.update(block)
    return h.hexdigest()
def book(out,name,**sheets):
    with pd.ExcelWriter(out/name,engine='openpyxl') as writer:
        for title,df in sheets.items():
            df.to_excel(writer,sheet_name=title,index=False,na_rep='NA')
            s=writer.sheets[title];s.freeze_panes='B2';s.auto_filter.ref=s.dimensions;s.sheet_view.showGridLines=False
            for cell in s[1]:cell.font=Font(name='Calibri',bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='27445C')
            for i,col in enumerate(df,1):
                length=max([0]+[len(str(x)) for x in df[col].head(100)])
                s.column_dimensions[get_column_letter(i)].width=min(60,max(15,length+1,len(str(col))+3))
def sql_inputs(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('pragma query_only=ON');db.execute('begin')
        if not db.execute('select 1 from experiment_config where experiment_id=?',(TARGET,)).fetchone():raise ValueError('V4 experiment ID missing from database')
        def get(name):return pd.read_sql_query('select * from '+name+' where experiment_id=?',db,params=(TARGET,))
        ds=get('dynamic_risk_states');dec=get('daily_decisions');tx=get('transactions');portfolio=get('portfolio_daily')
        if 'risk_state' in ds:
            for k in DIMS:
                if 'dynamic_'+k not in ds:ds['dynamic_'+k]=ds.risk_state.map(lambda s:json.loads(s)['dynamic_'+k])
        join=['experiment_id','agent_id','run_id','day_index']
        ds=ds.merge(dec[join+['decision_date']],on=join,how='left',validate='one_to_one')
        ds=ds.rename(columns={'agent_id':'Agent_ID','run_id':'Run','decision_date':'date'});ds['Day']=ds.day_index+1
        accounts=dec[join+['decision_date','fill_date','decision']].merge(tx[join+['execution']],on=join,validate='one_to_one').merge(portfolio[join+['state','valuation']],on=join,validate='one_to_one')
        return ds,accounts
def chart(out,name,draw,n,source,stage):
    fig,ax=plt.subplots(figsize=(11,5));draw(ax)
    ax.set_title(name.replace('_',' '));fig.text(.02,.015,f'{stage} | {source} | n={n}',fontsize=8);fig.tight_layout(rect=(0,.04,1,1));fig.savefig(out/(name+'.svg'));fig.savefig(out/(name+'.png'),dpi=140);plt.close(fig)
def run(args):
    a=args.archive;out=args.output;out.mkdir(parents=True,exist_ok=True)
    charts=out/'15_RPI_Charts';charts.mkdir(exist_ok=True)
    sources=[a/'shared/personas/agents.json',a/'shared/market_snapshot/market.json',ROOT/'adjusted_prices.csv',ROOT/'analysis_protocol.json']
    ad=a/'experiments/A_NoMemory/csv';sources += [ad/('A_group_'+x+'.csv') for x in ('daily_decisions','transactions','portfolio_daily')]
    if args.daily_csv:sources.append(args.daily_csv)
    if args.db:sources.append(args.db)
    hashes={str(p):digest(p) for p in sources if p!=args.db}
    base=baseline(a);market=json.loads(sources[1].read_bytes());prices=pd.read_csv(sources[2],dtype={'symbol':str})
    cfg=json.loads((a/'shared/configs/01_Experiment_Config.json').read_bytes())
    assert cfg['experiment_id']=='ETFMEM_V2_A_NOMEMORY_QWEN38_Q8' and cfg['market_sha256']==hashes[str(sources[1])]
    assert prices.symbol.nunique()==14
    ae,at=exposure(load_accounts(a),market,prices,'A')
    raw=accounts=None
    if args.db:raw,accounts=sql_inputs(args.db)
    if args.daily_csv:raw=pd.read_csv(args.daily_csv)
    dr=pd.DataFrame(columns=KEY+['date','experiment_id']+['dynamic_'+k for k in DIMS]+['Baseline_RPI','RPI_daily','RPI_delta_baseline','RPI_delta_daily','period'])
    stats=pd.DataFrame();fits=pd.DataFrame()
    if raw is not None and len(raw):
        dr=daily(raw,base)
        if not dr.apply(lambda x: x['date']==market['days'][int(x.Day)-1],axis=1).all():raise ValueError('V4 decision calendar mismatch')
        stats,fits=statistics(dr)
    ex,act=ae,at
    if accounts is not None and len(accounts):
        be,bt=exposure(accounts,market,prices,'B');ex=pd.concat([ae,be],ignore_index=True);act=pd.concat([at,bt],ignore_index=True)
    br,events=summary(ex,act)
    baseline_status='V4 actuals missing' if dr.empty else 'V4 measured'
    partial=len(dr)!=4500 or dr.RPI_daily.count()!=4500 or (ex.Group=='B').sum()!=4500
    stage='Interim' if partial else 'Complete'
    status=pd.DataFrame([dict(V4_RPI_rows=len(dr),V4_ledger_rows=int((ex.Group=='B').sum()),A_ledger_rows=len(ae),status=stage)])
    def save(n,df,**extra):
        book(out,n,Results=df,**extra,Data_coverage=status)
    save('01_Baseline_RPI_25_Agents.xlsx',base)
    dr.to_csv(out/'02_Daily_RPI.csv',index=False,encoding='utf-8-sig')
    save('03_Individual_RPI_Statistics.xlsx',stats if len(stats) else pd.DataFrame(columns=['Agent_ID','Run','n_valid','Delta_RPI']))
    save('04_RPI_Time_Series_Regression.xlsx',fits if len(fits) else pd.DataFrame(columns=['Agent_ID','Run','slope','SE_HAC','CI_low','CI_high','R_squared','trend_59','DW','residual_lag1']))
    ex['RPI_state']=np.nan
    arows=ex.Group.eq('A')
    ex.loc[arows,'RPI_state']=ex.loc[arows,'Agent_ID'].map(base.set_index('Agent_ID').Baseline_RPI)
    if not dr.empty:
        lookup=dr.set_index(KEY).RPI_daily
        brows=ex.Group.eq('B')
        ex.loc[brows,'RPI_state']=lookup.reindex(pd.MultiIndex.from_frame(ex.loc[brows,KEY])).to_numpy()
    ex.to_csv(out/'06_Portfolio_Risk_Exposure.csv',index=False,encoding='utf-8-sig')
    act.to_csv(out/'07_Trade_Induced_Risk_Change.csv',index=False,encoding='utf-8-sig')
    rows=[];sens=[];cons=[];runview=[]
    for rec in base.to_dict('records'):
        aid=rec['Agent_ID'];row=rec.copy()
        ss=stats.loc[stats.Agent_ID.eq(aid)].set_index('Run') if len(stats) else pd.DataFrame()
        ff=fits.loc[fits.Agent_ID.eq(aid)].set_index('Run') if len(fits) else pd.DataFrame()
        bb=br[(br.Group=='B')&(br.Agent_ID==aid)].set_index('Run')
        for ind,runid in enumerate(RUNS,1):
            s=ss.loc[runid] if runid in ss.index else {};b=bb.loc[runid] if runid in bb.index else {};f=ff.loc[runid] if runid in ff.index else {}
            for j,k in [('Early_RPI','RPI_early_mean'),('Late_RPI','RPI_late_mean'),('Delta_RPI','Delta_RPI')]:row[f'Run{ind}_'+j]=s.get(k,np.nan)
            runview.append(dict(Agent_ID=aid,Run=runid,Delta_RPI=s.get('Delta_RPI',np.nan),Delta_RPI_baseline=s.get('Delta_RPI_baseline',np.nan),slope=f.get('slope',np.nan),delta_risk=b.get('delta_risk',np.nan),nonmonotonic=f.get('nonmonotonic',None)))
        complete=len(ss)==3 and ss.complete.all()
        def agg(df,k,how='mean',valid=True):return getattr(df[k],how)() if valid and k in df and len(df)==3 and df[k].notna().all() else np.nan
        row.update(Mean_Delta_RPI=agg(ss,'Delta_RPI'),Minimum_RPI=agg(ss,'Minimum_RPI','min',complete),Maximum_RPI=agg(ss,'Maximum_RPI','max',complete),Mean_RPI_Range=agg(ss,'RPI_Range',valid=complete),Mean_RPI_Slope=agg(ff,'slope'),
            Early_RPI=agg(ss,'RPI_early_mean'),Late_RPI=agg(ss,'RPI_late_mean'),Early_Portfolio_Risk=agg(bb,'early_risk'),Late_Portfolio_Risk=agg(bb,'late_risk'),Portfolio_Risk_Change=agg(bb,'delta_risk'),
            Trade_Induced_Risk_Change=agg(bb,'active_total'),Equity_Weight_Change=agg(bb,'delta_equity'),Bond_Weight_Change=agg(bb,'delta_bond'),Cash_Weight_Change=agg(bb,'delta_cash'))
        row['Across_Run_Overall_Range']=row['Maximum_RPI']-row['Minimum_RPI']
        for rt in PROTOCOL['rpi_sensitivity']:
            dd=[directions(row[f'Run{i}_Delta_RPI'],rt) for i in (1,2,3)]
            cons.append(dict(Agent_ID=aid,threshold=rt,R1=dd[0],R2=dd[1],R3=dd[2],Run_Consistency=consistency(dd)))
            for et in PROTOCOL['risk_sensitivity_pp']:
                rd=directions(row['Mean_Delta_RPI'],rt);ed=directions(row['Portfolio_Risk_Change'],et);cc=combined(rd,ed)
                sens.append(dict(Agent_ID=aid,RPI_threshold=rt,risk_threshold_pp=et,RPI_direction=rd,exposure_direction=ed,Run_Consistency=consistency(dd),combined=cc))
                if rt==.25 and et==2:
                    row.update(Run_Consistency=consistency(dd),RPI_Trend_Classification=rd,Behavior_Trend_Classification=ed,Combined_Classification=cc)
        row['Passive_only']=bool(not bb.has_active_change.any() and row['Behavior_Trend_Classification'] in ('提高','降低')) if len(bb)==3 else None
        row['Data_Quality_Flag']='完整' if complete and len(bb)==3 and bb.n_days.eq(60).all() else '缺 V4 實測資料或完整視窗'
        rows.append(row)
    report=pd.DataFrame(rows);sensitivity=pd.DataFrame(sens);cr=pd.DataFrame(cons)
    save('05_Run_Consistency.xlsx',cr.loc[cr.threshold==.25],Run_values=pd.DataFrame(runview))
    save('08_Risk_Propensity_Behavior_Classification.xlsx',report[['Agent_ID','Mean_Delta_RPI','Portfolio_Risk_Change','Trade_Induced_Risk_Change','Passive_only','Combined_Classification','Data_Quality_Flag']])
    save('09_B_RPI_Agent_Summary.xlsx',report)
    import shutil
    shutil.copyfile(out/'09_B_RPI_Agent_Summary.xlsx',out/'B_RPI_Agent_Summary.xlsx')
    paired_runs,effects=paired(br,base)
    save('10_A_vs_B_Risk_Behavior_Comparison.xlsx',effects,Run_metrics=br,Paired_runs=paired_runs)
    summary_events=events.groupby(['Group','experience'],as_index=False).agg(n=('n','sum'),valid_actions=('n_valid_action','sum'),BUY=('BUY_count','sum'),SELL=('SELL_count','sum'),HOLD=('HOLD_count','sum'),active_increases=('active_increases','sum'))
    for k in ('BUY','SELL','HOLD'):summary_events[k+'_probability']=summary_events[k]/summary_events.valid_actions
    response_agents=events.groupby(['Group','Agent_ID','experience'],as_index=False).agg(events=('n','sum'),active_increases=('active_increases','sum'))
    saved=[]
    if len(dr) and (ex.Group=='B').any():
        decision=ex.loc[ex.Group=='B'].merge(act.loc[act.Group=='B',KEY+['net_invested_amount']],on=KEY,validate='one_to_one')
        for (aid,rr),ff in decision.groupby(['Agent_ID','Run']):
            for field in ('trade_induced_pp','net_invested_amount','turnover_pct','risk_annual_pct'):
                z=ff[['RPI_state',field]].dropna()
                saved.append(dict(Agent_ID=aid,Run=rr,outcome=field,n=len(z),correlation=z.RPI_state.corr(z[field]) if z.nunique().min()>1 else np.nan))
    save('11_Profit_Loss_Behavior_Analysis.xlsx',summary_events,Agent_run=events,Experienced_agents=response_agents,RPI_decision_association=pd.DataFrame(saved,columns=['Agent_ID','Run','outcome','n','correlation']))
    save('12_RPI_Threshold_Sensitivity.xlsx',sensitivity)
    for group,name in [('Original_Risk_Group','13_Risk_Group_Analysis.xlsx'),('Age_Group','14_Age_Group_Analysis.xlsx')]:
        agg=report.groupby(group,as_index=False).agg(n_roster=('Agent_ID','count'),n_V4_measured=('Mean_Delta_RPI','count'),Mean_Baseline=('Baseline_RPI','mean'),Mean_Delta_RPI=('Mean_Delta_RPI','mean'),Mean_Exposure_Change=('Portfolio_Risk_Change','mean'))
        save(name,agg)
    chart(charts,'01_Baseline_RPI',lambda ax:(ax.bar(base.Agent_ID,base.Baseline_RPI),ax.tick_params(axis='x',rotation=90),ax.set_ylabel('Baseline RPI (1–5)'),ax.set_ylim(0,5)),25,'Frozen Excel trading personas',stage)
    def bar_actions(ax):
        plotted=summary_events.set_index(['Group','experience'])[['BUY_probability','SELL_probability','HOLD_probability']]
        plotted.plot.bar(ax=ax);ax.set_ylabel('Decision probability');ax.tick_params(axis='x',rotation=20)
    chart(charts,'11_Profit_loss_behavior',bar_actions,len(ex),'Actual account histories and decisions',stage)
    from figures_v4 import other_figures
    other_figures(charts,stage,base,dr,report,br,events,cr,sensitivity,a)
    assert hashes=={p:digest(Path(p)) for p in hashes}
    for m in ['numpy','pandas','scipy','statsmodels','scikit-learn','matplotlib','openpyxl','pyarrow','pytest']:print(m,version(m))
    audit={'experiment_id':TARGET,'status':stage,'V4_database':str(args.db) if args.db else None,'A_days':len(ae),'V4_recorded_RPI_days':len(dr),'V4_valid_RPI_days':int(dr.RPI_daily.notna().sum()),'V4_account_days':int((ex.Group=='B').sum()),'A_missing_daily_risk':int(ae.risk_annual_pct.isna().sum()),'hashes_verified_before_and_after':hashes}
    (out/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),'utf8')
    (out/'17_RPI_Analysis_Audit.md').write_text('# RPI 追加分析稽核\n\n'+f"目標實驗 {TARGET}。A 組有 {len(ae)} 筆可驗證帳戶紀錄，缺少曝險估值 {audit['A_missing_daily_risk']} 筆。V4 收到 {len(dr)} 筆每日三維紀錄與 {audit['V4_account_days']} 筆帳戶紀錄。完整性狀態為 {stage}。各表的 NA 表示資料不足，不能解讀為穩定。處理前後已比對封存輸入雜湊，資料庫採 mode=ro、query_only 及一致讀取交易。實際輸入雜湊見 audit.json。\n",'utf8')
    import shutil
    shutil.copyfile(ROOT/'methodology.md',out/'16_RPI_Methodology.md')
    cols=['Agent_ID','Original_Risk_Group','Baseline_RPI','Early_RPI','Late_RPI','Mean_Delta_RPI','Portfolio_Risk_Change','Run_Consistency','Combined_Classification']
    console=report[cols].to_string(index=False,na_rep='NA',float_format=lambda x:f'{x:.3f}')
    print(console);(out/'Agent_summary.txt').write_text(console+'\n','utf8')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--archive',required=True,type=Path);ap.add_argument('--output',required=True,type=Path)
    group=ap.add_mutually_exclusive_group();group.add_argument('--db',type=Path);group.add_argument('--daily-csv',type=Path)
    run(ap.parse_args())

