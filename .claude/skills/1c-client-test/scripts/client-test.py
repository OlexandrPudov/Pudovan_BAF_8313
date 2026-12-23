#!/usr/bin/env python3
# Runtime test harness for the ordinary 1C:Enterprise thick/thin client.
# Python port of client-test.ps1 (PS1 is the master version).
# UI Automation: comtypes (UIAutomationCore.dll); Win32: ctypes; screenshots: Pillow;
# processes: psutil; SendKeys: WScript.Shell (pywin32).

import argparse
import ctypes
import datetime
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import warnings
from ctypes import wintypes


# Регистронезависимый ввод — паритет с PS1: в PowerShell имена параметров и [ValidateSet]
# регистр не различают, в argparse совпадение точное.
class CIDict(dict):
    # Ключи храним КАК ЕСТЬ; регистронезависим только поиск.
    def _actual(self, key):
        if not isinstance(key, str) or dict.__contains__(self, key):
            return key
        ci = self.__dict__.get('_ci')
        if ci is None or len(ci) != len(self):
            ci = {k.lower(): k for k in self if isinstance(k, str)}
            self.__dict__['_ci'] = ci
        return ci.get(key.lower(), key)

    def __getitem__(self, key):
        return dict.__getitem__(self, self._actual(key))

    def __contains__(self, key):
        return dict.__contains__(self, self._actual(key))

    def get(self, key, default=None):
        return dict.get(self, self._actual(key), default)

    def pop(self, key, *default):
        return dict.pop(self, self._actual(key), *default)

    def __setitem__(self, key, value):
        dict.__setitem__(self, self._actual(key), value)

def ci_json(obj):
    """Рекурсивно оборачивает разобранный JSON: словари → CIDict, списки обходятся."""
    if isinstance(obj, dict):
        return CIDict((k, ci_json(v)) for k, v in obj.items())
    if isinstance(obj, list):
        return [ci_json(v) for v in obj]
    return obj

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


class ClientTestError(Exception):
    pass


# ── Helpers mirroring PowerShell conversions ────────────────────────────────

def get_optional_property(obj, name, default=None):
    if not isinstance(obj, dict):
        return default
    value = obj.get(name, None)
    if value is None:
        return default
    return value

def has_property(obj, name):
    return isinstance(obj, dict) and name in obj

def ps_str(value):
    """[string]$value"""
    if value is None:
        return ''
    if isinstance(value, bool):
        return 'True' if value else 'False'
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, list):
        return ' '.join(ps_str(v) for v in value)
    return str(value)

def ps_double(value):
    """[double]$value — throws on non-convertible input."""
    if value is None:
        return 0.0
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        s = value.strip()
        if s == '':
            return 0.0
        low = s.lower()
        if low in ('infinity', '+infinity'):
            return math.inf
        if low == '-infinity':
            return -math.inf
        if low == 'nan':
            return math.nan
        return float(s)
    raise ValueError('Cannot convert value to System.Double.')

def ps_int(value):
    """[int]$value (banker's rounding)."""
    return int(round(ps_double(value)))

def in_ci(value, options):
    """PowerShell -in / -contains: case-insensitive; returns canonical option or None."""
    low = ps_str(value).lower()
    for o in options:
        if o.lower() == low:
            return o
    return None

def regex_match(text, pattern):
    """PowerShell -match: case-insensitive regex search."""
    return re.search(pattern, text if text is not None else '', re.IGNORECASE) is not None

def json_number(v):
    if isinstance(v, float) and math.isfinite(v) and v.is_integer():
        return int(v)
    return v

def to_jsonable(value):
    if isinstance(value, dict):
        return {k: to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, float):
        return json_number(value)
    return value

def write_json_file(value, path):
    """`$Value | ConvertTo-Json | Set-Content -Encoding UTF8`: the pipeline unrolls arrays,
    so a one-element array becomes the element and an empty array writes nothing."""
    if isinstance(value, list):
        if len(value) == 0:
            text = ''
        elif len(value) == 1:
            text = json.dumps(to_jsonable(value[0]), ensure_ascii=False, indent=2) + '\n'
        else:
            text = json.dumps(to_jsonable(value), ensure_ascii=False, indent=2) + '\n'
    else:
        text = json.dumps(to_jsonable(value), ensure_ascii=False, indent=2) + '\n'
    with open(path, 'w', encoding='utf-8-sig') as f:
        f.write(text)

