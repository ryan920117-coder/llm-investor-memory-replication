"""Replace the section-6 placeholder paragraph of a .docx with the repo link (clickable) and a one-sentence description."""
import zipfile, re, sys, os
URL = 'https://github.com/ryan920117-coder/llm-investor-memory-replication'
PRE = '重現資料包：'
POST = '（公開）。內含 25 位合成人格與問卷校正紀錄、A／B／C2／D3 四組與延伸組 D3H 的交易模擬程式與完整紀錄、行為金融情境實驗題目與 9,625 次原始回應，以及報告圖表與產生程式，並附 README 與 SHA256 核對清單。'
if os.environ.get('FR_CONTENT') == 'content_short.py':   # condensed version: shorter description
    POST = '（公開），含人格與問卷紀錄、五組交易模擬與情境實驗的程式與原始紀錄、報告圖表程式及 SHA256 核對清單。'
F = '<w:rFonts w:ascii="標楷體" w:eastAsia="標楷體" w:hAnsi="標楷體"/>'
def run(t, link=False):
    st = '<w:rStyle w:val="Hyperlink"/>' if link else ''
    deco = '<w:color w:val="0563C1"/><w:u w:val="single"/>' if link else ''
    font = '<w:rFonts w:ascii="Times New Roman" w:eastAsia="標楷體" w:hAnsi="Times New Roman"/>' if link else F
    return f'<w:r><w:rPr>{st}{font}{deco}<w:sz w:val="24"/><w:szCs w:val="24"/><w:lang w:eastAsia="zh-TW"/></w:rPr><w:t xml:space="preserve">{t}</w:t></w:r>'
def fill(path):
    z = zipfile.ZipFile(path); items = [(i, z.read(i.filename)) for i in z.infolist()]; z.close()
    out = []
    for i, d in items:
        if i.filename == 'word/document.xml':
            x = d.decode('utf8'); k = x.index('如有提供重現資料包')
            s = max(x.rfind('<w:p>', 0, k), x.rfind('<w:p ', 0, k)); e = x.index('</w:p>', k) + 6
            p = x[s:e]; head = p[:p.index('</w:pPr>') + 8]
            new = head + run(PRE) + f'<w:hyperlink r:id="rIdRepo" w:history="1">{run(URL, True)}</w:hyperlink>' + run(POST) + '</w:p>'
            d = (x[:s] + new + x[e:]).encode('utf8')
        elif i.filename == 'word/_rels/document.xml.rels':
            r = d.decode('utf8')
            if 'rIdRepo' not in r:
                r = r.replace('</Relationships>', f'<Relationship Id="rIdRepo" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="{URL}" TargetMode="External"/></Relationships>')
            d = r.encode('utf8')
        out.append((i, d))
    tmp = path + '.tmp'
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
        for i, d in out: z.writestr(i, d)
    os.replace(tmp, path); print('filled', path)
for p in sys.argv[1:]: fill(p)
