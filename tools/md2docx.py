# -*- coding: utf-8 -*-
r"""md2docx.py - проста конвертація Markdown -> DOCX без зовнішніх залежностей.

Лише стандартна бібліотека (zipfile). Підтримує: заголовки #..####, абзаци,
марковані/нумеровані списки, таблиці, блоки коду ```, горизонтальну лінію,
**жирний**, `код`.

Використання:  python tools\md2docx.py <вхід.md> [<вихід.docx>]
"""
import re
import sys
import zipfile
from xml.sax.saxutils import escape

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
INLINE = re.compile(r'(\*\*.+?\*\*|`[^`]+`)')


def runs(text, base_bold=False, mono=False):
    out = []
    for part in INLINE.split(text):
        if not part:
            continue
        bold, code = base_bold, mono
        if part.startswith('**') and part.endswith('**') and len(part) > 4:
            part, bold = part[2:-2], True
        elif part.startswith('`') and part.endswith('`') and len(part) > 2:
            part, code = part[1:-1], True
        rpr = ''
        if bold:
            rpr += '<w:b/>'
        if code:
            rpr += '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/><w:sz w:val="19"/>'
        out.append('<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>'
                   % ('<w:rPr>%s</w:rPr>' % rpr if rpr else '', escape(part)))
    return ''.join(out)


def para(text, style=None, bold=False, mono=False, num=False, shade=False):
    ppr = ''
    if style:
        ppr += '<w:pStyle w:val="%s"/>' % style
    if num:
        ppr += '<w:ind w:left="360" w:hanging="260"/>'
    if shade:
        ppr += '<w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/><w:spacing w:after="0"/>'
    return '<w:p>%s%s</w:p>' % ('<w:pPr>%s</w:pPr>' % ppr if ppr else '',
                                 runs(text, bold, mono))


def table(rows):
    ncols = max(len(r) for r in rows)
    border = ''.join('<w:%s w:val="single" w:sz="4" w:space="0" w:color="999999"/>' % s
                     for s in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'))
    x = ['<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>%s</w:tblBorders>'
         '<w:tblCellMar><w:left w:w="80" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar>'
         '</w:tblPr>' % border]
    for i, r in enumerate(rows):
        r = r + [''] * (ncols - len(r))
        x.append('<w:tr>')
        for c in r:
            shade = '<w:shd w:val="clear" w:color="auto" w:fill="D9E2F3"/>' if i == 0 else ''
            x.append('<w:tc><w:tcPr>%s</w:tcPr>%s</w:tc>' % (shade, para(c, bold=(i == 0))))
        x.append('</w:tr>')
    x.append('</w:tbl>')
    return ''.join(x) + '<w:p/>'


def split_row(line):
    line = line.strip()
    if line.startswith('|'):
        line = line[1:]
    if line.endswith('|'):
        line = line[:-1]
    return [c.strip().replace('\\|', '|') for c in re.split(r'(?<!\\)\|', line)]


def convert(md):
    body, lines, i = [], md.splitlines(), 0
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if s.startswith('```'):
            i += 1
            while i < len(lines) and not lines[i].strip().startswith('```'):
                body.append(para(lines[i] or ' ', mono=True, shade=True))
                i += 1
            body.append('<w:p/>')
        elif re.match(r'^-{3,}$', s):
            body.append('<w:p><w:pPr><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" '
                        'w:color="999999"/></w:pBdr></w:pPr></w:p>')
        elif s.startswith('|') and i + 1 < len(lines) and re.match(r'^\|[\s:|-]+\|?$', lines[i + 1].strip()):
            rows = [split_row(s)]
            i += 2
            while i < len(lines) and lines[i].strip().startswith('|'):
                rows.append(split_row(lines[i]))
                i += 1
            body.append(table(rows))
            continue
        elif re.match(r'^#{1,4} ', s):
            n = len(s) - len(s.lstrip('#'))
            body.append(para(s[n + 1:], style='Heading%d' % n))
        elif re.match(r'^[-*] ', s):
            body.append(para('• ' + s[2:], num=True))
        elif re.match(r'^\d+[.)] ', s):
            m = re.match(r'^(\d+[.)]) (.*)', s)
            body.append(para(m.group(1) + ' ' + m.group(2), num=True))
        elif s:
            body.append(para(s))
        i += 1
    return body


STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles %s>'
          '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" '
          'w:cs="Calibri" w:eastAsia="Calibri"/><w:sz w:val="22"/><w:lang w:val="uk-UA"/></w:rPr>'
          '</w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="100" w:line="264" '
          'w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
          '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
          % W)
for n, sz in ((1, 34), (2, 28), (3, 24), (4, 22)):
    STYLES += ('<w:style w:type="paragraph" w:styleId="Heading%d"><w:name w:val="heading %d"/>'
               '<w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/>'
               '<w:spacing w:before="240" w:after="100"/><w:outlineLvl w:val="%d"/></w:pPr>'
               '<w:rPr><w:b/><w:color w:val="1F3864"/><w:sz w:val="%d"/></w:rPr></w:style>'
               % (n, n, n - 1, sz))
STYLES += '</w:styles>'


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else re.sub(r'\.md$', '', src) + '.docx'
    md = open(src, encoding='utf-8').read()
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document %s><w:body>%s'
           '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1000" w:right="1000" '
           'w:bottom="1000" w:left="1100" w:header="500" w:footer="500" w:gutter="0"/></w:sectPr>'
           '</w:body></w:document>' % (W, ''.join(convert(md))))
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.'
          'openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType='
          '"application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" '
          'ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType='
          '"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-'
          'officedocument.wordprocessingml.styles+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://'
            'schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type='
            '"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="word/document.xml"/></Relationships>')
    drels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://'
             'schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type='
             '"http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
             'Target="styles.xml"/></Relationships>')
    with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', ct)
        z.writestr('_rels/.rels', rels)
        z.writestr('word/document.xml', doc)
        z.writestr('word/styles.xml', STYLES)
        z.writestr('word/_rels/document.xml.rels', drels)
    print('Записано:', dst)
    return 0


if __name__ == '__main__':
    sys.exit(main())
