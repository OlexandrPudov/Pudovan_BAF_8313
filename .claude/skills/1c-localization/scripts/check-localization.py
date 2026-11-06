#!/usr/bin/env python3
# check-localization.py — Python-порт check-localization.ps1 (PS1 — мастер-версия).
"""
check-localization.py — проверка обязательных правил локализации 1С-проекта.

Правила:
  1. Любой многоязычный блок XML (Title / Синоним / подсказка — любые группы <v8:item>)
     обязан содержать обе локали: ru и uk.
  2. Любой текст для пользователя в модулях обязан быть обёрнут в НСтр(...) и содержать
     обе локали: ru и uk.
  3. У каждой формы заполнен заголовок окна: свой <Title> (ru+uk) либо
     АвтоЗаголовок = Истина при непустом синониме объекта. АвтоЗаголовок = Ложь
     без своего <Title> — ошибка (окно остаётся без имени).
  4. Кириллические литералы вне НСтр — либо машинные значения (ключи, имена типов и
     метаданных, тексты запросов, значения перечислений), либо нарушение правила 2.
     Машинные значения перечислены в exceptions.txt; всё остальное выводится на проверку.

Запуск:
  python check-localization.py                       # проверить <проект>\\work\\*\\src
  python check-localization.py -Path "C:\\путь\\src"   # конкретный каталог или файл
  python check-localization.py -Strict               # код возврата 1 и при предупреждениях

Код возврата: 0 — нарушений правил 1-2 нет, 1 — есть ошибки (или предупреждения при -Strict).
"""

import argparse
import os
import re
import stat
import sys
import xml.parsers.expat as expat


# Регистронезависимый ввод — паритет с PS1: в PowerShell имена параметров и [ValidateSet]
# регистр не различают, в argparse совпадение точное.
def ci_parse_args(parser, argv=None):
    """parse_args по правилам PS: имена параметров и значения choices регистронезависимы."""
    argv = list(sys.argv[1:] if argv is None else argv)
    names = {s.lower(): s for a in parser._actions for s in a.option_strings}
    for i, tok in enumerate(argv):
        if tok.startswith('-') and tok.lower() in names:
            argv[i] = names[tok.lower()]
    # choices — зеркало [ValidateSet]; канонизируем ДО разбора, иначе argparse отвергнет регистр
    choice_map = {}
    for a in parser._actions:
        if a.choices:
            for s in a.option_strings:
                choice_map[s] = {str(c).lower(): c for c in a.choices}
    for i in range(len(argv) - 1):
        m = choice_map.get(argv[i])
        if m and argv[i + 1].lower() in m:
            argv[i + 1] = m[argv[i + 1].lower()]
    return parser.parse_args(argv)


def _make_culture_key():
    """Ключ сортировки как у Sort-Object в PS 5.1: текущая культура, без учёта регистра
    (Windows NLS LCMapStringEx). Вне Windows — приближение через lower()."""
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL('kernel32')
        fn = k32.LCMapStringEx
        fn.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.LPCWSTR, ctypes.c_int,
                       ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                       ctypes.c_void_p]
        fn.restype = ctypes.c_int
        flags = 0x00000400 | 0x00000001  # LCMAP_SORTKEY | NORM_IGNORECASE

        def key(s):
            s = '' if s is None else str(s)
            if not s:
                return b''
            n = fn(None, flags, s, len(s), None, 0, None, None, None)
            if n <= 0:
                return s.lower().encode('utf-8')
            buf = ctypes.create_string_buffer(n)
            fn(None, flags, s, len(s), buf, n, None, None, None)
            return buf.raw[:n]
        key('a')
        return key
    except Exception:
        return lambda s: ('' if s is None else str(s)).lower()


culture_key = _make_culture_key()

WS_RE = re.compile(r'\s')
CYR_RE = re.compile(r'[А-Яа-яЁёІіЇїЄєҐґ]', re.IGNORECASE)
NSTR_BEFORE_RE = re.compile(r'НСтр\s*\(\s*$', re.IGNORECASE)
RX_LANG = re.compile(r"(?P<lang>\w+)\s*=\s*'((?:[^']|'')*)'")
EXCLUDE_RE = re.compile(r'\\(backup|build|logs|vendor|\.opencode|\.git)\\', re.IGNORECASE)
CORE_NS = 'http://v8.1c.ru/8.1/data/core'

