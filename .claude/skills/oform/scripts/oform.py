#!/usr/bin/env python3
# oform v1.0 — звичайні форми 1С (Ext/Form.bin): info / unpack / pack / compile
# Формат макета — версія 27 (платформа 8.3.13). Прототипи елементів — ../prototypes/*.brace.
import argparse
import base64
import copy
import html
import json
import os
import re
import sys
import uuid
import zlib
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brace            # noqa: E402
import v8container      # noqa: E402

PROTO_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'prototypes')
EV = 'e1692cc2-605b-4535-84dd-28440238746c'          # маркер «процедура модуля форми»
GUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
NONE_SLOT = ['0', ['2', '-1', '6', '0'], ['2', '-1', '6', '0']]
BLOB_HDR = bytes.fromhex('0201534b6ff4888dc14ea0d5ebb6bda0a70d')
NS = {'md': 'http://v8.1c.ru/8.3/MDClasses', 'v8': 'http://v8.1c.ru/8.1/data/core',
      'xr': 'http://v8.1c.ru/8.3/xcf/readable'}

TYPES = {  # GUID типу елемента -> назва
    '0fc7e20d-f241-460c-bdf4-5ad88e5474a5': 'Надпись', '381ed624-9217-4e63-85db-c4c3cb87daae': 'ПолеВвода',
    'e69bf21d-97b2-4f37-86db-675aea9ec2cb': 'КоманднаяПанель', 'ea83fe3a-ac3c-4cce-8045-3dddf35b28b1': 'ТабличноеПоле',
    '35af3d93-d7c7-4a2e-a8eb-bac87a1a3f26': 'Флажок', '6ff79819-710e-4145-97cd-1618da79e3e2': 'Кнопка',
    '90db814a-c75f-4b54-bc96-df62e554d67d': 'РамкаГруппы', '09ccdc77-ea1a-4a6d-ab1c-3435eada2433': 'Панель',
    '782e569a-79a7-4a4f-a936-b48d013936ec': 'Переключатель', '64483e7f-3833-48e2-8c75-2c31aac49f6e': 'ПолеВыбора',
    '36e52348-5d60-4770-8e89-a16ed50a2006': 'Разделитель', '14c4a229-bfc3-42fe-9ce1-2da049fd0109': 'ПолеТекстовогоДокумента',
    '236a17b3-7f44-46d9-a907-75f9cdc61ab5': 'ПолеТабличногоДокумента', 'b1db1f86-abbb-4cf0-8852-fe6ae21650c2': 'Индикатор',
    'd92a805c-98ae-4750-9158-d9ce7cec2f20': 'ПолеHTMLДокумента', 'a8b97779-1a4b-4059-b09c-807f86d2a461': 'Диаграмма',
    '19f8b798-314e-4b4e-8121-905b2a7a03f5': 'ПолеСписка', '151ef23e-6bb2-4681-83d0-35bc2217230c': 'ПолеКартинки',
    '6c06cd5d-8481-4b6f-a90a-7a97a8bb8bef': 'ПолосаРегулирования',
}
EVENTS = {  # тип елемента -> подія -> числовий ідентифікатор у макеті (зібрано з форм Acc_copy)
    'form': {'ПриОткрытии': 70001, 'ПередЗакрытием': 70002, 'ПриЗакрытии': 70003, 'ОбработкаВыбора': 70004},
    'input': {'ПриИзменении': 2147483647, 'НачалоВыбора': 2, 'Очистка': 3, 'ОбработкаВыбора': 7,
              'НачалоВыбораИзСписка': 1},
    'button': {'Нажатие': 0},
    'check': {'ПриИзменении': 2147483647},
    'label': {'Нажатие': 0},
    'table': {'ПриВыводеСтроки': 47, 'ПриОкончанииРедактирования': 49, 'ПриИзмененииФлажка': 45,
              'ПриАктивизацииСтроки': 35, 'ОбработкаВыбора': 52},
}
REF_FOLDERS = {'CatalogRef': 'Catalogs', 'DocumentRef': 'Documents', 'EnumRef': 'Enums',
               'ChartOfCalculationTypesRef': 'ChartsOfCalculationTypes', 'ChartOfAccountsRef': 'ChartsOfAccounts',
               'ChartOfCharacteristicTypesRef': 'ChartsOfCharacteristicTypes', 'ExchangePlanRef': 'ExchangePlans',
               'BusinessProcessRef': 'BusinessProcesses', 'TaskRef': 'Tasks'}


def fail(msg):
    print('Помилка: ' + msg, file=sys.stderr)
    sys.exit(1)


def q(s):
    return '"%s"' % str(s).replace('"', '""')


def unq(s):
    return s[1:-1].replace('""', '"') if isinstance(s, str) and s.startswith('"') else s


LANGS = ('ru', 'uk', 'en')   # порядок мов у підписах, як у формах Acc_copy


