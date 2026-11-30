#!/usr/bin/env python3
# Картинки кнопок командних панелей звичайних форм (Form.bin):
#   button-pictures  — які картинки зараз на кнопках форми
#   pictures-index   — зібрати словник «картинка → підписи кнопок» з усіх звичайних форм вигрузки
#   pictures         — пошук картинки в словнику за підписом/ім'ям кнопки
#   set-picture      — призначити картинку кнопці наявної форми (без перегенерації форми)
# Картинка в записі кнопки: {0,<UUID>} — картинка з бібліотеки/конфігурації, {-N} — системна за номером.
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brace            # noqa: E402
import oform            # noqa: E402
import v8container      # noqa: E402

UUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
INDEX_DEFAULT = os.path.join('.cache', 'picture-index.json')
STD_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'references', 'std-pictures.json')
CONFIG_DEFAULT = os.path.join('src', 'acc')


def load_std():
    """Стандартні картинки (Бібліотека → «Стандартні»): [{ru, en, ref}] з references/std-pictures.json."""
    if not os.path.exists(STD_FILE):
        return []
    return json.load(open(STD_FILE, encoding='utf-8'))


def load_config_pictures(config_src):
    """Картинки конфігурації (Бібліотека → «Із конфігурації»): [{ru, ref}] з CommonPictures вигрузки."""
    out = []
    d = os.path.join(config_src, 'CommonPictures')
    if not os.path.isdir(d):
        return out
    for f in os.listdir(d):
        if not f.endswith('.xml'):
            continue
        head = open(os.path.join(d, f), encoding='utf-8-sig').read(3000)
        m = re.search(r'<CommonPicture uuid="([0-9a-f-]+)"', head)
        if m:
            out.append({'ru': f[:-4], 'ref': m.group(1)})
    return out


def describe(ref, std, cfg):
    for x in std:
        if x['ref'] == ref:
            return 'стандартна «%s»' % x['ru']
    for x in cfg:
        if x['ref'] == ref:
            return 'з конфігурації «%s»' % x['ru']
    return 'невідома (не з бібліотеки)'


def _caption(node):
    """Перший російський текст підпису з вузла {1,3,{"ru","…"},…} (або порожній рядок)."""
    if isinstance(node, list):
        if len(node) >= 2 and node[0] == '"ru"' and isinstance(node[1], str):
            return oform.unq(node[1])
        for x in node:
            r = _caption(x)
            if r:
                return r
    return ''


def ref_key(ref):
    """Вузол {0,uuid} або {-N} → рядок 'uuid' / '-N'."""
    return ref[1] if len(ref) > 1 and ref[0] == '0' else ref[0]


def make_ref(picture):
    p = str(picture).strip()
    if re.fullmatch(r'-?\d+', p):
        return [p]
    if UUID_RE.match(p.lower()):
        return ['0', p.lower()]
    raise ValueError('очікується UUID або номер системної картинки: ' + p)


def find_buttons(tree):
    """Повертає [(ім'я, підпис, вузол_дії, вузол_кнопки)] для всіх кнопок командних панелей форми."""
    acts, items = {}, {}

    def walk(n):
        if isinstance(n, list):
            if len(n) >= 6 and n[0] == '6' and isinstance(n[1], str) and UUID_RE.match(n[1]) and n[3] == oform.EV:
                acts[n[1]] = n
            for i in range(len(n) - 1):
                a, b = n[i], n[i + 1]
                if (isinstance(a, str) and UUID_RE.match(a) and isinstance(b, list) and len(b) > 10
                        and b[0] == '8' and isinstance(b[1], str) and b[1].startswith('"')):
                    items[a] = b
            for x in n:
                walk(x)
    walk(tree)
    out = []
    for g, act in acts.items():
        it = items.get(g)
        if it is not None:
            out.append((oform.unq(it[1]), _caption(it[4]), act, it))
    return out


def action_picture(act):
    if len(act) >= 7 and isinstance(act[-1], list) and act[-1] and act[-1][0] == '4' and len(act[-1]) > 2:
        return act[-1][2]
    return None


def cmd_button_pictures(form_path, config_src=CONFIG_DEFAULT):
    std, cfg = load_std(), load_config_pictures(config_src)
    text, _ = v8container.read_form_bin(form_path)
    for name, cap, act, it in find_buttons(brace.parse(text)):
        pic = action_picture(act)
        mode = {'1': 'text', '3': 'textPicture'}.get(it[10], it[10])
        rk = ref_key(pic) if pic and pic != ['0'] else None
        print('  %-24s «%s»  режим: %-11s картинка: %s' % (name, cap, mode, ('%s — %s' % (rk, describe(rk, std, cfg))) if rk else '—'))


