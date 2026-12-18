"""Authenticate the Windows controller without recording a credential."""
from pathlib import Path
import json
import time
import sys
import psycopg
from psycopg.rows import dict_row

work=Path(__file__).resolve().parent
params=dict(host='127.0.0.1',port=5432,dbname='alpha',user='postgres',connect_timeout=8,
            application_name='ETFMEM_V2_A_controller',row_factory=dict_row,autocommit=True)

def connection():
    try:
        return psycopg.connect(**params)
    except psycopg.OperationalError as exc:
        if 'no password supplied' not in str(exc): raise
    import tkinter as tk
    from tkinter.simpledialog import askstring
    root=tk.Tk()
    root.withdraw()
    root.attributes('-topmost',True)
    try:
        while True:
            pw=askstring('新版 A 組｜alpha 資料庫登入','請在此輸入本機 PostgreSQL 的 postgres 密碼。僅用於本次連線。',parent=root,show='*')
            if not pw:sys.exit('Login cancelled.')
            try:return psycopg.connect(**params,password=pw)
            except psycopg.OperationalError as exc:
                if 'password authentication failed' not in str(exc):raise
            finally:del pw
    finally:root.destroy()

if __name__=='__main__':
    with connection() as db:
        state=db.execute("select current_database() db, current_user usr, inet_server_port() port").fetchone()
        if state['db']!='alpha':raise ValueError(state)
        (work/'alpha_connected.json').write_text(json.dumps(state),encoding='utf8')
        print('Authenticated to alpha.',flush=True)
        while not (work/'etf_controller.ready').exists():time.sleep(2)
        from etf_controller import run
        run(db)
