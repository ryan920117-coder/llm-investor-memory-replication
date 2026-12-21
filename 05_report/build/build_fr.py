"""Builds the competition report from the user's two templates (cover / body), keeping their page setup, fonts and section titles.
Outputs: 封面.docx, 正文.docx, 完整版.docx (cover + body, body pages numbered from 1)."""
import os, re, sys, zipfile
from pathlib import Path
from xml.sax.saxutils import escape
from PIL import Image
HERE = Path(__file__).resolve().parent; TPL = HERE.parent / 'tpl'
exec(open(HERE / os.environ.get('FR_CONTENT', 'content.py'), encoding='utf8').read())  # FR_CONTENT=content_short.py for the condensed version
FIGS = {'figs/FS3_framing_by_group.png': HERE.parent / 'BFV1_S2_結果/figures/FS3_framing_by_group.png'}
CW = 8640  # Letter 12240 - 2 x 1800 (template margins)
F = '<w:rFonts w:ascii="標楷體" w:eastAsia="標楷體" w:hAnsi="標楷體"/>'

MARK = {'r': 'C00000', 'b': '1F5FBF', 'g': '2E7D32'}   # only used by content_mark.py
def runs(text, sz=24, bold=False, color=None):
    if '⟦' in text: return ''.join(runs(p[2:-1], sz, bold, MARK[p[1]]) if p.startswith('⟦') else runs(p, sz, bold, color) for p in re.split(r'(⟦[^⟧]*⟧)', text) if p)
    out = []
    for i, part in enumerate(re.split(r'\*\*', text)):
        if not part: continue
        b = '<w:b/>' if (bold or i % 2) else ''
        c = f'<w:color w:val="{color}"/>' if color else ''
        for m in re.finditer(r'_\{([^}]*)\}|\^\{([^}]*)\}|[^_^]+|[_^]', part):   # _{x} subscript, ^{x} superscript
            seg, va = (m.group(1), 'subscript') if m.group(1) is not None else (m.group(2), 'superscript') if m.group(2) is not None else (m.group(0), '')
            v = f'<w:vertAlign w:val="{va}"/>' if va else ''
            out.append(f'<w:r><w:rPr>{F}{b}{c}{v}<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/><w:lang w:eastAsia="zh-TW"/></w:rPr><w:t xml:space="preserve">{escape(seg)}</w:t></w:r>')
    return ''.join(out)
def para(text, sz=24, bold=False, jc='both', before=0, after=120, ind='<w:ind w:left="288"/>', keep=False, num=None, line=None, color=None):
    sp = f'<w:spacing w:before="{before}" w:after="{after}"' + (f' w:line="{line}" w:lineRule="auto"' if line else '') + '/>'
    np_ = f'<w:numPr><w:ilvl w:val="0"/><w:numId w:val="{num}"/></w:numPr>' if num else ''
    return (f'<w:p><w:pPr>{"<w:keepNext/>" if keep else ""}{np_}{sp}{ind}<w:jc w:val="{jc}"/><w:rPr>{F}<w:lang w:eastAsia="zh-TW"/></w:rPr></w:pPr>'
            f'{runs(text, sz, bold, color)}</w:p>')
def H1(t): return para(t, 28, True, 'left', 240, 120, '', keep=True)          # same as template section titles
def H2(t): return para(t, 24, True, 'left', 120, 60, '<w:ind w:left="288"/>', keep=True)
def P(t): return para(t)
def BUL(t): return para(t, num=90, ind='<w:ind w:left="768" w:hanging="360"/>', after=80)
def NUM(t):
    """Numbered item: 'n.\ttext' -> number, tab to the hanging indent, text."""
    n, rest = t.split('\t', 1); p = para(rest, ind='<w:ind w:left="768" w:hanging="360"/>', after=80); k = p.index('</w:pPr>') + 8
    tab = f'<w:r><w:rPr>{F}<w:sz w:val="24"/><w:szCs w:val="24"/></w:rPr><w:tab/></w:r>'
    return p[:k] + runs(n) + tab + p[k:]
def QUOTE(t):
    return (f'<w:p><w:pPr><w:pBdr><w:left w:val="single" w:sz="18" w:space="8" w:color="8EA9DB"/></w:pBdr><w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/>'
            f'<w:spacing w:before="40" w:after="120" w:line="276" w:lineRule="auto"/><w:ind w:left="576" w:right="144"/><w:jc w:val="both"/></w:pPr>{runs(t, 21)}</w:p>')