def ml(text):
    """Текст специфікації -> список (мова, текст). Рядок — лише ru; словник {"ru":..,"uk":..,"en":..} — усі мови."""
    if not text:
        return []
    if isinstance(text, dict):
        extra = [k for k in text if k not in LANGS]
        if extra:
            fail('невідомі мови %s у тексті %s (є %s)' % (extra, text, ', '.join(LANGS)))
        return [(k, text[k]) for k in LANGS if text.get(k)]
    return [('ru', text)]


def caption(text):
    items = ml(text)
    return ['1', str(len(items))] + [[q(k), q(v)] for k, v in items] if items else ['1', '0']


def synonym_xml(text, ind):
    """Вміст <Synonym> для XML-вигрузки: по одному v8:item на мову."""
    return ''.join('%s<v8:item>\n%s\t<v8:lang>%s</v8:lang>\n%s\t<v8:content>%s</v8:content>\n%s</v8:item>\n'
                   % (ind, ind, k, ind, html.escape(v, quote=False), ind) for k, v in ml(text))


# ============================================================ метадані (XML вигрузки)
class ObjectMeta:
    """Корінь обробки (ExternalDataProcessor / DataProcessor) з XML-вигрузки."""

    def __init__(self, path):
        self.path = path
        root = ET.parse(path).getroot()
        obj = root[0]
        self.kind = obj.tag.split('}')[1]
        if self.kind not in ('ExternalDataProcessor', 'DataProcessor'):
            fail('підтримуються лише обробки (ExternalDataProcessor / DataProcessor), а не ' + self.kind)
        self.version = root.get('version', '2.7')
        props = obj.find('md:Properties', NS)
        self.name = props.find('md:Name', NS).text
        self.object_type = None
        for gt in obj.findall('md:InternalInfo/xr:GeneratedType', NS):
            if gt.get('category') == 'Object':
                self.object_type = gt.find('xr:TypeId', NS).text
        self.attrs, self.ts = {}, {}
        co = obj.find('md:ChildObjects', NS)
        for a in (co if co is not None else []):
            tag = a.tag.split('}')[1]
            if tag == 'Attribute':
                self.attrs[a.find('md:Properties/md:Name', NS).text] = (a.get('uuid'), a.find('md:Properties/md:Type', NS))
            elif tag == 'TabularSection':
                tsname = a.find('md:Properties/md:Name', NS).text
                tid = next(g.find('xr:TypeId', NS).text for g in a.findall('md:InternalInfo/xr:GeneratedType', NS)
                           if g.get('category') == 'TabularSection')
                cols = {}
                for c in a.findall('md:ChildObjects/md:Attribute', NS):
                    cols[c.find('md:Properties/md:Name', NS).text] = (c.get('uuid'), c.find('md:Properties/md:Type', NS))
                self.ts[tsname] = (a.get('uuid'), tid, cols)
        self.by_uuid = {u: n for n, (u, t) in self.attrs.items()}
        for tsn, (u, tid, cols) in self.ts.items():
            self.by_uuid[u] = tsn
            for cn, (cu, ct) in cols.items():
                self.by_uuid[cu] = tsn + '.' + cn


class TypeResolver:
    def __init__(self, config_src):
        self.src = config_src
        self.cache = {}

    def ref(self, kind, name):
        key = kind + '.' + name
        if key not in self.cache:
            if not self.src:
                fail('тип %s: не задано -ConfigSrc (і не знайдено в .v8-project.json)' % key)
            p = os.path.join(self.src, REF_FOLDERS.get(kind, ''), name + '.xml')
            if not os.path.exists(p):
                fail('тип %s: немає файлу %s' % (key, p))
            m = re.search(r'name="%s" category="Ref">\s*<xr:TypeId>([0-9a-f-]+)<' % re.escape(key),
                          open(p, encoding='utf-8-sig').read())
            if not m:
                fail('тип %s: не знайдено TypeId у %s' % (key, p))
            self.cache[key] = m.group(1)
        return self.cache[key]

    def pattern(self, type_el):
        """<Type> з XML -> ['"Pattern"', ...]"""
        items = []
        for t in type_el.findall('v8:Type', NS):
            v = t.text
            if v == 'xs:string':
                sq = type_el.find('v8:StringQualifiers', NS)
                ln = int(sq.find('v8:Length', NS).text) if sq is not None else 0
                var = sq is None or sq.find('v8:AllowedLength', NS).text == 'Variable'
                items.append(['"S"'] if ln == 0 else ['"S"', str(ln), '1' if var else '0'])
            elif v == 'xs:decimal':
                nq = type_el.find('v8:NumberQualifiers', NS)
                d, f = nq.find('v8:Digits', NS).text, nq.find('v8:FractionDigits', NS).text
                items.append(['"N"', d, f, '1' if nq.find('v8:AllowedSign', NS).text == 'Nonnegative' else '0'])
            elif v == 'xs:dateTime':
                dq = type_el.find('v8:DateQualifiers', NS)
                fr = dq.find('v8:DateFractions', NS).text if dq is not None else 'DateTime'
                items.append({'Date': ['"D"', '"D"'], 'Time': ['"D"', '"T"']}.get(fr, ['"D"']))
            elif v == 'xs:boolean':
                items.append(['"B"'])
            elif v.startswith('cfg:'):
                kind, name = v[4:].split('.', 1)
                items.append(['"#"', self.ref(kind, name)])
            else:
                fail('тип %s не підтримується' % v)
        return ['"Pattern"'] + items


