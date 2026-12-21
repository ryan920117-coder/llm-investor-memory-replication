"""Advisor P1 experiments (user 2026-12-20): memory ablation (M0/M1/M2) and fixed-exposure scenarios (S0-S3). Builds jobs from the frozen C2 records; nothing is simulated again."""
import csv, json, random, hashlib, collections, sys
csv.field_size_limit(10**9)
enc = lambda o: json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
A_CSV, C2_CSV, OUT = sys.argv[1:4]
HIST, REFL = '過去所有交易日的個人經驗', '全部階段反思（長期記憶）'
# ---- time points: fixed rule, set before any new inference ----
c = collections.Counter(int(r['決策序號']) for r in csv.DictReader(open(A_CSV, encoding='utf-8-sig')) if r['行動'] != 'HOLD')
DAYS = [max(range(a, b + 1), key=lambda d: (c[d], -d)) for a, b in ((11, 20), (21, 40), (41, 60))]
NOTE = '若某個欄位為空，表示本次沒有提供該項資料。'
FULL = '「全部階段反思（長期記憶）」列出已完成的所有階段反思。'
jobs, persona, prev = [], {}, {}
rows = {}
for r in csv.DictReader(open(C2_CSV, encoding='utf-8-sig')):
    d = int(r['day_index']) + 1; k = (r['agent_id'], r['run_id'], d)
    if d == 1 and r['run_id'] == 'R1': persona[r['agent_id']] = json.loads(json.loads(r['request'])['messages'][1]['content'])['人格']
    if d in DAYS: rows[k] = (json.loads(r['request']), r['trade_date'], json.loads(r['decision']))
assert len(rows) == 225 and len(persona) == 25
for (a, run, d), (q, day, dec) in sorted(rows.items()):
    sysm = q['messages'][0]['content']; u = json.loads(q['messages'][1]['content']); assert enc(u) == q['messages'][1]['content'] and len(u[HIST]) == d - 1
    assert FULL in sysm
    fmt = json.loads(json.dumps(q['format'])); fmt['properties']['used_memory_ids'] = {'items': {'type': 'string'}, 'maxItems': 0, 'type': 'array'}
    for cond in ('M0', 'M1', 'M2'):
        v = dict(u); v[REFL] = []   # reflections contain reasons: left out of all three conditions
        v[HIST] = [] if cond == 'M0' else [{k: x for k, x in e.items() if k != 'reason'} for e in u[HIST]] if cond == 'M1' else u[HIST]
        diff = {k for k in u if u[k] != v[k]}; assert diff <= {HIST, REFL}
        jobs.append(dict(id=f'ABL-{cond}-{a}-{run}-D{d}', exp='ABL', cond=cond, agent=a, run=run, day=d, trade_date=day, prev_reason=u[HIST][-1]['reason'], c2_action=dec['action'],
                         body=dict(model=q['model'], messages=[dict(role='system', content=sysm + NOTE), dict(role='user', content=enc(v))], stream=False, think=False, format=fmt, options=dict(q['options']))))
# ---- fixed exposure: 60% in one ETF, persona only ----
SYS = ('你正在參與一項投資模擬，請以「人格」所描述的投資人身分作答。金額為新臺幣，風險特質各自 1 至 5 分，數值越高代表對該項描述程度越高。'
       '「題目」中的投資情境是一個獨立的假設問題，其中的資產、損益與資金需求一律以題目所述為準；作答不會產生任何實際交易，也不會改變任何帳戶。'
       '請依自己的判斷作答，reason 使用一句繁體中文簡短說明。')
COST = {'S0': '100.00 元，目前沒有帳面損益', 'S1': '83.33 元，目前帳面獲利 20%（約 100,000 元）', 'S2': '125.00 元，目前帳面虧損 20%（約 150,000 元）', 'S3': '100.00 元，目前沒有帳面損益'}
NEED = {'S3': '你必須在 7 天內支付一筆 700,000 元的款項，這筆錢只能從這個帳戶支出，不能延後，也不能借款。'}
def q_text(s):
    return ('你的投資帳戶總資產為 1,000,000 元，其中現金 400,000 元，另外持有一檔台灣大型股票 ETF 6,000 股，目前市價每股 100 元，市值 600,000 元，占總資產 60%。'
            f'你當初的買進價格為每股 {COST[s]}。這檔 ETF 最近一個月的價格大致持平，沒有重大消息，也沒有新的資訊顯示未來價格比較可能上漲或下跌。'
            + NEED.get(s, '你目前沒有需要動用這筆資金的計畫。') +
            '現在賣出沒有交易成本，也沒有稅負。請決定現在要賣出這檔 ETF 持股的百分之多少：0 代表全部繼續持有，100 代表全部賣出。在 sell_percent 填寫 0 至 100 之間的整數。')
FMT = {'type': 'object', 'properties': {'sell_percent': {'type': 'integer', 'minimum': 0, 'maximum': 100}, 'reason': {'type': 'string', 'minLength': 1, 'maxLength': 300}}, 'required': ['sell_percent', 'reason'], 'additionalProperties': False}
for a in sorted(persona):
    for run, seed in (('R1', 37), ('R2', 38), ('R3', 39)):
        for s in COST:
            jobs.append(dict(id=f'STR-{s}-{a}-{run}', exp='STR', cond=s, agent=a, run=run,
                             body=dict(model=q['model'], messages=[dict(role='system', content=SYS), dict(role='user', content=enc({'人格': persona[a], '題目': q_text(s)}))], stream=False, think=False, format=FMT, options=dict(num_ctx=4096, num_predict=384, seed=seed, temperature=0.2))))
for w in ('偏誤', '處分效果', '損失趨避', '慣性', '框架效應'): assert not any(w in j['body']['messages'][0]['content'] or (j['exp'] == 'STR' and w in j['body']['messages'][1]['content']) for j in jobs), w
random.Random(20261220).shuffle(jobs); jobs.sort(key=lambda j: j['exp'])   # random order inside each experiment
assert len({j['id'] for j in jobs}) == len(jobs) == 975
txt = '\n'.join(enc(j) for j in jobs) + '\n'; open(OUT, 'w', encoding='utf8', newline='').write(txt)
sys.stdout.reconfigure(encoding='utf8')
print('days', DAYS, 'jobs', collections.Counter((j['exp'], j['cond']) for j in jobs), 'bytes', len(txt.encode()), 'sha', hashlib.sha256(txt.encode()).hexdigest()); print(q_text('S3'))
print({k: sum(len(j['body']['messages'][1]['content']) for j in jobs if j['cond'] == k) // 225 for k in ('M0', 'M1', 'M2')}, 'C2 actual actions on these days', collections.Counter(x[2]['action'] for x in rows.values()))
