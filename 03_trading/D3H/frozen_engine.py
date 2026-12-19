"""Use the original verified A accounting and prompt implementations with the archived inputs."""
import ast
from copy import deepcopy
from decimal import Decimal
import hashlib
import json
import math
import re
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
from preflight import HERE, VERSION, enc, read, sha

def load_engine(archive):
    cfg=read(archive/'shared/configs/01_Experiment_Config.json')
    parent=archive/'shared/source_code'
    folder=HERE/'source_code/A_frozen'
    folder.mkdir(parents=True,exist_ok=True)
    for sub in ('market_lab_A_ETF/a_etf_engine.py','market_lab_A_ETF/engine_base.py','controller/daily_v2.py'):
        src=parent/sub
        dst=folder/src.name
        if not dst.exists(): shutil.copyfile(src,dst)
        assert sha(dst)==sha(src)
    sys.path.insert(0,str(folder))
    sys.path.insert(0,str(HERE/'python_deps'))
    import a_etf_engine
    text=(folder/'daily_v2.py').read_text(encoding='utf8')
    names={'initial','make_request','parse','settle','test_logic'}
    globals_={'CODES':cfg['symbols'],'MODEL':cfg['model'],'BASE':cfg['fees'],'D':Decimal,
              'S':a_etf_engine.base,'engine':a_etf_engine,'math':math,'deepcopy':deepcopy,'json':json,'enc':enc}
    chosen=ast.parse(text[text.index('SYMBOL='):text.index('def now(')]).body
    for block in re.split(r'(?m)(?=^def )',text):
        match=re.match(r'def (\w+)\(',block)
        if match and match.group(1) in names:
            chosen.extend(ast.parse(block).body)
    exec(compile(ast.Module(body=chosen,type_ignores=[]),str(folder/'daily_v2.py'),'exec'),globals_)
    market=archive/'shared/market_snapshot/market.json'
    assert sha(market)==cfg['market_sha256']
    return SimpleNamespace(**{k:globals_[k] for k in names}),cfg,read(market)