def default_config_src(start):
    d = os.path.abspath(start)
    while True:
        p = os.path.join(d, '.v8-project.json')
        if os.path.exists(p):
            cfg = json.load(open(p, encoding='utf-8-sig'))
            db = next((x for x in cfg.get('databases', []) if x.get('id') == cfg.get('default')), None)
            return db.get('configSrc') if db else None
        nd = os.path.dirname(d)
        if nd == d:
            return None
        d = nd


# ============================================================ команда compile — генерація форми
def load_proto(name):
    return brace.parse(open(os.path.join(PROTO_DIR, name + '.brace'), encoding='utf-8-sig').read())


def handler(ev_id, proc):
    d = ['1', '3', ['"ru"', q(proc)], ['"uk"', q(proc)], ['"en"', q(proc)]]
    return [str(ev_id), EV, ['3', q(proc), ['1', q(proc), copy.deepcopy(d), copy.deepcopy(d), copy.deepcopy(d),
                                            ['3', '0', ['0'], '""', '-1', '-1', '1', '0'], ['0', '0', '0']]]]


def events_node(kind, evs, where):
    if not evs:
        return ['0']
    out = []
    for ev, proc in evs.items():
        if ev not in EVENTS[kind]:
            fail('%s: подія «%s» не підтримується для %s (є: %s)' % (where, ev, kind, ', '.join(EVENTS[kind])))
        out.append(handler(EVENTS[kind][ev], proc))
    return [str(len(out))] + out


def cell_blob(field_props):
    text = b'\xef\xbb\xbf' + brace.dump(field_props).encode('utf-8')
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    data = BLOB_HDR + c.compress(len(text).to_bytes(8, 'little') + text) + c.flush()
    b64 = base64.b64encode(data).decode()
    return '#base64:' + '\r\n'.join(b64[i:i + 64] for i in range(0, len(b64), 64))