def EQ(t):
    """Centered equation with a right-aligned number: 'formula | (n)'. _{x} = subscript, ^{x} = superscript."""
    body, num = [s.strip() for s in t.rsplit(' | ', 1)]
    TF = '<w:rFonts w:ascii="Times New Roman" w:eastAsia="標楷體" w:hAnsi="Times New Roman"/>'
    def r(s, va=''):
        v = f'<w:vertAlign w:val="{va}"/>' if va else ''
        return f'<w:r><w:rPr>{TF}{v}<w:sz w:val="24"/><w:szCs w:val="24"/></w:rPr><w:t xml:space="preserve">{escape(s)}</w:t></w:r>'
    out = [r('\t').replace('<w:t xml:space="preserve">\t</w:t>', '<w:tab/>')]
    for m in re.finditer(r'_\{([^}]*)\}|\^\{([^}]*)\}|[^_^]+', body):
        if m.group(1) is not None: out.append(r(m.group(1), 'subscript'))
        elif m.group(2) is not None: out.append(r(m.group(2), 'superscript'))
        else: out.append(r(m.group(0)))
    out.append(r('\t').replace('<w:t xml:space="preserve">\t</w:t>', '<w:tab/>')); out.append(r(num))
    return ('<w:p><w:pPr><w:keepLines/><w:tabs><w:tab w:val="center" w:pos="4320"/><w:tab w:val="right" w:pos="8640"/></w:tabs>'
            '<w:spacing w:before="60" w:after="60"/><w:ind w:left="0"/></w:pPr>' + ''.join(out) + '</w:p>')
def CAP(t, keep=False): return para(t, 22, False, 'center', 60, 160, '', keep=keep)

