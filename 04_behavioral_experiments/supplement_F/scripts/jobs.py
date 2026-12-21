"""BFV1 job manifest (7,650 planned inferences) and deterministic request builder.

ORIG : 25 agents x 29 scenarios x 3 repetitions (fresh context each time, different seed)          = 2,175
A, C2, D3 : 25 x 19 (E01, E02, E03, E06) x 3 (repetition r uses formal run Rr's end state)       = 1,425 each
B    : 25 x 16 (E01, E02, E06) x 3                                                               = 1,200
Run:  python jobs.py            -> scenarios/jobs_manifest.jsonl, scenarios/benchmark_jobs.json, prompts/*.txt
"""
import json, random, sys, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bfcommon import *

SCEN = {s['scenario_id']: s for s in read(HERE / f"scenarios/scenarios_{CFG['scenario_version']}.json")['scenarios']}
PEOPLE = None
LETTERS = ['OPTION_A', 'OPTION_B', 'OPTION_C']
COND_ORDER = ['ORIG', 'A', 'B', 'C2', 'D3', 'F']   # grouped by num_ctx so the endpoint reloads the model at most once per condition

def people():
    global PEOPLE
    if PEOPLE is None:
        src = Path(os.environ.get('BF_PERSONAS', str(A_ARCHIVE / 'shared/personas/agents.json')))
        PEOPLE = {p['agent_id']: p for p in read(src)}
    return PEOPLE

def seed_of(job_id): return int(hashlib.sha256(f"{CFG['master_seed']}|seed|{job_id}".encode()).hexdigest()[:8], 16) & 0x7fffffff

def option_layout(job_id, s):
    """Random order of the answer options; codes for E04/E06 are assigned after shuffling (backend maps them back)."""
    rng = random.Random(f"{CFG['master_seed']}|opt|{job_id}")
    opts = [dict(o) for o in s['options']]
    if not opts: return []
    rng.shuffle(opts)
    if s['experiment_id'] in ('E04', 'E06'):
        for o, code in zip(opts, LETTERS): o['code'] = code
    return [dict(code=o['code'], meaning=o['meaning'], text=o['text'], role=o.get('role')) for o in opts]

def planned_jobs():
    jobs = []
    for cond in COND_ORDER:
        exps = CFG['conditions'][cond]['experiments']
        sids = [k for k, s in SCEN.items() if s['experiment_id'] in exps]
        cjobs = []
        for rep in (1, 2, 3):
            for aid in AGENTS:
                perm = list(sids); random.Random(f"{CFG['master_seed']}|perm|{cond}|{aid}|{rep}").shuffle(perm)
                for pos, sid in enumerate(perm, 1):
                    jid = f'{cond}|{sid}|{aid}|r{rep}'
                    s = SCEN[sid]
                    cjobs.append(dict(job_id=jid, condition=cond, experiment_id=s['experiment_id'], scenario_id=sid, pair_id=s.get('pair_id'),
                                      agent_id=aid, repetition=rep, state_run_id=None if cond == 'ORIG' else CFG['run_for_repetition'][str(rep)],
                                      scenario_order=pos, option_order=option_layout(jid, s), random_seed=seed_of(jid)))
        random.Random(f"{CFG['master_seed']}|exec|{cond}").shuffle(cjobs)
        for k, j in enumerate(cjobs): j['exec_rank'] = len(jobs) + k
        jobs += cjobs
    return jobs

def state_of(job):
    if job['condition'] == 'ORIG':
        return dict(context={'人格': people()[job['agent_id']]['agent_input']}, memory_ids=None, num_ctx=CFG['conditions']['ORIG']['num_ctx'])
    return read(HERE / 'states' / job['condition'] / job['state_run_id'] / f"{job['agent_id']}.json")