def compile_form(spec, meta, types, module_text):
    P = {k: load_proto(k) for k in ['label', 'input-ref', 'input-str', 'input-str-btn', 'input-date', 'check',
                                    'table', 'cmdbar', 'column-data', 'column-check', 'html', 'form-skeleton']}
    W, H = int(spec.get('width', 600)), int(spec.get('height', 400))
    elements, bindings = [], []

    def add(proto, el, rect, slots, data_uuid=None, pq=('0', '0')):
        node = copy.deepcopy(proto)
        eid = len(elements) + 1
        node[1] = str(eid)
        node[4][1] = q(el['name'])
        e = dict(node=node, id=eid, name=el['name'], rect=rect, slots=slots, pq=pq)
        elements.append(e)
        if data_uuid:
            bindings.append((eid, data_uuid))
        return e

    def geometry(el):
        l, t, w, h = el['rect']
        anchors = el.get('anchor', [])
        anchors = anchors.split(',') if isinstance(anchors, str) else anchors
        anchors = [a.strip() for a in anchors if a.strip()]
        slots = {}
        if 'dockBottom' in anchors:          # рухається разом з нижнім краєм форми, висота стала
            slots[0] = ('self', 1, -h)
            slots[1] = (0, 1, -(H - (t + h)))
        elif 'bottom' in anchors:            # розтягується донизу
            slots[1] = (0, 1, -(H - (t + h)))
        else:
            slots[1] = ('self', 0, h)
        if 'right' in anchors:               # розтягується праворуч
            slots[3] = (0, 3, -(W - (l + w)))
        else:
            slots[3] = ('self', 2, w)
        for a in anchors:
            if a not in ('right', 'bottom', 'dockBottom'):
                fail('%s: невідома прив’язка «%s» (є right, bottom, dockBottom)' % (el['name'], a))
        return (l, t, l + w, t + h), slots

    def attr(name, where):
        if name not in meta.attrs:
            fail('%s: у обробки %s немає реквізиту «%s»' % (where, meta.name, name))
        return meta.attrs[name]

    for el in spec['elements']:
        kind, name = el.get('type'), el.get('name')
        if not name:
            fail('у елемента немає name: %s' % el)
        if name in {e['name'] for e in elements}:
            fail('повторне ім’я елемента «%s»' % name)
        rect, slots = geometry(el)

        if kind == 'label':
            e = add(P['label'], el, rect, slots)
            e['node'][2][1][2] = caption(el.get('text', ''))
            if el.get('events'):
                fail('%s: події надпису не підтримуються генератором' % name)

        elif kind == 'input':
            au, at = attr(el.get('data', name), name)
            pat = types.pattern(at)
            first = pat[1][0] if len(pat) > 1 else '"S"'
            if first == '"#"':
                proto = P['input-ref']
            elif first == '"D"':
                proto = P['input-date']
            elif el.get('choiceButton'):
                proto = P['input-str-btn']
            else:
                proto = P['input-str']
            e = add(proto, el, rect, slots, au)
            props = e['node'][2]
            props[1] = pat
            props[2][0][0][12] = caption(el.get('tooltip', ''))
            props[4] = events_node('input', el.get('events'), name)

        elif kind == 'check':
            au, at = attr(el.get('data', name), name)
            e = add(P['check'], el, rect, slots, au)
            text = el.get('text', name)
            e['node'][2][1][0][2] = caption(text)
            e['node'][2][1][0][0][12] = caption(el.get('tooltip', text))
            if el.get('events'):
                fail('%s: події флажка поки не підтримуються генератором' % name)

        elif kind == 'cmdbar':
            e = add(P['cmdbar'], el, rect, slots)
            props = e['node'][2][1]
            props[4] = '2' if el.get('align') == 'right' else '0'
            pg = str(uuid.uuid4())
            acts, items, sep = [], [], 0
            for i, b in enumerate(el.get('buttons', []), 1):
                bg = str(uuid.uuid4())
                if b == '-':
                    sep += 1
                    acts.append(['6', bg, '1', 'abde0c9a-18a6-4e0c-bbaa-af26b911b3e6', ['1', '9d0a2e40-b978-11d4-84b6-008048da06df', '0'], '0'])
                    items += [bg, ['8', q('Разделитель' + ('' if sep == 1 else str(sep))), '0', '1', ['1', '0'], '0', pg, str(i),
                                   '1e2', '2', '1', '1', '0', '1', '0', '0']]
                else:
                    act = ['6', bg, '1', EV, handler(0, b['action'])[2], '0']
                    pic = b.get('picture')
                    if pic is not None:
                        # картинка кнопки — як пише Конфігуратор: загальна картинка конфігурації за UUID
                        # ({0,<uuid>}) або системна за номером ({-11})
                        ref = [str(pic)] if isinstance(pic, int) else ['0', pic]
                        act[5] = '1'
                        act.append(['4', '1', ref, '""', '-1', '-1', '1', '0', '""'])
                    acts.append(act)
                    # режим відображення: 1 — лише текст, 3 — надпис і картинка (як у Конфігураторі)
                    mode = {'text': '1', 'textPicture': '3'}.get(b.get('mode', 'textPicture' if pic is not None else 'text'))
                    if mode is None:
                        fail('%s: невідомий mode «%s» кнопки %s (є text, textPicture)' % (name, b.get('mode'), b['name']))
                    items += [bg, ['8', q(b['name']), '0', '1', caption(b.get('text', b['name'])), '1', pg, str(i),
                                   '1e2', '0', mode, '1', '0', '1', '0', '0']]
            n = len(el.get('buttons', []))
            props[7] = (['5', pg, str(n), '1', str(n)] + acts +
                        ['1', ['5', 'b78f2e80-ec68-11d4-9dcf-0050bae2bc79', '4', '0', str(n)] + items + [['-1', '0', ['0']]]])

        elif kind == 'table':
            tsname = el.get('data', name)
            if tsname not in meta.ts:
                fail('%s: у обробки %s немає табличної частини «%s»' % (name, meta.name, tsname))
            ts_uuid, ts_type, ts_cols = meta.ts[tsname]
            e = add(P['table'], el, rect, slots, ts_uuid)
            props = e['node'][2]
            props[1] = ['"Pattern"', ['"#"', ts_type]]
            props[4] = events_node('table', el.get('events'), name)
            cols = []
            for ci, c in enumerate(el.get('columns', [])):
                cname = c['data']
                if cname not in ts_cols:
                    fail('%s: у ТЧ «%s» немає реквізиту «%s»' % (name, tsname, cname))
                cu, ct = ts_cols[cname]
                pat = types.pattern(ct)
                is_check = c.get('kind') == 'check' or (c.get('kind') is None and pat[1:] == [['"B"']])
                if is_check:
                    col = copy.deepcopy(P['column-check'])
                    body = col[1][1][1]
                    body[6], body[7] = '-1', str(ci)
                    col[1][1][2], col[1][1][3] = ['-1'], ['0', cu]
                    body[9] = '12590592' if c.get('edit', True) else '12589058'
                else:
                    col = copy.deepcopy(P['column-data'])
                    body = col[1][1][1]
                    body[6], body[7] = str(ci), '-1'
                    col[1][1][2], col[1][1][3] = ['0', cu], ['-1']
                    body[35] = pat
                    cell_proto = P['input-ref'] if pat[1][0] == '"#"' else P['input-str']
                    cp = copy.deepcopy(cell_proto[2])
                    cp[1] = pat
                    cp[2][0][0][12] = ['1', '0']
                    cp[4] = ['0']
                    body[39] = [[cell_blob(cp)], '0']
                    body[9] = '12590592' if c.get('edit') else '12590594'
                chars = int(c.get('width', 10))
                body[1] = caption(c.get('text', cname))
                body[4] = '%.13g' % (chars * 6.83)
                body[5] = str(ci)
                body[26] = '0'
                body[30] = q(cname)
                body[32] = str(chars)
                cols.append(col)
            props[2][1][23] = [str(len(cols))] + cols
        elif kind == 'html':
            # Поле HTML-документа без прив'язки до даних: текст задається в модулі (УстановитьТекст).
            add(P['html'], el, rect, slots)
            if el.get('events'):
                fail('%s: події поля HTML-документа поки не підтримуються генератором' % name)
        else:
            fail('%s: невідомий тип «%s» (є label, input, check, cmdbar, table, html)' % (name, kind))

    # ---- прив’язки і списки залежних меж
    form_groups = {k: [] for k in range(4)}
    for e in elements:
        e['groups'] = {k: [] for k in range(4)}
    for e in elements:
        for slot, (ref, rb, off) in e['slots'].items():
            rid = e['id'] if ref == 'self' else ref
            (form_groups if rid == 0 else e['groups'])[rb].append(['0', str(e['id']), str(slot)])
    for z, e in enumerate(elements):
        l, t, r, b = e['rect']
        slots = []
        for s in range(6):
            if s in e['slots']:
                ref, rb, off = e['slots'][s]
                slots.append(['0', ['2', str(e['id'] if ref == 'self' else ref), str(rb), str(off)], ['2', '-1', '6', '0']])
            else:
                slots.append(copy.deepcopy(NONE_SLOT))
        groups = []
        for k in range(4):
            groups += [str(len(e['groups'][k]))] + e['groups'][k]
        e['node'][3] = ['8', str(l), str(t), str(r), str(b), '1'] + slots + groups + ['0', '0', '0', str(z), str(z + 1)] + list(e['pq'])

    # ---- форма
    form = P['form-skeleton']
    fp = form[1]
    fp[1] = [caption(spec.get('title', meta.name)), str(len(elements)), '4294967295']
    pprops = fp[2][1][1]
    groups = []
    for k in range(4):
        groups += [str(len(form_groups[k]))] + form_groups[k]
    old = 2
    for _ in range(4):                       # прибрати старі 4 групи з прототипу
        old += 1 + int(pprops[old])
    pprops[2:old] = groups
    gi = 2 + len(groups)
    guides = pprops.index('4', gi + 2)
    pprops[guides + 1:guides + 5] = [['2', '8', '1', '1', '1', '0', '0', '0', '0'], ['2', '33', '0', '1', '2', '0', '0', '0', '0'],
                                     ['2', str(W - 8), '1', '1', '3', '0', '0', '8', '0'], ['2', str(H - 33), '0', '1', '4', '0', '0', '33', '0']]
    fp[2][2] = [str(len(elements))] + [e['node'] for e in elements]
    fp[3], fp[4] = str(W), str(H)
    fp[10] = str(len(elements) + 20)
    form[2] = [['1'], '2', ['1', [['1'], '0', '0', '1', '"ОбработкаОбъект"', ['"Pattern"', ['"#"', meta.object_type]]]],
               [str(len(bindings))] + [[str(eid), ['2', ['1'], ['0', u]]] for eid, u in bindings]]
    form[4] = events_node('form', spec.get('events'), 'форма')
    text = brace.dump(form)
    assert brace.dump(brace.parse(text)) == text
    return text, len(elements), len(bindings)


