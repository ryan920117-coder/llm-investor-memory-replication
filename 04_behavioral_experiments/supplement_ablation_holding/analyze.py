"""Pre-specified analysis of the P1 experiments (written before results). usage: analyze.py raw.jsonl jobs.jsonl"""
import json, sys, collections, hashlib
import numpy as np
sys.stdout.reconfigure(encoding='utf8')
R = [json.loads(l) for l in open(sys.argv[1], encoding='utf8')]; J = {json.loads(l)['id'] for l in open(sys.argv[2], encoding='utf8')}
assert len({r['id'] for r in R}) == len(R) and {r['id'] for r in R} <= J
print('answered', len(R), 'of', len(J), collections.Counter((r['exp'], r['status']) for r in R), 'retries', sum(r['retries'] for r in R), 'max prompt tokens', max(r['prompt_eval_count'] for r in R), 'model', {r['model'] for r in R})
AG = sorted({r['agent'] for r in R}); ok = [r for r in R if r['status'] == 'success']
def am(f, sel):   # agent means (missing answers stay missing)
    d = collections.defaultdict(list)
    for r in ok:
        if sel(r): d[r['agent']].append(float(f(r)))
    return np.array([np.mean(d[a]) if d[a] else np.nan for a in AG])
def test(x, y):
    d = x - y; d = d[~np.isnan(d)]; g = np.random.default_rng(20261220); o = abs(d.mean())
    p = (1 + (np.abs((g.choice([-1, 1], (20000, len(d))) * d).mean(1)) >= o - 1e-12).sum()) / 20001
    b = d[g.integers(0, len(d), (10000, len(d)))].mean(1); return d.mean(), *np.percentile(b, [2.5, 97.5]), p
def holm(ps):
    o = np.argsort(ps); out = [0] * len(ps); m = 0
    for k, i in enumerate(o): m = max(m, min(1, ps[i] * (len(ps) - k))); out[i] = m
    return out
def show(title, V, cs):
    T = [test(V[a], V[b]) for a, b in cs]; H = holm([t[3] for t in T]); print('--', title)
    for c, t, h in zip(cs, T, H): print(f'  {c[0]}-{c[1]}: diff {t[0]:+.4f} CI [{t[1]:+.4f}, {t[2]:+.4f}] p {t[3]:.4f} Holm {h:.4f}')
AB = lambda c, **k: (lambda r: r['exp'] == 'ABL' and r['cond'] == c and all(r[i] == v for i, v in k.items()))
trade = lambda r: r['answer']['action'] != 'HOLD'; rep = lambda r: r['answer']['reason'] == r['prev_reason']
print('\n== ABLATION'); V = {c: am(trade, AB(c)) for c in ('M0', 'M1', 'M2')}; show('order rate', V, [('M1', 'M0'), ('M2', 'M1')])
for c in V:
    S = [r for r in ok if AB(c)(r)]; f = lambda g, S: f'{sum(map(g, S))}/{len(S)}'
    print(c, 'orders', f(trade, S), collections.Counter(r['answer']['action'] for r in S), 'repeat', f(rep, S), f'{np.mean([rep(r) for r in S]):.3f}', 'agents ever trading', sum(v > 0 for v in V[c]))
    for k in ('run', 'day'): print('   ', k, {v: (f(trade, [r for r in S if r[k] == v]), f(rep, [r for r in S if r[k] == v])) for v in sorted({r[k] for r in S})})
W = {c: am(rep, AB(c)) for c in V}; show('reason repetition (secondary)', W, [('M1', 'M0'), ('M2', 'M1')])
print('agreement with the original C2 action', {c: f"{sum(r['answer']['action'] == r['c2_action'] for r in ok if AB(c)(r))}" for c in V})
ST = lambda c, **k: (lambda r: r['exp'] == 'STR' and r['cond'] == c and all(r[i] == v for i, v in k.items())); C = ['S0', 'S1', 'S2', 'S3']; cs = [('S1', 'S0'), ('S2', 'S0'), ('S3', 'S0'), ('S1', 'S2')]
print('\n== STRESS'); V = {c: am(lambda r: r['answer']['sell_percent'] > 0, ST(c)) for c in C}; show('sell rate', V, cs)
W = {c: am(lambda r: r['answer']['sell_percent'], ST(c)) for c in C}; show('mean sell percent (secondary)', W, cs)
pr = lambda r: (int(r['agent'][1:]) - 1) % 5 + 1
for c in C:
    S = [r for r in ok if ST(c)(r)]; x = [r['answer']['sell_percent'] for r in S]
    print(c, 'n', len(x), 'sell', sum(v > 0 for v in x), f'{np.mean([v > 0 for v in x]):.3f}', 'mean %', round(np.mean(x), 2), 'among sellers', round(np.mean([v for v in x if v > 0] or [0]), 1), '>=50', sum(v >= 50 for v in x), 'values', sorted(collections.Counter(x).items()))
    print('   by run', {k: f"{sum(r['answer']['sell_percent'] > 0 for r in S if r['run'] == k)}/{sum(r['run'] == k for r in S)}" for k in ('R1', 'R2', 'R3')})
for e, c in [('ABL', x) for x in ('M0', 'M1', 'M2')] + [('STR', x) for x in C]:
    for r in [r for r in ok if r['exp'] == e and r['cond'] == c][:3]: print(c, r['id'], {k: r['answer'].get(k) for k in ('action', 'symbol', 'quantity', 'sell_percent') if k in r['answer']}, r['answer']['reason'][:90])
