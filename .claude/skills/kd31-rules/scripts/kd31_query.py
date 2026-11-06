#!/usr/bin/env python3
"""execute_query к toolkit КД 3.1 — Python-порт kd31_query.ps1.

Тіло запиту пишеться UTF-8-файлом і передається curl.exe
(кирилиця в аргументах командного рядка б'ється на кодуванні консолі).

Параметри (як у .ps1):
  Query (позиційний 0, обов'язковий) - текст запиту 1С;
  Out (позиційний 1)  - файл для відповіді, без нього відповідь іде в stdout;
  -Port               - порт toolkit, типово 6011 або $KD31_PORT;
  -Channel            - канал toolkit, типово conv30 або $KD31_CHANNEL
                        (у цьому проєкті КД 3.0 живе на спільному проксі: -Port 6003 -Channel conv30);
  -PayloadOnly        - не робити запит, лише показати JSON-payload (перевірка кодування).

Приклади:
  python kd31_query.py "ВЫБРАТЬ КОЛИЧЕСТВО(*) КАК Кол ИЗ Справочник.Конвертации"
  python kd31_query.py "ВЫБРАТЬ ПЕРВЫЕ 5 Конв.Код ИЗ Справочник.Конвертации КАК Конв" out.json
"""

import argparse
import os
import subprocess
import sys
import tempfile
import urllib.parse

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

ENV_PORT, DEFAULT_PORT = 'KD31_PORT', 6011
ENV_CHANNEL, DEFAULT_CHANNEL = 'KD31_CHANNEL', 'conv30'
PAYLOAD_KEY, ENDPOINT, MAX_TIME = 'query', 'execute_query', '30'
PARAMS = ['-Query', '-Out', '-Port', '-Channel', '-PayloadOnly']


def fail(message):
    print(message, file=sys.stderr)
    raise SystemExit(1)


class PsArgumentParser(argparse.ArgumentParser):
    # PowerShell завершує скрипт з кодом 1 при помилці прив'язки параметрів.
    def error(self, message):
        fail(message)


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


def ps_json_string(text):
    # Екранування як у ConvertTo-Json Windows PowerShell 5.1 (JavaScriptSerializer).
    out = ['"']
    for ch in text:
        if ch == '"':
            out.append('\\"')
        elif ch == '\\':
            out.append('\\\\')
        elif ch == '\b':
            out.append('\\b')
        elif ch == '\f':
            out.append('\\f')
        elif ch == '\n':
            out.append('\\n')
        elif ch == '\r':
            out.append('\\r')
        elif ch == '\t':
            out.append('\\t')
        elif ord(ch) < 0x20 or ch in '<>&\'\x85  ':
            out.append('\\u%04x' % ord(ch))
        else:
            out.append(ch)
    out.append('"')
    return ''.join(out)


def to_int(value, name):
    try:
        return int(str(value).strip())
    except ValueError:
        fail(f'Cannot convert value "{value}" of {name} to type "System.Int32".')


parser = PsArgumentParser(allow_abbrev=False)
parser.add_argument('positional', nargs='*')
parser.add_argument('-Query', dest='Query')
parser.add_argument('-Out', dest='Out')
parser.add_argument('-Port', dest='Port', default='0')
parser.add_argument('-Channel', dest='Channel', default='')
parser.add_argument('-PayloadOnly', dest='PayloadOnly', action='store_true')
args = parser.parse_intermixed_args(normalize_argv(sys.argv[1:]))

rest = list(args.positional)
if args.Query is None and rest:
    args.Query = rest.pop(0)
if args.Out is None and rest:
    args.Out = rest.pop(0)
if rest:
    fail(f"A positional parameter cannot be found that accepts argument '{rest[0]}'.")
if not args.Query:
    fail('Missing mandatory parameter: Query')

port = to_int(args.Port, '-Port')
if port <= 0:
    port = to_int(os.environ[ENV_PORT], ENV_PORT) if os.environ.get(ENV_PORT) else DEFAULT_PORT
channel = args.Channel
if not channel:
    channel = os.environ.get(ENV_CHANNEL) or DEFAULT_CHANNEL
channel_query = ('?channel=' + urllib.parse.quote(channel, safe='')) if channel else ''

payload = '{"' + PAYLOAD_KEY + '":' + ps_json_string(args.Query) + '}'
fd, tmp = tempfile.mkstemp(suffix='.tmp')
with os.fdopen(fd, 'w', encoding='utf-8', newline='') as stream:
    stream.write(payload)

try:
    if args.PayloadOnly:
        print(payload)
        raise SystemExit(0)

    url = f'http://localhost:{port}/api/{ENDPOINT}{channel_query}'
    hdr = 'Content-Type: application/json; charset=utf-8'
    cmd = ['curl.exe' if sys.platform == 'win32' else 'curl', '-s', '--max-time', MAX_TIME,
           '-X', 'POST', url, '-H', hdr, '--data-binary', '@' + tmp]
    if args.Out:
        rc = subprocess.run(cmd + ['-o', args.Out]).returncode
        if rc != 0:
            fail(f'curl.exe код {rc} (toolkit на порту {port} живий?)')
        print(f'saved -> {args.Out} (читати через Read: термінал псує кирилицю)')
    else:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE)
        body = proc.stdout
        if body:
            sys.stdout.flush()
            sys.stdout.buffer.write(body)
            if not body.endswith(b'\n'):
                sys.stdout.buffer.write(b'\n')
            sys.stdout.buffer.flush()
        if proc.returncode != 0:
            fail(f'curl.exe код {proc.returncode} (toolkit на порту {port} живий?)')
        print('')
finally:
    try:
        os.remove(tmp)
    except OSError:
        pass