def build_request(job, state=None):
    state = state or state_of(job)
    s = SCEN[job['scenario_id']]; cond = job['condition']; c = CFG['conditions'][cond]
    user = dict(state['context']); assert SCEN_KEY not in user
    q = '投資情境：' + s['text']
    if s['answer'] == 'choice': q += '\n可選答案：\n' + '\n'.join(f"{o['code']}：{o['text']}" for o in job['option_order'])
    user[SCEN_KEY] = q + '\n作答方式：' + HOW[s['answer']]
    codes = [o['code'] for o in job['option_order']] or None
    fmt = schema(s['answer'], codes, state['memory_ids'] if cond in ('C2', 'D3', 'F') else None)
    num_ctx = state['num_ctx'] if cond != 'ORIG' else c['num_ctx']
    return dict(model=CFG['model'], think=CFG['think'], stream=CFG['stream'], format=fmt,
                options=dict(temperature=CFG['temperature'], num_ctx=num_ctx, num_predict=c['num_predict'], seed=job['random_seed']),
                messages=[dict(role='system', content=system_prompt(cond)), dict(role='user', content=enc(user))])

def benchmark_ids(jobs):
    rng = random.Random(f"{CFG['master_seed']}|benchmark")
    orig = [j for j in jobs if j['condition'] == 'ORIG']
    picked = []
    for e, k in CFG['benchmark']['per_experiment'].items():
        pool = sorted((j for j in orig if j['experiment_id'] == e), key=lambda j: j['job_id'])
        picked += rng.sample(pool, k)
    rng.shuffle(picked)
    picked.sort(key=lambda j: j['experiment_id'])          # interleave experiments across the three blocks
    blocks = {1: [], 2: [], 3: []}
    for i, j in enumerate(picked): blocks[CFG['benchmark']['concurrency_levels'][i % 3]].append(j['job_id'])
    return blocks

def main(with_states=True):
    jobs = planned_jobs()
    counts = {}
    for j in jobs: counts[j['condition']] = counts.get(j['condition'], 0) + 1
    assert counts == {'ORIG': 2175, 'A': 1425, 'B': 1200, 'C2': 1425, 'D3': 1425} and len(jobs) == 7650, counts
    assert len({j['job_id'] for j in jobs}) == 7650
    out = HERE / 'scenarios/jobs_manifest.jsonl'
    with open(out, 'w', encoding='utf8') as f:
        cache = {}
        for j in jobs:
            if j['condition'] != 'ORIG' and not with_states: j['prompt_hash'] = None
            else:
                key = (j['condition'], j['state_run_id'], j['agent_id'])
                if key not in cache: cache = {key: state_of(j)}
                j['prompt_hash'] = sha_text(enc(build_request(j, cache[key])))
            f.write(json.dumps(j, ensure_ascii=False) + '\n')
    write(HERE / 'scenarios/benchmark_jobs.json', benchmark_ids(jobs))
    pdir = HERE / 'prompts'
    for cond in COND_ORDER: (pdir / f'system_{cond}.txt').write_text(system_prompt(cond), encoding='utf8')
    (pdir / 'answer_instructions.json').write_text(json.dumps(HOW, ensure_ascii=False, indent=1), encoding='utf8')
    print('jobs', len(jobs), counts, 'manifest', out, flush=True)

# ---------------- supplement S2 (user request 2026-12-18): E04 framing for B, C2, D3 ----------------
# Same 6 formal E04 scenarios (scenarios_BFV1-S1.json), same prompt version, same per-group system prompt, state files and schema as the
# main run; only new (condition, scenario, agent, repetition) cells are added. Written to scenarios/jobs_manifest_S2.jsonl (main manifest untouched).
SUPPLEMENTS = {'S2': dict(conditions=['B', 'C2', 'D3'], experiments=['E04'], expected=1350)}
def supplementary_jobs(tag='S2'):
    spec = SUPPLEMENTS[tag]; jobs = []
    for cond in spec['conditions']:
        sids = [k for k, s in SCEN.items() if s['experiment_id'] in spec['experiments']]
        cjobs = []
        for rep in (1, 2, 3):
            for aid in AGENTS:
                perm = list(sids); random.Random(f"{CFG['master_seed']}|perm-{tag}|{cond}|{aid}|{rep}").shuffle(perm)
                for pos, sid in enumerate(perm, 1):
                    jid = f'{cond}|{sid}|{aid}|r{rep}'
                    s = SCEN[sid]
                    cjobs.append(dict(job_id=jid, supplement=tag, condition=cond, experiment_id=s['experiment_id'], scenario_id=sid, pair_id=s.get('pair_id'),
                                      agent_id=aid, repetition=rep, state_run_id=CFG['run_for_repetition'][str(rep)], prompt_version=CFG['prompt_version'],
                                      scenario_order=pos, option_order=option_layout(jid, s), random_seed=seed_of(jid)))
        random.Random(f"{CFG['master_seed']}|exec-{tag}|{cond}").shuffle(cjobs)
        for k, j in enumerate(cjobs): j['exec_rank'] = 100000 + len(jobs) + k
        jobs += cjobs
    assert len(jobs) == spec['expected'] and len({j['job_id'] for j in jobs}) == len(jobs), len(jobs)
    main_ids = {j['job_id'] for j in planned_jobs()}
    assert not main_ids & {j['job_id'] for j in jobs}, 'supplement job ids collide with the main manifest'
    return jobs