FORM_XML = '''<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses" xmlns:app="http://v8.1c.ru/8.2/managed-application/core" xmlns:cfg="http://v8.1c.ru/8.1/data/enterprise/current-config" xmlns:cmi="http://v8.1c.ru/8.2/managed-application/cmi" xmlns:ent="http://v8.1c.ru/8.1/data/enterprise" xmlns:lf="http://v8.1c.ru/8.2/managed-application/logform" xmlns:style="http://v8.1c.ru/8.1/data/ui/style" xmlns:sys="http://v8.1c.ru/8.1/data/ui/fonts/system" xmlns:v8="http://v8.1c.ru/8.1/data/core" xmlns:v8ui="http://v8.1c.ru/8.1/data/ui" xmlns:web="http://v8.1c.ru/8.1/data/ui/colors/web" xmlns:win="http://v8.1c.ru/8.1/data/ui/colors/windows" xmlns:xen="http://v8.1c.ru/8.3/xcf/enums" xmlns:xpr="http://v8.1c.ru/8.3/xcf/predef" xmlns:xr="http://v8.1c.ru/8.3/xcf/readable" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="{ver}">
	<Form uuid="{uuid}">
		<Properties>
			<Name>{name}</Name>
			<Synonym>
{syn}			</Synonym>
			<Comment/>
			<FormType>Ordinary</FormType>
			<IncludeHelpInContents>false</IncludeHelpInContents>
			<UsePurposes>
				<v8:Value xsi:type="app:ApplicationUsePurpose">PlatformApplication</v8:Value>
				<v8:Value xsi:type="app:ApplicationUsePurpose">MobilePlatformApplication</v8:Value>
			</UsePurposes>
			<ExtendedPresentation/>
		</Properties>
	</Form>
</MetaDataObject>
'''


