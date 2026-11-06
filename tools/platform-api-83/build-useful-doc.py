"""Выжимка «что полезно проекту» из индекса Синтакс-Помощника 8.3."""

import io
import json
import os

INDEX = os.path.join("tools", "platform-api-83", "index.json")
OUT = os.path.join("docs", "platform-83-useful.md")

TOPICS = [
    ("Запросы и СКД", [
        "Запрос", "РезультатЗапроса", "ВыборкаИзРезультатаЗапроса", "ПостроительЗапроса",
        "СхемаЗапроса", "СхемаКомпоновкиДанных", "КомпоновщикНастроекКомпоновкиДанных",
        "ВнешниеИсточникиДанных", "КомпоновщикМакетаКомпоновкиДанных",
    ]),
    ("HTTP-сервисы и веб", [
        "HTTPСервис", "HTTPСервисОтвет", "HTTPЗапрос", "HTTPОтвет", "HTTPСоединение",
        "HTTPСервисЗапрос", "WebСервис", "WSСсылка", "WSОпределения",
    ]),
    ("Расширения конфигурации", [
        "РасширениеКонфигурации", "РасширениеКонфигурацииМенеджер", "РаботаСРасширениямиКонфигурации",
        "РежимСовместимости", "ИспользованиеРасширенийКонфигурации",
    ]),
    ("JSON, сериализация, XDTO", [
        "ЧтениеJSON", "ЗаписьJSON", "ПрочитатьJSON", "ЗаписатьJSON", "XMLСтрока", "XMLЗначение",
        "СериализаторXDTO", "ФабрикаXDTO", "ЧтениеXML", "ЗаписьXML",
    ]),
    ("Файлы и двоичные данные", [
        "ДвоичныеДанные", "ТекстовыйДокумент", "ЧтениеТекста", "ЗаписьТекста", "ЧтениеДанных",
        "ЗаписьДанных", "Файл", "КаталогВременныхФайлов", "НайтиФайлы", "КопироватьФайл",
        "ПереместитьФайл", "УдалитьФайлы", "СоздатьКаталог", "Картинка", "Поток",
    ]),
    ("Метаданные и объекты конфигурации", [
        "Метаданные", "ОбъектМетаданных", "СправочникМенеджер", "ДокументМенеджер",
        "ПланСчетовМенеджер", "РегистрСведенийМенеджер", "РегистрНакопленияМенеджер",
        "СправочникОбъект", "ДокументОбъект", "РегистрСведенийНаборЗаписей",
    ]),
    ("Формы", [
        "УправляемаяФорма", "ФормаКлиентскогоПриложения", "РасширениеУправляемойФормы",
        "ЭлементыФормы", "ДанныеФормыСтруктура", "ОткрытьФорму", "ОписаниеОповещения",
    ]),
    ("Табличный документ и печать", [
        "ТабличныйДокумент", "ОбластьЯчеекТабличногоДокумента", "Макет", "ТабличныйДокументТаблицы",
        "ПечатьДокументов", "НастройкиПечати",
    ]),
    ("Строки, коллекции, сравнение", [
        "СтрШаблон", "СтрРазделить", "СтрСоединить", "СтрНайти", "СтрЗаменить", "СтрНачинаетсяС",
        "Структура", "Соответствие", "Массив", "ТаблицаЗначений", "ДеревоЗначений",
        "ФиксированнаяСтруктура", "ФиксированныйМассив", "КлючИЗначение",
    ]),
    ("Транзакции, блокировки, обмен данными", [
        "НачатьТранзакцию", "ЗаблокироватьДанныеДляРедактирования", "БлокировкаДанных",
        "ОбменДанными", "ПланыОбмена", "УстановитьМонопольныйРежим", "ЗафиксироватьТранзакцию",
    ]),
    ("COM, внешние компоненты, приложения", [
        "COMОбъект", "ПодключитьВнешнююКомпоненту", "НачатьРаботуСВнешнимиКомпонентами",
        "SafeMode", "ЗапуститьПриложение", "ЗапуститьСистему", "ComОбъект",
    ]),
    ("Контекст выполнения и роли", [
        "ПравоДоступа", "РольДоступна", "УстановитьПривилегированныйРежим", "ИмяПользователяИБ",
        "ТекущийПользователь", "ПользователиИнформационнойБазы",
    ]),
]

rows = json.load(io.open(INDEX, encoding="utf-8"))
by_name = {}
for row in rows:
    by_name.setdefault(row["name"].lower(), []).append(row)
for row in rows:
    if row["en"]:
        by_name.setdefault(row["en"].lower(), []).append(row)


def clean_parent(row):
    return (row.get("parent_title") or row.get("parent") or "").lower()


constructors = {}
for row in rows:
    if row["kind"] == "ctors" and clean_parent(row):
        constructors.setdefault(clean_parent(row), []).append(row)


def ctor_syntax(row):
    for ctor in constructors.get(clean_parent(row), []):
        if ctor["syntax"] and "По умолчанию" not in ctor["name"]:
            return ctor["syntax"]
    for ctor in constructors.get(clean_parent(row), []):
        if ctor["syntax"]:
            return ctor["syntax"]
    return ""


def best(name):
    candidates = by_name.get(name.lower())
    if not candidates:
        return None
    order = {"methods": 0, "object": 1, "ctors": 2, "properties": 3, "events": 4}
    candidates = sorted(candidates, key=lambda row: (order.get(row["kind"], 9), len(row["syntax"])))
    return candidates[0]


def short(text, limit=180):
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


out = [
    "# Платформа 8.3: что полезно проекту",
    "",
    "Выжимка из Синтакс-Помощника 8.3.13 (файл `shcntx_ru.hbk`).",
    "Полный офлайн-поиск — `python tools\\platform-api-83\\platform83.py`",
    "(`search`, `show`, `syntax`, `check`, `members`).",
    "",
]

found_total = 0
for topic, names in TOPICS:
    lines = [f"## {topic}", "", "| Объект/метод | Синтаксис | Доступность |", "|---|---|---|"]
    for name in names:
        row = best(name)
        if not row:
            lines.append(f"| {name} | — (нет в индексе) | |")
            continue
        found_total += 1
        availability = short(row["availability"], 80) or "—"
        ctor = ctor_syntax(row) if row["kind"] == "object" else ""
        syntax = " ".join((row["syntax"] or ctor or "—").split())
        syntax = syntax.replace(" Методическая информация", "")
        syntax = syntax.replace("|", "\\|")[:200]
        lines.append(f"| **{row['name']}** ({row['kind']}) | `{syntax}` | {availability} |")
    lines.append("")
    out.extend(lines)

out.append("## Где что искать")
out.append("")
out.append("```powershell")
out.append("python tools\\platform-api-83\\platform83.py stats")
out.append("python tools\\platform-api-83\\platform83.py search запрос --kind methods")
out.append("python tools\\platform-api-83\\platform83.py show ЗаписатьJSON")
out.append("python tools\\platform-api-83\\platform83.py syntax СтрШаблон")
out.append("python tools\\platform-api-83\\platform83.py check МетодКоторогоНет")
out.append("python tools\\platform-api-83\\platform83.py members ТаблицаЗначений")
out.append("```")
out.append("")

io.open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(out))
print("записано:", OUT)
print("найдено записей:", found_total)