def state_file(job): return HERE / 'states' / job['condition'] / job['state_run_id'] / f"{job['agent_id']}.json"

def write_supplement(tag='S2'):
    jobs = supplementary_jobs(tag); missing = sorted({str(state_file(j).relative_to(HERE)) for j in jobs if not state_file(j).exists()})
    if missing: raise SystemExit(f'missing state checkpoints (no substitution with another run): {missing}')
    out = HERE / f'scenarios/jobs_manifest_{tag}.jsonl'
    with open(out, 'w', encoding='utf8') as f:
        cache = {}
        for j in jobs:
            key = (j['condition'], j['state_run_id'], j['agent_id'])
            if key not in cache: cache = {key: state_of(j)}
            j['state_snapshot_id'] = f"{state_file(j).relative_to(HERE).as_posix()}@{sha_file(state_file(j))[:16]}"
            j['prompt_hash'] = sha_text(enc(build_request(j, cache[key])))
            f.write(json.dumps(j, ensure_ascii=False) + '\n')
    counts = {}
    for j in jobs: counts[j['condition']] = counts.get(j['condition'], 0) + 1
    print('supplement', tag, 'jobs', len(jobs), counts, 'manifest', out, flush=True)

# ---------------- F add-on (user 2026-12-21 「跑情境測驗」), same rule as the D3H add-on ----------------
# F has one formal run (R1). Its 25 end states answer exactly the items D3 answered with its R1 states in repetition 1:
# main E01/E02/E03/E06 (19 scenarios) + S2 E04 (6 scenarios) = 25 x 25 = 625 jobs. Each F job copies the matching D3 job's
# scenario_order, option_order and random_seed, so the paired comparison differs only in the end state. Written to jobs_manifest_F.jsonl.
def fgrp_jobs():
    src = [j for j in planned_jobs() if j['condition'] == 'D3' and j['repetition'] == 1] + \
          [j for j in supplementary_jobs('S2') if j['condition'] == 'D3' and j['repetition'] == 1]
    out = []
    for k, j in enumerate(src):
        n = dict(j, job_id='F' + j['job_id'][2:], condition='F', supplement='F', paired_with=j['job_id'], exec_rank=200000 + k)
        out.append(n)
    assert len(out) == 625 and len({j['job_id'] for j in out}) == 625, len(out)
    return out

def write_fgrp():
    jobs = fgrp_jobs(); missing = sorted({str(state_file(j).relative_to(HERE)) for j in jobs if not state_file(j).exists()})
    if missing: raise SystemExit(f'missing F states: {missing}')
    with open(HERE / 'scenarios/jobs_manifest_F.jsonl', 'w', encoding='utf8') as f:
        cache = {}
        for j in jobs:
            key = (j['condition'], j['state_run_id'], j['agent_id'])
            if key not in cache: cache = {key: state_of(j)}
            j['state_snapshot_id'] = f"{state_file(j).relative_to(HERE).as_posix()}@{sha_file(state_file(j))[:16]}"
            j['prompt_hash'] = sha_text(enc(build_request(j, cache[key])))
            f.write(json.dumps(j, ensure_ascii=False) + '\n')
    print('F jobs', len(jobs), dict(collections.Counter(j['experiment_id'] for j in jobs)), flush=True)

if __name__ == '__main__':
    if '--fgrp' in sys.argv: write_fgrp(); sys.exit(0)
    if '--supplement' in sys.argv: write_supplement(sys.argv[sys.argv.index('--supplement') + 1])
    else: main(with_states='--no-states' not in sys.argv)
