from preflight import *
import sqlite3
print(EXP,EXEC)
if DB.exists():
    with sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True) as db:
        db.execute('begin')
        tables={r[0] for r in db.execute("select name from sqlite_master where type='table'")}
        n=lambda t,clause='',args=():db.execute('select count(*) from '+t+clause,args).fetchone()[0] if t in tables else 0
        print('Calibration',n('risk_calibration_multidimensional'),'/375')
        for run in ('R1','R2','R3'):print(run,n('checkpoints',' where run_id=?',(run,)),'/1500')
        print('Formal',n('checkpoints'),'/4500','RPI',n('daily_rpi'),'exposure valid',n('portfolio_risk_exposure',' where risk_annual_pct is not null'))
        print('Trade errors/rejections',n('error_logs'),'API errors',sum(1 for _ in HERE.rglob('*.error.json')))
p=HERE/'tests/seven_days/database/B_V4.sqlite3'
if p.exists():
    with sqlite3.connect(p.as_uri()+'?mode=ro',uri=True) as db:print('Pilot',db.execute('select count(*) from checkpoints').fetchone()[0],'/21')

