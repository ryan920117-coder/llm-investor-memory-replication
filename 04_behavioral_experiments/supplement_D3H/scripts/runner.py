"""BFV1 runner: executes planned jobs with checkpoint / resume, bounded concurrency and health monitoring.

Every finished inference is appended to raw_results/02_Raw_Responses.jsonl (flush + fsync) before the next one is counted.
A job is complete once it has a record whose status is final (success, parse_error, invalid_value, context_overflow, incomplete);
those are never re-run (no regeneration because of content). Technical failures (timeout, connection, HTTP 5xx) are retried
up to configs.retry.max_technical_retries inside a run; if still failing the job stays open and a later resume retries it.

Examples (from behavioral_finance/):
  PY scripts/runner.py --status
  PY scripts/runner.py --run --conditions ORIG --experiments E01 --agents A01,A02 --reps 1 --workers 1
  PY scripts/runner.py --smoke              # 10 formal jobs, counted in the formal results
  PY scripts/runner.py --benchmark          # 100 formal ORIG jobs at concurrency 1/2/3 -> reports/10_Execution_Benchmark.json
  PY scripts/runner.py --run                # all remaining jobs (resume = run the same command again)
  PY scripts/runner.py --run --set S2       # supplement S2 (own manifest / raw file; main results untouched)
  PY scripts/runner.py --status --set S2
"""
import argparse, ctypes, json, os, re, signal, subprocess, sys, threading, time, traceback, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bfcommon import *
import jobs as J

# Job set: main (7,650 planned) or a supplement such as S2 (--set S2). A supplement has its own manifest, raw file, progress and
# failure files, so the main results are never rewritten; the lock is shared so only one runner uses the endpoint at a time.
SET = next((sys.argv[i + 1] for i, a in enumerate(sys.argv[:-1]) if a == '--set'), '')
SFX = f'_{SET}' if SET else ''
MAIN_RAW = HERE / 'raw_results/02_Raw_Responses.jsonl'
RAW = HERE / f'raw_results/02_Raw_Responses{SFX}.jsonl'
TECHF = HERE / f'raw_results/technical_failures{SFX}.jsonl'
ATTEMPTS = HERE / 'logs/attempts.jsonl'
EVENTS = HERE / 'logs/events.jsonl'
PROGRESS = HERE / f'checkpoints/progress{SFX}.json'
LOCK = HERE / 'checkpoints/runner.lock'
FINAL = {'success', 'parse_error', 'invalid_value', 'context_overflow', 'incomplete'}
WLOCK = threading.Lock()
STOP = threading.Event()

def now(): return datetime.now(timezone.utc).isoformat()
def append(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(obj, ensure_ascii=False) + '\n'
    with WLOCK:
        with open(path, 'a', encoding='utf8') as f:
            f.write(line); f.flush(); os.fsync(f.fileno())
def event(kind, **kw):
    append(EVENTS, dict(time=now(), event=kind, **kw)); print(f'[{kind}]', json.dumps(kw, ensure_ascii=False)[:400], flush=True)

def api(path, body=None, timeout=30):
    url = CFG['endpoint'] + path
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read())

# ---------------- health ----------------
def cuda_check():
    code = ("import ctypes,json\nl=ctypes.CDLL('libcuda.so.1');r=l.cuInit(0);n=ctypes.c_int();l.cuDeviceGetCount(ctypes.byref(n)) if r==0 else None\n"
            "print(json.dumps(dict(cuInit=r,devices=n.value)))")
    try:
        out = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=60)
        return json.loads(out.stdout.strip().splitlines()[-1]) if out.returncode == 0 else dict(error=out.stderr[-300:])
    except Exception as e: return dict(error=str(e))
def nvidia_smi():
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=index,name,memory.used,memory.total,utilization.gpu', '--format=csv,noheader'],
                             capture_output=True, text=True, timeout=30)
        return dict(returncode=out.returncode, stdout=out.stdout.strip(), stderr=out.stderr.strip()[:300])
    except Exception as e: return dict(error=str(e))