def register_form(meta, form_name, title):
    base = os.path.join(os.path.dirname(meta.path), meta.name)
    fx = os.path.join(base, 'Forms', form_name + '.xml')
    os.makedirs(os.path.join(base, 'Forms', form_name, 'Ext'), exist_ok=True)
    msgs = []
    if not os.path.exists(fx):
        open(fx, 'w', encoding='utf-8-sig', newline='\r\n').write(
            FORM_XML.format(ver=meta.version, uuid=uuid.uuid4(), name=form_name, syn=synonym_xml(title or form_name, '\t\t\t\t')))
        msgs.append('створено ' + fx)
    txt = open(meta.path, encoding='utf-8-sig').read()
    nl = '\r\n' if '\r\n' in txt else '\n'
    if '<Form>%s</Form>' % form_name not in txt:
        if '<ChildObjects/>' in txt:
            txt = txt.replace('<ChildObjects/>', '<ChildObjects>%s\t\t\t<Form>%s</Form>%s\t\t</ChildObjects>' % (nl, form_name, nl), 1)
        elif '<Form>' in txt:
            # нова форма — одразу після останньої наявної, перед макетами (порядок вигрузки: Form, потім Template)
            i = txt.rindex('</Form>') + len('</Form>')
            txt = txt[:i] + '%s\t\t\t<Form>%s</Form>' % (nl, form_name) + txt[i:]
        else:
            i = txt.rindex('</ChildObjects>')
            txt = txt[:i] + '\t<Form>%s</Form>%s\t\t' % (form_name, nl) + txt[i:].lstrip('\t')
        msgs.append('форму додано в ChildObjects')
    if '<DefaultForm/>' in txt:
        txt = txt.replace('<DefaultForm/>', '<DefaultForm>%s.%s.Form.%s</DefaultForm>' % (meta.kind, meta.name, form_name), 1)
        msgs.append('форма стала основною (DefaultForm)')
    open(meta.path, 'w', encoding='utf-8-sig', newline='').write(txt)
    return os.path.join(base, 'Forms', form_name, 'Ext', 'Form.bin'), msgs


# ============================================================ команда info — склад форми
def element_nodes(n, out):
    if isinstance(n, list):
        if (len(n) >= 5 and isinstance(n[0], str) and GUID_RE.match(n[0]) and isinstance(n[1], str) and n[1].isdigit()
                and isinstance(n[3], list) and n[3] and n[3][0] == '8'):
            name = next((unq(b[1]) for b in n[2:] if isinstance(b, list) and len(b) > 1 and b[0] == '14'), '?')
            out.append((n, name))
        for x in n:
            element_nodes(x, out)
    return out


def handlers_in(n, stop_ids=()):
    res = []

    def walk(x):
        if isinstance(x, list):
            if len(x) >= 3 and x[1] == EV and isinstance(x[2], list) and len(x[2]) > 1:
                res.append((x[0], unq(x[2][1])))
                return
            if x is not n and len(x) >= 5 and isinstance(x[0], str) and GUID_RE.match(x[0]) and isinstance(x[1], str) and x[1].isdigit() \
                    and isinstance(x[3], list) and x[3] and x[3][0] == '8':
                return   # вкладений елемент
            for y in x:
                walk(y)
    walk(n)
    return res


def ev_name(kind, ev_id):
    for k, v in EVENTS.get(kind, {}).items():
        if str(v) == ev_id:
            return k
    return 'подія ' + ev_id


