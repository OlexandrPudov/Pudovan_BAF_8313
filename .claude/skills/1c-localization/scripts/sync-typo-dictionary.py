#!/usr/bin/env python3
# sync-typo-dictionary.py — Python-порт sync-typo-dictionary.ps1 (PS1 — мастер-версия).
"""
sync-typo-dictionary.py — словарь для диагностики Typo (BSL Language Server).

Зачем: Typo проверяет орфографию словарём LanguageTool и считает слова из
национальных строк (uk=, en= и т.п.) опечатками. Скрипт собирает такие слова
из вызовов НСтр(...) и записывает их в userWordsToIgnore конфигурации сервера.
Текст внутри национальной строки перестаёт быть "ошибкой", а настоящие опечатки
в комментариях и русских строках остаются видны.

Запуск:
  python sync-typo-dictionary.py                  # сухой прогон: что будет записано
  python sync-typo-dictionary.py -Apply           # записать .bsl-language-server.json
  python sync-typo-dictionary.py -Path "C:\\...\\src" -Apply

Повторять после каждого добавления/правки текстов на украинском.
"""

import argparse
import os
import re
import stat
import sys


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


class CISet:
    """HashSet[string] с StringComparer.OrdinalIgnoreCase: хранит первое написание,
    перечисляется в порядке добавления."""

    def __init__(self):
        self._d = {}

    def add(self, s):
        k = s.upper()
        if k not in self._d:
            self._d[k] = s

    def __contains__(self, s):
        return s.upper() in self._d

    def __len__(self):
        return len(self._d)

    def __iter__(self):
        return iter(self._d.values())


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='Словарь Typo для BSL Language Server', allow_abbrev=False)
    parser.add_argument('-Path', dest='Path', nargs='+')
    parser.add_argument('-Apply', dest='Apply', action='store_true')
    parser.add_argument('-MinWordLength', dest='MinWordLength', type=int, default=3)
    args = ci_parse_args(parser)
    min_word_length = args.MinWordLength

    # <проект>\.claude\skills\1c-localization\scripts\sync-typo-dictionary.py
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    skill_dir = os.path.dirname(scripts_dir)
    skills_dir = os.path.dirname(skill_dir)
    opencode_dir = os.path.dirname(skills_dir)
    project_root = os.path.dirname(opencode_dir)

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
    print('область: ' + '; '.join(paths))
    config_path = os.path.join(project_root, '.bsl-language-server.json')

    exclude = re.compile(r'\\(backup|build|logs|vendor|\.opencode|\.git)\\', re.IGNORECASE)
    files = []
    for p in paths:
        if not os.path.exists(p):
            print('пропущено (нет пути): ' + p)
            continue
        if os.path.isfile(p):
            files.append(os.path.abspath(p))
        else:
            for fp in walk_files(os.path.abspath(p)):
                if os.path.basename(fp).lower().endswith(('.bsl', '.os')) and not exclude.search(fp):
                    files.append(fp)
    print('источников BSL: ' + str(len(files)))

    rx_nstr = re.compile(r'(?s)НСтр\s*\(\s*"(?P<body>(?:[^"]|"")*)"')
    rx_lang = re.compile(r"(?P<lang>\w+)\s*=\s*'(?P<text>(?:[^']|'')*)'")
    rx_word = re.compile(r"[A-Za-zА-Яа-яЁёІіЇїЄєҐґ’'ʼ]+")
    rx_split = re.compile(r"[’'ʼ]", re.IGNORECASE)

    ru_words = CISet()
    other_words = CISet()

    for f in files:
        text = read_text_utf8(f)
        for m in rx_nstr.finditer(text):
            body = m.group('body').replace('""', '"')
            for lm in rx_lang.finditer(body):
                lang = lm.group('lang').lower()
                val = lm.group('text').replace("''", "'")
                for wm in rx_word.finditer(val):
                    for part in rx_split.split(wm.group(0)):
                        if len(part) < min_word_length:
                            continue
                        if lang == 'ru':
                            ru_words.add(part)
                        else:
                            other_words.add(part)

    # слово, встретившееся и в русской части, считаем русским — в словарь не пишем
    manual = CISet()
    manual_path = os.path.join(scripts_dir, 'extra-words.txt')
    if os.path.exists(manual_path):
        for line in read_lines_utf8(manual_path):
            t = dotnet_trim(line)
            if t == '' or t.startswith('#'):
                continue
            manual.add(t)

    # Sort-Object -Unique: культурная сортировка без учёта регистра, дубли без учёта регистра
    candidates = [w for w in other_words if w not in ru_words] + list(manual)
    words = []
    seen = set()
    for w in sorted(candidates, key=culture_key):
        k = culture_key(w)
        if k in seen:
            continue
        seen.add(k)
        words.append(w)
    dictionary = ','.join(words)

    json_text = (
        '{\n'
        '\t"$schema": "https://1c-syntax.github.io/bsl-language-server/configuration/schema.json",\n'
        '\t"diagnostics": {\n'
        '\t\t"parameters": {\n'
        '\t\t\t"Typo": {\n'
        '\t\t\t\t"userWordsToIgnore": "' + dictionary + '",\n'
        '\t\t\t\t"caseInsensitive": true,\n'
        '\t\t\t\t"minWordLength": ' + str(min_word_length) + '\n'
        '\t\t\t},\n'
        '\t\t\t"MultilingualStringHasAllDeclaredLanguages": {\n'
        '\t\t\t\t"declaredLanguages": "ru,uk"\n'
        '\t\t\t},\n'
        '\t\t\t"MultilingualStringUsingWithTemplate": {\n'
        '\t\t\t\t"declaredLanguages": "ru,uk"\n'
        '\t\t\t}\n'
        '\t\t}\n'
        '\t}\n'
        '}'
    )

    print('слов в НСтр: русских ' + str(len(ru_words)) + ', иноязычных ' + str(len(other_words))
          + ' -> в словарь Typo ' + str(len(words)))
    if words:
        print('первые: ' + ', '.join(words[:15]))
    if args.Apply:
        with open(config_path, 'w', encoding='utf-8', newline='') as fh:
            fh.write(json_text)
        print('записано: ' + config_path)
    else:
        print('сухой прогон, ничего не записано. Запись: -Apply  (файл: ' + config_path + ')')


if __name__ == '__main__':
    main()