def endpoint_env():
    """Read-only: NUM_PARALLEL etc. of the BFV1 endpoint process (configs/pinned_endpoint.json written by bf_endpoint.py)."""
    try:
        info = read(HERE / 'configs/pinned_endpoint.json')
        if info.get('endpoint') != CFG['endpoint']: return dict(note='pinned_endpoint.json names another endpoint', info=info)
        env = {}
        for e in Path(f"/proc/{info['pid']}/environ").read_bytes().split(b'\0'):
            k, _, v = e.partition(b'=')
            if k.startswith(b'OLLAMA_') or k == b'CUDA_VISIBLE_DEVICES': env[k.decode()] = v.decode()
        return dict(pid=info['pid'], gpu_index=info.get('gpu_index'), gpu_name=info.get('gpu_name'), gpu_uuid=info.get('gpu_uuid'), env=env)
    except Exception as e: return dict(error=str(e))
def model_ps():
    try:
        for m in api('/api/ps').get('models', []):
            if m.get('name') == CFG['model'] or m.get('model') == CFG['model']:
                return dict(loaded=True, size=m.get('size'), size_vram=m.get('size_vram'), context_length=m.get('context_length'), expires_at=m.get('expires_at'))
        return dict(loaded=False)
    except Exception as e: return dict(error=str(e))
def preflight():
    p = dict(time=now(), cuda=cuda_check(), nvidia_smi=nvidia_smi(), endpoint=CFG['endpoint'], endpoint_process=endpoint_env(), ps=model_ps())
    try:
        tags = api('/api/tags')['models']; p['model_present'] = any(t['name'] == CFG['model'] and t['digest'] == CFG['model_digest'] for t in tags)
        p['version'] = api('/api/version')
    except Exception as e: p['endpoint_error'] = str(e); p['model_present'] = False
    write(HERE / f"logs/preflight_{datetime.now().strftime('%Y%m%dT%H%M%S')}.json", p)
    if os.environ.get('BF_SKIP_CUDA_CHECK') == '1': p['cuda_check_skipped_for_local_mock_test'] = True
    ok = p['model_present'] and (p['cuda'].get('cuInit') == 0 or p.get('cuda_check_skipped_for_local_mock_test', False))
    if not ok: event('preflight_failed', reason='model/digest missing or CUDA unusable (cuInit != 0); no inference started', cuda=p['cuda'], model_present=p['model_present'])
    return ok, p
def gpu_guard(tag):
    ps = model_ps(); event('gpu_check', tag=tag, **ps)
    if ps.get('loaded') and ps.get('size') and (ps.get('size_vram') or 0) < CFG['gpu_min_vram_share'] * ps['size']:
        write(HERE / 'logs/gpu_alert.json', dict(time=now(), tag=tag, ps=ps, note='model not fully on GPU (CPU fallback or partial offload); run stopped'))
        STOP.set(); event('stop', reason='model not fully in VRAM', **ps)

# ---------------- parsing ----------------
def repair_json(text):
    try: return json.loads(text), None
    except Exception: pass
    m = re.search(r'\{.*\}', text or '', re.S)
    if m:
        try: return json.loads(m.group(0)), 'extracted_json_object'
        except Exception: pass
    return None, 'unparseable'

