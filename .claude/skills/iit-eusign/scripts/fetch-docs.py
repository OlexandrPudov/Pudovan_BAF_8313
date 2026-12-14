#!/usr/bin/env python3
"""Завантаження документації ІІТ (EUSignCP) і грубий розбір .doc у текст.

Параметри (стиль проєкту): -Files <ім'я.doc ...> -OutDir <тека>
За замовчанням: три основні документи -> tmp\\iit-docs у корені проєкту.
Нічого із завантажених файлів не запускається; лише читається як байти.
"""
import os
import re
import sys
import urllib.request

BASE = "https://iit.com.ua/download/productfiles/"
DEFAULT = ["EUSignMSWindowsD.doc", "EUSignMSWCPPAppendixA.doc", "EUSignCSAppendixG.doc"]


def root():
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        if os.path.exists(os.path.join(d, "AGENTS.md")):
            return d
        d = os.path.dirname(d)
    return os.getcwd()


def extract(path):
    b = open(path, "rb").read()
    out = []
    for m in re.finditer(rb"[\x20-\x7e\r\n\t\xc0-\xff]{6,}", b):
        out.append(m.group().decode("cp1251", "replace"))
    for m in re.finditer(rb"(?:[\x20-\x7e\r\n\t][\x00]|[\x00-\xff][\x04]){6,}", b):
        out.append(m.group().decode("utf-16le", "replace"))
    text = "\n".join(out).replace("\r", "\n")
    with open(os.path.splitext(path)[0] + ".txt", "w", encoding="utf-8") as f:
        f.write(text)
    return len(text)


def main(argv):
    files, outdir = [], os.path.join(root(), "tmp", "iit-docs")
    i = 0
    while i < len(argv):
        if argv[i].lower() == "-files":
            i += 1
            while i < len(argv) and not argv[i].startswith("-"):
                files.append(argv[i])
                i += 1
            continue
        if argv[i].lower() == "-outdir" and i + 1 < len(argv):
            outdir = argv[i + 1]
            i += 2
            continue
        i += 1
    files = files or DEFAULT
    os.makedirs(outdir, exist_ok=True)
    for name in files:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            print("пропущено (недопустиме ім'я):", name)
            continue
        dst = os.path.join(outdir, name)
        with urllib.request.urlopen(BASE + name, timeout=120) as r, open(dst, "wb") as f:
            f.write(r.read())
        size = os.path.getsize(dst)
        txt = extract(dst) if name.lower().endswith(".doc") else 0
        print(f"{name}: {size // 1024} КБ, текст {txt} символів -> {outdir}")


if __name__ == "__main__":
    main(sys.argv[1:])
