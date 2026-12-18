from pathlib import Path
import sys, time, traceback, os
from importlib import import_module

ROOT=Path(__file__).resolve().parent.parent/'outputs/research_outputs/ETFMEM_V2_A_NOMEMORY_QWEN38_Q8'
CODE=ROOT/'controller'
def run(db):
    sys.path.insert(0,str(CODE))
    while True:
        try:
            for name in ('study_v2','market_v2','daily_v2','report_v2'):
                sys.modules.pop(name,None)
            import_module('study_v2').main(db)
            return
        except Exception:
            trace=traceback.format_exc()
            (ROOT/'controller_error.txt').write_text(trace,encoding='utf8')
            print(trace,flush=True)
            marker=ROOT/'controller.retry'
            while not marker.exists():time.sleep(2)
            marker.unlink()
