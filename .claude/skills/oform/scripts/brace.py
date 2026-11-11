"""1C brace-format ("скобочный формат") parser / serializer for ordinary-form layouts.
Nodes: list = brace group; str = raw atom (strings keep their quotes, "" escapes untouched)."""


def parse(text):
    if text.startswith('﻿'):
        text = text[1:]
    pos = 0
    n = len(text)

    def skip_ws():
        nonlocal pos
        while pos < n and text[pos] in ' \r\n\t':
            pos += 1

    def atom():
        nonlocal pos
        if text[pos] == '"':
            j = pos + 1
            while True:
                k = text.index('"', j)
                if k + 1 < n and text[k + 1] == '"':
                    j = k + 2
                    continue
                break
            s = text[pos:k + 1]
            pos = k + 1
            return s
        j = pos
        if text[pos] == '#':   # #base64:... may span lines
            while pos < n and text[pos] not in ',}{':
                pos += 1
            return text[j:pos]
        while pos < n and text[pos] not in ',}{\r\n':
            pos += 1
        return text[j:pos]

    def group():
        nonlocal pos
        assert text[pos] == '{', (pos, text[pos:pos + 20])
        pos += 1
        items = []
        skip_ws()
        if text[pos] == '}':
            pos += 1
            return items
        while True:
            skip_ws()
            if text[pos] == '{':
                items.append(group())
            else:
                items.append(atom())
            skip_ws()
            if text[pos] == ',':
                pos += 1
                continue
            assert text[pos] == '}', (pos, text[pos - 40:pos + 20])
            pos += 1
            return items

    skip_ws()
    root = group()
    skip_ws()
    assert pos == n, ('trailing', text[pos:pos + 50])
    return root


def dump(node):
    out = []

    def w(g, first):
        if not first:
            out.append('\r\n')
        out.append('{')
        prev_list = False
        for i, it in enumerate(g):
            if i:
                out.append(',')
            if isinstance(it, list):
                w(it, False)
                prev_list = True
            else:
                out.append(it)
                prev_list = False
        if prev_list:
            out.append('\r\n')
        out.append('}')

    w(node, True)
    return ''.join(out)


def show(node, depth=0, maxdepth=99, out=None):
    """Indented debug view with child indexes."""
    if out is None:
        out = []
    pad = '  ' * depth
    if isinstance(node, list):
        if depth >= maxdepth or all(not isinstance(x, list) for x in node):
            out.append(pad + '{' + ','.join(x if not isinstance(x, list) else '{..}' for x in node) + '}')
        else:
            out.append(pad + '{')
            for i, x in enumerate(node):
                if isinstance(x, list):
                    out.append(pad + '  #%d' % i)
                    show(x, depth + 1, maxdepth, out)
                else:
                    out.append(pad + '  #%d %s' % (i, x))
            out.append(pad + '}')
    return out
