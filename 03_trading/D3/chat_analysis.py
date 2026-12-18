"""Descriptive group-chat tables for D2_CHAT_V1. Read-only on the given databases.

Unit notes: 108,000 message positions (25 observers x 60 sessions x 3 runs x 24 other members) and 4,500 posts share one market
path and one group across runs; they are not independent samples. Inference elsewhere uses the 25 personas as clusters.
"""
import itertools
import json
import re
import numpy as np
import pandas as pd
ACT = ('BUY', 'SELL', 'HOLD')
CODE = re.compile(r'(?<![0-9A-Za-z])(00\d{2,4}B?|\d{4})(?![0-9A-Za-z])')


def posts_frame(db, ident):
    rows = []
    for aid, run, day, rec in db.execute('select agent_id,run_id,id,record from chat_posts where experiment_id=?', (ident,)):
        r = json.loads(rec)
        msg = r.get('message')
        rows.append(dict(author_id=aid, run_id=run, trade_date=day, Day=r['day'] + 1, status=r['status'], reason=r.get('reason'), message=msg,
                         chars=len(msg.strip()) if isinstance(msg, str) else None, prompt_tokens=r.get('prompt_tokens'), eval_count=r.get('eval_count'),
                         memory_pops=r.get('memory_pops'), n_memory_offered=len(r.get('memory_offered') or [])))
    return pd.DataFrame(rows)


def filter_detail(posts):
    """Filtered posts with the matched rule and a literal (rule-based, not manually reviewed) reading of what the number refers to."""
    f = posts[posts.status.eq('filtered')].copy()
    out = []
    for r in f.itertuples():
        reason = r.reason or ''
        token, before, after, label = None, '', '', 'keyword'
        if reason.startswith('number with unit '):
            token = reason[len('number with unit '):]
            text = r.message or ''
            k = text.find(token)
            before = text[max(0, k - 6):k] if k >= 0 else ''
            after = text[k + len(token):k + len(token) + 3] if k >= 0 else ''
            unit = re.sub(r'^[\d,，.．\s]+', '', token)
            if after[:1] in ('手', '張') or '量' in before[-4:] or '成交' in before:
                label = 'market_volume'
            elif unit in ('元', '塊') and re.search(r'收|價|報|站|漲|跌|破|至|到|來到|守', before[-5:] or ''):
                label = 'price_level'
            else:
                label = 'other_or_personal'
        out.append(dict(author_id=r.author_id, run_id=r.run_id, trade_date=r.trade_date, Day=r.Day, rule='keyword' if reason.startswith('keyword') else 'number_unit',
                        reason=reason, matched=token, context_before=before, context_after=after, literal_reading=label, message=r.message))
    return pd.DataFrame(out, columns=['author_id', 'run_id', 'trade_date', 'Day', 'rule', 'reason', 'matched', 'context_before', 'context_after',
                                      'literal_reading', 'message'])


def code_mentions(posts, codes):
    rows = []
    for r in posts[posts.status.eq('valid')].itertuples():
        found = sorted({c for c in CODE.findall(r.message or '') if c in codes})
        for c in found:
            rows.append(dict(author_id=r.author_id, run_id=r.run_id, trade_date=r.trade_date, Day=r.Day, symbol=c))
    f = pd.DataFrame(rows, columns=['author_id', 'run_id', 'trade_date', 'Day', 'symbol'])
    n = int(posts.status.eq('valid').sum())
    s = f.groupby('symbol').size().rename('valid_posts_mentioning').reset_index()
    s['share_of_valid_posts'] = s.valid_posts_mentioning / max(1, n)
    return s.sort_values('valid_posts_mentioning', ascending=False), f


def exposure_frame(db, ident):
    rows = []
    for aid, run, day, rec in db.execute('select agent_id,run_id,id,record from chat_exposure where experiment_id=?', (ident,)):
        r = json.loads(rec)
        cited = set(r['valid_cited'])
        for s in r['shown']:
            rows.append(dict(observer_id=aid, run_id=run, trade_date=day, Day=r['day'] + 1, alias=s['alias'], author_id=s['author_id'], post_status=s['status'],
                             message_id=s['message_id'], citable=s['message_id'] is not None, cited=s['message_id'] is not None and s['message_id'] in cited,
                             decision_valid=r['decision_valid'], citation_valid=r['citation_valid']))
    return pd.DataFrame(rows)


