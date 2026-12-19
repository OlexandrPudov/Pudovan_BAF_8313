#!/usr/bin/env python3
# Запуск клієнтського сценарію на тестовій базі е-ТТН (co-netapp2\v82_ut_testsecond, Windows-вхід) і витяг текстів діалогів/повідомлень.
# Використання: python .claude\skills\1c-ettn-client-test\scripts\run-scenario.py <сценарій.json> [URL] [-Out каталог]
import json, os, re, subprocess, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
V8 = r'C:\Program Files (x86)\1cv8\8.3.13.1809\bin\1cv8.exe'
CT = os.path.join(ROOT, '.claude', 'skills', '1c-client-test', 'scripts', 'client-test.py')


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__); return 2
    scenario = args[0]
    url = args[1] if len(args) > 1 and not args[1].startswith('-') else 'e1cib/list/Document.МаршрутныйЛист'
    out = os.path.join(ROOT, 'tmp', 'ct', os.path.splitext(os.path.basename(scenario))[0])
    if '-Out' in args:
        out = args[args.index('-Out') + 1]
    cmd = [sys.executable, CT, '-V8Path', V8, '-InfoBaseServer', 'co-netapp2', '-InfoBaseRef', 'v82_ut_testsecond',
           '-WindowsAuth', '-URL', url, '-Client', 'Thick', '-ScenarioPath', scenario, '-OutputDir', out,
           '-DisableStartupDialogs', '-WaitReadySeconds', '180']
    rc = subprocess.call(cmd)
    tree = os.path.join(out, 'ui-tree.json')
    if os.path.exists(tree):
        text = open(tree, encoding='utf-8-sig').read()
        pat = r'"Name":\s*"([^"]*(Создано|Уже были|Ошибок|Переменная|Ошибка|Аннулировать е-ТТН|Сначала|Проведите|Запишите|Не заполнен)[^"]*)"'
        seen = set()
        for m in re.finditer(pat, text):
            t = m.group(1).replace('\\n', '\n')
            if t not in seen:
                seen.add(t); print('[ТЕКСТ] ' + t)
    print('Артефакти:', out)
    return rc


if __name__ == '__main__':
    sys.exit(main())
