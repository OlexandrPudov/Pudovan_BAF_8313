#!/usr/bin/env python3
# Рендер диапазона листа XLSX в PNG через Excel (для визуальной проверки макетов 1С).
# Python-порт tools\preview-xlsx.ps1 (Excel.Application через COM, pywin32).
#
# Пример:
#   python tools\preview-xlsx.py -Xlsx "work\ОтчетОстаткиПоДням\test\variant1-macket.xlsx" ^
#     -Range "A1:E45" -Out "work\ОтчетОстаткиПоДням\test\preview-top.png"

import argparse
import gc
import os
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


PARAMS = ['-Xlsx', '-Out', '-Range', '-Sheet']


def normalize_argv(argv):
    # Імена параметрів PowerShell: без урахування регістру, допускається унікальний префікс.
    result = []
    for arg in argv:
        if arg.startswith('-') and len(arg) > 1:
            hits = [p for p in PARAMS if p.lower().startswith(arg.lower())]
            if len(hits) == 1:
                arg = hits[0]
        result.append(arg)
    return result


parser = PsArgumentParser(allow_abbrev=False)
parser.add_argument('-Xlsx', dest='Xlsx', required=True)
parser.add_argument('-Out', dest='Out', required=True)
parser.add_argument('-Range', dest='Range', default='A1:E45')
parser.add_argument('-Sheet', dest='Sheet', default='1')
args = parser.parse_args(normalize_argv(sys.argv[1:]))
try:
    sheet = int(args.Sheet.strip())
except ValueError:
    fail(f'Cannot convert value "{args.Sheet}" to type "System.Int32".')

if not os.path.exists(args.Xlsx):
    fail(f"Cannot find path '{os.path.abspath(args.Xlsx)}' because it does not exist.")
src = os.path.abspath(args.Xlsx)
png = os.path.abspath(os.path.join(os.getcwd(), args.Out))
png_dir = os.path.dirname(png)
if not os.path.exists(png_dir):
    os.makedirs(png_dir)
if os.path.exists(png):
    os.remove(png)

if sys.platform != 'win32':
    fail('Excel COM is available only on Windows')
try:
    import pythoncom
    import win32com.client
except ImportError:
    fail('pywin32 is required: pip install pywin32')

pythoncom.CoInitialize()
excel = wb = ws = rng = chart_object = None
try:
    try:
        excel = win32com.client.DispatchEx('Excel.Application')
        excel.Visible = False
        excel.DisplayAlerts = False
        wb = excel.Workbooks.Open(src)
        ws = wb.Worksheets.Item(sheet)
        rng = ws.Range(args.Range)
        # 1 = xlScreen, 2 = xlBitmap
        rng.CopyPicture(1, 2)
        chart_object = ws.ChartObjects().Add(0, 0, float(rng.Width), float(rng.Height))
        chart_object.Chart.Paste()
        chart_object.Chart.Export(png, 'PNG')
        chart_object.Delete()
        wb.Close(False)
    finally:
        if excel is not None:
            excel.Quit()
        chart_object = rng = ws = wb = excel = None
        gc.collect()
except SystemExit:
    raise
except Exception as exc:
    fail(str(exc))
finally:
    pythoncom.CoUninitialize()

print('[OK] ' + png)
