"""Build the end-of-simulation context of every Agent x Run for A, B, C2, D3 (read-only on all formal data).

State = what the formal program would show the agent right after the 60th decision was settled, using each group's own
information access, with nothing written back anywhere:
  A  : persona (baseline risk values) + final account (formal A make_request fields); no memory.
  B  : A + dynamic risk values (formal profile(), last 5 events) + '最近五個交易日的個人經驗' (last 5 events, formal record fields).
  C2 : A + dynamic risk values + all 60 daily records (formal full-memory format incl. 拒單原因/帳戶收盤價值) + all reflections.
  D3 : C2 format + '當日引用的群組訊息' for days on which the agent validly cited group messages (formal chat memory C{day}).
Trading-day fields of the formal request that only make sense for a next-day order (決策日, 當日行情) are not included.
Run on the server:  <D3 venv python> build_states.py
"""
import csv, json, sqlite3, sys, hashlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bfcommon import *

sys.path.insert(0, str(D3_DIR))            # formal code (read only): preflight / common / frozen_engine
csv.field_size_limit(10**9)
import preflight
from common import profile
from frozen_engine import load_engine
RISK, DIMS = preflight.RISK, preflight.DIMS
FIELDS = ('decision_date', 'fill_date', 'action', 'symbol', 'quantity', 'reason', 'status', 'execution_price', 'filled_shares', 'commission',
          'tax', 'realized_pnl', 'unrealized_pnl', 'daily_return_pct', 'equity_change')
FULL_KEY, REFL_KEY, WORK_KEY = '過去所有交易日的個人經驗', '全部階段反思（長期記憶）', '最近五個交易日的個人經驗'
DROP_KEYS = ('決策日', '共同商品池與當日行情（代號、種類、開、高、低、收、成交量千股）')

def ro(p):
    db = sqlite3.connect(Path(p).as_uri() + '?mode=ro', uri=True); return db

def verify_formal_sources():
    """The prompt sentences copied into bfcommon must still be the formal ones."""
    out = {}
    d2 = (D3_DIR / 'decision_d2.py').read_text(encoding='utf8'); cm = (D3_DIR / 'common.py').read_text(encoding='utf8')
    out['FULL_NOTE in decision_d2.py'] = FULL_NOTE in d2
    out['MEMORY_NOTE in decision_d2.py'] = MEMORY_NOTE in d2
    out['RISK_NOTE in common.py'] = RISK_NOTE in cm
    out['record FIELDS in common.py'] = str(FIELDS).replace(' ', '') in cm.replace(' ', '')
    bsrc = '\n'.join(p.read_text(encoding='utf8', errors='replace') for p in B_DIR.glob('*.py'))
    out['RISK_NOTE in B formal sources'] = RISK_NOTE in bsrc
    out['WORK_KEY in B formal sources'] = WORK_KEY in bsrc
    out['record FIELDS in B formal sources'] = str(FIELDS).replace(' ', '') in bsrc.replace(' ', '')
    return out

def formal_ids(db, n=4500):
    rows = db.execute('select experiment_id, execution_id, count(*) from daily_decisions group by 1,2').fetchall()
    rows = [r for r in rows if not r[0].endswith('_PILOT')]
    assert len(rows) == 1 and rows[0][2] == n, rows
    return rows[0][0], rows[0][1]

def events_of(db, g):
    ev = [json.loads(r[0]) for r in db.execute('select event from memory_events where experiment_id=? and execution_id=? and agent_id=? and run_id=? order by day_index', g)]
    assert [e['day_index'] for e in ev] == list(range(60)), (g, len(ev))
    assert all(e['agent_id'] == g[2] and e['run_id'] == g[3] for e in ev)
    return ev

def final_state(db, g):
    r = db.execute('select state from portfolio_daily where experiment_id=? and execution_id=? and agent_id=? and run_id=? and day_index=59', g).fetchone()
    return json.loads(r[0])

def long_memory(db, g):
    return {x['id']: x for x in (json.loads(r[0]) for r in db.execute(
        'select record from long_memory where experiment_id=? and execution_id=? and agent_id=? and run_id=? order by id', g))}

def account_obs(engine, m, p, state, seed):
    req = engine.make_request(p, state, m, 59, seed)
    obs = json.loads(req['messages'][1]['content'])
    for k in DROP_KEYS: obs.pop(k)
    assert set(obs) == {'人格', '現金（元）', '目前持股', '各持股總成本含買進手續費（元）', '應收配息合計（元）'}, list(obs)
    return obs

def with_dynamic(obs, p, beta, events):
    now, risk, rpi = profile(p['agent_input'], beta, events[-5:], None)
    obs['人格'] = json.loads(json.dumps(obs['人格']))
    obs['人格'][RISK] = {k: (round(v, 4) if k in DIMS.values() else v) for k, v in now.items()}
    return now

def record(e): return {k: e[k] for k in FIELDS}

