"""BFV1 prompt-cache test (user approval 2026-12-17: test before changing the C2/D3 execution order).

1. pauses OUR formal runner (SIGTERM -> it finishes the in-flight request and exits; the pipeline records a resumable stop);
2. sends 7 D3 requests to our endpoint 127.0.0.1:11568 to measure whether consecutive requests that share the same
   agent/run memory prefix reuse the endpoint's prompt cache, and whether a cached answer equals an uncached one;
3. restarts the pipeline, which resumes the formal run exactly where it stopped (finished jobs are skipped).

Test answers are written only to logs/cache_test_<stamp>*.json(l); they are NOT formal results and are never counted.
"""
import json, os, signal, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bfcommon import *
import jobs as J
import runner as R

STAMP = time.strftime('%Y%m%dT%H%M%S')
OUT = HERE / f'logs/cache_test_{STAMP}.jsonl'
SUMMARY = HERE / f'logs/cache_test_{STAMP}_summary.json'
PY = sys.executable

def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)
def ours(pattern):
    """pids of OUR processes matching pattern that belong to this behavioral_finance directory (cmdline path or cwd)."""
    out = subprocess.run(f"ps -u {os.getuid()} -o pid=,args= | grep -E '{pattern}' | grep -v grep", shell=True, capture_output=True, text=True).stdout
    pids = []
    for l in out.splitlines():
        if not l.strip(): continue
        pid = int(l.split()[0])
        try:
            cmd = Path(f'/proc/{pid}/cmdline').read_bytes().decode(errors='replace'); cwd = os.readlink(f'/proc/{pid}/cwd')
        except OSError: continue
        if str(HERE) in cmd or Path(cwd).resolve() == HERE: pids.append(pid)
    return pids

def pause_formal():
    rp = ours('scripts/runner.py'); pp = ours('scripts/pipeline.py')
    log('runner pids', rp, 'pipeline pids', pp)
    for pid in rp:
        os.kill(pid, signal.SIGTERM); log('SIGTERM sent to our BFV1 runner', pid)
    t0 = time.time()
    while time.time() - t0 < 300:
        if not ours('scripts/runner.py') and not ours('scripts/pipeline.py'): log('formal run paused after', round(time.time() - t0), 's'); return True
        time.sleep(3)
    log('runner/pipeline did not exit within 300 s; test NOT run'); return False

def call(label, job):
    req = J.build_request(job)
    t0 = time.monotonic(); wire = R.api('/api/chat', req, timeout=900); lat = time.monotonic() - t0
    status, msg, out = R.interpret(job, wire, req['options']['num_ctx'], req['options']['num_predict'])
    rec = dict(label=label, job_id=job['job_id'], latency_seconds=round(lat, 2), prompt_eval_count=wire.get('prompt_eval_count'),
               prompt_eval_seconds=round((wire.get('prompt_eval_duration') or 0) / 1e9, 2), eval_count=wire.get('eval_count'),
               eval_seconds=round((wire.get('eval_duration') or 0) / 1e9, 2), load_seconds=round((wire.get('load_duration') or 0) / 1e9, 2),
               status=status, decision=out.get('decision'), value=out.get('value'), content=wire.get('message', {}).get('content'),
               prompt_chars=len(req['messages'][1]['content']), test_only_not_formal=True)
    with open(OUT, 'a', encoding='utf8') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    log(label, job['job_id'], 'lat', rec['latency_seconds'], 's | prompt_eval', rec['prompt_eval_count'], 'tok', rec['prompt_eval_seconds'], 's | gen',
        rec['eval_count'], 'tok', rec['eval_seconds'], 's | load', rec['load_seconds'], 's |', status, rec['decision'])
    return rec

def test():
    man = R.manifest(); done = R.completed()
    def block(aid):
        return sorted((j for j in man if j['condition'] == 'D3' and j['agent_id'] == aid and j['repetition'] == 1 and j['job_id'] not in done),
                      key=lambda j: j['scenario_order'])
    X = block('A07'); Y = block('A19')
    seq = [('X1_cold_first', X[0]), ('X2_same_prefix', X[1]), ('X3_same_prefix', X[2]), ('X4_same_prefix', X[3]),
           ('Y1_other_agent', Y[0]), ('X2_again_after_other_agent', X[1]), ('X2_again_identical', X[1])]
    recs = []
    for label, job in seq:
        recs.append(call(label, job))
        if label == 'X1_cold_first': log('ps after first D3 load', json.dumps(R.model_ps()))
    b = {r['label']: r for r in recs}
    cold = [b['X1_cold_first'], b['Y1_other_agent'], b['X2_again_after_other_agent']]
    warm = [b['X2_same_prefix'], b['X3_same_prefix'], b['X4_same_prefix']]
    mean = lambda rs, k: round(sum(r[k] for r in rs) / len(rs), 2)
    s = dict(time=STAMP, endpoint=CFG['endpoint'], model=CFG['model'], note='test only; not formal results', ps=R.model_ps(),
             cold_mean_latency=mean(cold, 'latency_seconds'), warm_mean_latency=mean(warm, 'latency_seconds'),
             cold_mean_prompt_eval_seconds=mean(cold, 'prompt_eval_seconds'), warm_mean_prompt_eval_seconds=mean(warm, 'prompt_eval_seconds'),
             cold_prompt_eval_counts=[r['prompt_eval_count'] for r in cold], warm_prompt_eval_counts=[r['prompt_eval_count'] for r in warm],
             X2_content_equal_warm_vs_uncached=b['X2_same_prefix']['content'] == b['X2_again_after_other_agent']['content'],
             X2_content_equal_uncached_vs_identical_repeat=b['X2_again_after_other_agent']['content'] == b['X2_again_identical']['content'],
             X2_decisions=[b['X2_same_prefix']['decision'], b['X2_again_after_other_agent']['decision'], b['X2_again_identical']['decision']],
             all_success=all(r['status'] == 'success' for r in recs))
    s['speedup_latency'] = round(s['cold_mean_latency'] / s['warm_mean_latency'], 2) if s['warm_mean_latency'] else None
    write(SUMMARY, s); log('SUMMARY', json.dumps(s))

def restart():
    if ours('scripts/pipeline.py') or ours('scripts/runner.py'): log('pipeline/runner already running; not starting another'); return
    lf = open(HERE / 'logs/pipeline.log', 'ab')
    p = subprocess.Popen([PY, '-u', 'scripts/pipeline.py'], cwd=HERE, stdin=subprocess.DEVNULL, stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
    log('PIPELINE RESTARTED pid', p.pid)

if __name__ == '__main__':
    log('cache test start', STAMP)
    if pause_formal():
        try: test()
        except Exception as e: log('TEST ERROR', type(e).__name__, str(e)[:400])
        finally: restart()
    log('CACHE TEST DONE')