def table(spec):
    header, rows, widths, caption = spec[:4]
    opts = spec[4] if len(spec) > 4 else {}
    fills, merge = opts.get('fill', [None] * len(rows)), set(opts.get('merge', []))
    assert sum(widths) == CW, (sum(widths), caption)
    bd = ''.join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="808080"/>' for s in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'))
    plain = lambda t: re.sub(r'⟦.|⟧|\*\*', '', t)
    short = [all(max(len(q) for q in plain(r[k]).split(chr(10))) <= 14 if chr(10) in r[k] else len(plain(r[k])) <= 12 for r in rows) for k in range(len(header))]
    def cell(t, w, head, first, k=0, kn=True, fill=None, vm=''):
        sh = '<w:shd w:val="clear" w:color="auto" w:fill="D9D9D9"/>' if head else (f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>' if fill else '')
        if vm == 'cont': t = ''
        sh += {'start': '<w:vMerge w:val="restart"/>', 'cont': '<w:vMerge/>', '': ''}[vm]
        jc = 'center' if head or ((not first or opts.get('center_first')) and short[k]) else 'left'
        return (f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{sh}<w:vAlign w:val="center"/></w:tcPr><w:p><w:pPr>{"<w:keepNext/>" if kn else ""}<w:spacing w:before="20" w:after="20" w:line="240" w:lineRule="auto"/>'
                f'<w:jc w:val="{jc}"/></w:pPr>{'<w:r><w:br/></w:r>'.join(runs(q, 21, head) for q in t.split(chr(10)))}</w:p></w:tc>')
    trs = ['<w:tr><w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>' + ''.join(cell(h, w, True, k == 0) for k, (h, w) in enumerate(zip(header, widths))) + '</w:tr>']
    def vm(i, k):
        if k not in merge: return ''
        return 'cont' if i and rows[i - 1][k] == rows[i][k] else 'start'
    for i, r in enumerate(rows): trs.append('<w:tr><w:trPr><w:cantSplit/></w:trPr>' + ''.join(cell(t, w, False, k == 0, k, (i < len(rows) - 1) and not opts.get('split'), fills[i], vm(i, k)) for k, (t, w) in enumerate(zip(r, widths))) + '</w:tr>')
    tbl = (f'<w:tbl><w:tblPr><w:tblW w:w="{CW}" w:type="dxa"/><w:jc w:val="center"/><w:tblBorders>{bd}</w:tblBorders><w:tblLayout w:type="fixed"/>'
           f'<w:tblCellMar><w:left w:w="70" w:type="dxa"/><w:right w:w="70" w:type="dxa"/></w:tblCellMar></w:tblPr>'
           f'<w:tblGrid>{"".join(f"<w:gridCol w:w=\"{w}\"/>" for w in widths)}</w:tblGrid>{"".join(trs)}</w:tbl>')
    return CAP(caption, keep=True) + tbl + para('', 12, after=100, ind='')

IMGS = []
def figure(path, caption, width_in=6.0):
    src = FIGS.get(path, HERE / path); w, h = Image.open(src).size
    n = len(IMGS) + 1; IMGS.append(src); cx = int(width_in * 914400); cy = int(cx * h / w)
    d = (f'<w:p><w:pPr><w:keepNext/><w:spacing w:before="120" w:after="0"/><w:jc w:val="center"/></w:pPr><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
         f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{100 + n}" name="Figure {n}"/><wp:cNvGraphicFramePr><a:graphicFrameLocks xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" noChangeAspect="1"/></wp:cNvGraphicFramePr>'
         f'<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
         f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="{100 + n}" name="fig{n}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
         f'<pic:blipFill><a:blip r:embed="rIdFig{n}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
         f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
         f'</a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>')
    return d + CAP(caption)

def blocks(items):
    out = []
    for kind, v in items:
        if kind == 'p': out.append(P(v))
        elif kind == 'b': out.append(BUL(v))
        elif kind == 'n': out.append(NUM(v))
        elif kind == 'h2': out.append(H2(v))
        elif kind == 'fig': out.append(figure(*v))
        elif kind == 'tbl': out.append(table(v))
        elif kind == 'q': out.append(QUOTE(v))
        elif kind == 'eq': out.append(EQ(v))
    return ''.join(out)

body = [para(TITLE, 32, True, 'center', 0, 240, ''), para('摘要', 28, True, 'center', 120, 120, '')]
body += [para(t, ind='<w:ind w:firstLine="480"/>') for t in ABSTRACT] + [*[para(k, 24, False, 'left', 60 if i == 0 else 0, 240 if i == KEYWORDS.count(chr(10)) else 0, '') for i, k in enumerate(KEYWORDS.split(chr(10)))]]
body += [H1('1. 問題定義'), blocks(S1), H1('2. 執行方法與資料說明'), blocks(S2_DESIGN), H1('3. 分析結果與實務應用'), blocks(S3),
         H1('4. 結論與具體建議'), blocks(S4), H1('5. 參考文獻')]
def LINK(u, label, sz=22):
    rid = f'rIdRef{len(REF_RELS) + 1}'; REF_RELS.append(u)
    return (f'<w:hyperlink r:id="{rid}" w:history="1"><w:r><w:rPr><w:rStyle w:val="Hyperlink"/><w:rFonts w:ascii="Times New Roman" w:eastAsia="標楷體" w:hAnsi="Times New Roman"/><w:color w:val="0563C1"/>'
            f'<w:u w:val="single"/><w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/></w:rPr><w:t xml:space="preserve">{escape(label)}</w:t></w:r></w:hyperlink>')
REF_RELS = []
for r, label, u in REFS:
    p = para(r, 22, False, 'left', 0, 60, '<w:ind w:left="768" w:hanging="480"/>')
    if u: p = p[:-len('</w:p>')] + runs(' ', 22) + LINK(u, label) + '</w:p>'
    body.append(p)
body.append(H1('6. 分析結果重現資料包連結網址 (自主提供)'))
p = para('', jc='left')   # left aligned, short link text: a long URL in a justified line gave the PDF link a page-sized click area
body.append(p[:-len('</w:p>')] + LINK(*REPO, 24) + '</w:p>'); body.append(P(S6))
BODY = ''.join(body)

FOOTER = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><w:p><w:pPr><w:jc w:val="center"/></w:pPr>'
          f'<w:r><w:rPr>{F}<w:sz w:val="20"/></w:rPr><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:rPr>{F}<w:sz w:val="20"/></w:rPr><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
          f'<w:r><w:rPr>{F}<w:sz w:val="20"/></w:rPr><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:rPr>{F}<w:sz w:val="20"/></w:rPr><w:t>1</w:t></w:r><w:r><w:rPr>{F}<w:sz w:val="20"/></w:rPr><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>')
