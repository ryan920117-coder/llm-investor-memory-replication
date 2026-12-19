"""BFV1 D3H add-on: states -> prompt-equivalence check -> jobs -> run (resume = run again). State in checkpoints/d3h.json.
Background:  nohup setsid PY -u scripts/run_d3h.py >> logs/run_d3h.log 2>&1 < /dev/null &
No answer is regenerated because of its content; only technical failures are retried (runner rules, unchanged).
"""
import json, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bfcommon import *
PY = sys.executable; S = HERE / 'scripts'; STATE = HERE / 'checkpoints/d3h.json'
def st(): return read(STATE) if STATE.exists() else dict(done=[], log=[])
def mark(step, **kw):
    s = st(); s['done'].append(step); s['log'].append(dict(step=step, time=time.strftime('%Y-%m-%d %H:%M:%S'), **kw)); write(STATE, s)
def fail(step, why):
    s = st(); s['failed'] = dict(step=step, why=why, time=time.strftime('%Y-%m-%d %H:%M:%S')); write(STATE, s); print('D3H STOP', step, why, flush=True); sys.exit(1)
def run(*args):
    print('$', ' '.join(map(str, args)), flush=True); return subprocess.run([PY, '-u', *map(str, args)], cwd=HERE).returncode

s = st(); s.pop('failed', None); write(STATE, s)
if 'states' not in s['done']:
    if run(S / 'build_states_d3h.py'): fail('states', 'build_states_d3h.py failed (self-check or source problem)')
    mark('states')
if 'equivalence' not in st()['done']:
    # The copied job builder must reproduce, for every D3 repetition-1 job, the prompt hash recorded in the original BFV1 manifests.
    import jobs as J
    orig = {}
    for f in ('jobs_manifest.jsonl', 'jobs_manifest_S2.jsonl'):
        for l in open(BFV1_DIR / 'scenarios' / f, encoding='utf8'):
            j = json.loads(l)
            if j['condition'] == 'D3' and j['repetition'] == 1: orig[j['job_id']] = j
    mine = [j for j in J.planned_jobs() if j['condition'] == 'D3' and j['repetition'] == 1] + \
           [j for j in J.supplementary_jobs('S2') if j['condition'] == 'D3' and j['repetition'] == 1]
    bad = []
    for j in mine:
        o = orig.get(j['job_id'])
        stt = read(BFV1_DIR / f"states/D3/R1/{j['agent_id']}.json")
        h = sha_text(enc(J.build_request(j, stt)))
        if o is None or h != o['prompt_hash'] or j['option_order'] != o['option_order'] or j['random_seed'] != o['random_seed'] or j['scenario_order'] != o['scenario_order']:
            bad.append(j['job_id'])
    if len(orig) != 625 or len(mine) != 625 or bad: fail('equivalence', f'orig {len(orig)} mine {len(mine)} mismatched {bad[:5]}')
    mark('equivalence', d3_jobs_reproduced=len(mine))
if 'jobs' not in st()['done']:
    if run(S / 'jobs.py', '--d3h'): fail('jobs', 'jobs.py --d3h failed')
    mark('jobs')
if 'run' not in st()['done']:
    t0 = time.time(); rc = run(S / 'runner.py', '--run', '--set', 'D3H', '--workers', '1')
    if rc: fail('run', f'runner exit {rc} (resume by running run_d3h.py again)')
    mark('run', minutes=round((time.time() - t0) / 60, 1))
print('D3H BF COMPLETE', flush=True)
