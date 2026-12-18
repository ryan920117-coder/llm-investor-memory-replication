"""BFV1 supplement S2 (user request 2026-12-18): E04 framing for B, C2, D3 + extended E06 break-even / house-money analysis.

Steps (state in checkpoints/supplement_S2.json; re-running continues after the last finished step):
  inspect  -> existing E04/E06 counts, state checkpoints, scenario checks, throughput estimate (logs/supplement_S2_inspect.json)
  jobs     -> scenarios/jobs_manifest_S2.jsonl (1,350 new jobs; main manifest untouched)
  endpoint -> scripts/bf_endpoint.py (reuses the running BFV1 endpoint)
  run      -> runner.py --run --set S2 (own raw file raw_results/02_Raw_Responses_S2.jsonl; resume = run again)
  analysis -> analyze_supp.py (new reports/figures; earlier reports are kept)
Background:  nohup setsid PY -u scripts/supplement.py >> logs/supplement_S2.log 2>&1 < /dev/null &
"""
import json, statistics, subprocess, sys, time
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bfcommon import *
import jobs as J

TAG = 'S2'; PY = sys.executable; S = HERE / 'scripts'
STATE = HERE / f'checkpoints/supplement_{TAG}.json'
def st(): return read(STATE) if STATE.exists() else dict(done=[], log=[])
def mark(step, **kw):
    s = st(); s['done'].append(step); s['log'].append(dict(step=step, time=time.strftime('%Y-%m-%d %H:%M:%S'), **kw)); write(STATE, s)
def fail(step, why):
    s = st(); s['failed'] = dict(step=step, why=why, time=time.strftime('%Y-%m-%d %H:%M:%S')); write(STATE, s); print('SUPPLEMENT STOP', step, why, flush=True); sys.exit(1)
def run(*args):
    print('$', ' '.join(map(str, args)), flush=True); return subprocess.run([PY, '-u', *map(str, args)], cwd=HERE).returncode