_DOTNET_WS = set('\t\n\x0b\x0c\r \x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006'
                 '\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000')


def dotnet_trim(s):
    """String.Trim() .NET: набор пробельных символов Char.IsWhiteSpace."""
    i, j = 0, len(s)
    while i < j and s[i] in _DOTNET_WS:
        i += 1
    while j > i and s[j - 1] in _DOTNET_WS:
        j -= 1
    return s[i:j]


def read_text_utf8(path):
    """[IO.File]::ReadAllText(path, UTF8): BOM снимается, битые байты -> U+FFFD."""
    with open(path, 'rb') as f:
        raw = f.read()
    if raw.startswith(b'\xef\xbb\xbf'):
        raw = raw[3:]
    return raw.decode('utf-8', errors='replace')


def read_lines_utf8(path):
    """Get-Content -Encoding UTF8: строки по \\r\\n, \\n, \\r; без пустого хвоста."""
    text = read_text_utf8(path)
    if text == '':
        return []
    lines = re.split(r'\r\n|\r|\n', text)
    if lines and lines[-1] == '' and re.search(r'(\r\n|\r|\n)$', text):
        lines.pop()
    return lines


def is_hidden(entry):
    """Get-ChildItem без -Force не показывает скрытые и системные элементы."""
    try:
        attrs = entry.stat(follow_symlinks=False).st_file_attributes
    except (AttributeError, OSError):
        return entry.name.startswith('.') and os.name != 'nt'
    return bool(attrs & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))


def walk_files(root):
    """Get-ChildItem -Recurse -File: файлы каталога, затем подкаталоги по порядку."""
    try:
        entries = list(os.scandir(root))
    except OSError:
        return
    dirs = []
    for e in entries:
        if is_hidden(e):
            continue
        try:
            if e.is_dir(follow_symlinks=False):
                dirs.append(e.path)
            elif e.is_file():
                yield e.path
        except OSError:
            continue
    for d in dirs:
        yield from walk_files(d)