def day_frame(db, ident):
    rows = []
    for aid, run, day, rec in db.execute('select agent_id,run_id,id,record from chat_exposure where experiment_id=?', (ident,)):
        r = json.loads(rec)
        raw = r['raw_cited']
        rows.append(dict(observer_id=aid, run_id=run, trade_date=day, Day=r['day'] + 1, own_post_status=r['own_post_status'], n_shown=len(r['shown']),
                         n_offered=len(r['offered']), n_valid_cited=len(r['valid_cited']), raw_cited=json.dumps(raw, ensure_ascii=False),
                         n_raw_cited=len(raw) if isinstance(raw, list) else None, invalid_cited=json.dumps(r['invalid_cited'], ensure_ascii=False),
                         citation_valid=r['citation_valid'], decision_valid=r['decision_valid'], chat_memory=r['chat_memory'], memory_pops=r['memory_pops'],
                         prompt_tokens=r['prompt_tokens'], n_memory_offered=len(r['memory_offered'])))
    return pd.DataFrame(rows)


def actions(db, ident):
    f = pd.read_sql_query('select agent_id,run_id,trade_date,day_index,decision from daily_decisions where experiment_id=?', db, params=(ident,))
    d = f.decision.map(json.loads)
    f['action'] = d.map(lambda x: x.get('action'))
    f['symbol'] = d.map(lambda x: x.get('symbol'))
    return f.drop(columns='decision')


def layers(expo, posts, sessions=60, runs=3, agents=25):
    theo = agents * sessions * runs * 24
    valid_posts = int(posts.status.eq('valid').sum())
    citable = int(expo.citable.sum())
    cited = int(expo.cited.sum())
    return pd.DataFrame([
        dict(layer='0 理論訊息位置', count=theo, difference_from_previous=None, reason='25 觀察者 × 60 交易日 × 3 Run × 其他 24 位成員'),
        dict(layer='0b 實際呈現的位置', count=len(expo), difference_from_previous=len(expo) - theo, reason='快照實際呈現的列數；差額表示缺漏'),
        dict(layer='1 有效發言（作者端）', count=valid_posts, difference_from_previous=None, reason='4,500 則發言中通過格式與內容檢查者；每則有效發言被其他 24 人看到'),
        dict(layer='2 實際送進 prompt 的可引用訊息', count=citable, difference_from_previous=citable - len(expo),
             reason='未通過檢查或無有效發言者只顯示「（訊息未通過檢查）」或「（無有效發言）」，沒有訊息 ID；應等於有效發言 × 24'),
        dict(layer='3 模型明確且有效引用', count=cited, difference_from_previous=cited - citable, reason='未被列入 used_chat_message_ids 的訊息；不代表未受影響'),
    ])


def rates(expo, days, keys):
    c = expo[expo.citable].groupby(keys, dropna=False).agg(messages_offered=('cited', 'size'), messages_cited=('cited', 'sum')).reset_index()
    c['message_citation_rate'] = c.messages_cited / c.messages_offered.replace(0, np.nan)
    dd = days[days.n_offered > 0].assign(any_cite=lambda f: f.n_valid_cited > 0)
    k = [x for x in keys if x in dd.columns]
    if k:
        a = dd.groupby(k, dropna=False).agg(agent_days_with_messages=('any_cite', 'size'), agent_days_citing=('any_cite', 'sum'),
                                            mean_cited_per_day=('n_valid_cited', 'mean')).reset_index()
        c = c.merge(a, on=k, how='left')
    else:
        c['agent_days_with_messages'] = len(dd)
        c['agent_days_citing'] = int(dd.any_cite.sum())
        c['mean_cited_per_day'] = dd.n_valid_cited.mean()
    c['agent_day_citation_share'] = c.agent_days_citing / c.agent_days_with_messages.replace(0, np.nan)
    return c


def author_influence(expo, posts):
    """Citations each author's messages received (as seen by the other 24)."""
    p = posts.groupby('author_id').agg(posts=('status', 'size'), valid_posts=('status', lambda s: int((s == 'valid').sum())),
                                       filtered_posts=('status', lambda s: int((s == 'filtered').sum())), mean_chars=('chars', 'mean')).reset_index()
    c = expo[expo.citable].groupby('author_id').agg(times_offered=('cited', 'size'), times_cited=('cited', 'sum'),
                                                     distinct_citers=('observer_id', lambda s: 0)).reset_index()
    c['distinct_citers'] = c.author_id.map(expo[expo.cited].groupby('author_id').observer_id.nunique()).fillna(0).astype(int)
    c['citation_rate'] = c.times_cited / c.times_offered.replace(0, np.nan)
    f = p.merge(c, on='author_id', how='left')
    f['cited_per_valid_post'] = f.times_cited / f.valid_posts.replace(0, np.nan)
    return f.sort_values('times_cited', ascending=False)


def citation_matrix(expo):
    return expo[expo.citable].pivot_table(index='observer_id', columns='author_id', values='cited', aggfunc='mean')