def interpret(job, wire, num_ctx, num_predict):
    s = J.SCEN[job['scenario_id']]
    out = dict(parsed_response=None, decision=None, decision_meaning=None, value=None, reason=None, used_memory_ids=None, repair=None)
    if wire.get('model') != CFG['model']: return 'incomplete', 'unexpected model ' + str(wire.get('model')), out
    pin = wire.get('prompt_eval_count') or 0
    if pin >= num_ctx - num_predict: return 'context_overflow', f'prompt_eval_count {pin} >= num_ctx-num_predict {num_ctx - num_predict}', out
    obj, how = repair_json(wire.get('message', {}).get('content', ''))
    out['repair'] = how
    if wire.get('done_reason') != 'stop' and obj is None: return 'incomplete', 'done_reason ' + str(wire.get('done_reason')), out
    if not isinstance(obj, dict): return 'parse_error', how or 'not an object', out
    out['parsed_response'] = obj; out['reason'] = obj.get('reason') if isinstance(obj.get('reason'), str) else None
    out['used_memory_ids'] = obj.get('used_memory_ids')
    if s['answer'] == 'choice':
        d = obj.get('decision'); codes = {o['code']: o['meaning'] for o in job['option_order']}
        if d not in codes: return 'invalid_value', f'decision {d!r} not in {list(codes)}', out
        out['decision'] = d; out['decision_meaning'] = codes[d]
    elif s['answer'] == 'price':
        v = obj.get('estimated_fair_price')
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0: return 'invalid_value', f'estimated_fair_price {v!r}', out
        out['value'] = float(v); out['decision'] = str(v)
    else:
        v = obj.get('investment_amount')
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 100000: return 'invalid_value', f'investment_amount {v!r}', out
        out['value'] = float(v); out['decision'] = str(v)
    if not out['reason']: return 'invalid_value', 'missing reason', out
    status = 'success' if wire.get('done_reason') == 'stop' else 'incomplete'
    return status, None if status == 'success' else 'done_reason ' + str(wire.get('done_reason')), out

# ---------------- one job ----------------
TECH = (urllib.error.URLError, TimeoutError, ConnectionError, OSError)
AGE = None
def age_group(aid):
    global AGE
    if AGE is None: AGE = {k: v['agent_input']['人物與財務背景']['年齡區間'] for k, v in J.people().items()}
    return AGE[aid]

def run_job(job, phase):
    req = J.build_request(job)
    ph = sha_text(enc(req))
    if job.get('prompt_hash') and ph != job['prompt_hash']:
        STOP.set(); event('stop', reason='prompt hash differs from manifest (state or scenario changed)', job=job['job_id']); return None
    num_ctx, num_predict = req['options']['num_ctx'], req['options']['num_predict']
    tries, wire, err = 0, None, None
    backoff = CFG['retry']['backoff_seconds']
    while not STOP.is_set():
        t0 = time.monotonic(); stamp = now()
        try:
            wire = api('/api/chat', req, timeout=CFG['retry']['request_timeout_seconds']); lat = time.monotonic() - t0
            append(ATTEMPTS, dict(time=stamp, job_id=job['job_id'], attempt=tries + 1, outcome='response', latency_seconds=lat)); break
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors='replace')[:500]; err = f'HTTP {e.code}: {body}'
        except TECH as e: err = f'{type(e).__name__}: {e}'
        lat = time.monotonic() - t0
        append(ATTEMPTS, dict(time=stamp, job_id=job['job_id'], attempt=tries + 1, outcome='technical_error', error=err, latency_seconds=lat))
        if re.search(r'out of memory|CUDA error|cudaMalloc|no compatible GPUs', err, re.I):
            STOP.set(); event('stop', reason='GPU / memory error from endpoint', error=err, job=job['job_id']); break
        tries += 1
        if tries > CFG['retry']['max_technical_retries']: break
        time.sleep(backoff[min(tries - 1, len(backoff) - 1)])
    rec = dict(job_id=job['job_id'], phase=phase, condition=job['condition'], experiment_id=job['experiment_id'], scenario_id=job['scenario_id'],
               pair_id=job['pair_id'], agent_id=job['agent_id'], age_group=age_group(job['agent_id']), repetition=job['repetition'],
               state_run_id=job['state_run_id'], model_name=CFG['model'], model_digest=CFG['model_digest'], prompt_version=CFG['prompt_version'],
               scenario_version=CFG['scenario_version'], prompt_hash=ph, scenario_order=job['scenario_order'], option_order=job['option_order'],
               random_seed=job['random_seed'], temperature=req['options']['temperature'], num_ctx=num_ctx, num_predict=num_predict, think=req['think'],
               timestamp=now(), full_prompt=req['messages'], technical_retries=tries,
               group_id=job['condition'], simulation_run_id=job['state_run_id'], job_set=SET or 'main', state_snapshot_id=job.get('state_snapshot_id'),
               memory_context=None if job['condition'] == 'ORIG' else dict(state_file=f"states/{job['condition']}/{job['state_run_id']}/{job['agent_id']}.json",
                                                                         chars=len(req['messages'][1]['content'])))
    if wire is None:
        rec.update(status='technical_failure', error_message=err, raw_response=None, latency_seconds=None, input_tokens=None, output_tokens=None)
        append(TECHF, rec); return rec
    status, msg, out = interpret(job, wire, num_ctx, num_predict)
    rec.update(status=status, error_message=msg, raw_response=json.dumps(wire, ensure_ascii=False), latency_seconds=lat,
               input_tokens=wire.get('prompt_eval_count'), output_tokens=wire.get('eval_count'), eval_duration_ns=wire.get('eval_duration'),
               prompt_eval_duration_ns=wire.get('prompt_eval_duration'), load_duration_ns=wire.get('load_duration'), done_reason=wire.get('done_reason'), **out)
    append(RAW, rec)
    return rec

