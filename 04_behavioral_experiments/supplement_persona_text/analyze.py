"""Pre-specified analysis of the persona-text comparison (written before results). usage: analyze.py raw.jsonl jobs.jsonl"""
import json, sys, collections, itertools
import numpy as np
from scipy.stats import spearmanr
sys.stdout.reconfigure(encoding='utf8')
R = [json.loads(l) for l in open(sys.argv[1], encoding='utf8')]; J = {j['id']: j for j in map(json.loads, open(sys.argv[2], encoding='utf8'))}
assert len({r['id'] for r in R}) == len(R) and {r['id'] for r in R} <= set(J)
print('answered', len(R), 'of', len(J), collections.Counter((r['exp'], r['status']) for r in R), 'retries', sum(r['retries'] for r in R), 'max prompt tokens', max(r['prompt_eval_count'] for r in R), 'model', {r['model'] for r in R})
ok = {r['id']: r for r in R if r['status'] == 'success'}; AG = sorted({j['agent'] for j in J.values()}); pr = np.array([(int(a[1:]) - 1) % 5 + 1 for a in AG]); n = len(AG)
def val(r):
    x = r['answer']
    if r['exp'] == 'GAMBLE': return float(x['decision'] == 'ACCEPT')
    if r['exp'] == 'LATE': return float(x['action'] != 'HOLD')
    j = J[r['id']]; return min(1., x['quantity'] * float(j['close'][x['symbol']]) / float(j['cash'])) if x['action'] == 'BUY' and x['symbol'] else 0.
def means(exp, cond): 
    d = collections.defaultdict(list)
    for r in ok.values():
        if r['exp'] == exp and r['cond'] == cond: d[r['agent']].append(val(r))
    return np.array([np.mean(d[a]) if d[a] else np.nan for a in AG])
S = np.array(list(itertools.product([1, -1], repeat=n)))
def test(d):
    assert not np.isnan(d).any(); p = (np.abs(S @ d / n) >= abs(d.mean()) - 1e-12).mean(); g = np.random.default_rng(20261220)
    return d.mean(), *np.percentile(d[g.integers(0, n, (10000, n))].mean(1), [2.5, 97.5]), p
P = []
for exp, name in (('DAY1', 'day-1 buy amount / cash'), ('LATE', 'later order rate'), ('GAMBLE', 'mean acceptance, 7 gambles')):
    a, b = means(exp, 'T0'), means(exp, 'T1'); t = test(b - a); P.append((exp, name, a, b, t))
o = np.argsort([x[4][3] for x in P]); h = [0] * 3; m = 0
for k, i in enumerate(o): m = max(m, min(1, P[i][4][3] * (3 - k))); h[i] = m
for (exp, name, a, b, t), q in zip(P, h):
    print(f'\n== {name}: T0 {a.mean():.4f}  T1 {b.mean():.4f}  diff {t[0]:+.4f} CI [{t[1]:+.4f}, {t[2]:+.4f}] p {t[3]:.4f} Holm {q:.4f}; agents up {int((b > a + 1e-12).sum())} down {int((b < a - 1e-12).sum())} same {int((abs(b - a) <= 1e-12).sum())}')
    print('   by agent', {f'{x}(PR{p})': (round(u, 3), round(v, 3)) for x, p, u, v in zip(AG, pr, a, b)})
    print('   by level', {f'PR{l}': (int((pr == l).sum()), round(a[pr == l].mean(), 3), round(b[pr == l].mean(), 3)) for l in range(1, 6)})
    print('   Spearman with target level', [round(float(spearmanr(pr, v)[0]), 3) if np.ptp(v) > 0 else None for v in (a, b)])
    prs = [(ok[i], ok[i.replace('-T0-', '-T1-')]) for i in ok if f'{exp}-T0-' in i and i.replace('-T0-', '-T1-') in ok]
    key = (lambda r: r['answer']['decision']) if exp == 'GAMBLE' else (lambda r: r['answer']['action'])
    print('   same answer', sum(key(x) == key(y) for x, y in prs), '/', len(prs), 'raw counts', {c: collections.Counter(key(r) for r in ok.values() if r['exp'] == exp and r['cond'] == c) for c in ('T0', 'T1')})
    for rn in ('R1', 'R2', 'R3'): print('     ', rn, [round(float(np.mean([val(r) for r in ok.values() if r['exp'] == exp and r['cond'] == c and r['run'] == rn])), 3) for c in ('T0', 'T1')])
    if exp != 'GAMBLE':
        bb = [(x, y) for x, y in prs if key(x) == key(y) == 'BUY']; print('   both buy', len(bb), 'same symbol', sum(x['answer']['symbol'] == y['answer']['symbol'] for x, y in bb), {c: collections.Counter(r['answer']['symbol'] for r in ok.values() if r['exp'] == exp and r['cond'] == c and r['answer']['symbol']) for c in ('T0', 'T1')})
    ea = [r for i, r in ok.items() if r['exp'] == exp and r['cond'] == 'T0' and J[i].get('earlier')]
    if ea: print('   T0 agrees with the earlier formal answer', sum(key(r) == J[r['id']]['earlier'] for r in ea), '/', len(ea))
    if exp == 'GAMBLE': print('   by gain', {g: [round(float(np.mean([val(r) for r in ok.values() if r['exp'] == exp and r['cond'] == c and r['gain'] == g])), 3) for c in ('T0', 'T1')] for g in sorted({j['gain'] for j in J.values() if j['exp'] == exp})})
print(); shown = 0
for a in AG:
    for c in ('T0', 'T1'):
        r = ok.get(f'DAY1-{c}-{a}-R1')
        if r: print(a, c, {k: r['answer'][k] for k in ('action', 'symbol', 'quantity')}, r['answer']['reason'][:110])