def alignment(expo, acts):
    """Observer's action on day t against the same-day actual decision of each author whose valid message the observer saw. Descriptive only."""
    a = acts[['agent_id', 'run_id', 'trade_date', 'action', 'symbol']]
    f = expo[expo.citable].merge(a.rename(columns={'agent_id': 'observer_id', 'action': 'own_action', 'symbol': 'own_symbol'}),
                                 on=['observer_id', 'run_id', 'trade_date'], how='left', validate='many_to_one')
    f = f.merge(a.rename(columns={'agent_id': 'author_id', 'action': 'author_action', 'symbol': 'author_symbol'}),
                on=['author_id', 'run_id', 'trade_date'], how='left', validate='many_to_one')
    return mark(f)


def mark(f):
    f['same_action'] = f.own_action == f.author_action
    f['author_trade'] = f.author_action.isin(['BUY', 'SELL'])
    f['own_trade'] = f.own_action.isin(['BUY', 'SELL'])
    f['same_action_symbol'] = f.same_action & f.author_trade & (f.own_symbol == f.author_symbol)
    f['same_symbol_both_trade'] = f.author_trade & f.own_trade & (f.own_symbol == f.author_symbol)
    return f


def pseudo_pairs(acts):
    """Every ordered observer/author pair of the same run and day (no chat shown); benchmark for common-market similarity."""
    a = acts[['agent_id', 'run_id', 'trade_date', 'action', 'symbol']]
    f = a.rename(columns={'agent_id': 'observer_id', 'action': 'own_action', 'symbol': 'own_symbol'}).merge(
        a.rename(columns={'agent_id': 'author_id', 'action': 'author_action', 'symbol': 'author_symbol'}), on=['run_id', 'trade_date'])
    f = f[f.observer_id != f.author_id].copy()
    f['cited'] = False
    return mark(f)


def align_summary(f, keys):
    g = f.groupby(keys, dropna=False) if keys else [((), f)]
    rows = []
    for k, h in g:
        k = k if isinstance(k, tuple) else (k,)
        t = h[h.author_trade]
        both = h[h.author_trade & h.own_trade]
        rows.append({**dict(zip(keys, k)), 'pairs': len(h), 'same_action_all': h.same_action.mean(), 'pairs_author_trade': len(t),
                     'same_action_author_trade': t.same_action.mean() if len(t) else np.nan,
                     'same_action_and_symbol_author_trade': t.same_action_symbol.mean() if len(t) else np.nan, 'pairs_both_trade': len(both),
                     'same_symbol_both_trade': both.same_symbol_both_trade.mean() if len(both) else np.nan,
                     'own_hold_share': (h.own_action == 'HOLD').mean(), 'author_hold_share': (h.author_action == 'HOLD').mean()})
    return pd.DataFrame(rows)


def herding(acts, group):
    """Per run and session: how alike the 25 decisions are (unordered pairs with the same action; largest single-action share)."""
    rows = []
    for (run, day, i), g in acts.groupby(['run_id', 'trade_date', 'day_index']):
        v = list(zip(g.action, g.symbol))
        pairs = list(itertools.combinations(v, 2))
        same = np.mean([a[0] == b[0] for a, b in pairs]) if pairs else np.nan
        tr = [(a, b) for a, b in pairs if a[0] in ('BUY', 'SELL') and b[0] in ('BUY', 'SELL')]
        counts = pd.Series([x[0] for x in v]).value_counts(normalize=True)
        rows.append(dict(Group=group, run_id=run, trade_date=day, Day=i + 1, n=len(v), pair_same_action=same,
                         trading_pairs=len(tr), pair_same_action_symbol_trading=np.mean([a == b for a, b in tr]) if tr else np.nan,
                         largest_action_share=counts.max() if len(counts) else np.nan, hold_share=(pd.Series([x[0] for x in v]) == 'HOLD').mean(),
                         buy_share=(pd.Series([x[0] for x in v]) == 'BUY').mean(), sell_share=(pd.Series([x[0] for x in v]) == 'SELL').mean()))
    return pd.DataFrame(rows)


def chat_memory(mem, ret):
    """Chat memories (kind=chat) in the final inventory and in retrieval logs."""
    m = mem[mem.kind.eq('chat')]
    inv = m.groupby(['layer', 'active'], dropna=False).size().rename('count').reset_index()
    r = ret[ret.kind.eq('chat')]
    use = pd.DataFrame([dict(chat_memories_created=len(m), promoted_beyond_shallow=int(m.layer.ne('Shallow').sum()), candidate_days=len(r),
                             provided=int(r.injected.sum()), cited=int(r.cited.sum()),
                             cited_per_provided=r.cited.sum() / max(1, r.injected.sum()))])
    return inv, use
