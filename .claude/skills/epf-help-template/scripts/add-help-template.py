#!/usr/bin/env python3
# add-help-template.py — Python-порт add-help-template.ps1 (PS1 — мастер-версия).
#
# Прикрепляет справку к внешней обработке (EPF) или отчёту (ERF) через МАКЕТЫ.
#   Templates\<Prefix>_ru.xml + Templates\<Prefix>_ru\Ext\Template.txt (HTML-текст)
#   Templates\<Prefix>_uk.xml + Templates\<Prefix>_uk\Ext\Template.txt
#   Forms\<HelpFormName>.xml + Ext\Form.xml + Ext\Form\Module.bsl (Поле HTML-документа)
#   регистрация <Form> и <Template> в ChildObjects корневого XML
#   (необязательно) команда и кнопка в главной форме + обработчик в её модуле
#
# Справка хранится в самой обработке, внешних файлов и Ext\Help не требуется.
#
# Пример:
#   python add-help-template.py -ObjectXml "src\МояОбработка.xml" `
#       -RuHtml "help\ru.html" -UkHtml "help\uk.html" `
#       -MainFormXml "src\МояОбработка\Forms\Форма\Ext\Form.xml"

import argparse
import os
import re
import sys
import uuid


# Регистронезависимый ввод — паритет с PS1: в PowerShell имена параметров и [ValidateSet]
# регистр не различают, в argparse совпадение точное.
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


class ScriptError(Exception):
    pass


NS_HEADER = 'xmlns="http://v8.1c.ru/8.3/MDClasses" xmlns:app="http://v8.1c.ru/8.2/managed-application/core" xmlns:cfg="http://v8.1c.ru/8.1/data/enterprise/current-config" xmlns:cmi="http://v8.1c.ru/8.2/managed-application/cmi" xmlns:ent="http://v8.1c.ru/8.1/data/enterprise" xmlns:lf="http://v8.1c.ru/8.2/managed-application/logform" xmlns:style="http://v8.1c.ru/8.1/data/ui/style" xmlns:sys="http://v8.1c.ru/8.1/data/ui/fonts/system" xmlns:v8="http://v8.1c.ru/8.1/data/core" xmlns:v8ui="http://v8.1c.ru/8.1/data/ui" xmlns:web="http://v8.1c.ru/8.1/data/ui/colors/web" xmlns:win="http://v8.1c.ru/8.1/data/ui/colors/windows" xmlns:xen="http://v8.1c.ru/8.3/xcf/enums" xmlns:xpr="http://v8.1c.ru/8.3/xcf/predef" xmlns:xr="http://v8.1c.ru/8.3/xcf/readable" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="2.7"'
FORM_NS_HEADER = 'xmlns="http://v8.1c.ru/8.3/xcf/logform" xmlns:app="http://v8.1c.ru/8.2/managed-application/core" xmlns:cfg="http://v8.1c.ru/8.1/data/enterprise/current-config" xmlns:dcscor="http://v8.1c.ru/8.1/data-composition-system/core" xmlns:dcsset="http://v8.1c.ru/8.1/data-composition-system/settings" xmlns:ent="http://v8.1c.ru/8.1/data/enterprise" xmlns:lf="http://v8.1c.ru/8.2/managed-application/logform" xmlns:style="http://v8.1c.ru/8.1/data/ui/style" xmlns:sys="http://v8.1c.ru/8.1/data/ui/fonts/system" xmlns:v8="http://v8.1c.ru/8.1/data/core" xmlns:v8ui="http://v8.1c.ru/8.1/data/ui" xmlns:web="http://v8.1c.ru/8.1/data/ui/colors/web" xmlns:win="http://v8.1c.ru/8.1/data/ui/colors/windows" xmlns:xr="http://v8.1c.ru/8.3/xcf/readable" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="2.7"'

# Тексты-шаблоны — дословно here-string'и из add-help-template.ps1; подстановки $... —
# одним проходом в expand(), как интерполяция PowerShell.

