#!/usr/bin/env python3
# Точечное обновление вендорного набора cc-1c-skills (ветка port-opencode).
# Python-порт tools\update-cc-1c-skills.ps1.
#
# Что делает:
#   1) копирует из свежего ZIP-а (-Sources) только те файлы, которые отличаются;
#   2) повторно применяет ЛОКАЛЬНЫЙ патч 1 (корень проекта в web-*) к четырём web-скриптам;
#   3) не трогает наши добавленные навыки (1c-client-test, db-query) и junction-ы.
#
# Сам скрипт ничего не скачивает. Порядок (ZIP скачивается вручную):
#   https://codeload.github.com/Nikolay-Shirokov/cc-1c-skills/zip/refs/heads/port-opencode -> tmp\po.zip
#   распаковать tmp\po.zip в tmp                 # даст tmp\cc-1c-skills-port-opencode
#   python tools\update-cc-1c-skills.py -Sources tmp\cc-1c-skills-port-opencode\.claude\skills -DryRun
#   python tools\update-cc-1c-skills.py -Sources tmp\cc-1c-skills-port-opencode\.claude\skills
#
# После обновления: перепроверить парсинг (Parser::ParseFile / py_compile) и прогнать
# cf-info, meta-info, web-info, db-query — см. LOCAL-PATCHES.md.

import argparse
import filecmp
import os
import re
import shutil
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')


def fail(message):
    print(message, file=sys.stderr)
    raise SystemExit(1)


class PsArgumentParser(argparse.ArgumentParser):
    # PowerShell завершает скрипт с кодом 1 при ошибке привязки параметров.
    def error(self, message):
        fail(message)


PARAMS = ['-Sources', '-Target', '-DryRun']


def normalize_argv(argv):
    # Имена параметров PowerShell: без учёта регистра, допускается уникальный префикс.
    result = []
    for arg in argv:
        if arg.startswith('-') and len(arg) > 1:
            hits = [p for p in PARAMS if p.lower().startswith(arg.lower())]
            if len(hits) == 1:
                arg = hits[0]
        result.append(arg)
    return result


parser = PsArgumentParser(allow_abbrev=False)
parser.add_argument('-Sources', dest='Sources', default='')
parser.add_argument('-Target', dest='Target', default='')
parser.add_argument('-DryRun', dest='DryRun', action='store_true')
args = parser.parse_args(normalize_argv(sys.argv[1:]))

script_root = os.path.dirname(os.path.abspath(__file__))
if not args.Target:
    args.Target = os.path.join(script_root, '..', '.opencode', 'vendor', 'cc-1c-skills-port-opencode', '.claude', 'skills')
if not args.Sources:
    fail('Укажите -Sources <каталог .claude\\skills из распакованного ZIP>')
if not os.path.exists(args.Sources):
    fail(f'Нет каталога-источника: {args.Sources}')
if not os.path.exists(args.Target):
    fail(f'Нет целевого каталога: {args.Target}')

src = os.path.abspath(args.Sources)
dst = os.path.abspath(args.Target)

patched_skills = ['web-info', 'web-publish', 'web-stop', 'web-unpublish']
patch_anchor = (
    'if (-not $ApachePath) {\n'
    '    $projectRoot = (Get-Item $PSScriptRoot).Parent.Parent.Parent.Parent.FullName\n'
    '    $ApachePath = Join-Path $projectRoot "tools\\apache24"\n'
    '}'
)

patch_replacement = (
    'if (-not $ApachePath) {\n'
    '    # Project root: nearest ancestor holding .v8-project.json (fallback: vendored layout)\n'
    '    $projectRoot = $null\n'
    '    $d = (Get-Location).Path\n'
    '    for ($i = 0; $i -lt 20 -and $d; $i++) {\n'
    '        if (Test-Path (Join-Path $d ".v8-project.json")) { $projectRoot = $d; break }\n'
    '        $p = [System.IO.Path]::GetDirectoryName($d)\n'
    '        if ($p -eq $d) { break }\n'
    '        $d = $p\n'
    '    }\n'
    '    if (-not $projectRoot) { $projectRoot = (Get-Item $PSScriptRoot).Parent.Parent.Parent.Parent.FullName }\n'
    '    $ApachePath = Join-Path $projectRoot "tools\\apache24"\n'
    '}'
)


def iter_files(root):
    # Порядок как у Get-ChildItem -Recurse: файлы каталога, затем подкаталоги по имени.
    for current, dirs, files in os.walk(root):
        dirs.sort(key=str.lower)
        for name in sorted(files, key=str.lower):
            yield os.path.join(current, name)


updated = 0
added = 0

for full_name in iter_files(src):
    if re.search(r'\\node_modules\\', full_name, re.IGNORECASE):
        continue
    rel = full_name[len(src) + 1:]
    out = os.path.join(dst, rel)
    exists = os.path.exists(out)
    if exists and filecmp.cmp(full_name, out, shallow=False):
        continue

    if args.DryRun:
        print('[dry] ' + ('update' if exists else 'add') + f' {rel}')
        continue

    out_dir = os.path.dirname(out)
    if not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)
    shutil.copy2(full_name, out)
    if exists:
        updated += 1
    else:
        added += 1

if args.DryRun:
    raise SystemExit(0)

print(f'Обновлено файлов: {updated}, новых: {added}')

for skill in patched_skills:
    file = os.path.join(dst, skill, 'scripts', f'{skill}.ps1')
    if not os.path.exists(file):
        print(f'Нет файла: {file}')
        continue
    with open(file, 'r', encoding='utf-8-sig', newline='') as stream:
        text = stream.read()
    if patch_replacement in text:
        print(f'Патч 1 уже на месте: {skill}')
        continue
    if patch_anchor not in text:
        print(f'ЯКОРЬ ПАТЧА 1 НЕ НАЙДЕН: {skill}')
        continue
    with open(file, 'w', encoding='utf-8-sig', newline='') as stream:
        stream.write(text.replace(patch_anchor, patch_replacement))
    print(f'Патч 1 применён: {skill}')
