import json,sqlite3,shutil,hashlib
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from preflight import *
from generate_rpi_reports import book,digest
from analyze_rpi import statistics
def finish(out,long,qf,dims,effects):
    chart=HERE/'charts';chart.mkdir(exist_ok=True)
    mapped={4:'01_Baseline_RPI',5:'03_Agent_trajectories',6:'02_Agent_trajectories',7:'04_PR_group_RPI',8:'05_Age_group_RPI',9:'06_RPI_period_means',11:'08_RPI_and_risk_change',12:'09_Run_classifications',13:'10_A_B_exposure_change',16:'11_Profit_loss_behavior',17:'12_Run_direction_consistency',19:'13_RPI_threshold_sensitivity',21:'14_GL_and_trading'}
    for n,old in mapped.items():
        for ext in ['png','svg']:
            shutil.copyfile(out/'15_RPI_Charts'/(old+'.'+ext),chart/(f'{n:02d}_'+old[3:]+'.'+ext))
    def fig(n,name,source,count,draw):
        f,ax=plt.subplots(figsize=(10,5.4));draw(ax);ax.set_title(name.replace('_',' '))
        f.text(.02,.012,f'B V4 | {source} | n={count}',fontsize=8);f.tight_layout(rect=(0,.045,1,1))
        for ext in ('png','svg'):f.savefig(chart/(f'{n:02d}_'+name+'.'+ext),dpi=150)
        plt.close(f)
    base=pd.DataFrame(read(HERE/'personas/baseline.json')).set_index('agent_id')
    zh=['本金保全優先度','報酬追求程度','短期波動容忍度','損失容忍度','持倉集中容忍度','決策審慎程度','金融知識程度','商品複雜度容忍']
    def heat(ax):
        im=ax.imshow(base[zh].T,aspect='auto',vmin=1,vmax=5,cmap='viridis');ax.set_yticks(range(8),['Preserve','Return','Volatility','Loss','Concentration','Caution','Knowledge','Complexity']);ax.set_xticks(range(25),base.index,rotation=90);ax.figure.colorbar(im,label='Excel control (1–5)')
    fig(1,'Baseline_profiles','Frozen Excel',25,heat)
    cal=pd.read_csv(HERE/'calibration/raw.csv')
    fig(2,'Calibration_responses','Independent model calls',375,lambda ax:(cal.groupby('scenario_return')[list(DIMS)].mean().plot(ax=ax,marker='o'),ax.set(xlabel='Hypothetical five-day return (%)',ylabel='Self-rated control (1–5)')))
    co=read(HERE/'risk_coefficients_b_v4.json')['results']
    def error(ax):
        v=np.array([co[k]['beta'] for k in DIMS]);interval=np.array([co[k]['ci95_cluster_t'] for k in DIMS]).T
        ax.errorbar(range(3),v,yerr=[v-interval[0],interval[1]-v],fmt='o',capsize=5);ax.axhline(0,color='grey');ax.set_xticks(range(3),DIMS);ax.set_ylabel('Control points per return percentage point')
    fig(3,'Common_beta_and_95pct_cluster_CI','25 Agent clusters',25,error)
    agent=pd.read_excel(HERE/'21_B_RPI_Agent_Summary.xlsx').set_index('Agent_ID')
    fig(10,'Late_minus_early_RPI','Three runs per agent',25,lambda ax:(agent.Mean_Delta_RPI.plot.bar(ax=ax),ax.set_ylabel('RPI points')))
    means=long.groupby('Group').mean(numeric_only=True)
    fig(14,'Active_trade_risk','Daily active change averaged within accounts',150,lambda ax:(means.trade_induced_pp.plot.bar(ax=ax),ax.set_ylabel('Annualized volatility percentage points')))
    fig(15,'Account_allocation','60-day account means',150,lambda ax:(means[['stock_pct','equity_etf_pct','bond_etf_pct','cash_pct']].plot.bar(ax=ax),ax.set_ylabel('Percent of equity')))
    def disposition(ax):
        for j,metric in enumerate(('PGR','PLR')):
            for i,group in enumerate(('A','B')):
                available=pd.to_numeric(long.loc[long.Group.eq(group),metric],errors='raise').dropna()
                x=i+(j-.5)*.37
                if len(available):
                    ax.bar(x,available.mean(),width=.34,color=['#286c9e','#bc672c'][j])
                    ax.text(x,available.mean()+.025,f'n={len(available)}',ha='center',fontsize=8)
                else:
                    ax.text(x,.04,'NA\nn=0',ha='center',fontsize=8)
        from matplotlib.patches import Patch
        ax.legend(handles=[Patch(color=c,label=m) for c,m in zip(('#286c9e','#bc672c'),('PGR','PLR'))])
        ax.set(xticks=[0,1],xticklabels=['A','B'],ylim=(0,1.15),ylabel='Fraction')
    fig(18,'Disposition_effect','Agent-runs with a nonzero denominator for each rate',len(long),disposition)
    sens=pd.read_excel(HERE/'28_Risk_Exposure_Threshold_Sensitivity.xlsx')
    labels={'提高':'increase','降低':'decrease','穩定':'stable'}
    fig(20,'Exposure_thresholds','25 agent estimates',25,lambda ax:(pd.crosstab(sens.risk_threshold_pp,sens.exposure_direction.map(labels)).plot.bar(ax=ax),ax.set(xlabel='Annualized risk threshold (pp)',ylabel='Agents')))
    # Retain all three runs' values in the same workbook as the person-level summaries.
    ss=pd.read_excel(HERE/'17_Individual_RPI_Statistics.xlsx');tr=pd.read_excel(HERE/'18_RPI_Time_Series_Regression.xlsx')
    full=agent.reset_index().merge(base.reset_index().rename(columns={'agent_id':'Agent_ID'})[['Agent_ID']+zh],on='Agent_ID',validate='one_to_one')
    for field in ['RPI_early_mean','RPI_middle_mean','RPI_late_mean','Minimum_RPI','Maximum_RPI','Mean_Abs_Daily','Delta_RPI']:
        wide=ss.pivot(index='Agent_ID',columns='Run',values=field).add_prefix(field+'_')
        full=full.join(wide,on='Agent_ID')
    book(HERE,'21_B_RPI_Agent_Summary.xlsx',agents=full,all_runs=ss,dimensions=dims,trends=tr)
    # Evaluate HAC lag sensitivity without changing the primary lag.
    import statsmodels.api as sm
    dr=pd.read_csv(HERE/'08_Daily_RPI.csv');sensitivity=[]
    for (aid,r),g in dr.groupby(['agent_id','run_id']):
        for lag in (2,4,6):
            fit=sm.OLS(g.current_rpi,sm.add_constant(g.day_index)).fit(cov_type='HAC',cov_kwds={'maxlags':lag,'use_correction':True},use_t=True)
            sensitivity.append(dict(agent_id=aid,run_id=r,lag=lag,slope=fit.params['day_index'],low=fit.conf_int().loc['day_index',0],high=fit.conf_int().loc['day_index',1]))
    book(HERE,'18_RPI_Time_Series_Regression.xlsx',primary=tr,lag_sensitivity=pd.DataFrame(sensitivity))
    with sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True) as db:
        tabs=[r[0] for r in db.execute("select name from sqlite_master where type='table' order by name")]
        counts={t:db.execute('select count(*) from '+t).fetchone()[0] for t in tabs};assert counts['daily_rpi']==4500
    counts['raw_formal_packets']=len(list((HERE/'raw_responses').glob('R*/A*/????-??-??.json')))
    assert counts['raw_formal_packets']==4500
    assert len(list(chart.glob('*.svg')))==len(list(chart.glob('*.png')))==21
    (HERE/'31_B_Audit_Report.md').write_text('# B V4 稽核\n\n'+EXEC+'\n\n'+'\n'.join(f'- {k}　{v}' for k,v in counts.items())+'\n\n校準、前測與正式交易獨立儲存。運行前凍結檔案雜湊見 configs/formal_freeze.json。','utf8')
    (HERE/'32_B_Execution_Report.md').write_text('# B V4 執行結果\n\n'+str(HERE)+'\n\n'+EXP+'\n\n'+EXEC+'\n\n校準 375 次。三次正式 Run 各 1,500 個 Agent-Day。其餘計數見稽核報告。','utf8')
    def ids(mask):return '、'.join(full.loc[mask,'Agent_ID']) or '無'
    lines=['# B V4 研究結果','',f'模型與取樣版本見 01 設定，執行識別碼 {EXEC}。','']
    for k in ('一致積極化','一致保守化','相對穩定','部分一致','不穩定或方向不一致','混合變化'):
        lines.append('- '+k+'　'+ids(full.Run_Consistency==k))
    for pr,level in [('PR1','提高'),('PR2','提高'),('PR3','提高'),('PR3','降低'),('PR4','降低'),('PR5','降低')]:
        lines.append('- '+pr+' 三次平均 RPI '+level+'　'+ids((full.Original_Risk_Group==pr)&(full.RPI_Trend_Classification==level)))
    lines.append('- 狀態與曝險方向相反　'+ids(full.Combined_Classification.str.contains('不一致',na=False)))
    for k,v in co.items():lines.append(f"- {k} 共同係數 {v['beta']:.4f}，人格叢集 95% 區間 {v['ci95_cluster_t']}。")
    events=pd.read_excel(HERE/'25_Profit_Loss_Behavior_Analysis.xlsx',sheet_name='Experienced_agents')
    for sign in ['gain','loss']:
        g=events[(events.Group=='B')&(events.experience==sign)&(events.active_increases>0)]
        lines.append('- '+sign+' 後至少觀察到一次主動曝險增加　'+('、'.join(g.Agent_ID) or '無')+'。事件頻次及分母見 25 號工作簿。')
    for k in ('cumulative_return_pct','risk_annual_pct','trade_induced_pp','filled_orders'):
        rec=effects.loc[effects.metric.eq(k)].iloc[0];lines.append(f"- {k} 的 B 減 A 平均差 {rec.mean_B_minus_A:.4g}，人格 bootstrap 95% 區間 [{rec.ci_cluster_low:.4g}, {rec.ci_cluster_high:.4g}]。")
    lines+=['','各人三維變幅、三次 Run 及門檻敏感度見 16–29 號工作簿。研究限制與配對方法詳見 30 號方法文件。']
    (HERE/'33_B_Research_Report.md').write_text('\n'.join(lines)+'\n','utf8')
    files=[f for f in HERE.rglob('*') if f.is_file() and not set(f.relative_to(HERE).parts).intersection({'.venv_b_v4','__pycache__','.pytest_cache','mpl_cache'}) and f.name not in {'34_B_File_Manifest.csv','35_B_SHA256SUMS.txt'} and f.suffix!='.lock' and f.name not in ('workflow.log','reports.log')]
    manifest=[dict(path=f.relative_to(HERE).as_posix(),bytes=f.stat().st_size,sha256=digest(f)) for f in sorted(files)]
    pd.DataFrame(manifest).to_csv(HERE/'34_B_File_Manifest.csv',index=False,encoding='utf-8-sig')
    sums=[r['sha256']+'  '+r['path'] for r in manifest]+[digest(HERE/'34_B_File_Manifest.csv')+'  34_B_File_Manifest.csv']
    (HERE/'35_B_SHA256SUMS.txt').write_text('\n'.join(sums)+'\n','utf8')