CSS = '''<style type="text/css">
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 13px; color: #1a1a1a; margin: 10px 14px; }
h1 { font-size: 20px; color: #1b4f8a; margin: 2px 0 12px 0; }
p { margin: 6px 0; }
ul, ol { margin: 6px 0 6px 22px; padding: 0; }
li { margin: 3px 0; }
a { color: #1b4f8a; }
table.section { width: 100%; border-collapse: collapse; margin: 18px 0 8px 0; }
table.section td { background: #ffefd5; border: none; padding: 5px 8px; font-weight: bold; font-size: 14px; }
table.grid { width: 100%; border-collapse: collapse; margin: 6px 0; }
table.grid td { border: 1px solid #b9c6d6; padding: 4px 6px; vertical-align: top; }
</style>'''

TPL_TEMPLATE_XML = '''<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject $NsHeader>
	<Template uuid="$(New-Guid)">
		<Properties>
			<Name>$tplName</Name>
			<Synonym>
				<v8:item>
					<v8:lang>ru</v8:lang>
					<v8:content>$($t.Title) (текст HTML)</v8:content>
				</v8:item>
				<v8:item>
					<v8:lang>uk</v8:lang>
					<v8:content>$($t.Title) (текст HTML)</v8:content>
				</v8:item>
			</Synonym>
			<Comment/>
			<TemplateType>TextDocument</TemplateType>
		</Properties>
	</Template>
</MetaDataObject>'''

TPL_FORM_META = '''<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject $NsHeader>
	<Form uuid="$(New-Guid)">
		<Properties>
			<Name>$HelpFormName</Name>
			<Synonym>
				<v8:item>
					<v8:lang>ru</v8:lang>
					<v8:content>$CommandTitleRu</v8:content>
				</v8:item>
				<v8:item>
					<v8:lang>uk</v8:lang>
					<v8:content>$CommandTitleUk</v8:content>
				</v8:item>
			</Synonym>
			<Comment/>
			<FormType>Managed</FormType>
			<IncludeHelpInContents>false</IncludeHelpInContents>
			<UsePurposes>
				<v8:Value xsi:type="app:ApplicationUsePurpose">PlatformApplication</v8:Value>
				<v8:Value xsi:type="app:ApplicationUsePurpose">MobilePlatformApplication</v8:Value>
			</UsePurposes>
			<ExtendedPresentation/>
		</Properties>
	</Form>
</MetaDataObject>'''

TPL_FORM_TITLE = '''	<Title>
		<v8:item>
			<v8:lang>ru</v8:lang>
			<v8:content>$HelpFormTitleRu</v8:content>
		</v8:item>
		<v8:item>
			<v8:lang>uk</v8:lang>
			<v8:content>$HelpFormTitleUk</v8:content>
		</v8:item>
	</Title>'''

TPL_FORM_XML = '''<?xml version="1.0" encoding="UTF-8"?>
<Form $FormNsHeader>
$formTitleXml
	<AutoTitle>false</AutoTitle>
	<AutoFillCheck>false</AutoFillCheck>
	<Customizable>false</Customizable>
	<VerticalScroll>useIfNecessary</VerticalScroll>
	<AutoCommandBar name="ФормаКоманднаяПанель" id="-1">
		<Autofill>false</Autofill>
	</AutoCommandBar>
	<Events>
		<Event name="OnCreateAtServer">ПриСозданииНаСервере</Event>
	</Events>
	<ChildItems>
		<HTMLDocumentField name="ПолеHTMLДокумента" id="1">
			<DataPath>ТекстHTML</DataPath>
			<SkipOnInput>true</SkipOnInput>
			<TitleLocation>None</TitleLocation>
			<ContextMenu name="ПолеHTMLДокументаКонтекстноеМеню" id="2"/>
			<ExtendedTooltip name="ПолеHTMLДокументаExtendedTooltip" id="3"/>
		</HTMLDocumentField>
	</ChildItems>
	<Attributes>
		<Attribute name="Объект" id="5">
			<Title>
				<v8:item>
					<v8:lang>ru</v8:lang>
					<v8:content>Объект</v8:content>
				</v8:item>
				<v8:item>
					<v8:lang>uk</v8:lang>
					<v8:content>Об'єкт</v8:content>
				</v8:item>
			</Title>
			<Type>
				<v8:Type>cfg:$objectTypeName</v8:Type>
			</Type>
			<MainAttribute>true</MainAttribute>
		</Attribute>
		<Attribute name="ТекстHTML" id="4">
			<Title>
				<v8:item>
					<v8:lang>ru</v8:lang>
					<v8:content>Текст HTML</v8:content>
				</v8:item>
				<v8:item>
					<v8:lang>uk</v8:lang>
					<v8:content>Текст HTML</v8:content>
				</v8:item>
			</Title>
			<Type>
				<v8:Type>xs:string</v8:Type>
				<v8:StringQualifiers>
					<v8:Length>0</v8:Length>
					<v8:AllowedLength>Variable</v8:AllowedLength>
				</v8:StringQualifiers>
			</Type>
		</Attribute>
	</Attributes>
</Form>'''

