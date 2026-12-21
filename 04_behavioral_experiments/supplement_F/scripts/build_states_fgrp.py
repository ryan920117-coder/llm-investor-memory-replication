"""F end states for the BFV1 scenarios (read only on all formal data), built with the original BFV1 D3 logic.

* F R1: persona + final account + dynamic risk values + all 60 daily records (+ cited group messages) + all reflections,
  exactly the D3 state format. The 60-day price history is a trading-day field like the same-day quotes and is not part of the
  state (account_obs builds the context from the frozen A request; the scenario supplies its own prices).
* Self-check: the same code rebuilds D3 R1 from the D3 formal database and must equal the original BFV1 state files byte for byte
  (context, memory ids, num_ctx); otherwise nothing is written.
* F only: the block 目前情緒狀態 the agent saw in every post and decision (same wording and frozen code, emotion.py of the F run, with the persona sensitivity), computed at the
  close of day 60. It is a state of the agent, so it belongs to the end state. Self-check: day-60 decision states are reproduced from the records.
* num_ctx 65536 = the D3 value used in BFV1, so the paired D3 / F prompts differ only in the state.
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bfcommon import *
import build_states as BS
sys.path.insert(0, str(F_DIR)); import emotion   # frozen F code (read only)

def build(db, ident, execution, aid, run, engine, m, people, beta, seeds, end_fill, cond):
    g = (ident, execution, aid, run); p = people[aid]
    ev = BS.events_of(db, g); st = BS.final_state(db, g)
    obs = BS.account_obs(engine, m, p, st, seeds[run]); now = BS.with_dynamic(obs, p, beta, ev)
    info = dict(experiment_id=ident, execution_id=execution, dynamic_risk={k: now[k] for k in BS.DIMS.values()})
    mem = BS.long_memory(db, g); full = []
    for e in ev:
        w = BS.record(e); w.update(拒單原因=e['rejection'], 帳戶收盤價值=e['equity_after'])
        cmem = mem.get(f"C{e['day_index'] + 1:02d}")
        if cmem:
            assert cmem['kind'] == 'chat' and cmem['origin'] == e['day_index'] and cmem['available_at'] <= end_fill
            w['當日引用的群組訊息'] = json.loads(cmem['text'])['引用的群組訊息']
        full.append(w)
    refl = sorted((x for x in mem.values() if x['kind'] == 'reflection' and x['available_at'] <= end_fill), key=lambda x: (x['origin'], x['id']))
    obs[BS.FULL_KEY] = full
    obs[BS.REFL_KEY] = [dict(memory_id=x['id'], layer=x['layer'], experience=x['text']) for x in refl]
    info.update(reflections=len(refl), chat_days=sum('當日引用的群組訊息' in w for w in full))
    return dict(condition=cond, run_id=run, agent_id=aid, context=obs, memory_ids=[x['id'] for x in refl], num_ctx=65536, info=info)

def main():
    checks = BS.verify_formal_sources(); print('formal source checks', checks, flush=True)
    if not all(checks.values()): raise SystemExit('formal prompt texts differ from the BFV1 copy; stop')
    engine, acfg, m = BS.load_engine(A_ARCHIVE)
    people = {p['agent_id']: p for p in read(A_ARCHIVE / 'shared/personas/agents.json')}
    co = read(D3_DIR / '06_Frozen_Risk_Coefficients.json'); beta = {k: co['results'][k]['beta'] for k in BS.DIMS}
    assert read(F_DIR / '06_Frozen_Risk_Coefficients.json') == co, 'F beta differs from D3'
    seeds = dict(zip(RUNS, acfg['seeds'])); end_fill = m['days'][60]
    # 1. self-check against the original BFV1 D3 R1 states
    db = BS.ro(D3_DIR / 'database/D2_V4.sqlite3'); ident, execution = BS.formal_ids(db)
    same = 0
    for aid in AGENTS:
        mine = build(db, ident, execution, aid, 'R1', engine, m, people, beta, seeds, end_fill, 'D3')
        orig = read(BFV1_DIR / f'states/D3/R1/{aid}.json')
        if not (mine['context'] == orig['context'] and mine['memory_ids'] == orig['memory_ids'] and mine['num_ctx'] == orig['num_ctx']):
            raise SystemExit(f'self-check failed: rebuilt D3 R1 {aid} differs from the original BFV1 state; nothing written')
        same += 1
    db.close(); print('self-check: rebuilt D3 R1 states identical to BFV1 originals', same, flush=True)
    # 2. F R1
    db = BS.ro(F_DIR / 'database/D2_V4.sqlite3'); ident, execution = BS.formal_ids(db, n=1500)
    manifest = dict(source=dict(path=str(F_DIR / 'database/D2_V4.sqlite3'), experiment_id=ident, execution_id=execution), states=[])
    for aid in AGENTS:
        st = build(db, ident, execution, aid, 'R1', engine, m, people, beta, seeds, end_fill, 'F')
        g = (ident, execution, aid, 'R1'); ev = BS.events_of(db, g)
        states = [json.loads(x[0]) for x in db.execute('select state from portfolio_daily where experiment_id=? and execution_id=? and agent_id=? and run_id=? order by day_index', g)]
        seen = read(F_DIR / f"emotion_states/R1/{aid}/{m['days'][59]}.json"); again = json.loads(json.dumps(emotion.compute(ev[:59], states[:59], m['days'], 59, aid)))
        assert seen == again, ('emotion state not reproduced', aid)
        est = emotion.compute(ev, states, m['days'], 60, aid); assert est['decision_day'] == end_fill
        st['context'].update(emotion.block(est)); st['info']['emotion'] = {k: est[k] for k in ('V', 'A', 'V_int', 'A_int', 'g_V', 'g_A')}
        assert max(st['context']) < SCEN_KEY and not any(k.startswith('近三個月歷史行情') for k in st['context'])
        path = HERE / f'states/F/R1/{aid}.json'; write(path, st)
        manifest['states'].append(dict(agent_id=aid, sha256=sha_file(path), chars=len(enc(st['context'])), reflections=st['info']['reflections'], chat_days=st['info']['chat_days']))
    write(HERE / 'states/manifest_F.json', manifest)
    print('F states written', len(manifest['states']), flush=True)

if __name__ == '__main__':
    main()