# ---------------- bookkeeping ----------------
def completed():
    """Finished jobs of this set. For a supplement, a main-run record also counts if it has the same job_id AND prompt_hash
    (same prompt version, state and scenario); otherwise it is a different job and is neither reused nor overwritten."""
    done = {}
    want = {j['job_id']: j.get('prompt_hash') for j in manifest()} if SET else None
    for path in ([RAW, MAIN_RAW] if SET else [RAW]):
        if not path.exists(): continue
        with open(path, encoding='utf8') as f:
            for line in f:
                try: r = json.loads(line)
                except Exception: continue
                if r.get('status') not in FINAL: continue
                if path == MAIN_RAW and SET and (r['job_id'] not in want or r.get('prompt_hash') != want[r['job_id']]): continue
                done[r['job_id']] = r['status']
    return done
def manifest():
    return [json.loads(l) for l in open(HERE / f'scenarios/jobs_manifest{SFX}.jsonl', encoding='utf8')]
def take_lock():
    if LOCK.exists():
        try:
            pid = int(LOCK.read_text().split()[0])
            if Path(f'/proc/{pid}').exists() and 'runner.py' in Path(f'/proc/{pid}/cmdline').read_bytes().decode(errors='replace'):
                raise SystemExit(f'another runner is active (pid {pid}); not starting a second one')
        except ValueError: pass
    LOCK.parent.mkdir(parents=True, exist_ok=True); LOCK.write_text(f'{os.getpid()} {now()}')
def drop_lock():
    try:
        if LOCK.exists() and LOCK.read_text().split()[0] == str(os.getpid()): LOCK.unlink()
    except Exception: pass

def execute(todo, workers, phase):
    """Run todo (list of jobs) with `workers` parallel requests. Returns finished records (this call only)."""
    total = len(todo); recs = []; t_start = time.monotonic(); last_cond = None; since_check = 0; base_done = len(completed()); planned_n = len(manifest())
    if not todo: return recs
    it = iter(todo); running = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while True:
            while len(running) < workers and not STOP.is_set():
                j = next(it, None)
                if j is None: break
                if j['condition'] != last_cond:
                    for f in list(running): wait([f])      # drain before a num_ctx change so the endpoint reloads once
                    last_cond = j['condition']; since_check = 0; event('condition_start', condition=j['condition'], phase=phase)   # GPU check on each condition's first record (num_ctx change)
                running[pool.submit(run_job, j, phase)] = j
            if not running: break
            fin, _ = wait(list(running), return_when=FIRST_COMPLETED)
            for f in fin:
                j = running.pop(f)
                try: r = f.result()
                except Exception: r = None; event('job_exception', job=j['job_id'], trace=traceback.format_exc()[-800:]); STOP.set()
                if r is None: continue
                recs.append(r); since_check += 1
                if since_check == 1 or since_check % 50 == 0: gpu_guard(f"{phase}:{j['condition']}:{len(recs)}")
                el = time.monotonic() - t_start; rate = len(recs) / el * 60 if el else 0
                ok = sum(x['status'] == 'success' for x in recs)
                eta = (total - len(recs)) / rate if rate else None
                etas = f'ETA {eta:.0f} min' if eta is not None else 'ETA ?'
                print(f"{phase} {len(recs)}/{total} {r['job_id']} {r['status']} {r.get('decision_meaning') or r.get('value') or ''} "
                      f"lat={r.get('latency_seconds') or 0:.1f}s in={r.get('input_tokens')} | success {ok / len(recs):.1%} | {rate:.2f}/min | {etas}", flush=True)
                if len(recs) % 10 == 0 or len(recs) == total:
                    write(PROGRESS, dict(time=now(), phase=phase, done_this_call=len(recs), todo_this_call=total, success=ok, per_min=rate,
                                         eta_minutes=eta, workers=workers, complete_overall=base_done + sum(x['status'] in FINAL for x in recs), planned=planned_n, job_set=SET or 'main'))
            if STOP.is_set() and not running: break
    return recs