def info(form_bin, object_xml):
    text, module = v8container.read_form_bin(form_bin)
    t = brace.parse(text)
    meta = None
    if object_xml is None:
        m = re.match(r'(.*[\\/](?:DataProcessors|Reports|Documents|Catalogs)[\\/][^\\/]+)[\\/]Forms[\\/]', form_bin)
        if m and os.path.exists(m.group(1) + '.xml'):
            object_xml = m.group(1) + '.xml'
    if object_xml:
        try:
            meta = ObjectMeta(object_xml)
        except SystemExit:
            meta = None
    by_uuid = meta.by_uuid if meta else {}
    fp = t[1]
    cap = fp[1][0] if isinstance(fp[1], list) and fp[1] and isinstance(fp[1][0], list) else []
    title = unq(cap[2][1]) if len(cap) > 2 and isinstance(cap[2], list) and len(cap[2]) > 1 else ''
    print('Форма: «%s»  %sx%s  версія формату %s' % (title, fp[3], fp[4], t[0]))
    form_attrs = {}
    if len(t) > 2 and isinstance(t[2], list) and len(t[2]) > 2:
        for a in t[2][2][1:]:
            if isinstance(a, list) and len(a) > 4:
                nm = next((unq(x) for x in a if isinstance(x, str) and x.startswith('"')), '?')
                form_attrs[a[0][0]] = nm
        print('Реквізити форми: ' + ', '.join(form_attrs.values()))
    binds = {}
    if len(t) > 2 and isinstance(t[2], list) and len(t[2]) > 3:
        for b in t[2][3][1:]:
            p = b[1]
            if p[0] == '2':
                base = form_attrs.get(p[1][0], '?')
                sub = by_uuid.get(p[2][1], p[2][1]) if len(p) > 2 and len(p[2]) > 1 else ''
                binds[b[0]] = sub if base == 'ОбработкаОбъект' else base + '.' + sub
            elif p[0] == '1':
                binds[b[0]] = form_attrs.get(p[1][0], '?')
            else:
                binds[b[0]] = brace.dump(p).replace('\r\n', '')
    fev = handlers_in(t[4]) if len(t) > 4 else []
    if fev:
        print('Події форми: ' + ', '.join('%s → %s' % (ev_name('form', i), h) for i, h in fev))
    kind_map = {'ПолеВвода': 'input', 'ПолеВыбора': 'input', 'Флажок': 'check', 'Надпись': 'label',
                'ТабличноеПоле': 'table', 'Кнопка': 'button'}
    print('Елементи:')
    for n, name in element_nodes(t[1][2], []):
        typ = TYPES.get(n[0], n[0])
        c = n[3]
        line = '  %-28s %-22s [%s,%s %sx%s]' % (name, typ, c[1], c[2], int(c[3]) - int(c[1]), int(c[4]) - int(c[2]))
        if n[1] in binds:
            line += '  дані: ' + binds[n[1]]
        hs = handlers_in(n)
        if typ == 'КоманднаяПанель':
            btns = [unq(x[1]) for x in brace_walk(n[2]) if isinstance(x, list) and len(x) > 8 and x[0] == '8' and isinstance(x[1], str)
                    and x[1].startswith('"') and x[8] == '1e2']
            if btns:
                line += '  кнопки: ' + ', '.join(btns)
            if hs:
                line += '  дії: ' + ', '.join(h for i, h in hs)
        elif hs:
            line += '  події: ' + ', '.join('%s → %s' % (ev_name(kind_map.get(typ, ''), i), h) for i, h in hs)
        print(line)
        if typ == 'ТабличноеПоле':
            try:
                cols = n[2][2][1][23]
                for col in cols[1:]:
                    body = col[1][1][1]
                    data = col[1][1][2]
                    chk = col[1][1][3]
                    d = by_uuid.get(data[1], data[1]) if len(data) > 1 else (('☑ ' + by_uuid.get(chk[1], chk[1])) if len(chk) > 1 else '')
                    print('      колонка %-22s «%s»  %s' % (unq(body[30]), unq(body[1][2][1]) if len(body[1]) > 2 else '', d))
            except (IndexError, TypeError):
                pass
    nproc = len(re.findall(r'(?im)^\s*(процедура|функция)\s', module))
    print('Модуль: %d рядків, процедур/функцій: %d' % (module.count('\n') + 1, nproc))


def brace_walk(n):
    if isinstance(n, list):
        yield n
        for x in n:
            yield from brace_walk(x)


# ============================================================ командний рядок
def ci_args(parser):
    argv = list(sys.argv[1:])
    names = {s.lower(): s for a in parser._actions for s in a.option_strings}
    for sp in [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]:
        for p in sp.choices.values():
            names.update({s.lower(): s for a in p._actions for s in a.option_strings})
    argv = [names.get(x.lower(), x) if x.startswith('-') else x for x in argv]
    return parser.parse_args(argv)


