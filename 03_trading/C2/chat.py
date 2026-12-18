"""D2b V4 group chat layer (spec D2_CHAT_V2: same as D2_CHAT_V1 but no message filter; the posting prompt only asks not to reveal risk-trait scores or account amounts): one same-day round in a 25-member group.

Each session: every agent first posts one short message (after the close, before deciding, without seeing anyone else's post);
when all 25 posts of that session exist, an immutable snapshot is stored; then every agent decides seeing the other 24 posts.
Messages never enter the retrieval query, persona, risk values, beta or RPI. Only messages an agent explicitly and validly cites
are written to that agent's own FinMem as one Shallow 'chat' memory for the session.
"""
import datetime
import hashlib
import json
import re
from preflight import enc, EXEC

SPEC = 'D2_CHAT_V2'
SALT = 'D2_CHAT_V1|'  # unchanged on purpose: same roster order and aliases as D2
MAX_CHARS = 60
BLOCK = '投資人交流群組'
FIELDS = ['訊息ID', '成員', '訊息']
NEUTRAL = '下列為今天收盤後其他 24 位投資人在群組的發言（你的發言不列出）。請依你自己的財務條件、帳戶及市場資料獨立決策，可參考或忽略。'
MAX_CITE = 5
SYSTEM_NOTE = f'只在確實參考群組訊息時，於 used_chat_message_ids 填寫本次提供的訊息ID，最多 {MAX_CITE} 則，可填空陣列。'
POST_SYSTEM = ('你在進行歷史投資模擬。現在是當日收盤後、決定下一交易日行動之前的投資人交流時間：25 位模擬投資人在同一個群組，'
               '每人發言一次，大家都會看到彼此的發言。請依你的人格、帳戶、近期經驗與市場資訊，用一則繁體中文訊息說明你下一交易日'
               f'打算怎麼操作（買進、賣出或觀望，以及哪一檔）和原因，最多 {MAX_CHARS} 字。不要透露你的風險特質分數或帳戶金額；其他內容都可以說，'
               '包括商品代號、價格、漲跌、成交量與張數股數等數字。只輸出 message 欄位。')
FILTERED = '（訊息未通過檢查）'
NO_POST = '（無有效發言）'
KEYWORDS = ()  # D2_CHAT_V2: no content filter (user decision 2026-12-14); compliance is audited after the run, never blocked
NUMBER_UNIT = None
TEMPLATE = dict(spec=SPEC, salt=SALT, max_chars=MAX_CHARS, max_cite=MAX_CITE, block=BLOCK, fields=FIELDS, neutral=NEUTRAL, system_note=SYSTEM_NOTE,
                post_system=POST_SYSTEM, filtered_label=FILTERED, no_post_label=NO_POST, keywords=[], number_unit=None,
                content_filter='none: every non-empty post of at most %d characters is shown verbatim (D2 V1 filtered keywords and number+unit)' % MAX_CHARS,
                roster='members sorted by sha256(SALT+agent_id); alias 成員01..成員25; same aliases for every observer and run',
                message_id='M + first 10 hex of sha256(SALT|experiment_id|execution_id|run_id|author|trade_date)',
                timing='same session: all 25 posts (independent, no peer content) -> immutable snapshot -> 25 decisions each seeing the other 24',
                serialization='block value = [neutral sentence, header, one row per other member in alias order]; row = [message_id or "", alias, text]',
                memory='validly cited messages of the session -> one Shallow memory kind=chat id C{day:02d} in the observer FinMem; nothing written when none cited',
                context='num_ctx 8192 (C used 4096) so the 24 messages fit without truncating account, market, persona or memories',
                num_predict='768 (C used 384) for every request; pilot attempt 1 stopped when one decision listed all 21 message IDs and was cut at 384 tokens',
                citation_cap='at most %d message IDs per decision (schema maxItems and code check); more is an invalid chat citation' % MAX_CITE)