TPL_FORM_MODULE = '''#Область ОбработчикиСобытийФормы

&НаСервере
Процедура ПриСозданииНаСервере(Отказ, СтандартнаяОбработка)
\t
	// Текст справки хранится в макетах самой обработки: $($TemplatePrefix)_ru и $($TemplatePrefix)_uk.
	// ПолучитьМакет() для внешней обработки доступен только в модуле объекта,
	// поэтому текст берётся через экспортную функцию объекта ТекстСправки().
	ОбъектОбработки = РеквизитФормыВЗначение("Объект");
	ТекстHTML = ОбъектОбработки.ТекстСправки(ТекущийЯзык().КодЯзыка);
\t
КонецПроцедуры

#КонецОбласти'''

TPL_OBJ_FUNC = '''
// Возвращает HTML-текст справки из макетов обработки ($($TemplatePrefix)_ru / $($TemplatePrefix)_uk).
//
// Макеты хранятся в самой обработке, поэтому справка доступна без внешних файлов
// и без встроенной справки платформы. Модуль объекта — единственное место, где
// доступен ПолучитьМакет() для внешней обработки; форма справки вызывает эту
// функцию через свой основной реквизит Объект.
//
// Параметры:
//   КодЯзыка - Строка - код языка сеанса: "ru" или "uk" (регистр не важен).
//
// Возвращаемое значение:
//   Строка - HTML-текст справки.
//
Функция ТекстСправки(КодЯзыка) Экспорт
\t
	ИмяМакета = "$($TemplatePrefix)_" + НРег(КодЯзыка);
\t
	Попытка
		Возврат ПолучитьМакет(ИмяМакета).ПолучитьТекст();
	Исключение
		Возврат ПолучитьМакет("$($TemplatePrefix)_ru").ПолучитьТекст();
	КонецПопытки;
\t
КонецФункции'''

TPL_COMMAND = '''		<Command name="$CommandName" id="$nextId">
			<Title>
				<v8:item>
					<v8:lang>ru</v8:lang>
					<v8:content>$CommandTitleRu</v8:content>
				</v8:item>
				<v8:item>
					<v8:lang>uk</v8:lang>
					<v8:content>$CommandTitleUk</v8:content>
				</v8:item>
			</Title>
			<Action>$handler</Action>
			<CurrentRowUse>DontUse</CurrentRowUse>
		</Command>'''

TPL_BUTTON = '''				<Button name="$ButtonName" id="$nextId">
					<Type>CommandBarButton</Type>
					<CommandName>Form.Command.$CommandName</CommandName>
					<ExtendedTooltip name="$($ButtonName)ExtendedTooltip" id="$($nextId + 1)"/>
				</Button>'''

TPL_REGION = '''#Область Справка

&НаКлиенте
Процедура $handler(Команда)

	// Справка хранится в макетах самой обработки (Справка_ru / Справка_uk)
	// и показывается в отдельном окне.
	ОткрытьФорму("$open");

КонецПроцедуры

#КонецОбласти'''


def expand(template, values):
    """Интерполяция here-string: подстановка всех $-токенов за один проход
    (подставленный текст повторно не разбирается — как в PowerShell)."""
    keys = sorted(values, key=len, reverse=True)
    rx = re.compile('|'.join(re.escape(k) for k in keys))
    return rx.sub(lambda m: values[m.group(0)], template)


