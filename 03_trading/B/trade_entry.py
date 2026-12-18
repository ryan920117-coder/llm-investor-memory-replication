import sys
from preflight import *
from calibration_v4 import ready
from trading_v4 import run_trade
mode=sys.argv[1]
assert mode in ('formal','pilot','pilot-one')
if mode=='formal':
    f=read(HERE/'configs/formal_freeze.json')
    assert all(sha(HERE/k)==v for k,v in f.items())
ready()
run_trade(mode!='formal',1 if mode=='pilot-one' else None)