def iso_o(dt):
    """DateTime.ToString('o') for local time: 7 fractional digits and offset."""
    s = dt.strftime('%Y-%m-%dT%H:%M:%S.%f') + '0'
    off = dt.utcoffset()
    if off is None:
        return s
    total = int(off.total_seconds())
    sign = '+' if total >= 0 else '-'
    total = abs(total)
    return s + '%s%02d:%02d' % (sign, total // 3600, (total % 3600) // 60)

def now_local():
    return datetime.datetime.now().astimezone()


# ── Win32 native layer (ClientTestNative) ───────────────────────────────────

user32 = None
kernel32 = None
gdi32 = None

class RECT(ctypes.Structure):
    _fields_ = [('Left', ctypes.c_long), ('Top', ctypes.c_long), ('Right', ctypes.c_long), ('Bottom', ctypes.c_long)]

class POINT(ctypes.Structure):
    _fields_ = [('X', ctypes.c_long), ('Y', ctypes.c_long)]

EnumWindowsProc = None
if os.name == 'nt':
    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

def init_native():
    global user32, kernel32, gdi32
    if user32 is not None:
        return
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    gdi32 = ctypes.WinDLL('gdi32', use_last_error=True)
    H = wintypes.HWND
    user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]
    user32.GetWindowThreadProcessId.argtypes = [H, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetWindowTextW.argtypes = [H, wintypes.LPWSTR, ctypes.c_int]
    user32.IsWindowVisible.argtypes = [H]
    user32.GetWindowRect.argtypes = [H, ctypes.POINTER(RECT)]
    user32.SetForegroundWindow.argtypes = [H]
    user32.GetForegroundWindow.restype = H
    user32.BringWindowToTop.argtypes = [H]
    user32.SetFocus.argtypes = [H]
    user32.SetFocus.restype = H
    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    user32.mouse_event.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]
    user32.mouse_event.restype = None
    user32.PostMessageW.argtypes = [H, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PrintWindow.argtypes = [H, wintypes.HDC, wintypes.UINT]
    user32.ShowWindow.argtypes = [H, ctypes.c_int]
    user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
    user32.GetWindow.argtypes = [H, wintypes.UINT]
    user32.GetWindow.restype = H
    user32.SendMessageTimeoutW.argtypes = [H, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                           wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
    user32.SendMessageTimeoutW.restype = ctypes.c_size_t
    user32.GetDC.argtypes = [H]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [H, wintypes.HDC]
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
                                       ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]

def hwnd_int(h):
    return int(h or 0)

def get_window_text(hwnd):
    buf = ctypes.create_unicode_buffer(1024)
    user32.GetWindowTextW(hwnd, buf, 1024)
    return buf.value

def enumerate_windows(wanted_pid):
    result = []

    def callback(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value != wanted_pid:
            return True
        rect = RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        result.append({
            'Handle': hwnd_int(hwnd), 'Title': get_window_text(hwnd),
            'Visible': bool(user32.IsWindowVisible(hwnd)),
            'Left': rect.Left, 'Top': rect.Top,
            'Width': rect.Right - rect.Left, 'Height': rect.Bottom - rect.Top,
        })
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    return result

def native_click(x, y):
    old = POINT()
    user32.GetCursorPos(ctypes.byref(old))
    user32.SetCursorPos(x, y)
    user32.mouse_event(0x0002, 0, 0, 0, 0)
    user32.mouse_event(0x0004, 0, 0, 0, 0)
    user32.SetCursorPos(old.X, old.Y)

def native_activate(hwnd):
    foreground = user32.GetForegroundWindow()
    ignored = wintypes.DWORD()
    foreground_thread = user32.GetWindowThreadProcessId(foreground, ctypes.byref(ignored))
    target_thread = user32.GetWindowThreadProcessId(hwnd, ctypes.byref(ignored))
    current_thread = kernel32.GetCurrentThreadId()
    attach_foreground = (foreground_thread != 0 and foreground_thread != current_thread
                         and bool(user32.AttachThreadInput(current_thread, foreground_thread, True)))
    attach_target = (target_thread != 0 and target_thread != current_thread and target_thread != foreground_thread
                     and bool(user32.AttachThreadInput(current_thread, target_thread, True)))
    try:
        user32.ShowWindow(hwnd, 9)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    finally:
        if attach_target:
            user32.AttachThreadInput(current_thread, target_thread, False)
        if attach_foreground:
            user32.AttachThreadInput(current_thread, foreground_thread, False)

def native_send_escape(hwnd):
    user32.PostMessageW(hwnd, 0x0100, 0x1B, 0)
    user32.PostMessageW(hwnd, 0x0101, 0x1B, 0)

def send_keys_wait(keys):
    """[Windows.Forms.SendKeys]::SendWait — WScript.Shell uses the same SendKeys syntax."""
    import win32com.client
    win32com.client.Dispatch('WScript.Shell').SendKeys(keys, True)


# ── Process wrapper (System.Diagnostics.Process) ────────────────────────────

class ClientProcess:
    def __init__(self, pid, popen=None):
        import psutil
        self._psutil = psutil
        self.Id = pid
        self.popen = popen
        self.proc = psutil.Process(pid)
        self._exit_code = None

    def refresh(self):
        pass

    def _poll(self):
        if self._exit_code is not None:
            return True
        if self.popen is not None:
            rc = self.popen.poll()
            if rc is not None:
                self._exit_code = rc
                return True
            return False
        try:
            rc = self.proc.wait(timeout=0)
            self._exit_code = rc
            return True
        except self._psutil.TimeoutExpired:
            return False
        except self._psutil.NoSuchProcess:
            return True

    @property
    def HasExited(self):
        return self._poll()

    @property
    def ExitCode(self):
        self._poll()
        return self._exit_code

    @property
    def MainWindowHandle(self):
        return find_main_window_handle(self.Id)

    @property
    def MainWindowTitle(self):
        h = self.MainWindowHandle
        return get_window_text(h) if h else ''

    @property
    def Responding(self):
        h = self.MainWindowHandle
        if not h:
            return True
        res = ctypes.c_size_t()
        return user32.SendMessageTimeoutW(h, 0, 0, 0, 0x0002, 5000, ctypes.byref(res)) != 0

    def kill(self):
        try:
            self.proc.kill()
        except Exception:
            pass

def get_process(pid):
    import psutil
    try:
        return ClientProcess(pid)
    except psutil.NoSuchProcess:
        raise ClientTestError('Cannot find a process with the process identifier %d.' % pid)

def find_main_window_handle(pid):
    """First visible unowned top-level window of the process that has a title.

    Tooltips and menus of 1C are unowned windows without a title; they are used
    only when the process has no titled window (as .NET Process.MainWindowHandle does).
    """
    found = [0]
    untitled = [0]

    def callback(hwnd, _):
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and not user32.GetWindow(hwnd, 4) and user32.IsWindowVisible(hwnd):
            if get_window_text(hwnd):
                found[0] = hwnd_int(hwnd)
                return False
            untitled[0] = untitled[0] or hwnd_int(hwnd)
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    return found[0] or untitled[0]


# ── UI Automation (System.Windows.Automation) ───────────────────────────────

UIA = None
UIA_MOD = None
TOGGLE_PATTERN_ID = 10015
INVOKE_PATTERN_ID = 10000
SELECTION_ITEM_PATTERN_ID = 10010
BOUNDING_RECTANGLE_PROPERTY_ID = 30001

CONTROL_TYPE_NAMES = {
    50000: 'Button', 50001: 'Calendar', 50002: 'CheckBox', 50003: 'ComboBox', 50004: 'Edit',
    50005: 'Hyperlink', 50006: 'Image', 50007: 'ListItem', 50008: 'List', 50009: 'Menu',
    50010: 'MenuBar', 50011: 'MenuItem', 50012: 'ProgressBar', 50013: 'RadioButton',
    50014: 'ScrollBar', 50015: 'Slider', 50016: 'Spinner', 50017: 'StatusBar', 50018: 'Tab',
    50019: 'TabItem', 50020: 'Text', 50021: 'ToolBar', 50022: 'ToolTip', 50023: 'Tree',
    50024: 'TreeItem', 50025: 'Custom', 50026: 'Group', 50027: 'Thumb', 50028: 'DataGrid',
    50029: 'DataItem', 50030: 'Document', 50031: 'SplitButton', 50032: 'Window', 50033: 'Pane',
    50034: 'Header', 50035: 'HeaderItem', 50036: 'Table', 50037: 'TitleBar', 50038: 'Separator',
    50039: 'SemanticZoom', 50040: 'AppBar',
}
TOGGLE_STATE_NAMES = {0: 'Off', 1: 'On', 2: 'Indeterminate'}

def init_uia():
    global UIA, UIA_MOD
    if UIA is not None:
        return
    warnings.filterwarnings('ignore', category=FutureWarning)
    import comtypes
    import comtypes.client
    try:
        comtypes.CoInitialize()
    except OSError:
        pass
    UIA_MOD = comtypes.client.GetModule('UIAutomationCore.dll')
    UIA = comtypes.client.CreateObject('{ff48dba4-60ef-4201-aa87-54103eef594e}', interface=UIA_MOD.IUIAutomation)

def try_get_pattern(element, pattern_id):
    """TryGetCurrentPattern: typed pattern interface or None."""
    try:
        unk = element.GetCurrentPattern(pattern_id)
    except Exception:
        return None
    if not unk:
        return None
    iface = {TOGGLE_PATTERN_ID: UIA_MOD.IUIAutomationTogglePattern,
             INVOKE_PATTERN_ID: UIA_MOD.IUIAutomationInvokePattern,
             SELECTION_ITEM_PATTERN_ID: UIA_MOD.IUIAutomationSelectionItemPattern}[pattern_id]
    return unk.QueryInterface(iface)

def ps_round1(v):
    if not math.isfinite(v):
        return v
    return round(v, 1)

def get_ui_entries(handle, max_elements=5000):
    result = []
    try:
        root = UIA.ElementFromHandle(handle)
    except Exception:
        return []
    if not root:
        return []
    queue = [root]
    qi = 0
    walker = UIA.RawViewWalker
    while qi < len(queue) and len(result) < max_elements:
        element = queue[qi]
        queue[qi] = None
        qi += 1
        try:
            raw = element.GetCurrentPropertyValue(BOUNDING_RECTANGLE_PROPERTY_ID)
            if isinstance(raw, (tuple, list)) and len(raw) == 4:
                left, top, width, height = (float(x) for x in raw)
            else:  # Rect.Empty
                left, top, width, height = math.inf, math.inf, -math.inf, -math.inf
            patterns = []
            if try_get_pattern(element, TOGGLE_PATTERN_ID) is not None:
                patterns.append('Toggle')
            if try_get_pattern(element, INVOKE_PATTERN_ID) is not None:
                patterns.append('Invoke')
            if try_get_pattern(element, SELECTION_ITEM_PATTERN_ID) is not None:
                patterns.append('SelectionItem')
            ct = element.CurrentControlType
            result.append({
                'Element': element,
                'Name': element.CurrentName,
                'AutomationId': element.CurrentAutomationId,
                'ControlType': 'ControlType.' + CONTROL_TYPE_NAMES.get(ct, str(ct)),
                'IsEnabled': bool(element.CurrentIsEnabled),
                'IsOffscreen': bool(element.CurrentIsOffscreen),
                'Left': ps_round1(left),
                'Top': ps_round1(top),
                'Width': ps_round1(width),
                'Height': ps_round1(height),
                'Patterns': patterns,
            })
            child = walker.GetFirstChildElement(element)
            while child:
                queue.append(child)
                child = walker.GetNextSiblingElement(child)
        except Exception:
            pass
    return result


# ── Window / element search ─────────────────────────────────────────────────

def get_client_windows(pid):
    return [w for w in enumerate_windows(pid) if w['Visible'] and w['Width'] > 0 and w['Height'] > 0]

def get_main_window_info(pid):
    process = get_process(pid)
    handle = process.MainWindowHandle
    windows = get_client_windows(pid)
    for w in windows:
        if w['Handle'] == handle:
            return w
    if windows:
        return sorted(windows, key=lambda w: w['Width'] * w['Height'], reverse=True)[0]
    return None

def normalize_ui_caption(value):
    if value is None:
        return ''
    return re.sub(r'[:：]\s*$', '', value.strip()).strip()

def eq_ci(a, b):
    return (a or '').lower() == (b or '').lower()

def find_ui_entry(pid, name, window_title=''):
    normalized_name = normalize_ui_caption(name)
    candidates = []
    for window in get_client_windows(pid):
        if window_title and not regex_match(window['Title'], window_title):
            continue
        for entry in get_ui_entries(window['Handle']):
            if entry['Name'] and (eq_ci(entry['Name'], name) or
                                  eq_ci(normalize_ui_caption(entry['Name']), normalized_name)):
                candidates.append({'Window': window, 'Entry': entry})
    if not candidates:
        return None
    candidates.sort(key=lambda c: (0 if c['Entry']['IsEnabled'] else 1, -len(c['Entry']['Patterns'])))
    return candidates[0]

def _center_distance(entry, ax, ay):
    cx = entry['Left'] + entry['Width'] / 2
    cy = entry['Top'] + entry['Height'] / 2
    try:
        return math.sqrt(math.pow(cx - ax, 2) + math.pow(cy - ay, 2))
    except (OverflowError, ValueError):
        return math.inf

def find_nearest_ui_entry(pid, anchor_name, target_name='', window_title='', control_type='',
                          pattern='', relation='', max_distance=0.0):
    anchor = find_ui_entry(pid, anchor_name, window_title)
    if not anchor:
        return None
    if control_type and not control_type.startswith('ControlType.'):
        control_type = 'ControlType.' + control_type
    normalized_target = normalize_ui_caption(target_name)
    a = anchor['Entry']
    a_left, a_top = a['Left'], a['Top']
    a_right, a_bottom = a['Left'] + a['Width'], a['Top'] + a['Height']
    relation = (relation or '').lower()
    candidates = []
    for e in get_ui_entries(anchor['Window']['Handle']):
        if target_name and not eq_ci(normalize_ui_caption(e['Name']), normalized_target):
            continue
        if control_type and not eq_ci(e['ControlType'], control_type):
            continue
        if pattern and in_ci(pattern, e['Patterns']) is None:
            continue
        if relation and not (
                (relation == 'below' and e['Top'] >= a_bottom) or
                (relation == 'above' and (e['Top'] + e['Height']) <= a_top) or
                (relation == 'right' and e['Left'] >= a_right) or
                (relation == 'left' and (e['Left'] + e['Width']) <= a_left)):
            continue
        if e['IsOffscreen'] or not (e['Width'] > 0) or not (e['Height'] > 0):
            continue
        if math.isinf(e['Left']) or math.isinf(e['Top']):
            continue
        candidates.append(e)
    ax = a_left + a['Width'] / 2
    ay = a_top + a['Height'] / 2
    nearest = min(candidates, key=lambda e: _center_distance(e, ax, ay)) if candidates else None
    if nearest and max_distance > 0:
        if _center_distance(nearest, ax, ay) > max_distance:
            nearest = None
    if not nearest:
        return None
    return {'Window': anchor['Window'], 'Anchor': a, 'Entry': nearest}

def wait_condition(condition, timeout_seconds=0, poll_ms=250):
    deadline = time.monotonic() + max(0, timeout_seconds)
    while True:
        if condition():
            return True
        if time.monotonic() >= deadline:
            break
        time.sleep(poll_ms / 1000.0)
    return False

def wait_value(probe, timeout_seconds=0, poll_ms=250):
    deadline = time.monotonic() + max(0, timeout_seconds)
    while True:
        value = probe()
        if value is not None:
            return value
        if time.monotonic() >= deadline:
            break
        time.sleep(poll_ms / 1000.0)
    return None

def resolve_ui_target_for_pattern(target, pattern_name):
    if not target:
        return None
    if pattern_name in target['Entry']['Patterns']:
        return target
    label = target['Entry']
    candidates = [e for e in get_ui_entries(target['Window']['Handle'])
                  if pattern_name in e['Patterns'] and not e['IsOffscreen']]
    if not candidates:
        return target
    lx = label['Left'] + label['Width'] / 2
    ly = label['Top'] + label['Height'] / 2
    nearest = min(candidates, key=lambda e: _center_distance(e, lx, ly))
    if nearest:
        return {'Window': target['Window'], 'Entry': nearest, 'MatchedByLabel': label['Name']}
    return target

def find_matching_windows(pid, title_pattern='.*', contains_element=''):
    matching = []
    for window in get_client_windows(pid):
        if not regex_match(window['Title'], title_pattern):
            continue
        if contains_element:
            found = next((e for e in get_ui_entries(window['Handle'])
                          if regex_match(e['Name'], contains_element)), None)
            if not found:
                continue
        matching.append(window)
    return matching


# ── Artifacts ───────────────────────────────────────────────────────────────

client_process = None
output_root = None

def capture_window(handle, left, top, width, height):
    from PIL import Image, ImageGrab

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [('biSize', wintypes.DWORD), ('biWidth', ctypes.c_long), ('biHeight', ctypes.c_long),
                    ('biPlanes', wintypes.WORD), ('biBitCount', wintypes.WORD), ('biCompression', wintypes.DWORD),
                    ('biSizeImage', wintypes.DWORD), ('biXPelsPerMeter', ctypes.c_long),
                    ('biYPelsPerMeter', ctypes.c_long), ('biClrUsed', wintypes.DWORD),
                    ('biClrImportant', wintypes.DWORD)]

    screen_dc = user32.GetDC(None)
    mem_dc = gdi32.CreateCompatibleDC(screen_dc)
    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = width
    bmi.biHeight = -height
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bits = ctypes.c_void_p()
    hbmp = gdi32.CreateDIBSection(mem_dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
    if not hbmp:
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(None, screen_dc)
        raise ClientTestError('Parameter is not valid.')
    old = gdi32.SelectObject(mem_dc, hbmp)
    try:
        rendered = bool(user32.PrintWindow(handle, mem_dc, 2))
        if rendered:
            data = ctypes.string_at(bits, width * height * 4)
            image = Image.frombuffer('RGB', (width, height), data, 'raw', 'BGRX', 0, 1)
        else:
            image = ImageGrab.grab(bbox=(left, top, left + width, top + height), all_screens=True)
        return image.copy()
    finally:
        gdi32.SelectObject(mem_dc, old)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(None, screen_dc)

def save_window_screenshot(handle, path):
    window = next((w for w in get_client_windows(client_process.Id) if w['Handle'] == handle), None)
    if not window:
        raise ClientTestError('Window handle %d is not available for screenshot.' % handle)
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    native_activate(handle)
    time.sleep(0.1)
    window = next((w for w in get_client_windows(client_process.Id) if w['Handle'] == handle), None)
    if not window:
        raise ClientTestError('Window handle %d is not available for screenshot.' % handle)
    image = capture_window(handle, window['Left'], window['Top'], window['Width'], window['Height'])
    image.save(path, 'PNG')

DUMP_FIELDS = ('Name', 'AutomationId', 'ControlType', 'IsEnabled', 'IsOffscreen',
               'Left', 'Top', 'Width', 'Height', 'Patterns')

def save_ui_dump(path):
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    dump = []
    for window in get_client_windows(client_process.Id):
        dump.append({
            'Window': window,
            'Elements': [{k: e[k] for k in DUMP_FIELDS} for e in get_ui_entries(window['Handle'])],
        })
    write_json_file(dump, path)

def invoke_ui_action(entry, window_handle, operation, desired_state=''):
    element = entry['Element']
    native_activate(window_handle)
    time.sleep(0.2)
    if operation == 'Toggle':
        pattern = try_get_pattern(element, TOGGLE_PATTERN_ID)
        if pattern is None:
            raise ClientTestError("UI element '%s' does not support TogglePattern." % entry['Name'])
        before = TOGGLE_STATE_NAMES.get(pattern.CurrentToggleState, str(pattern.CurrentToggleState))
        if not desired_state or not eq_ci(before, desired_state):
            pattern.Toggle()
        time.sleep(0.5)
        after = TOGGLE_STATE_NAMES.get(pattern.CurrentToggleState, str(pattern.CurrentToggleState))
        if desired_state and not eq_ci(after, desired_state):
            raise ClientTestError("Toggle '%s' is '%s', expected '%s'." % (entry['Name'], after, desired_state))
        return
    if operation == 'Invoke':
        pattern = try_get_pattern(element, INVOKE_PATTERN_ID)
        if pattern is not None:
            # Толстый клиент 1С 8.3.13 объявляет InvokePattern, но Invoke() возвращает E_NOTIMPL (0x80004001):
            # при отказе паттерна переходим на клик по кликабельной точке (как и при отсутствии паттерна).
            try:
                pattern.Invoke()
                return
            except Exception:
                pass
    if operation == 'Select':
        pattern = try_get_pattern(element, SELECTION_ITEM_PATTERN_ID)
        if pattern is not None:
            try:
                pattern.Select()
                time.sleep(0.3)
                if pattern.CurrentIsSelected:
                    return
            except Exception:
                pass
    try:
        point, got = element.GetClickablePoint()
        if not got:
            raise ClientTestError('no clickable point')
        native_click(int(round(point.x)), int(round(point.y)))
    except Exception:
        raise ClientTestError("UI element '%s' has no supported action or clickable point." % entry['Name'])

INVALID_FILE_NAME_CHARS = set(chr(c) for c in range(32)) | set('"<>|:*?\\/')

def _is_path_rooted(p):
    return p.startswith(('\\', '/')) or re.match(r'^[A-Za-z]:', p) is not None

def resolve_artifact_path(file):
    if file is None or file.strip() == '':
        raise ClientTestError('Artifact file name cannot be empty.')
    if any(seg == '..' for seg in re.split(r'[\\/]', file)):
        raise ClientTestError("Artifact path cannot contain '..': '%s'." % file)
    root = os.path.abspath(output_root).rstrip('\\/')
    if _is_path_rooted(file):
        candidate = os.path.abspath(file)
    else:
        candidate = os.path.abspath(os.path.join(root, file))
    prefix = root + os.sep
    if candidate.lower() == root.lower() or not candidate.lower().startswith(prefix.lower()):
        raise ClientTestError("Artifact path must stay inside OutputDir: '%s'." % file)
    relative = candidate[len(prefix):]
    for segment in re.split(r'[\\/]', relative):
        if segment and any(ch in INVALID_FILE_NAME_CHARS for ch in segment):
            raise ClientTestError("Artifact path contains invalid file-name characters: '%s'." % file)
    return candidate


# ── Scenario validation ─────────────────────────────────────────────────────

SUPPORTED_ACTIONS = [
    'wait', 'screenshot', 'dumpUi', 'assertWindow', 'assertNoWindow', 'dismissWindow',
    'invoke', 'select', 'clickElement', 'clickNearest', 'assertNearest', 'assertNoNearest',
    'toggle', 'assertToggle', 'assertElement', 'assertNoElement', 'clickRelative', 'sendKeys',
]

def test_regex(pattern, field, index):
    if not pattern:
        return
    try:
        re.compile(pattern)
    except re.error as e:
        raise ClientTestError("Action %d has invalid regex in '%s': %s" % (index, field, e))

def get_required_text(action, field, index):
    value = ps_str(get_optional_property(action, field, ''))
    if value.strip() == '':
        raise ClientTestError("Action %d requires '%s'." % (index, field))
    return value

def test_boolean_property(action, field, index):
    if has_property(action, field) and not isinstance(action[field], bool):
        raise ClientTestError("Action %d '%s' must be a JSON boolean." % (index, field))

def action_label(action, number, type_):
    return ps_str(get_optional_property(action, 'name', '%02d-%s' % (number, type_)))

def _bad_number(v):
    return math.isnan(v) or math.isinf(v)

def test_scenario(scenario):
    if not isinstance(scenario, dict) or 'actions' not in scenario:
        raise ClientTestError("Scenario root must contain an 'actions' array.")
    raw = scenario['actions']
    actions = raw if isinstance(raw, list) else [raw]
    for index, action in enumerate(actions):
        number = index + 1
        type_ = ps_str(get_optional_property(action, 'type', ''))
        canonical = in_ci(type_, SUPPORTED_ACTIONS)
        if canonical is None:
            raise ClientTestError("Action %d has unknown type '%s'." % (number, type_))
        label = action_label(action, number, type_)

        if has_property(action, 'timeoutSeconds'):
            try:
                timeout = ps_double(action['timeoutSeconds'])
            except Exception:
                raise ClientTestError('Action %d has invalid timeoutSeconds.' % number)
            if _bad_number(timeout) or timeout < 0 or timeout > 3600 or timeout != math.floor(timeout):
                raise ClientTestError('Action %d timeoutSeconds must be an integer from 0 to 3600.' % number)
        test_boolean_property(action, 'screenshotAfter', number)
        test_boolean_property(action, 'optional', number)
        test_boolean_property(action, 'visible', number)

        if has_property(action, 'windowTitle'):
            test_regex(ps_str(action['windowTitle']), 'windowTitle', number)
        if canonical in ('assertWindow', 'assertNoWindow', 'dismissWindow'):
            test_regex(ps_str(get_optional_property(action, 'title', '.*')), 'title', number)
            test_regex(ps_str(get_optional_property(action, 'containsElement', '')), 'containsElement', number)
        if canonical == 'dismissWindow':
            dismiss_title = ps_str(get_optional_property(action, 'title', ''))
            dismiss_contains = ps_str(get_optional_property(action, 'containsElement', ''))
            if dismiss_contains.strip() == '' and (
                    dismiss_title.strip() == '' or in_ci(dismiss_title, ['.*', '^.*$']) is not None):
                raise ClientTestError("Action %d dismissWindow requires a specific 'title' or 'containsElement'." % number)
        if canonical == 'screenshot':
            resolve_artifact_path(ps_str(get_optional_property(action, 'file', label + '.png')))
        if canonical == 'dumpUi':
            resolve_artifact_path(ps_str(get_optional_property(action, 'file', label + '-ui.json')))
        if bool(get_optional_property(action, 'screenshotAfter', False)):
            resolve_artifact_path(label + '.png')
        if canonical == 'wait':
            try:
                milliseconds = ps_double(get_optional_property(action, 'milliseconds', 500))
            except Exception:
                raise ClientTestError('Action %d has invalid milliseconds.' % number)
            if _bad_number(milliseconds) or milliseconds < 0 or milliseconds > 3600000 or milliseconds != math.floor(milliseconds):
                raise ClientTestError('Action %d milliseconds must be an integer from 0 to 3600000.' % number)
        if canonical == 'clickNearest':
            get_required_text(action, 'anchorAutomationName', number)
            get_required_text(action, 'automationName', number)
        if canonical in ('assertNearest', 'assertNoNearest'):
            get_required_text(action, 'anchorAutomationName', number)
        if has_property(action, 'maxDistance'):
            try:
                max_distance = ps_double(action['maxDistance'])
            except Exception:
                raise ClientTestError('Action %d has invalid maxDistance.' % number)
            if _bad_number(max_distance) or max_distance < 0:
                raise ClientTestError('Action %d maxDistance must be a non-negative finite number.' % number)
        if canonical in ('invoke', 'select', 'clickElement', 'toggle', 'assertToggle', 'assertElement', 'assertNoElement'):
            get_required_text(action, 'automationName', number)
        if canonical == 'clickRelative':
            if not has_property(action, 'x') or not has_property(action, 'y'):
                raise ClientTestError("Action %d requires 'x' and 'y'." % number)
            try:
                x = ps_double(action['x'])
                y = ps_double(action['y'])
            except Exception:
                raise ClientTestError('Action %d has invalid x or y.' % number)
            if _bad_number(x) or _bad_number(y):
                raise ClientTestError('Action %d x and y must be finite numbers.' % number)
        if canonical == 'sendKeys':
            get_required_text(action, 'keys', number)
        if has_property(action, 'state'):
            state = ps_str(action['state'])
            if in_ci(state, ['On', 'Off', 'Indeterminate']) is None:
                raise ClientTestError("Action %d has invalid state '%s'." % (number, state))
        if has_property(action, 'pattern'):
            pattern = ps_str(action['pattern'])
            if in_ci(pattern, ['Invoke', 'Toggle', 'SelectionItem']) is None:
                raise ClientTestError("Action %d has invalid pattern '%s'." % (number, pattern))
        if has_property(action, 'relation'):
            relation = ps_str(action['relation'])
            if in_ci(relation, ['below', 'above', 'left', 'right']) is None:
                raise ClientTestError("Action %d has invalid relation '%s'." % (number, relation))
    return actions


# ── V8 executable / diagnostics ─────────────────────────────────────────────

def find_v8_project(start_dir):
    d = os.path.abspath(start_dir)
    for _ in range(20):
        if not d:
            break
        candidate = os.path.join(d, '.v8-project.json')
        if os.path.exists(candidate):
            return candidate
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return None

def _version_key(path):
    name = os.path.basename(os.path.dirname(os.path.dirname(path)))
    parts = name.split('.')
    if 2 <= len(parts) <= 4 and all(p.isdigit() for p in parts):
        return tuple(int(p) for p in parts) + (-1,) * (4 - len(parts))
    return (0, 0, -1, -1)

def resolve_v8_executable(requested, kind):
    candidate = requested
    if not candidate:
        project_file = find_v8_project(os.getcwd())
        if project_file:
            try:
                with open(project_file, 'r', encoding='utf-8-sig') as f:
                    candidate = ci_json(json.load(f)).get('v8path')
            except Exception:
                pass
    if not candidate:
        found = (glob.glob(r'C:\Program Files\1cv8\*\bin\1cv8.exe') +
                 glob.glob(r'C:\Program Files (x86)\1cv8\*\bin\1cv8.exe'))
        if found:
            found.sort(key=lambda p: (_version_key(p), p), reverse=True)
            candidate = found[0]
    if not candidate:
        raise ClientTestError('1cv8 executable was not found; pass -V8Path.')
    candidate = str(candidate)
    if os.path.isdir(candidate):
        candidate = os.path.join(candidate, '1cv8.exe')
    if kind == 'Thin':
        candidate = os.path.join(os.path.dirname(candidate), '1cv8c.exe')
    if not os.path.isfile(candidate):
        raise ClientTestError('1C client executable not found: %s' % candidate)
    return os.path.abspath(candidate)

def copy_client_diagnostics(pid, since, destination, tech_log, dumps):
    local1c = os.path.join(os.environ.get('LOCALAPPDATA', ''), '1C', '1cv8')
    if tech_log:
        log_root = os.path.join(local1c, 'logs')
        for prefix in ('1cv8_', '1cv8c_'):
            source = os.path.join(log_root, prefix + str(pid))
            if os.path.isdir(source):
                target = os.path.join(destination, 'tech-log', os.path.basename(source))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copytree(source, target, dirs_exist_ok=True)
    dump_root = os.path.join(local1c, 'dumps')
    if dumps and os.path.isdir(dump_root):
        pid_token = '(^|[^0-9])' + re.escape(str(pid)) + '([^0-9]|$)'
        since_ts = since.timestamp()
        fresh = []
        try:
            for name in os.listdir(dump_root):
                full = os.path.join(dump_root, name)
                if os.path.isfile(full) and os.path.getmtime(full) >= since_ts and regex_match(name, pid_token):
                    fresh.append(full)
        except OSError:
            pass
        if fresh:
            target = os.path.join(destination, 'dumps')
            os.makedirs(target, exist_ok=True)
            for f in fresh:
                shutil.copy2(f, target)


# ── Main ────────────────────────────────────────────────────────────────────

def wait_ready_seconds(value):
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("invalid int value: '%s'" % value)
    if n < 0 or n > 3600:
        raise argparse.ArgumentTypeError('The argument "%s" is not in the range 0..3600.' % value)
    return n

def main():
    global client_process, output_root
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(
        description='Runtime test harness for the ordinary 1C:Enterprise thick/thin client.',
        allow_abbrev=False)
    parser.add_argument('-V8Path', default='')
    parser.add_argument('-InfoBasePath', default='')
    parser.add_argument('-InfoBaseServer', default='')
    parser.add_argument('-InfoBaseRef', default='')
    parser.add_argument('-UserName', default='')
    parser.add_argument('-Password', default='')
    parser.add_argument('-URL', default='')
    parser.add_argument('-Execute', default='', help='EPF/ERF to open at startup')
    parser.add_argument('-Client', choices=['Thick', 'Thin'], default='Thick')
    parser.add_argument('-WaitReadySeconds', type=wait_ready_seconds, default=300)
    parser.add_argument('-AttachProcessId', type=int, default=0)
    parser.add_argument('-ScenarioPath', default='')
    parser.add_argument('-OutputDir', default='')
    parser.add_argument('-KeepClient', action='store_true')
    parser.add_argument('-WindowsAuth', action='store_true')
    parser.add_argument('-DisableStartupDialogs', action='store_true')
    parser.add_argument('-IncludeEventLog', action='store_true')
    parser.add_argument('-IncludeTechLog', action='store_true')
    parser.add_argument('-IncludeDumps', action='store_true')
    parser.add_argument('-ValidateScenarioOnly', action='store_true')
    args = ci_parse_args(parser)

    started_at = now_local()
    output_dir = args.OutputDir
    if not output_dir:
        output_dir = os.path.join(os.getcwd(), 'build', '1c-client-test-' + started_at.strftime('%Y%m%d-%H%M%S'))
    output_dir = os.path.abspath(output_dir)
    output_root = output_dir
    actions = []
    try:
        if args.ScenarioPath:
            if not os.path.isfile(args.ScenarioPath):
                raise ClientTestError('Scenario not found: %s' % args.ScenarioPath)
            with open(args.ScenarioPath, 'r', encoding='utf-8-sig') as f:
                text = f.read()
            scenario = ci_json(json.loads(text)) if text.strip() else None
            actions = test_scenario(scenario)
        elif args.ValidateScenarioOnly:
            raise ClientTestError('ValidateScenarioOnly requires ScenarioPath.')
    except Exception as e:
        print('[ERROR] Scenario validation failed: %s' % e, file=sys.stderr)
        sys.exit(1)
    if args.ValidateScenarioOnly:
        print('[OK] Scenario is valid (%d actions).' % len(actions))
        sys.exit(0)

    init_native()
    os.makedirs(output_dir, exist_ok=True)
    steps = []
    failures = []
    started_by_harness = False
    client_process = None
    ready_at = None
    current_stage = 'startup'

    try:
        if args.AttachProcessId > 0:
            client_process = get_process(args.AttachProcessId)
        else:
            if not args.InfoBasePath and (not args.InfoBaseServer or not args.InfoBaseRef):
                raise ClientTestError('Pass -InfoBasePath or -InfoBaseServer with -InfoBaseRef.')
            exe = resolve_v8_executable(args.V8Path, args.Client)
            arguments = ['ENTERPRISE']
            if args.InfoBasePath:
                arguments.append('/F"' + os.path.abspath(args.InfoBasePath) + '"')
            else:
                arguments.append('/S"' + args.InfoBaseServer + '\\' + args.InfoBaseRef + '"')
            # ПОА 2026: вхід Windows-автентифікацією (тестова база co-netapp2\v82_ut_testsecond)
            if args.WindowsAuth:
                arguments.append('/WA+')
            if args.UserName:
                arguments.append('/N"' + args.UserName + '"')
            if args.Password:
                arguments.append('/P"' + args.Password + '"')
            if args.URL:
                arguments.append('/URL"' + args.URL + '"')
            if args.Execute:
                arguments.append('/Execute"' + args.Execute + '"')
            if args.DisableStartupDialogs:
                arguments.append('/DisableStartupDialogs')
            popen = subprocess.Popen('"' + exe + '" ' + ' '.join(arguments),
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            client_process = ClientProcess(popen.pid, popen)
            started_by_harness = True

        init_uia()
        deadline = time.monotonic() + args.WaitReadySeconds
        main_window = None
        ready = False
        while True:
            time.sleep(0.5)
            if client_process.HasExited:
                raise ClientTestError('1C client exited before readiness (code %s).' % client_process.ExitCode)
            main_window = get_main_window_info(client_process.Id)
            ready = (main_window is not None and client_process.Responding and
                     not regex_match(main_window['Title'], 'Загрузка конфигурационной информации|Loading configuration information'))
            if ready or time.monotonic() >= deadline:
                break
        if not ready:
            raise ClientTestError('1C client did not become ready in %d seconds.' % args.WaitReadySeconds)

        ready_at = now_local()
        current_stage = 'scenario'
        print('[READY] PID %d: %s' % (client_process.Id, main_window['Title']))
        save_window_screenshot(main_window['Handle'], os.path.join(output_dir, 'initial.png'))

        pid = client_process.Id
        for index, action in enumerate(actions):
            type_raw = ps_str(get_optional_property(action, 'type', ''))
            type_ = in_ci(type_raw, SUPPORTED_ACTIONS) or type_raw
            label = action_label(action, index + 1, type_raw)
            timeout_seconds = ps_int(get_optional_property(action, 'timeoutSeconds', 0))
            step_start = time.monotonic()
            try:
                if type_ == 'wait':
                    time.sleep(ps_int(get_optional_property(action, 'milliseconds', 500)) / 1000.0)
                elif type_ == 'screenshot':
                    file = ps_str(get_optional_property(action, 'file', label + '.png'))
                    main_window = get_main_window_info(pid)
                    save_window_screenshot(main_window['Handle'] if main_window else 0, resolve_artifact_path(file))
                elif type_ == 'dumpUi':
                    save_ui_dump(resolve_artifact_path(ps_str(get_optional_property(action, 'file', label + '-ui.json'))))
                elif type_ in ('assertWindow', 'assertNoWindow'):
                    title = ps_str(get_optional_property(action, 'title', '.*'))
                    contains = ps_str(get_optional_property(action, 'containsElement', ''))

                    def window_condition():
                        count = len(find_matching_windows(pid, title, contains))
                        return count > 0 if type_ == 'assertWindow' else count == 0

                    if not wait_condition(window_condition, timeout_seconds):
                        if type_ == 'assertWindow':
                            raise ClientTestError("Expected window not found: title='%s', contains='%s'." % (title, contains))
                        raise ClientTestError("Unexpected window found: title='%s', contains='%s'." % (title, contains))
                elif type_ == 'dismissWindow':
                    title = ps_str(get_optional_property(action, 'title', '.*'))
                    contains = ps_str(get_optional_property(action, 'containsElement', ''))
                    button_name = ps_str(get_optional_property(action, 'buttonName', 'Закрыть'))
                    candidate_windows = find_matching_windows(pid, title, contains)
                    if not candidate_windows and timeout_seconds > 0:
                        wait_condition(lambda: len(find_matching_windows(pid, title, contains)) > 0, timeout_seconds)
                        candidate_windows = find_matching_windows(pid, title, contains)
                    modal_index = 0
                    for window in candidate_windows:
                        if not find_matching_windows(pid, title, contains):
                            break
                        modal_index += 1
                        save_window_screenshot(window['Handle'], os.path.join(
                            output_dir, 'modal-before-dismiss-%02d-%02d.png' % (index + 1, modal_index)))
                        button = next((e for e in get_ui_entries(window['Handle'])
                                       if e['Name'] and eq_ci(e['Name'], button_name)), None)
                        if button:
                            invoke_ui_action(button, window['Handle'], 'Click')
                        else:
                            native_send_escape(window['Handle'])
                        time.sleep(0.5)
                        if find_matching_windows(pid, title, contains):
                            native_send_escape(window['Handle'])
                            time.sleep(0.5)
                    dismissed = wait_condition(lambda: len(find_matching_windows(pid, title, contains)) == 0, timeout_seconds)
                    if not dismissed:
                        raise ClientTestError("Known window was not dismissed: title='%s', contains='%s'." % (title, contains))
                elif type_ == 'clickNearest':
                    anchor_name = ps_str(get_optional_property(action, 'anchorAutomationName', ''))
                    target_name = ps_str(get_optional_property(action, 'automationName', ''))
                    window_title = ps_str(get_optional_property(action, 'windowTitle', ''))
                    required_pattern = in_ci(get_optional_property(action, 'pattern', ''), ['Invoke', 'Toggle', 'SelectionItem']) or ''
                    nearest_target = wait_value(lambda: find_nearest_ui_entry(
                        pid, anchor_name, target_name, window_title, '', required_pattern), timeout_seconds)
                    skip = False
                    if not nearest_target:
                        anchor = find_ui_entry(pid, anchor_name, window_title)
                        if not anchor and bool(get_optional_property(action, 'optional', False)):
                            skip = True
                        elif not anchor:
                            raise ClientTestError("Anchor UI element not found: '%s'." % anchor_name)
                        else:
                            raise ClientTestError("No visible '%s' element was found near '%s'." % (target_name, anchor_name))
                    if not skip:
                        invoke_ui_action(nearest_target['Entry'], nearest_target['Window']['Handle'], 'Click')
                elif type_ in ('assertNearest', 'assertNoNearest'):
                    anchor_name = ps_str(get_optional_property(action, 'anchorAutomationName', ''))
                    window_title = ps_str(get_optional_property(action, 'windowTitle', ''))
                    target_name = ps_str(get_optional_property(action, 'automationName', ''))
                    control_type = ps_str(get_optional_property(action, 'controlType', ''))
                    required_pattern = in_ci(get_optional_property(action, 'pattern', ''), ['Invoke', 'Toggle', 'SelectionItem']) or ''
                    relation = ps_str(get_optional_property(action, 'relation', ''))
                    max_distance = ps_double(get_optional_property(action, 'maxDistance', 0))

                    def nearest_probe():
                        return find_nearest_ui_entry(pid, anchor_name, target_name, window_title,
                                                     control_type, required_pattern, relation, max_distance)

                    if type_ == 'assertNearest':
                        nearest_target = wait_value(nearest_probe, timeout_seconds)
                        if not nearest_target:
                            if not find_ui_entry(pid, anchor_name, window_title):
                                raise ClientTestError("Anchor UI element not found: '%s'." % anchor_name)
                            raise ClientTestError("Expected nearby UI element was not found near '%s'." % anchor_name)
                    else:
                        if not wait_value(lambda: find_ui_entry(pid, anchor_name, window_title), timeout_seconds):
                            raise ClientTestError("Anchor UI element not found: '%s'." % anchor_name)
                        if not wait_condition(lambda: nearest_probe() is None, timeout_seconds):
                            raise ClientTestError("Unexpected nearby UI element was found near '%s'." % anchor_name)
                elif type_ in ('assertElement', 'assertNoElement', 'assertToggle', 'toggle', 'invoke', 'select', 'clickElement'):
                    automation_name = ps_str(get_optional_property(action, 'automationName', ''))
                    window_title = ps_str(get_optional_property(action, 'windowTitle', ''))

                    def target_probe():
                        return find_ui_entry(pid, automation_name, window_title)

                    if type_ == 'assertNoElement':
                        if not wait_condition(lambda: target_probe() is None, timeout_seconds):
                            raise ClientTestError("Unexpected UI element found: '%s'." % automation_name)
                    else:
                        target = wait_value(target_probe, timeout_seconds)
                        if not target:
                            raise ClientTestError("UI element not found: '%s'." % automation_name)
                        if type_ in ('assertToggle', 'toggle'):
                            target = resolve_ui_target_for_pattern(target, 'Toggle')
                        if type_ == 'assertElement':
                            if bool(get_optional_property(action, 'visible', False)):
                                def visible_probe():
                                    current = find_ui_entry(pid, automation_name, window_title)
                                    return current is not None and not current['Entry']['IsOffscreen']
                                if not wait_condition(visible_probe, timeout_seconds):
                                    raise ClientTestError("UI element '%s' is offscreen." % automation_name)
                        elif type_ == 'assertToggle':
                            pattern = try_get_pattern(target['Entry']['Element'], TOGGLE_PATTERN_ID)
                            if pattern is None:
                                raise ClientTestError("'%s' has no TogglePattern." % automation_name)
                            desired = ps_str(get_optional_property(action, 'state', ''))
                            if desired:
                                def state_probe():
                                    current = find_ui_entry(pid, automation_name, window_title)
                                    if not current:
                                        return False
                                    current = resolve_ui_target_for_pattern(current, 'Toggle')
                                    current_pattern = try_get_pattern(current['Entry']['Element'], TOGGLE_PATTERN_ID)
                                    if current_pattern is None:
                                        return False
                                    return eq_ci(TOGGLE_STATE_NAMES.get(current_pattern.CurrentToggleState), desired)
                                if not wait_condition(state_probe, timeout_seconds):
                                    actual = TOGGLE_STATE_NAMES.get(pattern.CurrentToggleState, str(pattern.CurrentToggleState))
                                    raise ClientTestError("Toggle '%s' is '%s', expected '%s'." % (automation_name, actual, desired))
                        elif type_ == 'toggle':
                            invoke_ui_action(target['Entry'], target['Window']['Handle'], 'Toggle',
                                             ps_str(get_optional_property(action, 'state', '')))
                        elif type_ == 'invoke':
                            invoke_ui_action(target['Entry'], target['Window']['Handle'], 'Invoke')
                        elif type_ == 'select':
                            invoke_ui_action(target['Entry'], target['Window']['Handle'], 'Select')
                        else:
                            invoke_ui_action(target['Entry'], target['Window']['Handle'], 'Click')
                elif type_ == 'clickRelative':
                    title = ps_str(get_optional_property(action, 'windowTitle', ''))

                    def window_probe():
                        if title:
                            found = find_matching_windows(pid, title, '')
                            return found[0] if found else None
                        return get_main_window_info(pid)

                    window = wait_value(window_probe, timeout_seconds)
                    if not window:
                        raise ClientTestError("Window not found for relative click: '%s'." % title)
                    x = ps_double(get_optional_property(action, 'x', 0))
                    y = ps_double(get_optional_property(action, 'y', 0))
                    x = window['Left'] + window['Width'] * x if 0 <= x <= 1 else x + window['Left']
                    y = window['Top'] + window['Height'] * y if 0 <= y <= 1 else y + window['Top']
                    native_activate(window['Handle'])
                    native_click(int(round(x)), int(round(y)))
                elif type_ == 'sendKeys':
                    keys_title = ps_str(get_optional_property(action, 'windowTitle', ''))
                    if keys_title:
                        # typing into a dialog: never fall back to the main window
                        targets = find_matching_windows(pid, keys_title)
                        if not targets:
                            raise ClientTestError("sendKeys: window '%s' not found." % keys_title)
                        native_activate(targets[0]['Handle'])
                    else:
                        main_window = get_main_window_info(pid)
                        native_activate(main_window['Handle'] if main_window else 0)
                    send_keys_wait(ps_str(get_optional_property(action, 'keys', '')))
                else:
                    raise ClientTestError("Unknown scenario action: '%s'." % type_raw)
                if bool(get_optional_property(action, 'screenshotAfter', False)):
                    main_window = get_main_window_info(pid)
                    save_window_screenshot(main_window['Handle'] if main_window else 0, resolve_artifact_path(label + '.png'))
                steps.append({'Index': index + 1, 'Name': label, 'Type': type_raw, 'Status': 'passed',
                              'DurationMs': int(round((time.monotonic() - step_start) * 1000))})
                print('[PASS] %s' % label)
            except Exception as e:
                message = str(e)
                steps.append({'Index': index + 1, 'Name': label, 'Type': type_raw, 'Status': 'failed', 'Error': message,
                              'DurationMs': int(round((time.monotonic() - step_start) * 1000))})
                failures.append('%s: %s' % (label, message))
                print('[FAIL] %s: %s' % (label, message))
                main_window = get_main_window_info(pid)
                if main_window:
                    save_window_screenshot(main_window['Handle'], os.path.join(output_dir, 'failure-%02d.png' % (index + 1)))
                break

        current_stage = 'artifact-collection'
        unexpected = find_matching_windows(pid, '.*', 'К сожалению, возникла непредвиденная ситуация|unexpected situation')
        if unexpected:
            failures.append('The client contains an unexpected-situation dialog.')

        main_window = get_main_window_info(pid)
        if main_window:
            save_window_screenshot(main_window['Handle'], os.path.join(output_dir, 'final.png'))
        save_ui_dump(os.path.join(output_dir, 'ui-tree.json'))
        write_json_file(get_client_windows(pid), os.path.join(output_dir, 'windows.json'))

        current_stage = 'event-log'
        if args.IncludeEventLog and args.InfoBasePath and os.path.exists(os.path.join(args.InfoBasePath, '1Cv8Log')):
            if args.V8Path:
                resolved = resolve_v8_executable(args.V8Path, 'Thick')
            else:
                resolved = resolve_v8_executable('', 'Thick')
            ibcmd = os.path.join(os.path.dirname(resolved), 'ibcmd.exe')
            if os.path.exists(ibcmd):
                event_file = os.path.join(output_dir, 'eventlog.json')
                from_arg = '--from=' + started_at.strftime('%Y-%m-%dT%H:%M:%S')
                subprocess.run([ibcmd, 'eventlog', 'export', '--format=json', from_arg, '--out=' + event_file,
                                os.path.join(args.InfoBasePath, '1Cv8Log')],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
                if os.path.exists(event_file):
                    try:
                        with open(event_file, 'r', encoding='utf-8-sig') as f:
                            parsed = ci_json(json.load(f))
                        if isinstance(parsed, dict) and 'events' in parsed:
                            events = parsed['events']
                        elif isinstance(parsed, dict) and 'EventLog' in parsed:
                            events = parsed['EventLog']
                        else:
                            events = parsed
                        if not isinstance(events, list):
                            events = [events]
                        event_errors = [ev for ev in events if isinstance(ev, dict) and (
                            in_ci(ev.get('Level'), ['Error', 'Warning']) is not None or
                            regex_match(ps_str(ev.get('Comment')), 'ошиб|exception'))]
                        write_json_file(event_errors, os.path.join(output_dir, 'eventlog-errors.json'))
                    except Exception:
                        pass
        current_stage = 'complete'
    except Exception as e:
        failures.append(str(e))
        print('[ERROR] %s' % e)
    finally:
        ended_at = now_local()
        if client_process:
            if args.IncludeTechLog or args.IncludeDumps:
                try:
                    copy_client_diagnostics(client_process.Id, started_at, output_dir, args.IncludeTechLog, args.IncludeDumps)
                except Exception:
                    pass
            try:
                exited = client_process.HasExited
                snapshot = {'Id': client_process.Id, 'HasExited': exited}
                if exited:
                    snapshot.update({'Responding': None, 'MainWindowHandle': 0, 'MainWindowTitle': '',
                                     'TotalProcessorSeconds': None, 'WorkingSetBytes': None, 'PrivateMemoryBytes': None})
                else:
                    cpu = client_process.proc.cpu_times()
                    mem = client_process.proc.memory_info()
                    snapshot.update({
                        'Responding': client_process.Responding,
                        'MainWindowHandle': client_process.MainWindowHandle,
                        'MainWindowTitle': client_process.MainWindowTitle,
                        'TotalProcessorSeconds': round(cpu.user + cpu.system, 3),
                        'WorkingSetBytes': mem.rss,
                        'PrivateMemoryBytes': getattr(mem, 'private', getattr(mem, 'vms', None)),
                    })
                write_json_file(snapshot, os.path.join(output_dir, 'process.json'))
                if not client_process.HasExited:
                    diagnostic_windows = get_client_windows(client_process.Id)
                    if not os.path.exists(os.path.join(output_dir, 'windows.json')):
                        write_json_file(diagnostic_windows, os.path.join(output_dir, 'windows.json'))
                    if diagnostic_windows and not os.path.exists(os.path.join(output_dir, 'ui-tree.json')):
                        init_uia()
                        save_ui_dump(os.path.join(output_dir, 'ui-tree.json'))
                        diagnostic_window = sorted(diagnostic_windows, key=lambda w: w['Width'] * w['Height'], reverse=True)[0]
                        save_window_screenshot(diagnostic_window['Handle'], os.path.join(output_dir, 'diagnostic-window.png'))
            except Exception:
                pass
        result = {
            'Status': 'passed' if not failures else 'failed',
            'StartedAt': iso_o(started_at),
            'EndedAt': iso_o(ended_at),
            'DurationSeconds': round((ended_at - started_at).total_seconds(), 3),
            'StartupSeconds': round((ready_at - started_at).total_seconds(), 3) if ready_at else None,
            'FinalStage': current_stage,
            'ProcessId': client_process.Id if client_process else None,
            'StartedByHarness': started_by_harness,
            'Client': args.Client,
            'URLProvided': bool(args.URL),
            'Diagnostics': {
                'EventLog': bool(args.IncludeEventLog),
                'TechLog': bool(args.IncludeTechLog),
                'Dumps': bool(args.IncludeDumps),
            },
            'Steps': steps,
            'Failures': failures,
        }
        write_json_file(result, os.path.join(output_dir, 'result.json'))
        if started_by_harness and not args.KeepClient and client_process and not client_process.HasExited:
            client_process.kill()

    if failures:
        sys.exit(1)
    print('[OK] Runtime test passed. Artifacts: %s' % output_dir)


if __name__ == '__main__':
    main()