def tail_window(text, end):
    """Хвост text[:end], в котором гарантированно начинается любое совпадение
    контекстных шаблонов вида '...\\(\\s*$' (без копирования всего префикса)."""
    j = end
    while j > 0 and WS_RE.match(text[j - 1]):
        j -= 1
    s = j - 64
    if s <= 0:
        return text[:end]
    k = s
    while k > 0 and WS_RE.match(text[k - 1]):
        k -= 1
    s = k - 64
    if s <= 0:
        return text[:end]
    return text[s:end]


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='Проверка локализации 1С (ru+uk)', allow_abbrev=False)
    parser.add_argument('-Path', dest='Path', nargs='+')
    parser.add_argument('-Strict', dest='Strict', action='store_true')
    parser.add_argument('-All', dest='All', action='store_true')
    args = ci_parse_args(parser)

    # <проект>\.claude\skills\1c-localization\scripts\check-localization.py
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    skill_dir = os.path.dirname(scripts_dir)
    skills_dir = os.path.dirname(skill_dir)
    opencode_dir = os.path.dirname(skills_dir)
    project_root = os.path.dirname(opencode_dir)
    exceptions_path = os.path.join(skill_dir, 'exceptions.txt')

    paths = args.Path
    if not paths:
        # по умолчанию — исходники внешних обработок/отчётов: <проект>\work\*\src
        src_roots = []
        work_dir = os.path.join(project_root, 'work')
        try:
            for e in os.scandir(work_dir):
                if is_hidden(e) or not e.is_dir():
                    continue
                cand = os.path.join(e.path, 'src')
                if os.path.exists(cand):
                    src_roots.append(cand)
        except OSError:
            pass
        paths = src_roots if src_roots else [project_root]
    print('область проверки: ' + '; '.join(paths))

    # короткий путь для отчёта
    def show_path(p):
        if p.lower().startswith(project_root.lower()):
            return p[len(project_root):].lstrip('\\')
        return p

    # --- машинные значения: служебные слова, типы, ключи сопоставления -------------------
    known_values = [
        'Строка', 'Число', 'Булево', 'Дата', 'Логическое значение', 'Платформа', 'Авто', 'Excel', 'ADO',
        'Ошибка', 'Предупреждение', 'Документ', 'Регистр', 'Действие', 'Проверка', 'Загрузка', 'Шаблон',
        'истина', 'ложь', 'да', 'нет', 'включено', 'выключено', 'Истина', 'Ложь',
        'Дт', 'Кт', 'Дебет', 'Кредит', 'активность', 'Активность', 'Активен',
        'Массовый', 'Точечный', 'УСПЕХ', 'Файл', 'Лист', 'Комментарий', 'Способ'
    ]
    # ключи сопоставления: синонимы полей регистра и служебные слова из файла Excel
    known_headers = [
        'Дата', 'Счет дебета', 'Счет кредита', 'Счет Дт', 'Счет Кт', 'Субконто Дт', 'Субконто Кт',
        'Субконто Д', 'Субконто К', 'Субконто', 'Кол-во', 'Количество', 'Вид расчета', 'Вид расчёта',
        'Номер строки', 'Валюта', 'Сумма', 'Контрагент', 'Номенклатура', 'Организация', 'Ответственный',
        'Содержание', 'Документ партии', 'Сумма регл.', 'Сумма НУ', 'Статья затрат',
        'Период', 'Период движения', 'Сумма движения', 'Вид движения', 'ВидДвижения', 'Счет', 'счёт',
        'СчетКредита', 'Ссылка', 'Наименование', 'Код', 'код', 'Артикул', 'артикул', 'Номер',
        'итого', 'всего', 'итог', 'итого по', 'обязательное', 'Первая', 'Последняя', 'Приложение', 'Книга',
        'Регистратор', 'Движение', 'Активность', 'ЕстьРегистратор', 'ЕстьПериод', 'ЕстьВидДвижения',
        'измерение', 'ресурс', 'реквизит', 'Массив', 'Пакет', 'Описание', 'Контекст'
    ]
    # имена видов метаданных: сравнения и ключи вида Метаданные[...]
    known_metadata_kinds = [
        'Справочник', 'Документ', 'РегистрБухгалтерии', 'РегистрНакопления', 'РегистрСведений',
        'РегистрРасчета', 'Перечисление', 'ПланСчетов', 'ПланВидовХарактеристик', 'ПланВидовРасчета',
        'ПланОбмена', 'Константа', 'Отчет', 'Обработка', 'БизнесПроцесс', 'Задача', 'ОбщийМодуль'
    ]
    # -contains в PS регистронезависим
    known_values_ci = {x.lower() for x in known_values}
    known_headers_ci = {x.lower() for x in known_headers}
    known_kinds_ci = {x.lower() for x in known_metadata_kinds}

    # --- файл исключений ----------------------------------------------------------------
    exceptions = {}  # ключ upper() — как StringComparer.OrdinalIgnoreCase
    exceptions_loaded = 0
    if os.path.exists(exceptions_path):
        section = 'исключения'
        for line in read_lines_utf8(exceptions_path):
            t = dotnet_trim(line)
            if t == '':
                continue
            if t.startswith('##'):
                section = dotnet_trim(t[2:])
                continue
            if t.startswith('#'):
                continue
            if t.upper() not in exceptions:
                exceptions[t.upper()] = section
            exceptions_loaded += 1

    rx_ctx = [
        (re.compile(r'(?i)(ОписаниеОповещения|ПодключитьОбработчикОжидания|ПодключитьОбработчикОжиданияНаСервере|НачатьПомещениеФайла|НачатьПомещениеФайлов|НачатьВыборФайла|НачатьВыборФайлов|НачатьЗаписьФайла)\s*\(\s*$'), 'имя процедуры-обработчика'),
        (re.compile(r'Новый\s+(Структура|ФиксированнаяСтруктура)\(\s*$', re.I), 'ключи структуры'),
        (re.compile(r'\.(Получить|Вставить|Удалить|Свойство|УстановитьПараметр|УстановитьПараметрЗначения)\(\s*$', re.I), 'ключ доступа (структура/соответствие)'),
        (re.compile(r'\[\s*$', re.I), 'ключ доступа (индекс)'),
        (re.compile(r'\.Колонки\.(Добавить|Вставить)\(\s*$', re.I), 'имя колонки таблицы значений'),
        (re.compile(r'(?i)(Тип|ТипЗнч|ОписаниеТипов)\(\s*$'), 'имя типа платформы'),
    ]
    rx_bracket = re.compile(r'^\[.*\]$', re.I)
    rx_comma = re.compile(r'^,', re.I)
    rx_code = re.compile(r'[=_|]', re.I)
    rx_prefix = re.compile(r'^[А-ЯЁІЇЄҐ][А-Яа-яЁёІіЇїЄєҐґ0-9]*\.$')
    rx_query = re.compile(r'\b(ВЫБРАТЬ|ИЗ|ГДЕ|КАК|УПОРЯДОЧИТЬ|СГРУППИРОВАТЬ|ПОМЕСТИТЬ|ОБЪЕДИНИТЬ|ВНУТРЕННЕЕ|ЛЕВОЕ|ВЫРАЗИТЬ|СОЕДИНЕНИЕ)\b')
    rx_list = re.compile(r'^[А-ЯЁІЇЄҐ][А-Яа-яЁёІіЇїЄєҐґ0-9]*(\s*,\s*[А-ЯЁІЇЄҐ][А-Яа-яЁёІіЇїЄєҐґ0-9]*)+$', re.I)
    rx_upper = re.compile(r'^[А-ЯЁІЇЄҐ]{3,}$')
    rx_camel = re.compile(r'^[А-ЯЁІЇЄҐ][а-яёіїєґ]*[А-ЯЁІЇЄҐ][а-яёіїєґА-ЯЁІЇЄҐ0-9]*$')
    rx_meta = re.compile(r'^[А-Яа-яЁёІіЇїЄєҐґ][А-Яа-яЁёІіЇїЄєҐґ0-9]*(\.[А-Яа-яЁёІіЇїЄєҐґ0-9]+)+\(?\)?$', re.I)

    def get_literal_category(value, before):
        if not CYR_RE.search(value):
            return None
        v = dotnet_trim(value)

        # контекст вызова: машинные имена, а не текст для пользователя
        for rx, cat in rx_ctx:
            if rx.search(before):
                return cat

        vl = v.lower()
        if vl in known_values_ci:
            return 'служебное значение (тип/перечисление/способ)'
        if vl in known_headers_ci:
            return 'ключ сопоставления (шапка Excel / служебное слово)'
        if vl in known_kinds_ci:
            return 'имя вида метаданных'
        if v.upper() in exceptions:
            return exceptions[v.upper()]
        if rx_bracket.search(v):
            return 'маркер формата пакетного отчёта'
        if rx_comma.search(v):
            return 'фрагмент текста запроса'
        if rx_code.search(v):
            return 'ключ/код/маска/формат'
        if rx_prefix.search(v):
            return 'префикс имени метаданных'
        if rx_query.search(v):
            return 'текст запроса'
        if rx_list.search(v):
            return 'список имён/полей (через запятую)'
        if rx_upper.search(v):
            return 'ключ/код (верхний регистр)'
        if rx_camel.search(v):
            return 'имя поля/реквизита (CamelCase)'
        if rx_meta.search(v):
            return 'имя метаданных/выражение'
        return 'ПРОВЕРИТЬ'

    # --- 1. XML: полнота локализации всех блоков <v8:item> ------------------------------
    def build_xml_nodes(raw):
        """Последовательность узлов как у XmlReader (IgnoreComments): элементы (пустой
        <a/> — без EndElement), закрывающие теги, текст/CDATA/PI. Возвращает (узлы, ошибка)."""
        nodes = []
        state = {'text_open': False, 'in_cdata': False}
        empty_stack = []
        p = expat.ParserCreate(namespace_separator=' ')
        p.buffer_text = True

        def tag_is_empty(idx):
            q = None
            n = len(raw)
            i = idx
            while i < n:
                c = raw[i]
                if q is not None:
                    if c == q:
                        q = None
                elif c in (0x22, 0x27):
                    q = c
                elif c == 0x3E:  # '>'
                    return raw[i - 1] == 0x2F  # '/'
                i += 1
            return False

        def on_start(name, attrs):
            state['text_open'] = False
            if ' ' in name:
                ns, local = name.split(' ', 1)
            else:
                ns, local = '', name
            idx = p.CurrentByteIndex
            empty = tag_is_empty(idx) if 0 <= idx < len(raw) and raw[idx] == 0x3C else False
            empty_stack.append(empty)
            nodes.append({'t': 'E', 'ns': ns, 'local': local, 'line': p.CurrentLineNumber,
                          'empty': empty})

        def on_end(name):
            state['text_open'] = False
            empty = empty_stack.pop() if empty_stack else False
            if not empty:
                nodes.append({'t': '/'})

        def on_char(data):
            if state['in_cdata']:
                nodes[-1]['text'] += data
                return
            if state['text_open'] and nodes and nodes[-1]['t'] == 'T':
                nodes[-1]['text'] += data
            else:
                nodes.append({'t': 'T', 'text': data})
                state['text_open'] = True

        def on_cdata_start():
            state['text_open'] = False
            state['in_cdata'] = True
            nodes.append({'t': 'C', 'text': ''})

        def on_cdata_end():
            state['in_cdata'] = False
            state['text_open'] = False

        def on_comment(data):
            state['text_open'] = False

        def on_pi(target, data):
            state['text_open'] = False
            nodes.append({'t': 'P'})

        p.StartElementHandler = on_start
        p.EndElementHandler = on_end
        p.CharacterDataHandler = on_char
        p.StartCdataSectionHandler = on_cdata_start
        p.EndCdataSectionHandler = on_cdata_end
        p.CommentHandler = on_comment
        p.ProcessingInstructionHandler = on_pi
        err = None
        try:
            p.Parse(raw, True)
        except expat.ExpatError as e:
            err = str(e)
        return nodes, err

    class XmlReadError(Exception):
        pass

    def test_xml_file(path):
        found = []
        text = read_text_utf8(path)
        if not re.search('<v8:item', text, re.I):
            return found
        try:
            with open(path, 'rb') as f:
                raw = f.read()
        except OSError as e:
            found.append({'File': path, 'Line': 0, 'Element': 'XML не прочитан', 'Missing': '-',
                          'Langs': str(e)})
            return found
        nodes, err = build_xml_nodes(raw)
        total = len(nodes)
        pos = [-1]

        def read():
            pos[0] += 1
            if pos[0] < total:
                return True
            if err:
                raise XmlReadError(err)
            return False

        try:
            stack = []
            while read():
                node = nodes[pos[0]]
                if node['t'] == 'E':
                    if node['local'] == 'lang' and node['ns'] == CORE_NS:
                        # ReadElementContentAsString: читает содержимое и встаёт на узел
                        # ПОСЛЕ закрывающего тега; следующий Read() его пропускает (как в PS1).
                        val = ''
                        if node['empty']:
                            pos[0] += 1
                        else:
                            j = pos[0] + 1
                            while True:
                                if j >= total:
                                    raise XmlReadError(err or 'Unexpected end of file.')
                                nd = nodes[j]
                                if nd['t'] in ('T', 'C'):
                                    val += nd['text']
                                elif nd['t'] == 'E':
                                    raise XmlReadError("ReadElementContentAsString method is not supported on node type Element.")
                                elif nd['t'] == '/':
                                    break
                                j += 1
                            pos[0] = j + 1
                        if pos[0] >= total and err:
                            raise XmlReadError(err)
                        if stack:
                            stack[-1]['Langs'].append(val.lower())
                        continue
                    stack.append({'Name': node['local'], 'Line': node['line'], 'Langs': [],
                                  'IsItem': node['local'] == 'item' and node['ns'] == CORE_NS})
                elif node['t'] == '/':
                    if not stack:
                        raise XmlReadError('Stack empty.')
                    frame = stack.pop()
                    if frame['IsItem'] and stack:
                        parent = stack[-1]
                        for l in frame['Langs']:
                            if l not in parent['Langs']:
                                parent['Langs'].append(l)
                    elif frame['Langs']:
                        for need in ('ru', 'uk'):
                            if need not in frame['Langs']:
                                found.append({'File': path, 'Line': frame['Line'],
                                              'Element': frame['Name'], 'Missing': need,
                                              'Langs': ','.join(frame['Langs'])})
        except XmlReadError as e:
            found.append({'File': path, 'Line': 0, 'Element': 'XML не прочитан', 'Missing': '-',
                          'Langs': str(e)})
        return found

    # --- 2/3. BSL: НСтр и незавёрнутые литералы -----------------------------------------
    def test_bsl_file(path):
        problems = []
        unwrapped = []
        text = read_text_utf8(path)
        n = len(text)
        i = 0
        line = 1
        in_comment = False

        while i < n:
            c = text[i]
            if in_comment:
                if c == '\n':
                    in_comment = False
                    line += 1
                i += 1
                continue
            if c == '\n':
                line += 1
                i += 1
                continue
            if c == '/' and (i + 1) < n and text[i + 1] == '/':
                in_comment = True
                i += 2
                continue
            if c == '"':
                start_line = line
                start_idx = i
                val = []
                i += 1
                while i < n:
                    ch = text[i]
                    if ch == '"':
                        if (i + 1) < n and text[i + 1] == '"':
                            val.append('"')
                            i += 2
                            continue
                        i += 1
                        break
                    if ch == '\n':
                        line += 1
                        val.append('\n')
                        i += 1
                        while i < n and (text[i] == ' ' or text[i] == '\t'):
                            i += 1
                        if i < n and text[i] == '|':
                            i += 1
                        continue
                    val.append(ch)
                    i += 1
                value = ''.join(val)
                if not CYR_RE.search(value):
                    continue
                before = tail_window(text, start_idx)
                if NSTR_BEFORE_RE.search(before):
                    langs = [lm.group('lang').lower() for lm in RX_LANG.finditer(value)]
                    for need in ('ru', 'uk'):
                        if need not in langs:
                            problems.append({'File': path, 'Line': start_line, 'Kind': 'НСтр без языка',
                                             'Missing': need,
                                             'Detail': ','.join(langs) + ' :: ' + value})
                    continue
                unwrapped.append({'File': path, 'Line': start_line,
                                  'Value': value.replace('\n', ' \\n '),
                                  'Category': get_literal_category(value, before)})
                continue
            i += 1
        return problems, unwrapped

    # --- сбор файлов и прогон -----------------------------------------------------------
    bsl_files = []
    xml_files = []
    for p in paths:
        if not os.path.exists(p):
            print('пропущено (нет пути): ' + p)
            continue
        if os.path.isfile(p):
            full = os.path.abspath(p)
            if os.path.basename(full).lower().endswith(('.bsl', '.os')):
                bsl_files.append(full)
            else:
                xml_files.append(full)
            continue
        for fp in walk_files(os.path.abspath(p)):
            lname = os.path.basename(fp).lower()
            if not lname.endswith(('.bsl', '.os', '.xml')):
                continue
            if EXCLUDE_RE.search(fp):
                continue
            if lname.endswith(('.bsl', '.os')):
                bsl_files.append(fp)
            else:
                xml_files.append(fp)

    xml_problems = []
    for f in xml_files:
        xml_problems.extend(test_xml_file(f))

    # --- 4. Заголовок окна формы ---------------------------------------------------------
    # АвтоЗаголовок = Ложь и своего <Title> нет -> окно без имени (дефект).
    # АвтоЗаголовок = Истина (или не задан) -> заголовок берётся из синонима объекта,
    # поэтому синоним обязан быть непустым.
    title_problems = []
    rx_form_path = re.compile(r'\\Forms\\[^\\]+\\Ext\\Form\.xml$', re.I)
    rx_auto = re.compile(r'<AutoTitle>(true|false)</AutoTitle>', re.I)
    rx_has_title = re.compile(r'(?s)<Form[^>]*>\s*<Title>', re.I)
    rx_syn = re.compile(r'(?s)<Synonym>(.*?)</Synonym>')
    rx_syn_content = re.compile(r'<v8:content>[^<]+</v8:content>', re.I)
    for f in xml_files:
        if not rx_form_path.search(f):
            continue
        txt = read_text_utf8(f)
        auto = 'true'
        m = rx_auto.search(txt)
        if m:
            auto = m.group(1)
        has_title = bool(rx_has_title.search(txt))
        if auto.lower() == 'false' and not has_title:
            title_problems.append({'File': f, 'Kind': 'АвтоЗаголовок = Ложь, своего <Title> нет'})
            continue
        if has_title:
            continue
        # ...\src\<Объект>\Forms\<Форма>\Ext\Form.xml -> ...\src\<Объект>.xml
        obj_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(f))))
        object_xml = obj_dir + '.xml'
        if not os.path.exists(object_xml):
            continue
        obj_txt = read_text_utf8(object_xml)
        syn = rx_syn.search(obj_txt)
        has_syn = bool(syn) and bool(rx_syn_content.search(syn.group(1)))
        if not has_syn:
            title_problems.append({'File': f, 'Kind': 'АвтоЗаголовок, но синоним объекта пуст'})

    bsl_problems = []
    unwrapped = []
    for f in bsl_files:
        pr, un = test_bsl_file(f)
        bsl_problems.extend(pr)
        unwrapped.extend(un)

    print('проверено файлов: BSL ' + str(len(bsl_files)) + ', XML ' + str(len(xml_files))
          + '; исключений в exceptions.txt: ' + str(exceptions_loaded))
    print('')

    errors = 0
    if xml_problems:
        print('ОШИБКИ: заголовки/синонимы без полного набора языков (' + str(len(xml_problems)) + '):')
        for x in xml_problems:
            print('  ' + show_path(x['File']) + ':' + str(x['Line']) + '  <' + x['Element']
                  + '>  нет языка [' + x['Missing'] + ']  есть: ' + x['Langs'])
        errors += len(xml_problems)
    if title_problems:
        print('ОШИБКИ: форма без заголовка окна (' + str(len(title_problems)) + '):')
        for x in title_problems:
            print('  ' + show_path(x['File']) + '  ' + x['Kind'])
        errors += len(title_problems)
    if bsl_problems:
        print('ОШИБКИ: НСтр без полного набора языков (' + str(len(bsl_problems)) + '):')
        for x in bsl_problems:
            print('  ' + show_path(x['File']) + ':' + str(x['Line']) + '  нет языка ['
                  + x['Missing'] + ']  ' + x['Detail'])
        errors += len(bsl_problems)
    if errors == 0:
        print('ОШИБОК нет: все заголовки окон и все НСтр содержат ru и uk.')

    review = [x for x in unwrapped if (x['Category'] or '').lower() == 'проверить']
    known = [x for x in unwrapped if (x['Category'] or '').lower() != 'проверить']
    print('')
    print('ПРЕДУПРЕЖДЕНИЯ: кириллических литералов вне НСтр ' + str(len(unwrapped))
          + ' (машинных ' + str(len(known)) + ', на проверку ' + str(len(review)) + ')')
    if review:
        print('  ТРЕБУЮТ решения: если это текст для пользователя — обернуть в НСтр;')
        print('  если машинное значение — добавить в exceptions.txt:')
        for x in sorted(review, key=lambda x: (culture_key(x['File']), x['Line'])):
            print('    ' + show_path(x['File']) + ':' + str(x['Line']) + '  [' + x['Value'] + ']')
    if known:
        if args.All:
            print('  ВСЕ литералы вне НСтр с категориями:')
            for x in sorted(known, key=lambda x: (culture_key(x['Category']), culture_key(x['File']), x['Line'])):
                print('    [' + x['Value'] + '] ' + x['Category'] + ' | '
                      + os.path.basename(x['File']) + ':' + str(x['Line']))
        else:
            # Group-Object: группировка без учёта регистра, имя группы — первое вхождение
            groups = {}
            for x in known:
                k = x['Category'].lower()
                if k not in groups:
                    groups[k] = [x['Category'], 0]
                groups[k][1] += 1
            for name, cnt in sorted(groups.values(), key=lambda g: culture_key(g[0])):
                print('  машинное: ' + name + ' — ' + str(cnt))

    if errors > 0:
        sys.exit(1)
    if args.Strict and review:
        sys.exit(1)
    sys.exit(0)


if __name__ == '__main__':
    main()