def h(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def roster(agent_ids):
    keyed = sorted((h(SALT + a), a) for a in sorted(set(agent_ids)))
    if len(keyed) != 25:
        raise ValueError('group requires 25 unique agents')
    return [dict(position=i, alias='成員%02d' % (i + 1), agent_id=a, sha256=x) for i, (x, a) in enumerate(keyed)]


def message_id(ident, run, author, day):
    return 'M' + h('|'.join((SALT[:-1], ident, EXEC, run, author, day)))[:10]


def check_message(text):
    """Returns (status, reason). status: valid / filtered / invalid."""
    if not isinstance(text, str) or not text.strip():
        return 'invalid', 'empty or not a string'
    t = text.strip()
    if len(t) > MAX_CHARS:
        return 'invalid', 'longer than %d characters' % MAX_CHARS
    return 'valid', None  # D2_CHAT_V2: no content filter


def tables(db):
    db.execute('create table if not exists chat_posts(experiment_id text,execution_id text,agent_id text,run_id text,id text,record text,'
               'primary key(experiment_id,execution_id,agent_id,run_id,id))')
    db.execute('create table if not exists chat_snapshots(experiment_id text not null,execution_id text not null,run_id text not null,'
               'day_index integer not null,trade_date text not null,snapshot text not null,sha256 text not null,created_utc text not null,'
               'primary key(experiment_id,execution_id,run_id,day_index))')
    db.execute('create table if not exists chat_messages(experiment_id text not null,execution_id text not null,run_id text not null,'
               'day_index integer not null,trade_date text not null,author_id text not null,alias text not null,status text not null,'
               'message_id text,text text not null,snapshot_sha256 text not null,primary key(experiment_id,execution_id,run_id,day_index,author_id),unique(message_id))')
    db.execute('create table if not exists chat_exposure(experiment_id text,execution_id text,agent_id text,run_id text,id text,record text,'
               'primary key(experiment_id,execution_id,agent_id,run_id,id))')
    db.execute('create table if not exists execution_order(experiment_id text,execution_id text,run_id text,day_index integer,agent_order text,'
               'primary key(experiment_id,execution_id,run_id,day_index))')


def build(db, ident, run, i, days, members, agents):
    """Snapshot of session i from the 25 stored posts of the same experiment, execution, run and session only."""
    day = days[i]
    rows = {a: json.loads(r) for a, r in db.execute('select agent_id,record from chat_posts where experiment_id=? and execution_id=? and run_id=? and id=?',
                                                    (ident, EXEC, run, day))}
    if set(rows) != set(agents):
        raise RuntimeError('posts incomplete for chat snapshot %s %s day %d' % (ident, run, i))
    entries = []
    for x in members:
        r = rows[x['agent_id']]
        if r['day'] != i:
            raise RuntimeError('post day mismatch')
        ok = r['status'] == 'valid'
        entries.append(dict(alias=x['alias'], author_id=x['agent_id'], status=r['status'],
                            message_id=message_id(ident, run, x['agent_id'], day) if ok else None,
                            text=r['message'].strip() if ok else (FILTERED if r['status'] == 'filtered' else NO_POST)))
    sources = [dict(agent_id=a, post_sha256=h(enc(rows[a]))) for a in sorted(rows)]
    return dict(spec=SPEC, experiment_id=ident, execution_id=EXEC, run_id=run, day_index=i, trade_date=day, sources=sources, entries=entries)


def ensure(db, ident, run, i, days, members, agents):
    snap = build(db, ident, run, i, days, members, agents)
    digest = h(enc(snap))
    row = db.execute('select snapshot,sha256 from chat_snapshots where experiment_id=? and execution_id=? and run_id=? and day_index=?',
                     (ident, EXEC, run, i)).fetchone()
    if row:
        if row[1] != digest or h(row[0]) != digest or json.loads(row[0]) != snap:
            raise RuntimeError('stored chat snapshot differs from its posts %s %s %d' % (ident, run, i))
        return snap, digest, True
    with db:
        db.execute('insert into chat_snapshots values(?,?,?,?,?,?,?,?)', (ident, EXEC, run, i, snap['trade_date'], enc(snap), digest,
                   datetime.datetime.now(datetime.timezone.utc).isoformat()))
        for e in snap['entries']:
            db.execute('insert into chat_messages values(?,?,?,?,?,?,?,?,?,?,?)', (ident, EXEC, run, i, snap['trade_date'], e['author_id'], e['alias'],
                       e['status'], e['message_id'], e['text'], digest))
    return snap, digest, False


def view(snap, observer):
    """Rows the observer sees: the other 24 members in alias order; filtered or missing posts carry no citable ID."""
    rows, offered, others = [], [], []
    for e in snap['entries']:
        if e['author_id'] == observer:
            continue
        others.append(e)
        rows.append([e['message_id'] or '', e['alias'], e['text']])
        if e['message_id']:
            offered.append(e['message_id'])
    if len(rows) != 24:
        raise ValueError('observer must see 24 members ' + observer)
    return rows, offered, others


def block(rows):
    return {BLOCK: [NEUTRAL, FIELDS, *rows]}


def cite_valid(ids, offered):
    from finmem import ids_valid
    return ids_valid(ids, offered) and len(ids) <= MAX_CITE


def schema(offered):
    return {'type': 'array', 'items': {'type': 'string', 'enum': offered} if offered else {'type': 'string'}, 'maxItems': min(MAX_CITE, len(offered))}


def post_format():
    return dict(type='object', properties={'message': {'type': 'string', 'minLength': 1, 'maxLength': MAX_CHARS}}, required=['message'], additionalProperties=False)
