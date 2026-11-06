#!/usr/bin/env python3
"""Самоперевірка інспектора .mslx (навичка cleverence-mslx) на фікстурах.

Python-порт tools\\mslx-selftest\\run.ps1.

Реальних .mslx на цій машині немає (Mobile SMARTS не встановлено), тому
інспектор перевіряється на форматних фікстурах у цьому каталозі:

  good\\*.mslx - коректний граф: усі переходи резолвляться, меню збалансоване;
                очікується exit 0 і "OK:";
  bad\\*.mslx  - по одному дефекту (підвішений перехід, розсинхрон кнопок);
                очікується exit 1 і конкретне повідомлення.

Скрипт не робить нічого з реальними даними - лише читає фікстури.

Приклади:
  python tools\\mslx-selftest\\run.py
  python tools\\mslx-selftest\\run.py -Verbose
"""

import argparse
import os
import re
import subprocess
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')


def fail(message):
    print(message, file=sys.stderr)
    raise SystemExit(1)


class PsArgumentParser(argparse.ArgumentParser):
    # PowerShell завершує скрипт з кодом 1 при помилці прив'язки параметрів.
    def error(self, message):
        fail(message)


def normalize_argv(argv):
    # Імена параметрів PowerShell: без урахування регістру, допускається унікальний префікс.
    return ['-Verbose' if a.startswith('-') and len(a) > 1 and '-verbose'.startswith(a.lower()) else a
            for a in argv]


parser = PsArgumentParser(allow_abbrev=False)
parser.add_argument('-Verbose', dest='Verbose', action='store_true')
args = parser.parse_args(normalize_argv(sys.argv[1:]))

env = dict(os.environ)
env['PYTHONIOENCODING'] = 'utf-8'

root = os.path.dirname(os.path.abspath(__file__))
inspector = os.path.join(root, '..', '..', '.claude', 'skills', 'cleverence-mslx', 'scripts', 'mslx_inspect.py')
if not os.path.exists(inspector):
    fail(f"Cannot find path '{os.path.abspath(inspector)}' because it does not exist.")
inspector = os.path.abspath(inspector)

if not os.path.exists(inspector):
    fail(f'Не знайдено інспектор: {inspector}')

# очікування: шлях -> [exit code, обов'язкові підрядки]
cases = [
    {'File': os.path.join(root, 'good', 'CL_ПрийманняТовару.mslx'), 'Exit': 0, 'Expect': ['OK: XML valid']},
    {'File': os.path.join(root, 'bad', 'CL_ПереходВНикуда.mslx'), 'Exit': 1, 'Expect': ['DANGLING', 'ЭкранКоличества']},
    {'File': os.path.join(root, 'bad', 'CL_МенюКнопки.mslx'), 'Exit': 1, 'Expect': ['BUTTON IMBALANCE', 'DANGLING', 'УдалитьСтроку']},
]

fail_count = 0
for c in cases:
    name = os.path.basename(c['File'])
    proc = subprocess.run([sys.executable, inspector, c['File'], '--validate'],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    text = proc.stdout.decode('utf-8', errors='replace')
    # Out-String: кожен рядок + перевід рядка
    out = ''.join(line + '\n' for line in text.splitlines())
    code = proc.returncode

    problems = []
    if code != c['Exit']:
        problems.append(f"exit {code}, очікувався {c['Exit']}")
    for e in c['Expect']:
        # -notmatch у PowerShell не враховує регістр
        if not re.search(re.escape(e), out, re.IGNORECASE):
            problems.append(f'немає очікуваного тексту: {e}')

    if not problems:
        print(f'PASS  {name}')
    else:
        fail_count += 1
        print(f'FAIL  {name}')
        for p in problems:
            print(f'      - {p}')
        if args.Verbose:
            for line in out.split('\n'):
                print(f'      | {line}')

print('')
if fail_count == 0:
    print(f'OK: фікстури {len(cases)}/{len(cases)} - інспектор працює як задокументовано.')
    raise SystemExit(0)
else:
    print(f'ПРОВАЛ: {fail_count} з {len(cases)} фікстур.')
    raise SystemExit(1)