_DOTNET_WS = set('\t\n\x0b\x0c\r \x85\xa0        '
                 '        　')


def dotnet_trim_end(s):
    """String.TrimEnd() .NET: набор пробельных символов Char.IsWhiteSpace."""
    j = len(s)
    while j > 0 and s[j - 1] in _DOTNET_WS:
        j -= 1
    return s[:j]


def is_null_or_whitespace(s):
    return s is None or all(c in _DOTNET_WS for c in s)


def new_guid():
    return str(uuid.uuid4())


def read_text_utf8(path):
    """[IO.File]::ReadAllText(path, UTF8): BOM снимается, битые байты -> U+FFFD."""
    with open(path, 'rb') as f:
        raw = f.read()
    if raw.startswith(b'\xef\xbb\xbf'):
        raw = raw[3:]
    return raw.decode('utf-8', errors='replace')


def save_text(path, text, bom=False):
    """Save-Text: создать каталог, переводы строк -> CRLF, UTF-8 с BOM или без."""
    d = os.path.dirname(path)
    if d and not os.path.exists(d):
        os.makedirs(d, exist_ok=True)
    text = re.sub(r'\r?\n', '\r\n', text)
    with open(path, 'w', encoding='utf-8-sig' if bom else 'utf-8', newline='') as f:
        f.write(text)


def convert_help_html(html_path, title):
    if not os.path.exists(html_path):
        raise ScriptError('Не найден файл справки: ' + html_path)
    html = read_text_utf8(html_path)
    # Тело документа берём из <body>; если это фрагмент без обёртки - используем весь текст.
    body_match = re.search(r'(?s)<body[^>]*>(.*)</body>', html)
    if body_match:
        body = body_match.group(1)
    else:
        body = html
    body = re.sub(re.escape('<table width="100%" bgcolor="#ffefd5">'),
                  lambda m: '<table class="section">', body, flags=re.IGNORECASE)
    body = re.sub(re.escape('<table border="1" cellpadding="4" cellspacing="0" width="100%">'),
                  lambda m: '<table class="grid">', body, flags=re.IGNORECASE)
    return ('<!DOCTYPE html>\r\n<html>\r\n<head>\r\n<meta charset="utf-8">\r\n<title>' + title
            + '</title>\r\n' + CSS + '</head>\r\n<body>' + body + '</body>\r\n</html>')


