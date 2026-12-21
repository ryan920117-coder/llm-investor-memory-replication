"""Runs jobs.jsonl one by one against our own endpoint; resume = run again. Stops only the endpoint it was told it owns."""
import json, os, sys, time, signal, urllib.request, urllib.error
from pathlib import Path
H = Path(__file__).resolve().parent; URL = sys.argv[1]; OWN = int(sys.argv[2]) if len(sys.argv) > 2 else 0
RAW = H / 'raw.jsonl'; done = set()
if RAW.exists(): done = {json.loads(l)['id'] for l in open(RAW, encoding='utf8') if l.strip()}
jobs = [json.loads(l) for l in open(H / 'jobs.jsonl', encoding='utf8')]
def api(path, body=None, t=600):
    r = urllib.request.Request(URL + path, data=None if body is None else json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r, timeout=t) as f: return json.loads(f.read())
def check(j, w):
    pin = w.get('prompt_eval_count') or 0; o = j['body']['options']
    if pin >= o['num_ctx'] - o['num_predict']: return 'context_overflow', None
    try: x = json.loads(w['message']['content'])
    except Exception: return 'parse_error', None
    if w.get('done_reason') != 'stop': return 'incomplete', x
    ok = (x.get('action') in ('BUY', 'SELL', 'HOLD')) if j['exp'] == 'ABL' else (isinstance(x.get('sell_percent'), int) and 0 <= x['sell_percent'] <= 100)
    return ('success' if ok and x.get('reason') else 'invalid_value'), x
t0 = time.time(); n = 0
with open(RAW, 'a', encoding='utf8') as out:
    for k, j in enumerate(jobs):
        if j['id'] in done: continue
        for a in range(4):
            try: w = api('/api/chat', j['body']); break
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                print('technical', j['id'], a, repr(e)[:200], flush=True)
                if a == 3: sys.exit(3)
                time.sleep((10, 30, 90)[a])
        st, x = check(j, w)
        out.write(json.dumps(dict({i: j.get(i) for i in ('id', 'exp', 'cond', 'agent', 'run', 'day', 'trade_date', 'prev_reason', 'c2_action')}, status=st, answer=x, retries=a, content=w.get('message', {}).get('content'),
                  **{i: w.get(i) for i in ('model', 'done_reason', 'prompt_eval_count', 'eval_count', 'total_duration')}, time=time.strftime('%Y-%m-%dT%H:%M:%S%z')), ensure_ascii=False) + '\n'); out.flush(); os.fsync(out.fileno())
        n += 1
        if n in (3, 350) or (n % 300 == 0):
            p = [m for m in api('/api/ps', t=30).get('models', [])]
            for m in p:
                if m.get('size') and (m.get('size_vram') or 0) < .95 * m['size']: print('STOP model not fully on GPU', m.get('size_vram'), m.get('size'), flush=True); sys.exit(4)
        if n % 25 == 0: print('%d/%d %.1f min' % (len(done) + n, len(jobs), (time.time() - t0) / 60), flush=True)
print('ALL DONE %d' % (len(done) + n), flush=True)
if OWN: os.kill(OWN, signal.SIGTERM); print('stopped our endpoint', OWN, flush=True)