def cmd_index(config_src, out_file):
    idx = collections.defaultdict(lambda: {'count': 0, 'forms': set(), 'captions': collections.Counter()})
    n_forms = 0
    for root, _, files in os.walk(config_src):
        if 'Form.bin' not in files or 'Forms' not in root:
            continue
        path = os.path.join(root, 'Form.bin')
        try:
            text, _ = v8container.read_form_bin(path)
            tree = brace.parse(text)
        except Exception:
            continue
        n_forms += 1
        for name, cap, act, it in find_buttons(tree):
            pic = action_picture(act)
            if not pic or pic == ['0']:
                continue
            e = idx[ref_key(pic)]
            e['count'] += 1
            e['forms'].add(path)
            e['captions'][cap or name] += 1
    data = {k: {'count': v['count'], 'forms': len(v['forms']), 'captions': v['captions'].most_common(8)}
            for k, v in idx.items()}
    os.makedirs(os.path.dirname(os.path.abspath(out_file)), exist_ok=True)
    json.dump(data, open(out_file, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('Форм розібрано: %d; різних картинок на кнопках: %d → %s' % (n_forms, len(data), out_file))


def load_index(path):
    if not os.path.exists(path):
        oform.fail('немає словника картинок %s: спершу pictures-index -ConfigSrc <вигрузка>' % path)
    return json.load(open(path, encoding='utf-8'))


def search(data, query):
    q = query.lower()
    hits = []
    for k, v in data.items():
        score = sum(c for cap, c in v['captions'] if q in cap.lower())
        if score:
            hits.append((score, k, v))
    hits.sort(key=lambda t: -t[0])
    return hits


def find_named(query, config_src):
    """Пошук за назвою (рос./англ.) серед стандартних і картинок конфігурації: [(вид, ru, en, ref)]."""
    q = query.lower()
    res = [('стандартна', x['ru'], x['en'], x['ref']) for x in load_std()
           if q in x['ru'].lower() or q in x['en'].lower()]
    res += [('конфігурація', x['ru'], '', x['ref']) for x in load_config_pictures(config_src) if q in x['ru'].lower()]
    return res


def cmd_find(index_path, query, config_src=CONFIG_DEFAULT):
    named = find_named(query, config_src)
    for kind, ru, en, ref in named[:40]:
        print('  %-12s %-34s %-34s %s' % (kind, ru, en, ref))
    if len(named) > 40:
        print('  … ще %d (уточніть запит)' % (len(named) - 40))
    # додатково — словник підписів кнопок з форм (якщо збудований): де картинку вже вживали
    if os.path.exists(index_path):
        hits = search(load_index(index_path), query)
        if hits:
            print('  — за підписами кнопок у формах конфігурації:')
        for score, k, v in hits[:8]:
            caps = ', '.join('%s×%d' % (c, n) for c, n in v['captions'][:3])
            print('  %-38s форм: %-4d підписи: %s' % (k, v['forms'], caps))
    if not named and not os.path.exists(index_path):
        print('нічого не знайдено за «%s»' % query)


def cmd_set(form_path, button, picture, mode, index_path, config_src=CONFIG_DEFAULT):
    text, module = v8container.read_form_bin(form_path)
    tree = brace.parse(text)
    found = [b for b in find_buttons(tree) if b[0] == button]
    if len(found) != 1:
        oform.fail('кнопку «%s» не знайдено (або їх кілька): %s' % (button, ', '.join(b[0] for b in find_buttons(tree))))
    _, _, act, it = found[0]
    try:
        ref = make_ref(picture)
    except ValueError:
        # спершу точна назва (рос. або англ.), потім єдиний збіг за підрядком, потім словник підписів кнопок
        named = find_named(picture, config_src)
        exact = [n for n in named if picture.lower() in (n[1].lower(), n[2].lower())]
        pick = exact or (named if len(named) == 1 else [])
        if len(pick) > 1:
            oform.fail('назва «%s» неоднозначна: %s' % (picture, ', '.join('%s (%s)' % (n[1], n[0]) for n in pick[:8])))
        if pick:
            ref = make_ref(pick[0][3])
            print('картинка «%s» (%s): %s' % (pick[0][1], pick[0][0], pick[0][3]))
        else:
            if named:
                oform.fail('назва «%s» неоднозначна: %s …' % (picture, ', '.join(n[1] for n in named[:8])))
            hits = search(load_index(index_path), picture) if os.path.exists(index_path) else []
            if not hits:
                oform.fail('картинку «%s» не знайдено; вкажіть точну назву, UUID або номер (команда pictures -Find)' % picture)
            ref = make_ref(hits[0][1])
            print('картинка за підписом кнопок «%s»: %s' % (picture, hits[0][1]))
    pic_node = ['4', '1', ref, '""', '-1', '-1', '1', '0', '""']
    if action_picture(act) is not None:
        act[-1] = pic_node
    else:
        act[5] = '1'
        act.append(pic_node)
    it[10] = {'text': '1', 'textPicture': '3'}[mode]
    out = brace.dump(tree)
    assert brace.dump(brace.parse(out)) == out
    v8container.write_form_bin(form_path, out, module)
    print('кнопці «%s» призначено картинку %s (режим %s)' % (button, ref_key(ref), mode))