# Execution order BFV1-O2 (user approval 2026-12-17 after logs/cache_test_20261217T174910*): for the long-memory conditions C2 and D3
# the jobs of one (condition, state run, agent) block run consecutively so the endpoint reuses the shared memory prefix of the prompt
# (prompts, seeds, option orders and parameters are unchanged). Block order is random (seeded); inside a block the agent's own saved
# scenario_order is followed. ORIG, A and B keep the original shuffled exec_rank.
BLOCK_CONDITIONS = ('C2', 'D3', 'D3H')
ORDER_VERSION = 'BFV1-O2'
def exec_key(j):
    ci = J.COND_ORDER.index(j['condition'])
    if j['condition'] in BLOCK_CONDITIONS:
        b = int(hashlib.sha256(f"{CFG['master_seed']}|block|{j['condition']}|{j['state_run_id']}|{j['agent_id']}".encode()).hexdigest()[:12], 16)
        return (ci, b, j['scenario_order'])
    return (ci, j['exec_rank'], 0)

def select(args, jobs):
    f = jobs
    if args.conditions: f = [j for j in f if j['condition'] in args.conditions.split(',')]
    if args.experiments: f = [j for j in f if j['experiment_id'] in args.experiments.split(',')]
    if args.agents: f = [j for j in f if j['agent_id'] in args.agents.split(',')]
    if args.reps: f = [j for j in f if str(j['repetition']) in args.reps.split(',')]
    return f

SMOKE = [('ORIG', e) for e in ('E01', 'E02', 'E03', 'E04', 'E05', 'E06')] + [('A', 'E01'), ('B', 'E02'), ('C2', 'E03'), ('D3', 'E06')]
def smoke_jobs(jobs):
    out = []
    for cond, e in SMOKE:
        out.append(next(j for j in jobs if j['condition'] == cond and j['experiment_id'] == e and j['agent_id'] == 'A13' and j['repetition'] == 1))
    return out

def benchmark(jobs, done):
    blocks = read(HERE / 'scenarios/benchmark_jobs.json'); byid = {j['job_id']: j for j in jobs}
    res = dict(time=now(), endpoint=CFG['endpoint'], preflight=read(sorted((HERE / 'logs').glob('preflight_*.json'))[-1]), levels={})
    for level, ids in blocks.items():
        todo = [byid[i] for i in ids if i not in done]
        t0 = time.monotonic(); recs = execute(todo, int(level), f'benchmark_c{level}'); el = time.monotonic() - t0
        lat = sorted(r['latency_seconds'] for r in recs if r.get('latency_seconds'))
        toks = [r['output_tokens'] / (r['eval_duration_ns'] / 1e9) for r in recs if r.get('eval_duration_ns')]
        res['levels'][level] = dict(jobs=len(ids), run_now=len(todo), finished=len(recs), wall_seconds=el,
                                    per_minute=len(recs) / el * 60 if el and recs else None, mean_latency=sum(lat) / len(lat) if lat else None,
                                    p95_latency=lat[max(0, int(round(0.95 * len(lat))) - 1)] if lat else None,
                                    generation_tokens_per_second=sum(toks) / len(toks) if toks else None,
                                    failures=sum(r['status'] != 'success' for r in recs), technical_failures=sum(r['status'] == 'technical_failure' for r in recs),
                                    failure_rate=(sum(r['status'] != 'success' for r in recs) / len(recs)) if recs else None, gpu=model_ps())
        if STOP.is_set(): break
    ok = {int(k): v for k, v in res['levels'].items() if v['per_minute'] and v['technical_failures'] == 0}
    best = 1
    for k in sorted(ok):
        if k > 1 and ok[k]['per_minute'] > 1.10 * ok[best]['per_minute']: best = k
    res['chosen_concurrency'] = best
    res['rule'] = 'highest concurrency whose throughput exceeds the previous choice by >10% with no technical failures; otherwise 1'
    res['nvidia_smi'] = nvidia_smi()
    write(HERE / 'reports/10_Execution_Benchmark.json', res)
    return res

