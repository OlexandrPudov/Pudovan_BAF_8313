# Збирає .claude\skills\oform\references\std-pictures.json: стандартні картинки
# (вікно «Вибір картинки» -> «Із бібліотеки» -> «Стандартні») з UUID або номером, як їх пише Form.bin.
#
# 1) імена беруться зі Синтакс-Помічника (devdocs_ru.bin у каталозі платформи):
#    «БиблиотекаКартинок.<Ru> (PictureLib.<En>)»;
# 2) UUID — через ЗначениеВСтрокуВнутр(БиблиотекаКартинок.<Ім'я>) у зовнішній обробці-пробі
#    (probe.bsl: експортна функція Внутр(Имя)); пробу зібрати epf-init + epf-build у будь-якій базі.
#
# Виклик (облікові дані — лише в параметрах, у файл не записувати):
#   python build-std-pictures.py -InfoBasePath P:\o.pudov\Acc_copy -UserName "<користувач>" [-Password "<пароль>"] -Epf <ПробаКартинок.epf>
import argparse
import glob
import json
import os
import re
import sys

import win32com.client

sys.stdout.reconfigure(encoding='utf-8')
ap = argparse.ArgumentParser()
ap.add_argument('-InfoBasePath', required=True)
ap.add_argument('-UserName', default='')
ap.add_argument('-Password', default='')
ap.add_argument('-Epf', required=True)
ap.add_argument('-Bin', default=r'C:\Program Files (x86)\1cv8\8.3.13.1809\bin')
ap.add_argument('-OutFile', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..',
                                                  '.claude', 'skills', 'oform', 'references', 'std-pictures.json'))
a = ap.parse_args()

doc = open(os.path.join(a.Bin, 'devdocs_ru.bin'), 'rb').read().decode('utf-16-le', errors='ignore')
pairs = {}
for m in re.finditer(r'БиблиотекаКартинок\.(\w+) \(PictureLib\.(\w+)\)', doc):
    pairs[m.group(2)] = m.group(1)
print('імен у довідці:', len(pairs))

conn = win32com.client.Dispatch('V83.COMConnector').Connect(
    'File="%s";Usr="%s";Pwd="%s"' % (a.InfoBasePath, a.UserName, a.Password))
dp = conn.ExternalDataProcessors.Create(a.Epf, False)
out, bad = [], []
for en, ru in sorted(pairs.items(), key=lambda t: t[1]):
    try:
        s = dp.Внутр(en)
    except Exception:
        bad.append(en)
        continue
    m = re.search(r'\{4,1,\s*\{(?:0,([0-9a-f-]{36})|(-?\d+))\}', s)
    if not m:
        bad.append(en + ' (формат)')
        continue
    out.append({'ru': ru, 'en': en, 'ref': m.group(1) or m.group(2)})
print('отримано:', len(out), 'помилок:', len(bad), bad[:15])
json.dump(out, open(a.OutFile, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
