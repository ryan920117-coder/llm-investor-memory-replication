import csv
import hashlib
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
EXP = 'ETFMEM_V4_F_EMOTIONTRAIT_FULLMEMORY_CHAT_NOFILTER_PRICEHIST60_MULTIDIM_RPI_QWEN38_Q8'
VERSION = 'A_20261205_v01'
A = Path.home()/'SinoPac_Financial_Research'/VERSION
EXEC = HERE.name
DB = HERE/'database/D2_V4.sqlite3'
DIMS = {'return_seeking':'報酬追求程度','volatility_tolerance':'短期波動容忍度','loss_tolerance':'損失容忍度'}
RISK = '風險特質控制值（1 至 5 分）'
def enc(obj): return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path): return json.loads(path.read_bytes())
def write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.pending')
    tmp.write_text(enc(obj),encoding='utf8')
    tmp.replace(path)
def tab(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as out:
        w=csv.DictWriter(out,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

