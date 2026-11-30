#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Додає українські (uk) тексти до макетів MXL (Template.xml) поруч із російськими (ru).

Режими:
  extract -Template <файл.xml ...> [-Glossary глосарій.tsv]
      друкує тексти ru, яким бракує uk (TSV: ru<TAB>uk; uk порожній, якщо в глосарії немає)
  apply   -Template <файл.xml ...> -Dict <файл.tsv> [-Glossary глосарій.tsv]
      вставляє <v8:item> uk одразу після ru там, де uk ще немає; наявні uk НЕ чіпає
  list    -Template <файл.xml ...>
      звіт: скільки ru / uk і які ru-тексти без uk

TSV: рядки `ru<TAB>uk`; переведення рядка в тексті — `\\n`; `#` — коментар.
Змінні `[Параметр]` лишаються як у ru. Файли пишуться в тому самому кодуванні/EOL.
"""
import re, sys, io, argparse
from xml.sax.saxutils import escape, unescape

RX = re.compile(r'(?P<ind>[ \t]*)<v8:item>\s*<v8:lang>(?P<lang>\w+)</v8:lang>\s*<v8:content>(?P<c>.*?)</v8:content>\s*</v8:item>', re.S)


def load_tsv(path):
    d = {}
    if not path:
        return d
    for line in io.open(path, encoding='utf-8-sig'):
        line = line.rstrip('\r\n')
        if not line or line.startswith('#') or '\t' not in line:
            continue
        ru, uk = line.split('\t', 1)
        d[ru.replace('\\n', '\n')] = uk.replace('\\n', '\n')
    return d


def read(path):
    raw = open(path, 'rb').read()
    bom = raw.startswith(b'\xef\xbb\xbf')
    t = raw.decode('utf-8-sig')
    crlf = '\r\n' in t
    return t.replace('\r\n', '\n'), bom, crlf


def write(path, t, bom, crlf):
    if crlf:
        t = t.replace('\n', '\r\n')
    open(path, 'wb').write((b'\xef\xbb\xbf' if bom else b'') + t.encode('utf-8'))


def pairs(t):
    """[(match_ru, has_uk)] — чи йде одразу після ru блок uk."""
    ms = list(RX.finditer(t))
    out = []
    for i, m in enumerate(ms):
        if m.group('lang') != 'ru':
            continue
        nxt = ms[i + 1] if i + 1 < len(ms) else None
        has = bool(nxt and nxt.group('lang') == 'uk' and not t[m.end():nxt.start()].strip())
        out.append((m, has))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['extract', 'apply', 'list'])
    ap.add_argument('-Template', nargs='+', required=True)
    ap.add_argument('-Dict')
    ap.add_argument('-Glossary')
    a = ap.parse_args()
    gl = load_tsv(a.Glossary)
    dc = load_tsv(a.Dict)
    gl.update(dc)
    seen = set()
    rc = 0
    for p in a.Template:
        t, bom, crlf = read(p)
        ps = pairs(t)
        miss = [(m, ) for m, h in ps if not h]
        if a.mode == 'list':
            print('%s: ru=%d, без uk=%d' % (p, len(ps), len(miss)))
            for (m,) in miss:
                print('   ', unescape(m.group('c')).replace('\n', '\\n'))
        elif a.mode == 'extract':
            for (m,) in miss:
                ru = unescape(m.group('c'))
                if ru in seen or not ru.strip():
                    continue
                seen.add(ru)
                print('%s\t%s' % (ru.replace('\n', '\\n'), gl.get(ru, '').replace('\n', '\\n')))
        else:
            out, last, added, absent = [], 0, 0, []
            for m, h in ps:
                if h:
                    continue
                ru = unescape(m.group('c'))
                if not ru.strip():
                    continue
                uk = gl.get(ru)
                if uk is None:
                    absent.append(ru)
                    continue
                ind = m.group('ind')
                out.append(t[last:m.end()])
                out.append('\n%s<v8:item>\n%s\t<v8:lang>uk</v8:lang>\n%s\t<v8:content>%s</v8:content>\n%s</v8:item>'
                           % (ind, ind, ind, escape(uk), ind))
                last = m.end()
                added += 1
            out.append(t[last:])
            if added:
                write(p, ''.join(out), bom, crlf)
            print('%s: додано uk=%d, без перекладу=%d' % (p, added, len(absent)))
            for ru in absent:
                print('    НЕМАЄ В СЛОВНИКУ:', ru.replace('\n', '\\n'))
            if absent:
                rc = 1
    sys.exit(rc)


if __name__ == '__main__':
    main()