def main():
    checks = verify_formal_sources(); print('formal source checks', checks, flush=True)
    if not all(checks.values()): raise SystemExit('Formal prompt texts / record format differ from BFV1 copy; stop (see checks).')
    engine, acfg, m = load_engine(A_ARCHIVE)
    people = {p['agent_id']: p for p in read(A_ARCHIVE / 'shared/personas/agents.json')}
    assert sorted(people) == AGENTS
    co = read(D3_DIR / '06_Frozen_Risk_Coefficients.json'); beta = {k: co['results'][k]['beta'] for k in DIMS}
    seeds = dict(zip(RUNS, acfg['seeds']))
    end_fill = m['days'][60]
    bcfg = read(B_DIR / '01_B_V4_Experiment_Config.json')
    found = []
    def walk(o, path=''):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == 'num_ctx' and isinstance(v, int): found.append((path + '/' + k, v))
                walk(v, path + '/' + k)
    walk(bcfg); print('B config num_ctx entries', found, flush=True)
    vals = {v for _, v in found}
    if len(vals) != 1: raise SystemExit(f'B formal num_ctx not unique in config: {found}')
    b_ctx = vals.pop()
    c2g, d3g = read(C2_DIR / 'configs/group.json'), read(D3_DIR / 'configs/group.json')
    assert c2g['memory'] == d3g['memory'] == 'full' and not c2g['chat'] and d3g['chat']
    ctx = {'A': acfg['params']['num_ctx'], 'B': b_ctx, 'C2': c2g['num_ctx'], 'D3': d3g['num_ctx']}
    print('formal num_ctx', ctx, flush=True)
    manifest = dict(sources={}, num_ctx=ctx, states=[])
    # ---- A: sealed CSV exports
    acsv = A_ARCHIVE / 'experiments/A_NoMemory/csv/A_group_portfolio_daily.csv'
    manifest['sources']['A'] = dict(path=str(acsv), sha256=sha_file(acsv))
    astate = {}
    with open(acsv, encoding='utf8') as f:
        for r in csv.DictReader(f):
            if r['day_index'] == '59': astate[(r['agent_id'], r['run_id'])] = json.loads(r['state'])
    assert len(astate) == 75
    for run in RUNS:
        for aid in AGENTS:
            obs = account_obs(engine, m, people[aid], astate[(aid, run)], seeds[run])
            assert obs['人格'] == people[aid]['agent_input']
            save('A', run, aid, obs, [], ctx['A'], dict(source='A_group_portfolio_daily.csv day_index 59'), manifest)
    # ---- B, C2, D3: formal SQLite (read only)
    for cond, path in (('B', B_DIR / 'database/B_V4.sqlite3'), ('C2', C2_DIR / 'database/D2_V4.sqlite3'), ('D3', D3_DIR / 'database/D2_V4.sqlite3')):
        db = ro(path)
        tabs = {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
        need = {'daily_decisions', 'portfolio_daily', 'memory_events'} | ({'long_memory'} if cond != 'B' else set())
        if not need <= tabs: raise SystemExit(f'{cond}: missing tables {need - tabs}; tables={sorted(tabs)}')
        ident, execution = formal_ids(db)
        manifest['sources'][cond] = dict(path=str(path), experiment_id=ident, execution_id=execution, bytes=path.stat().st_size, mtime=path.stat().st_mtime)
        for run in RUNS:
            for aid in AGENTS:
                g = (ident, execution, aid, run); p = people[aid]
                ev = events_of(db, g); st = final_state(db, g)
                obs = account_obs(engine, m, p, st, seeds[run]); now = with_dynamic(obs, p, beta, ev)
                info = dict(experiment_id=ident, execution_id=execution, dynamic_risk={k: now[k] for k in DIMS.values()})
                if cond == 'B':
                    obs[WORK_KEY] = [record(e) for e in ev[-5:]]; mids = None
                else:
                    mem = long_memory(db, g); full = []
                    for e in ev:
                        w = record(e); w.update(拒單原因=e['rejection'], 帳戶收盤價值=e['equity_after'])
                        cmem = mem.get(f"C{e['day_index'] + 1:02d}")
                        if cond == 'D3' and cmem:
                            assert cmem['kind'] == 'chat' and cmem['origin'] == e['day_index'] and cmem['available_at'] <= end_fill
                            w['當日引用的群組訊息'] = json.loads(cmem['text'])['引用的群組訊息']
                        full.append(w)
                    if cond == 'C2': assert not any(x['kind'] == 'chat' for x in mem.values())
                    refl = sorted((x for x in mem.values() if x['kind'] == 'reflection' and x['available_at'] <= end_fill), key=lambda x: (x['origin'], x['id']))
                    obs[FULL_KEY] = full
                    obs[REFL_KEY] = [dict(memory_id=x['id'], layer=x['layer'], experience=x['text']) for x in refl]
                    mids = [x['id'] for x in refl]
                    info.update(reflections=len(refl), chat_days=sum('當日引用的群組訊息' in w for w in full))
                save(cond, run, aid, obs, mids, ctx[cond], info, manifest)
        db.close()
    write(HERE / 'states/manifest.json', manifest)
    print('states written', len(manifest['states']), flush=True)

def save(cond, run, aid, obs, mids, num_ctx, info, manifest):
    st = dict(condition=cond, run_id=run, agent_id=aid, context=obs, memory_ids=mids, num_ctx=num_ctx, info=info)
    path = HERE / 'states' / cond / run / f'{aid}.json'; write(path, st)
    manifest['states'].append(dict(condition=cond, run_id=run, agent_id=aid, sha256=sha_file(path), chars=len(enc(obs)), **{k: v for k, v in info.items() if k in ('reflections', 'chat_days')}))

if __name__ == '__main__':
    main()
