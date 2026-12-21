"""Advisor P1 'complete persona prompt' comparison (user 2026-12-20). Structured persona (T0, used in all earlier experiments) vs the same persona plus the paragraph
written during questionnaire calibration (T1), for the 13 agents that have one. Nothing is simulated again; earlier records are read only."""
import csv, json, random, hashlib, collections, sys, os
csv.field_size_limit(10**9); sys.stdout.reconfigure(encoding='utf8')
enc = lambda o: json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
L = lambda p: '\\\\?\\' + os.path.abspath(p)
XLSX, C2_CSV, P1_JOBS, BFM, OUT = sys.argv[1:6]
KEY = '資金配置與決策習慣'
import openpyxl
w = openpyxl.load_workbook(L(XLSX), read_only=True)
g = lambda s: {r[0]: r[1] for r in w[s].iter_rows(values_only=True) if r and len(str(r[0])) == 3 and str(r[0]).startswith('A')}
old, new = g('盲測背景原文'), g('問卷凍結人格'); EXTRA = {}
for a in old:
    x = [p for p in new[a].split('\n\n') if p not in old[a].split('\n\n')]
    if x: assert len(x) == 1; EXTRA[a] = x[0]
assert len(EXTRA) == 13
jobs = []
def add(i, exp, a, run, body, persona0, **k):
    u = json.loads(body['messages'][1]['content']); assert enc(u) == body['messages'][1]['content'] and u['人格'] == persona0 and KEY not in u['人格']
    for cond in ('T0', 'T1'):
        b = json.loads(json.dumps(body))
        if cond == 'T1': b['messages'][1]['content'] = enc(dict(u, 人格=dict(u['人格'], **{KEY: EXTRA[a]})))
        jobs.append(dict(id=f'{exp}-{cond}-{i}', exp=exp, cond=cond, agent=a, run=run, body=b, **k))
persona = {}
for r in csv.DictReader(open(L(C2_CSV), encoding='utf-8-sig')):
    if r['day_index'] == '0' and r['agent_id'] in EXTRA:
        q = json.loads(r['request']); u = json.loads(q['messages'][1]['content']); a = r['agent_id']
        persona.setdefault(a, u['人格']); assert persona[a] == u['人格'] and not u['目前持股']
        px = {x[0]: x[5] for x in u['共同商品池與當日行情（代號、種類、開、高、低、收、成交量千股）']}
        add(f'{a}-{r["run_id"]}', 'DAY1', a, r['run_id'], q, persona[a], day=1, cash=u['現金（元）'], close=px, earlier=json.loads(r['decision'])['action'])
n1 = len(jobs)
for l in open(P1_JOBS, encoding='utf8'):
    j = json.loads(l)
    if j['cond'] == 'M0' and j['agent'] in EXTRA: # no past records: the only later state in which agents still traded
        add(f'{j["agent"]}-{j["run"]}-D{j["day"]}', 'LATE', j['agent'], j['run'], j['body'], json.loads(j['body']['messages'][1]['content'])['人格'], day=j['day'])
n2 = len(jobs)
whole = lambda o: {k: whole(v) for k, v in o.items()} if isinstance(o, dict) else int(o) if isinstance(o, float) and o == int(o) else o
sys.path.insert(0, BFM + '/scripts'); import jobs as J
same = 0
import zipfile
for l in zipfile.ZipFile('BFV1_results_download.zip').open('behavioral_finance/raw_results/02_Raw_Responses.jsonl'):   # formal records hold the exact messages, options and seed
    m = json.loads(l)
    if m['condition'] == 'ORIG' and m['experiment_id'] == 'E01' and m['agent_id'] in EXTRA:
        a = m['agent_id']; pa = whole(persona[a]); req = J.build_request(m, dict(context={'人格': pa}, memory_ids=None, num_ctx=4096))   # formal original-persona prompts write the risk values as integers (3, not 3.0)
        same += req['messages'] == m['full_prompt'] and req['options'] == dict(temperature=m['temperature'], num_ctx=m['num_ctx'], num_predict=m['num_predict'], seed=m['random_seed'])
        add(f'{m["scenario_id"]}-{a}-R{m["repetition"]}', 'GAMBLE', a, f'R{m["repetition"]}', req, pa, gain=J.SCEN[m['scenario_id']]['gain'], earlier=m['decision'])
print('gamble prompts identical to the formal ones:', same, 'of', (len(jobs) - n2) // 2)
assert same == 273 and (n1, n2 - n1, len(jobs) - n2) == (78, 234, 546) and len({j['id'] for j in jobs}) == 858
for j in jobs: assert not any(x in j['body']['messages'][0]['content'] for x in ('偏誤', '損失趨避', '慣性', '校準'))
random.Random(20261221).shuffle(jobs); jobs.sort(key=lambda j: ('DAY1', 'LATE', 'GAMBLE').index(j['exp']))   # conditions mixed at random inside each part
t = '\n'.join(enc(j) for j in jobs) + '\n'; open(OUT, 'w', encoding='utf8', newline='').write(t)
print(collections.Counter((j['exp'], j['cond']) for j in jobs), len(t.encode()), hashlib.sha256(t.encode()).hexdigest()); print({a: len(x) for a, x in EXTRA.items()})
