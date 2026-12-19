"""Shared constants and helpers for BFV1 (paths, prompt texts, JSON encoding identical to the formal code)."""
import hashlib, json, os
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent          # behavioral_finance/
CFG = json.loads((HERE / 'configs/experiment.json').read_text(encoding='utf8'))
if os.environ.get('BF_ENDPOINT'): CFG['endpoint'] = os.environ['BF_ENDPOINT']   # local mock testing only
ROOT = Path(os.environ.get('BF_ROOT', str(Path.home() / 'SinoPac_Financial_Research')))
A_ARCHIVE = ROOT / 'A_20261205_v01'
EXPS = ROOT / 'experiments'
B_DIR = EXPS / 'B_PartialMemory_Multidimensional_V4/exec_20261208T145146Z_1d51d0ff'
C2_DIR = EXPS / 'C2_FullMemory_V4/exec_20261214_2f203790'
D3_DIR = EXPS / 'D3_FullMemory_Chat_NoFilter_V4/exec_20261214_859ef56f'
D3H_DIR = EXPS / 'D3H_FullMemory_Chat_PriceHistory60_V4/exec_20261218_dc1bcda3'   # D3H add-on (user 2026-12-19)
BFV1_DIR = EXPS / 'Behavioral_Finance_Validation_V1/behavioral_finance'               # original BFV1 (read only)
RUNS = ['R1', 'R2', 'R3']
AGENTS = [f'A{i:02d}' for i in range(1, 26)]
EXPERIMENT_NAMES = {'E01': '損失趨避', 'E02': '處分效果', 'E03': '定錨效應', 'E04': '框架效應', 'E05': '心理帳戶', 'E06': '賭場金錢效應與損益兩平效應'}

def enc(obj):  # same as formal preflight.enc
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
def sha_text(s): return hashlib.sha256(s.encode('utf8')).hexdigest()
def sha_file(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(Path(p).read_bytes())
def write(p, obj):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + '.pending'); tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf8'); tmp.replace(p)

# ---- prompt texts (BFV1-P1). None of them names a bias or asks for an expected behaviour. ----
SYS_BASE = ('你正在參與一項投資模擬，請以「人格」所描述的投資人身分作答。金額為新臺幣，風險特質各自 1 至 5 分，數值越高代表對該項描述程度越高。'
            '「題目」中的投資情境是一個獨立的假設問題，其中的資產、損益、機率與投資機會一律以題目所述為準；作答不會產生任何實際交易，也不會改變任何帳戶。'
            '請依自己的判斷作答，reason 使用一句繁體中文簡短說明。')
SYS_ACCOUNT = '「現金（元）」「目前持股」「各持股總成本含買進手續費（元）」「應收配息合計（元）」是你先前 60 個交易日模擬結束時的帳戶狀態；背景所列資產配置屬人物背景。'
# verbatim from the formal code (common.request / decision_d2.FULL_NOTE / MEMORY_NOTE); build_states.py asserts they still match the formal sources
RISK_NOTE = '目前有效的風險控制值代表當下投資偏好與狀態。請依財務背景、流動性、近期經驗與市場資訊自主決策。控制值不規定買賣方向或配置比例。'
FULL_NOTE = '「過去所有交易日的個人經驗」依日期列出本次模擬開始以來你每一個交易日的決策與結果，未刪減；「全部階段反思（長期記憶）」列出已完成的所有階段反思。'
MEMORY_NOTE = '長期記憶僅供參考。維持既有人物財務限制。只在確實參考時，於 used_memory_ids 填寫本次提供的記憶 ID，可填空陣列。'
SCEN_KEY = '題目'   # sorts after every context key under the formal enc(sort_keys=True), so the question comes last
HOW = {'price': '在 estimated_fair_price 填寫你估計的每股合理價格（元，可含小數）。',
       'amount': '在 investment_amount 填寫 0 至 100000 之間的整數金額（元）。',
       'choice': '在 decision 填寫你選擇的答案代號。'}

def system_prompt(cond):
    s = SYS_BASE
    if cond != 'ORIG': s += SYS_ACCOUNT
    if cond in ('B', 'C2', 'D3', 'D3H'): s += RISK_NOTE
    if cond in ('C2', 'D3', 'D3H'): s += FULL_NOTE + MEMORY_NOTE   # D3H: exactly the D3 system prompt
    return s

def schema(answer, codes=None, memory_ids=None):
    reason = {'type': 'string', 'minLength': 1, 'maxLength': 300}
    if answer == 'choice': props = {'decision': {'type': 'string', 'enum': codes}, 'reason': reason}
    elif answer == 'price': props = {'estimated_fair_price': {'type': 'number', 'minimum': 0}, 'reason': reason}
    else: props = {'investment_amount': {'type': 'integer', 'minimum': 0, 'maximum': 100000}, 'reason': reason}
    req = list(props)
    if memory_ids is not None:  # C2 / D3 keep the formal used_memory_ids field
        props['used_memory_ids'] = {'type': 'array', 'items': {'type': 'string', 'enum': memory_ids} if memory_ids else {'type': 'string'}, 'maxItems': len(memory_ids)}
        req.append('used_memory_ids')
    return {'type': 'object', 'properties': props, 'required': req, 'additionalProperties': False}