def run(args):
    object_xml = args.ObjectXml
    help_form_name = args.HelpFormName
    command_name = args.CommandName
    command_title_ru = args.CommandTitleRu
    command_title_uk = args.CommandTitleUk
    button_name = args.ButtonName
    help_form_title_ru = args.HelpFormTitleRu
    help_form_title_uk = args.HelpFormTitleUk
    template_prefix = args.TemplatePrefix
    main_form_xml = args.MainFormXml

    # ------------------------------------------------------------ разбор объекта

    object_text = read_text_utf8(object_xml)

    if re.search(r'<ExternalDataProcessor\s', object_text, re.IGNORECASE):
        kind = 'ВнешняяОбработка'
    elif re.search(r'<ExternalReport\s', object_text, re.IGNORECASE):
        kind = 'Отчет'
    else:
        raise ScriptError('Не удалось определить вид объекта (ожидался ExternalDataProcessor или ExternalReport): '
                          + object_xml)

    name_match = re.search(r'<Name>([^<]+)</Name>', object_text)
    if not name_match:
        raise ScriptError('В ' + object_xml + ' не найдено имя объекта')
    object_name = name_match.group(1)

    # В выгрузке внешней обработки/отчёта исходники лежат в подкаталоге с именем объекта:
    #   src\<Имя>.xml  +  src\<Имя>\Forms, src\<Имя>\Templates
    object_xml_full = os.path.abspath(object_xml)
    src_dir = os.path.join(os.path.dirname(object_xml_full), object_name)
    # Тип объекта нужен для основного реквизита формы справки: без него в модуле формы
    # внешней обработки недоступен ПолучитьМакет().
    if kind == 'ВнешняяОбработка':
        object_type_name = 'ExternalDataProcessorObject.' + object_name
    else:
        object_type_name = 'ExternalReportObject.' + object_name

    print('объект: ' + kind + '.' + object_name)
    print('каталог исходников: ' + src_dir)

    # ------------------------------------------------------------ макеты справки

    templates = [
        {'Code': 'ru', 'Html': args.RuHtml, 'Title': 'Справка'},
        {'Code': 'uk', 'Html': args.UkHtml, 'Title': 'Довідка'},
    ]

    template_names = []
    for t in templates:
        tpl_name = template_prefix + '_' + t['Code']
        template_names.append(tpl_name)

        xml = expand(TPL_TEMPLATE_XML, {
            '$NsHeader': NS_HEADER, '$(New-Guid)': new_guid(), '$tplName': tpl_name,
            '$($t.Title)': t['Title']})
        save_text(os.path.join(src_dir, 'Templates', tpl_name + '.xml'), xml)

        doc = convert_help_html(t['Html'], t['Title'])
        save_text(os.path.join(src_dir, 'Templates', tpl_name, 'Ext', 'Template.txt'), doc, True)
        print('макет: ' + tpl_name)

    # ------------------------------------------------------------ форма справки

    form_dir = os.path.join(src_dir, 'Forms', help_form_name)
    form_meta = expand(TPL_FORM_META, {
        '$NsHeader': NS_HEADER, '$(New-Guid)': new_guid(), '$HelpFormName': help_form_name,
        '$CommandTitleRu': command_title_ru, '$CommandTitleUk': command_title_uk})
    # Заголовок окна формы обязателен: без него платформа показывает пустое имя окна
    # (у формы справки нет синонима объекта, на который можно опереться).
    if is_null_or_whitespace(help_form_title_ru):
        help_form_title_ru = command_title_ru
    if is_null_or_whitespace(help_form_title_uk):
        help_form_title_uk = command_title_uk
    form_title_xml = expand(TPL_FORM_TITLE, {
        '$HelpFormTitleRu': help_form_title_ru, '$HelpFormTitleUk': help_form_title_uk})
    form_xml = expand(TPL_FORM_XML, {
        '$FormNsHeader': FORM_NS_HEADER, '$formTitleXml': form_title_xml,
        '$objectTypeName': object_type_name})

    form_module = expand(TPL_FORM_MODULE, {'$($TemplatePrefix)': template_prefix})

    # ------------------------------------------------------------ модуль объекта

    # ПолучитьМакет() во внешней обработке доступен только в модуле объекта,
    # поэтому там появляется экспортная функция, а форма справки вызывает её.
    object_module_path = os.path.join(src_dir, 'Ext', 'ObjectModule.bsl')
    object_module_text = ''
    if os.path.exists(object_module_path):
        object_module_text = read_text_utf8(object_module_path)
    if not re.search(r'Функция\s+ТекстСправки', object_module_text, re.IGNORECASE):
        nl_obj = '\r\n' if '\r\n' in object_module_text else '\n'
        obj_func = expand(TPL_OBJ_FUNC, {'$($TemplatePrefix)': template_prefix}).replace('\n', nl_obj)
        object_module_text = dotnet_trim_end(object_module_text) + nl_obj + obj_func + nl_obj
        save_text(object_module_path, object_module_text, True)
        print('функция ТекстСправки добавлена в модуль объекта')

    # Форму и её модули не перезаписываем без -Force: в них могут быть ручные правки.
    form_meta_path = os.path.join(src_dir, 'Forms', help_form_name + '.xml')
    form_xml_path = os.path.join(form_dir, 'Ext', 'Form.xml')
    form_module_path = os.path.join(form_dir, 'Ext', 'Form', 'Module.bsl')
    write_form = args.Force or not (os.path.exists(form_meta_path) and os.path.exists(form_xml_path)
                                    and os.path.exists(form_module_path))

    if write_form:
        save_text(form_meta_path, form_meta)
        save_text(form_xml_path, form_xml)
        save_text(form_module_path, form_module, True)
        print('форма справки создана: ' + help_form_name)
    else:
        print('форма справки уже есть, оставлена как есть: ' + help_form_name
              + ' (перезаписать - с ключом -Force)')

    # ------------------------------------------------------------ ChildObjects

    # Блок ChildObjects собирается заново: сначала формы, затем макеты, затем прочие
    # записи (реквизиты, табличные части, команды). Операция идемпотентна.
    # Исправление относительно PS1: пустой <ChildObjects/> раскрывается, иначе появлялся второй блок.
    object_text = re.sub(r'<ChildObjects\s*/>', '<ChildObjects>\r\n\t\t</ChildObjects>', object_text)
    if not re.search(r'<ChildObjects>', object_text, re.IGNORECASE):
        object_text = re.sub(r'</Properties>',
                             lambda m: '</Properties>\r\n\t\t<ChildObjects>\r\n\t\t</ChildObjects>',
                             object_text, flags=re.IGNORECASE)

    co_match = re.search(r'(?s)<ChildObjects>(.*?)</ChildObjects>', object_text)
    if not co_match:
        raise ScriptError('В ' + object_xml + ' не найден блок ChildObjects')

    co_inner = co_match.group(1)
    existing_forms = [m.group(1) for m in re.finditer(r'<Form>([^<]+)</Form>', co_inner)]
    existing_templates = [m.group(1) for m in re.finditer(r'<Template>([^<]+)</Template>', co_inner)]
    other_entries = [ln for ln in re.split(r'\r?\n', co_inner)
                     if ln.strip() != '' and not re.search('<Form>', ln, re.IGNORECASE)
                     and not re.search('<Template>', ln, re.IGNORECASE)]

    # Select-Object -Unique: первое вхождение, сравнение с учётом регистра
    co_lines = []
    for f in dict.fromkeys(existing_forms + [help_form_name]):
        co_lines.append('\t\t\t<Form>' + f + '</Form>')
    for tp in dict.fromkeys(existing_templates + template_names):
        co_lines.append('\t\t\t<Template>' + tp + '</Template>')
    co_lines += other_entries

    new_inner = '\r\n' + '\r\n'.join(co_lines) + '\r\n\t\t'
    object_text = (object_text[:co_match.start()] + '<ChildObjects>' + new_inner + '</ChildObjects>'
                   + object_text[co_match.end():])
    save_text(object_xml_full, object_text)
    print('зарегистрировано в ChildObjects: ' + str(len(co_lines)) + ' записей')

    # ------------------------------------------------------------ команда и кнопка

    if main_form_xml:
        if not os.path.exists(main_form_xml):
            raise ScriptError('Не найден Form.xml главной формы: ' + main_form_xml)
        form_text = read_text_utf8(main_form_xml)
        handler = 'Команда' + command_name

        # Свободные идентификаторы: в форме они уникальны для элементов, реквизитов и команд.
        ids = [int(m.group(1)) for m in re.finditer(r'id="(\d+)"', form_text)]
        next_id = 1
        if ids:
            next_id = max(ids) + 1

        # 1. Команда.
        if not re.search('<Command name="' + re.escape(command_name) + '"', form_text, re.IGNORECASE):
            command = expand(TPL_COMMAND, {
                '$CommandName': command_name, '$nextId': str(next_id),
                '$CommandTitleRu': command_title_ru, '$CommandTitleUk': command_title_uk,
                '$handler': handler})
            if re.search('</Commands>', form_text, re.IGNORECASE):
                form_text = re.sub('</Commands>', lambda m: command + '\r\n\t</Commands>',
                                   form_text, flags=re.IGNORECASE)
            elif re.search('</Attributes>', form_text, re.IGNORECASE):
                form_text = re.sub('</Attributes>',
                                   lambda m: '</Attributes>\r\n\t<Commands>\r\n' + command + '\r\n\t</Commands>',
                                   form_text, flags=re.IGNORECASE)
            else:
                raise ScriptError('Не удалось добавить команду: в Form.xml нет ни </Commands>, ни </Attributes>')
            next_id = next_id + 1

        # 2. Кнопка: если кнопка уже есть — меняем команду, иначе добавляем в первую командную панель.
        if re.search('<Button name="' + re.escape(button_name) + '"', form_text, re.IGNORECASE):
            form_text = re.sub(
                '(?s)(<Button name="' + re.escape(button_name) + '".*?<CommandName>)[^<]*(</CommandName>)',
                lambda m: m.group(1) + 'Form.Command.' + command_name + m.group(2),
                form_text)
        else:
            button = expand(TPL_BUTTON, {
                '$ButtonName': button_name, '$nextId': str(next_id), '$CommandName': command_name,
                '$($ButtonName)': button_name, '$($nextId + 1)': str(next_id + 1)})
            bar_match = re.search(r'(?s)<CommandBar name="[^"]+" id="-?\d+">.*?</CommandBar>', form_text)
            if not bar_match:
                raise ScriptError('Не найдена командная панель формы для кнопки справки')
            bar = bar_match.group(0)
            if '</ChildItems>' in bar:
                cut = bar.rfind('</ChildItems>')
                # Исправление относительно PS1: там +12 при длине '</ChildItems>' 13 давало '</ChildItems>>'
                new_bar = bar[:cut] + button + '\r\n\t\t\t</ChildItems>' + bar[cut + len('</ChildItems>'):]
            else:
                cut = bar.rfind('</CommandBar>')
                new_bar = bar[:cut] + '\t\t\t<ChildItems>\r\n' + button + '\r\n\t\t\t</ChildItems>\r\n\t\t' + bar[cut:]
            form_text = form_text[:bar_match.start()] + new_bar + form_text[bar_match.end():]
        save_text(main_form_xml, form_text)

        # 3. Обработчик в модуле формы.
        # Модуль формы лежит в Forms\<Форма>\Ext\Form\Module.bsl (рядом с Form.xml в подкаталоге Form).
        main_form_dir = os.path.dirname(os.path.dirname(main_form_xml))
        module_path = os.path.join(main_form_dir, 'Ext', 'Form', 'Module.bsl')
        module_text = ''
        if os.path.exists(module_path):
            module_text = read_text_utf8(module_path)
        if not re.search('Процедура\\s+' + re.escape(handler) + '\\s*\\(', module_text, re.IGNORECASE):
            open_name = kind + '.' + object_name + '.Форма.' + help_form_name
            nl = '\r\n' if '\r\n' in module_text else '\n'
            region = expand(TPL_REGION, {'$handler': handler, '$open': open_name}).replace('\n', nl)
            module_text = dotnet_trim_end(module_text) + nl + nl + region + nl
            save_text(module_path, module_text, True)
        print('команда ' + command_name + ' и кнопка ' + button_name + ' добавлены в главную форму')

    print('готово')


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(
        description='Справка внешней обработки/отчёта в макетах (Справка_ru / Справка_uk)',
        allow_abbrev=False)
    parser.add_argument('-ObjectXml', dest='ObjectXml', required=True)
    parser.add_argument('-RuHtml', dest='RuHtml', required=True)
    parser.add_argument('-UkHtml', dest='UkHtml', required=True)
    parser.add_argument('-HelpFormName', dest='HelpFormName', default='ФормаСправки')
    parser.add_argument('-CommandName', dest='CommandName', default='Справка')
    parser.add_argument('-CommandTitleRu', dest='CommandTitleRu', default='Справка')
    parser.add_argument('-CommandTitleUk', dest='CommandTitleUk', default='Довідка')
    parser.add_argument('-ButtonName', dest='ButtonName', default='КнопкаСправка')
    parser.add_argument('-HelpFormTitleRu', dest='HelpFormTitleRu', default='')
    parser.add_argument('-HelpFormTitleUk', dest='HelpFormTitleUk', default='')
    parser.add_argument('-TemplatePrefix', dest='TemplatePrefix', default='Справка')
    parser.add_argument('-MainFormXml', dest='MainFormXml', default=None)
    parser.add_argument('-Force', dest='Force', action='store_true')
    args = ci_parse_args(parser)
    try:
        run(args)
    except (ScriptError, OSError) as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