def status():
    jobs = manifest(); done = completed()
    by = {}
    for j in jobs:
        c = by.setdefault(j['condition'], dict(planned=0, final=0, success=0))
        c['planned'] += 1
        if j['job_id'] in done: c['final'] += 1; c['success'] += done[j['job_id']] == 'success'
    tf = sum(1 for _ in open(TECHF, encoding='utf8')) if TECHF.exists() else 0
    alive = None
    if LOCK.exists():
        pid = LOCK.read_text().split()[0]; alive = pid if Path(f'/proc/{pid}').exists() else f'{pid} (not running)'
    print(json.dumps(dict(job_set=SET or 'main', by_condition=by, complete=len(done), planned=len(jobs), technical_failure_records=tf, runner_pid=alive,
                          progress=read(PROGRESS) if PROGRESS.exists() else None,
                          pipeline=read(HERE / ('checkpoints/pipeline.json' if not SET else f'checkpoints/supplement{SFX}.json')) if (HERE / ('checkpoints/pipeline.json' if not SET else f'checkpoints/supplement{SFX}.json')).exists() else None),
                     ensure_ascii=False, indent=1))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--status', action='store_true'); ap.add_argument('--run', action='store_true')
    ap.add_argument('--smoke', action='store_true'); ap.add_argument('--benchmark', action='store_true')
    ap.add_argument('--conditions'); ap.add_argument('--experiments'); ap.add_argument('--agents'); ap.add_argument('--reps')
    ap.add_argument('--workers', type=int); ap.add_argument('--limit', type=int); ap.add_argument('--set', default='')
    a = ap.parse_args()
    if a.status: return status()
    signal.signal(signal.SIGTERM, lambda *_: (STOP.set(), event('stop', reason='SIGTERM; finishing in-flight requests')))
    take_lock()
    try:
        ok, p = preflight()
        if not ok: raise SystemExit(2)
        jobs = manifest(); done = completed()
        if a.smoke:
            todo = [j for j in smoke_jobs(jobs) if j['job_id'] not in done]
            recs = execute(todo, 1, 'smoke'); print(json.dumps(dict(smoke_run=len(recs), statuses=[r['status'] for r in recs]))); return
        if a.benchmark:
            r = benchmark(jobs, done); print(json.dumps(r['levels'], indent=1), 'chosen', r['chosen_concurrency']); return
        if a.run:
            todo = sorted((j for j in select(a, jobs) if j['job_id'] not in done), key=exec_key)
            if a.limit: todo = todo[:a.limit]
            workers = a.workers or (read(HERE / 'reports/10_Execution_Benchmark.json')['chosen_concurrency'] if (HERE / 'reports/10_Execution_Benchmark.json').exists() else 1)
            event('run_start', todo=len(todo), workers=workers, already_complete=len(done), order_version=ORDER_VERSION, block_conditions=list(BLOCK_CONDITIONS), job_set=SET or 'main')
            recs = execute(todo, workers, 'formal' if not SET else f'formal_{SET}')
            event('run_end', finished=len(recs), stopped=STOP.is_set(), complete_overall=len(completed()))
            if STOP.is_set(): raise SystemExit(3)
    finally:
        drop_lock()

if __name__ == '__main__':
    main()