def main():
    ap = argparse.ArgumentParser(description='Звичайні форми 1С (Form.bin)')
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('info'); p.add_argument('-FormPath', required=True); p.add_argument('-ObjectXml')
    p = sp.add_parser('unpack'); p.add_argument('-FormPath', required=True); p.add_argument('-OutDir', required=True)
    p = sp.add_parser('pack'); p.add_argument('-SrcDir', required=True); p.add_argument('-FormPath', required=True)
    p = sp.add_parser('compile')
    p.add_argument('-Spec', required=True); p.add_argument('-ObjectXml'); p.add_argument('-ConfigSrc')
    p.add_argument('-Module'); p.add_argument('-FormName', default='Форма'); p.add_argument('-OutFile')
    p.add_argument('-Register', action='store_true')
    p = sp.add_parser('button-pictures'); p.add_argument('-FormPath', required=True); p.add_argument('-ConfigSrc', default=os.path.join('src', 'acc'))
    p = sp.add_parser('pictures-index'); p.add_argument('-ConfigSrc', required=True)
    p.add_argument('-OutFile', default=os.path.join('.cache', 'picture-index.json'))
    p = sp.add_parser('pictures'); p.add_argument('-Find', required=True); p.add_argument('-ConfigSrc', default=os.path.join('src', 'acc'))
    p.add_argument('-Index', default=os.path.join('.cache', 'picture-index.json'))
    p = sp.add_parser('set-picture'); p.add_argument('-FormPath', required=True)
    p.add_argument('-Button', required=True); p.add_argument('-Picture', required=True)
    p.add_argument('-Mode', default='textPicture', choices=['text', 'textPicture']); p.add_argument('-ConfigSrc', default=os.path.join('src', 'acc'))
    p.add_argument('-Index', default=os.path.join('.cache', 'picture-index.json'))
    a = ci_args(ap)

    if a.cmd in ('button-pictures', 'pictures-index', 'pictures', 'set-picture'):
        import pictures
        if a.cmd == 'button-pictures':
            pictures.cmd_button_pictures(a.FormPath, a.ConfigSrc)
        elif a.cmd == 'pictures-index':
            pictures.cmd_index(a.ConfigSrc, a.OutFile)
        elif a.cmd == 'pictures':
            pictures.cmd_find(a.Index, a.Find, a.ConfigSrc)
        else:
            pictures.cmd_set(a.FormPath, a.Button, a.Picture, a.Mode, a.Index, a.ConfigSrc)
    elif a.cmd == 'info':
        info(a.FormPath, a.ObjectXml)
    elif a.cmd == 'unpack':
        form, module = v8container.read_form_bin(a.FormPath)
        os.makedirs(a.OutDir, exist_ok=True)
        brace.parse(form)
        open(os.path.join(a.OutDir, 'form.txt'), 'w', encoding='utf-8-sig', newline='').write(form)
        open(os.path.join(a.OutDir, 'module.bsl'), 'w', encoding='utf-8-sig', newline='').write(module)
        print('Розпаковано: form.txt (%d симв.), module.bsl (%d рядків) → %s' % (len(form), module.count('\n') + 1, a.OutDir))
    elif a.cmd == 'pack':
        form = open(os.path.join(a.SrcDir, 'form.txt'), encoding='utf-8-sig').read()
        mp = os.path.join(a.SrcDir, 'module.bsl')
        module = open(mp, encoding='utf-8-sig').read() if os.path.exists(mp) else ''
        try:
            brace.parse(form)
        except Exception as e:
            fail('form.txt не розбирається як скобочний формат: %s' % e)
        n = v8container.write_form_bin(a.FormPath, form, module)
        print('Запаковано: %s (%d байт)' % (a.FormPath, n))
    elif a.cmd == 'compile':
        spec_dir = os.path.dirname(os.path.abspath(a.Spec))
        spec = json.load(open(a.Spec, encoding='utf-8-sig'))
        obj = a.ObjectXml or (os.path.join(spec_dir, spec['object']) if spec.get('object') else None)
        if not obj:
            fail('не задано -ObjectXml (або "object" у специфікації)')
        meta = ObjectMeta(obj)
        cfg = a.ConfigSrc or spec.get('configSrc') or default_config_src(os.getcwd()) or default_config_src(spec_dir)
        out = a.OutFile
        if a.Register:
            out2, msgs = register_form(meta, a.FormName, spec.get('title'))
            out = out or out2
            for m in msgs:
                print(m)
        if not out:
            out = os.path.join(os.path.dirname(meta.path), meta.name, 'Forms', a.FormName, 'Ext', 'Form.bin')
        if a.Module:
            module = open(a.Module, encoding='utf-8-sig').read()
        elif os.path.exists(out):
            module = v8container.read_form_bin(out)[1]
            print('модуль узято з наявного ' + out)
        else:
            module = ''
        text, ne, nb = compile_form(spec, meta, TypeResolver(cfg), module)
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        size = v8container.write_form_bin(out, text, module)
        print('Form.bin: %s — елементів %d, прив’язок даних %d, %d байт' % (out, ne, nb, size))


if __name__ == '__main__':
    main()