BULLET_ABS = ('<w:abstractNum w:abstractNumId="90"><w:multiLevelType w:val="singleLevel"/><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/>'
              '<w:lvlText w:val="●"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="768" w:hanging="360"/></w:pPr><w:rPr><w:rFonts w:ascii="標楷體" w:eastAsia="標楷體" w:hAnsi="標楷體" w:hint="eastAsia"/><w:sz w:val="16"/></w:rPr></w:lvl></w:abstractNum>')

def package(tpl, out, inner, sect_extra='', with_body_parts=True):
    files = {}
    with zipfile.ZipFile(TPL / f'{tpl}.docx') as z:
        for n in z.namelist(): files[n] = z.read(n)
    doc = files['word/document.xml'].decode('utf8')
    head = doc[:doc.index('<w:body>') + len('<w:body>')]
    sect = re.findall(r'<w:sectPr.*?</w:sectPr>', doc, flags=re.S)[-1]
    if with_body_parts:
        sect = sect.replace('<w:pgSz', '<w:footerReference w:type="default" r:id="rIdFtr1"/><w:pgSz', 1).replace('<w:cols', '<w:pgNumType w:start="1"/><w:cols', 1)
        files['word/footer1.xml'] = FOOTER.encode('utf8')
        rels = files['word/_rels/document.xml.rels'].decode('utf8')
        add = '<Relationship Id="rIdFtr1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>'
        for k, u in enumerate(REF_RELS, 1):
            add += f'<Relationship Id="rIdRef{k}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="{escape(u)}" TargetMode="External"/>'
        for k, src in enumerate(IMGS, 1):
            add += f'<Relationship Id="rIdFig{k}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/fig{k}.png"/>'
            files[f'word/media/fig{k}.png'] = Path(src).read_bytes()
        files['word/_rels/document.xml.rels'] = rels.replace('</Relationships>', add + '</Relationships>').encode('utf8')
        ct = files['[Content_Types].xml'].decode('utf8')
        if 'Extension="png"' not in ct: ct = ct.replace('<Default Extension="xml"', '<Default Extension="png" ContentType="image/png"/><Default Extension="xml"')
        ct = ct.replace('</Types>', '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/></Types>')
        files['[Content_Types].xml'] = ct.encode('utf8')
        num = files['word/numbering.xml'].decode('utf8')
        i = num.index('<w:num ')
        num = num[:i] + BULLET_ABS + num[i:]
        num = num.replace('</w:numbering>', '<w:num w:numId="90"><w:abstractNumId w:val="90"/></w:num></w:numbering>')
        files['word/numbering.xml'] = num.encode('utf8')
    files['word/document.xml'] = (head + inner + sect + '</w:body></w:document>').encode('utf8')
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items(): z.writestr(n, b)

def cover_inner():
    doc = (TPL / 'cover/word/document.xml').read_text(encoding='utf8')
    inner = doc[doc.index('<w:body>') + len('<w:body>'):doc.rindex('<w:sectPr')]
    ps = re.findall(r'<w:p[ >].*?</w:p>', inner, flags=re.S)
    tgt = [q for q in ps if '研究題目' in ''.join(re.findall(r'<w:t[^>]*>([^<]*)</w:t>', q))][0]
    rpr = re.search(r'<w:r><w:rPr>(.*?)</w:rPr>', tgt).group(1)
    ppr = re.search(r'<w:pPr>.*?</w:pPr>', tgt).group(0)
    new = f'<w:p>{ppr}<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">研究題目：{escape(TITLE)}</w:t></w:r></w:p>'
    return inner.replace(tgt, new)

OUT = HERE / os.environ.get('FR_OUT', 'out'); OUT.mkdir(exist_ok=True)
package('body', OUT / '正文.docx', BODY)
cov = cover_inner()
package('cover', OUT / '封面.docx', cov, with_body_parts=False)
csect = re.findall(r'<w:sectPr.*?</w:sectPr>', (TPL / 'cover/word/document.xml').read_text(encoding='utf8'), flags=re.S)[-1]
package('body', OUT / '完整版.docx', cov + f'<w:p><w:pPr>{csect}</w:pPr></w:p>' + BODY)
print('built', [p.name for p in OUT.iterdir()], 'images', len(IMGS))

