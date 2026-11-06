r"""Распаковка Синтакс-Помощника 8.3 (.hbk) в HTML.

Файлы платформы: <bin>\shcntx_ru.hbk (контекст, 37 МБ), shquery_ru.hbk (язык
запросов), shlang_ru.hbk (язык), shclang_ru.hbk (константы/перечисления).

.hbk — это тот же контейнер 1С, что у .cf/.epf (сигнатура FF FF FF 7F), внутри 7
элементов:
  Book              — UTF-8 JSON: идентификатор книги и контексты (CONF_*)
  FileStorage       — ZIP с HTML-страницами (objects/, tables/)
  IndexMainData     — короткий бинарный индекс
  IndexPackBlock / PackBlock / PackLookup / MainData — служебные блоки

Использование:
    python extract-hbk.py                       # shcntx_ru.hbk по умолчанию
    python extract-hbk.py --hbk <путь> --out <каталог>
    python build-index.py                       # index.json из tmp/hbk-html

Результат: <out>/objects/**/*.html, <out>/tables/*.html (23 619 страниц).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import zipfile

from v8unpack.container import Container

HERE = os.path.dirname(os.path.abspath(__file__))


def default_hbk() -> str:
    """Спершу копія в проєкті (hbk/shcntx_ru.hbk), далі інсталяція 8.3.13 (x86 або x64)."""
    import glob
    local = os.path.join(HERE, "hbk", "shcntx_ru.hbk")
    if os.path.exists(local):
        return local
    for pattern in (r"C:\Program Files (x86)\1cv8\8.3.13.*\bin\shcntx_ru.hbk",
                    r"C:\Program Files\1cv8\8.3.13.*\bin\shcntx_ru.hbk"):
        found = sorted(glob.glob(pattern))
        if found:
            return found[-1]
    return local


DEFAULT_HBK = default_hbk()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Распаковать Синтакс-Помощник 8.3 (.hbk) в HTML")
    parser.add_argument("--hbk", default=DEFAULT_HBK)
    parser.add_argument("--out", default=os.path.join("tmp", "hbk-html"))
    parser.add_argument("--raw", default=os.path.join("tmp", "hbk-raw"))
    args = parser.parse_args(argv)

    if not os.path.exists(args.hbk):
        raise SystemExit(f"нет файла: {args.hbk}")

    for folder in (args.raw, args.out):
        if os.path.exists(folder):
            shutil.rmtree(folder)
        os.makedirs(folder, exist_ok=True)

    with open(args.hbk, "rb") as handle:
        container = Container()
        container.read(handle)
        names = []
        for name, file_obj in container.files.items():
            data = b"".join(file_obj.data)
            with open(os.path.join(args.raw, name), "wb") as out:
                out.write(data)
            names.append((name, len(data)))
    print("элементы контейнера:", names)

    book = os.path.join(args.raw, "Book")
    if os.path.exists(book):
        info = open(book, encoding="utf-8-sig", errors="replace").read()
        print("Book:", info[:120].replace("\n", " "))

    storage = os.path.join(args.raw, "FileStorage")
    if not os.path.exists(storage):
        raise SystemExit("в контейнере нет FileStorage — это не Синтакс-Помощник")

    with zipfile.ZipFile(storage) as archive:
        archive.extractall(args.out)
        print("страниц извлечено:", len(archive.namelist()))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
