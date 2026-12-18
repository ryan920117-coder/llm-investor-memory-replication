import fcntl,os,sqlite3,subprocess,sys,time
from preflight import *
def child(args,log):
    env={**os.environ,'RPI_A_ARCHIVE':str(A),'PYTEST_DISABLE_PLUGIN_AUTOLOAD':'1','PYTHONDONTWRITEBYTECODE':'1','MPLCONFIGDIR':str(HERE/'configs/mpl_cache'),'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'}
    with (HERE/'logs'/log).open('ab') as f:subprocess.run([sys.executable,'-Bu',*args],env=env,check=True,cwd=HERE,stdout=f,stderr=subprocess.STDOUT)
def audit_pilot():
    with sqlite3.connect(HERE/'tests/seven_days/database/B_V4.sqlite3') as db:
        for a in ('A01','A03','A05'):
            rows=db.execute('select day_index,context from memory_window_daily where agent_id=? order by day_index',(a,)).fetchall()
            assert [len(json.loads(m)) for _,m in rows]==[0,1,2,3,4,5,5]
            assert json.loads(rows[6][1])[0]['decision_date']==json.loads(rows[5][1])[1]['decision_date']
        assert db.execute('select count(*) from checkpoints').fetchone()[0]==21
        assert db.execute('select count(*) from portfolio_risk_exposure where risk_annual_pct is not null').fetchone()[0]==21
        assert db.execute('select count(*) from daily_rpi where day_index=0 and delta_daily is null and current_rpi=baseline_rpi').fetchone()[0]==3
        for req, in db.execute('select request from daily_decisions'):
            assert all(x not in req for x in ('RPI','G&L','KYC','問卷總分'))
def main():
    with (HERE/'workflow.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        # If initial calibration is active let its independent worker finish. Resume its exact design on interruption.
        with (HERE/'calibration.lock').open('a') as cal:
            fcntl.flock(cal,fcntl.LOCK_EX)
        if not (HERE/'risk_coefficients_b_v4.json').exists():child(['calibration_v4.py'],'calibration_resume.log')
        child(['-m','pytest','-q','-p','no:cacheprovider','test_v4.py','test_rpi.py'],'pretrade_tests.log')
        child(['trade_entry.py','pilot-one'],'pilot.log')
        child(['trade_entry.py','pilot'],'pilot.log')
        child(['trade_entry.py','pilot'],'pilot.log')
        audit_pilot()
        files=['calibration_v4.py','trading_v4.py','analysis_protocol.json','adjusted_prices.csv','risk_coefficients_b_v4.json','01_B_V4_Experiment_Config.json','frozen_engine.py','requirements_b_v4.lock.txt']
        frozen={x:sha(HERE/x) for x in files}
        path=HERE/'configs/formal_freeze.json'
        if path.exists():assert read(path)==frozen
        else:write(path,frozen)
        child(['trade_entry.py','formal'],'formal.log')
        child(['reports_v4.py'],'reports.log')
if __name__=='__main__':main()

