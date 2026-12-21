# 12-page version: same text as content.py without the items marked 'F'
FULL = False
from pathlib import Path as _P
exec(open(_P(HERE) / 'content.py', encoding='utf8').read())