def inspect():
    raw = [json.loads(l) for l in open(HERE / 'raw_results/02_Raw_Responses.jsonl', encoding='utf8')]
    fin = {r['job_id']: r for r in raw if r.get('status') in ('success', 'parse_error', 'invalid_value', 'context_overflow', 'incomplete')}
    cnt = lambda e: {c: dict(final=sum(1 for r in fin.values() if r['condition'] == c and r['experiment_id'] == e),
                             success=sum(1 for r in fin.values() if r['condition'] == c and r['experiment_id'] == e and r['status'] == 'success'))
                     for c in ('ORIG', 'A', 'B', 'C2', 'D3')}
    e04, e06 = cnt('E04'), cnt('E06')
    missing = [f'{c}/R{r}/{a}.json' for c in ('A', 'B', 'C2', 'D3') for r in (1, 2, 3) for a in AGENTS if not (HERE / f'states/{c}/R{r}/{a}.json').exists()]
    # E04 design check: each positive/negative pair must have identical economics; only the framed option's wording differs
    sc = J.SCEN; pairs = defaultdict(dict); issues = []
    for s in sc.values():
        if s['experiment_id'] == 'E04': pairs[s['pair_id']][s['frame']] = s
    for pid, d in sorted(pairs.items()):
        if set(d) != {'positive', 'negative'}: issues.append(f'{pid}: frames {sorted(d)}'); continue
        p, n = d['positive'], d['negative']
        if p['econ'] != n['econ']: issues.append(f'{pid}: economics differ')
        if p['text'] != n['text']: issues.append(f'{pid}: stem differs')
        po = {o['role']: o for o in p['options']}; no = {o['role']: o for o in n['options']}
        if set(po) != {'framed', 'alternative'} or set(no) != set(po): issues.append(f'{pid}: options incomplete'); continue
        if po['alternative']['text'] != no['alternative']['text'] or po['alternative']['meaning'] != no['alternative']['meaning']: issues.append(f'{pid}: alternative differs')
        if po['framed']['meaning'] != no['framed']['meaning']: issues.append(f'{pid}: framed option meaning differs')
        if po['framed']['text'] == no['framed']['text']: issues.append(f'{pid}: framed wording identical')
    eq = read(HERE / 'scenarios/equivalence_checks.json'); eqf = [c for c in eq if not c.get('passed', False)]
    # E06 compliance with the 2026-12-18 wording (reported, not re-run)
    e06s = [s for s in sc.values() if s['experiment_id'] == 'E06']
    e06_notes = ['decision codes: existing E06 used OPTION_A/OPTION_B/OPTION_C (assigned after shuffling, mapping saved in option_order); the 2026-12-18 text writes A/B/C',
                 'scenario text does not repeat "no transaction cost / tax" or "probabilities are known and credible"; the wording is identical across the three prior conditions',
                 'amounts, options, expected values (0) and standard deviations (10,000) match the 2026-12-18 specification; backend meanings SAFE / RISK_NO_BREAK_EVEN / RISK_BREAK_EVEN = SAFE / RISK_1 / RISK_2']
    # throughput estimate from the main run (block-consecutive order for C2/D3)
    lat = defaultdict(list); first = defaultdict(list); rest = defaultdict(list); seen = set()
    for r in sorted((r for r in fin.values() if r.get('phase') == 'formal'), key=lambda r: r['timestamp']):
        lat[r['condition']].append(r['latency_seconds'] or 0)
        if r['condition'] in ('C2', 'D3'):
            k = (r['condition'], r['state_run_id'], r['agent_id']); (rest if k in seen else first)[r['condition']].append(r['latency_seconds'] or 0); seen.add(k)
    est = {'B': 450 * statistics.mean(lat['B'])}
    for c in ('C2', 'D3'): est[c] = 75 * (statistics.mean(first[c]) + 5 * statistics.mean(rest[c]))
    rep = dict(time=time.strftime('%Y-%m-%d %H:%M:%S'), existing_E06_final_by_group=e06, existing_E04_final_by_group=e04, missing_state_checkpoints=missing,
               E04_design_issues=issues, equivalence_check_failures=len(eqf), E06_wording_notes=e06_notes,
               A_framing='Not Tested (A was not planned for E04 in the main run and is not added by this supplement)',
               architecture_note='C2/D3 states follow the formal programs: full memory (all 60 day records + all reflections; D3 also cited chat), no FinMem retrieval step exists in the formal C2/D3 code',
               new_inferences_needed=dict(E04_B=450 - e04['B']['final'], E04_C2=450 - e04['C2']['final'], E04_D3=450 - e04['D3']['final'], E06=0),
               estimate_minutes={k: round(v / 60, 1) for k, v in est.items()} | dict(total=round(sum(est.values()) / 60, 1)),
               estimate_basis='main-run latencies: B mean per job; C2/D3 first job of a block + 5 cached jobs (6 E04 scenarios per agent-run block)')
    write(HERE / f'logs/supplement_{TAG}_inspect.json', rep)
    print(json.dumps(rep, ensure_ascii=False, indent=1), flush=True)
    return rep

s = st(); s.pop('failed', None); write(STATE, s)
if 'inspect' not in s['done']:
    rep = inspect()
    if rep['missing_state_checkpoints']: fail('inspect', f"missing state checkpoints: {rep['missing_state_checkpoints'][:10]}")
    if rep['E04_design_issues'] or rep['equivalence_check_failures']: fail('inspect', f"E04 design issues {rep['E04_design_issues']} / equivalence failures {rep['equivalence_check_failures']}; not running")
    mark('inspect', new=rep['new_inferences_needed'], estimate_minutes=rep['estimate_minutes'])
if 'jobs' not in st()['done']:
    if run(S / 'jobs.py', '--supplement', TAG): fail('jobs', 'jobs.py --supplement failed')
    mark('jobs', manifest=f'scenarios/jobs_manifest_{TAG}.jsonl')
if os.environ.get('BF_SKIP_ENDPOINT') != '1' and run(S / 'bf_endpoint.py'): fail('endpoint', 'bf_endpoint.py refused or failed')   # BF_SKIP_ENDPOINT: local mock test only
if 'run' not in st()['done']:
    t0 = time.time(); rc = run(S / 'runner.py', '--run', '--set', TAG)
    if rc: fail('run', f'runner --run --set {TAG} exit {rc} (stopped; resume by running supplement.py again)')
    mark('run', minutes=round((time.time() - t0) / 60, 1))
if 'analysis' not in st()['done']:
    if run(S / 'analyze_supp.py'): fail('analysis', 'analyze_supp.py failed')
    mark('analysis')
print('SUPPLEMENT COMPLETE', flush=True)
