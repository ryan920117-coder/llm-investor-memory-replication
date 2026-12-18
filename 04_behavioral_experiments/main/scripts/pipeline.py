"""BFV1 pipeline: states -> jobs -> smoke -> resume check -> benchmark -> formal -> analysis -> completeness.
Each finished step is recorded in checkpoints/pipeline.json; re-running the pipeline continues after the last finished step.
Background:  nohup setsid PY -u scripts/pipeline.py >> logs/pipeline.log 2>&1 < /dev/null &
"""
import json, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bfcommon import *
PY = sys.executable; S = HERE / 'scripts'; STATE = HERE / 'checkpoints/pipeline.json'
def st(): return read(STATE) if STATE.exists() else dict(done=[], log=[])
def mark(step, **kw):
    s = st(); s['done'].append(step); s['log'].append(dict(step=step, time=time.strftime('%Y-%m-%d %H:%M:%S'), **kw)); write(STATE, s)
def fail(step, why):
    s = st(); s['failed'] = dict(step=step, why=why, time=time.strftime('%Y-%m-%d %H:%M:%S')); write(STATE, s); print('PIPELINE STOP', step, why, flush=True); sys.exit(1)
def run(*args):
    print('$', ' '.join(map(str, args)), flush=True); return subprocess.run([PY, '-u', *map(str, args)], cwd=HERE).returncode
def raw_count():
    p = HERE / 'raw_results/02_Raw_Responses.jsonl'; return sum(1 for _ in open(p, encoding='utf8')) if p.exists() else 0
def raw(): p = HERE / 'raw_results/02_Raw_Responses.jsonl'; return [json.loads(l) for l in open(p, encoding='utf8')] if p.exists() else []
s = st(); s.pop('failed', None); write(STATE, s)
if 'states' not in s['done']:
    if run(S / 'build_states.py'): fail('states', 'build_states.py failed')
    mark('states')
if 'jobs' not in st()['done']:
    if run(S / 'jobs.py'): fail('jobs', 'jobs.py failed')
    mark('jobs')
if run(S / 'bf_endpoint.py'): fail('endpoint', 'bf_endpoint.py refused or failed (see logs/pipeline.log)')
if 'smoke' not in st()['done']:
    rc = run(S / 'runner.py', '--smoke')
    import runner
    smoke = {j['job_id'] for j in runner.smoke_jobs(runner.manifest())}
    got = {r['job_id']: r for r in raw() if r['job_id'] in smoke}
    bad = {k: (v['status'], v.get('error_message')) for k, v in got.items() if v['status'] != 'success'}
    if rc or len(got) != len(smoke) or bad: fail('smoke', f'rc={rc} finished={len(got)}/{len(smoke)} non-success={bad}')
    mark('smoke', jobs=len(got), max_input_tokens=max(r['input_tokens'] for r in got.values()))
if 'resume_check' not in st()['done']:
    before = raw_count(); rc = run(S / 'runner.py', '--smoke'); after = raw_count()
    if rc or after != before: fail('resume_check', f'rc={rc}; re-running finished smoke jobs added {after - before} records (expected 0)')
    mark('resume_check', records=after)
if 'benchmark' not in st()['done']:
    if run(S / 'runner.py', '--benchmark'): fail('benchmark', 'runner --benchmark failed (see logs/events.jsonl)')
    mark('benchmark', chosen=read(HERE / 'reports/10_Execution_Benchmark.json')['chosen_concurrency'])
if 'formal' not in st()['done']:
    rc = run(S / 'runner.py', '--run')
    if rc: fail('formal', f'runner --run exit {rc} (stopped; resume by running the pipeline again)')
    mark('formal')
if 'analysis' not in st()['done']:
    if not (S / 'analyze.py').exists(): fail('analysis', 'scripts/analyze.py not deployed yet; formal inference is complete')
    if run(S / 'analyze.py'): fail('analysis', 'analyze.py failed')
    mark('analysis')
print('PIPELINE COMPLETE', flush=True)
