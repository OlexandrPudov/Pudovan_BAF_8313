"""Збирає вихідні тексти РеестрЗаказовСКД: схему СКД з zapros.txt і форму звіту.

Запуск: python erf/РеестрЗаказовСКД/skd/gen.py   (потім epf-build.py)
"""
import json, os, re, subprocess, sys

R = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(R, 'erf', 'РеестрЗаказовСКД', 'src')
NAME = 'РеестрЗаказовСКД'
OBJ = os.path.join(SRC, NAME)
T_RU, T_UK = 'Реестр заказов (СКД)', 'Реєстр замовлень (СКД)'


def rd(*p):
    return open(os.path.join(*p), encoding='utf-8-sig').read().replace('\r\n', '\n')


def wr(text, *p):
    path = os.path.join(*p)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(b'\xef\xbb\xbf' + text.replace('\n', '\r\n').encode('utf-8'))


# Поля документа (ім'я | ru | uk); порядок і видимість колонок — нижче, у COLS
DOC = '''Ссылка|Ссылка|Посилання
ПометкаУдаления|Пометка удаления|Позначка вилучення
Номер|Номер|Номер
Дата|Дата|Дата
Проведен|Проведен|Проведений
Автор|Автор|Автор
АвторасчетНДС|Авторасчет НДС|Авторозрахунок ПДВ
АдресДоставки|Адрес доставки|Адреса доставки
БанковскийСчет|Банковский счет|Банківський рахунок
БанковскийСчетГрузоотправителя|Банковский счет грузоотправителя|Банківський рахунок вантажовідправника
БанковскийСчетГрузополучателя|Банковский счет грузополучателя|Банківський рахунок вантажоодержувача
БанковскийСчетКонтрагента|Банковский счет контрагента|Банківський рахунок контрагента
Валюта|Валюта|Валюта
ВидСписанияБрака|Вид списания брака|Вид списання браку
ВидТранспорта|Вид транспорта|Вид транспорту
ГрафикОплаты|График оплаты|Графік оплати
Грузоотправитель|Грузоотправитель|Вантажовідправник
Грузополучатель|Грузополучатель|Вантажоодержувач
ГруппаФинансовогоУчета|Группа финансового учета|Група фінансового обліку
ДатаОтгрузки|Дата отгрузки|Дата відвантаження
ДатаПоДаннымКлиента|Дата по данным клиента|Дата за даними клієнта
ДатаСогласования|Дата согласования|Дата погодження
ДетализацияБрака|Детализация брака|Деталізація браку
Договор|Договор|Договір
ДокументОснование|Документ основание|Документ-підстава
ДополнительнаяИнформация|Информация для печати|Інформація для друку
ЖелаемаяДатаОтгрузки|Планируемая дата доставки|Планова дата доставки
КартаЛояльности|Карта лояльности|Картка лояльності
Касса|Касса|Каса
Комментарий|Комментарий|Коментар
Контрагент|Контрагент|Контрагент
МаксимальноеКоличествоВЗаказе|Максимальное количество в заказе|Максимальна кількість у замовленні
МаксимальныйКодСтроки|Максимальный код строки|Максимальний код рядка
МаркетинговоеМероприятие|Маркетинговое мероприятие|Маркетинговий захід
МаршрутТорговогоПредставителя|Маршрут торгового представителя|Маршрут торгового представника
Менеджер|Менеджер|Менеджер
НазначениеПродукции|Назначение продукции|Призначення продукції
НалогообложениеНДС|Налогообложение|Оподаткування
НеОтгружатьЧастями|Отгружать одной датой|Відвантажувати однією датою
НомерПоДаннымКлиента|Номер по данным клиента|Номер за даними клієнта
Организация|Организация|Організація
Партнер|Клиент|Клієнт
Подразделение|Подразделение|Підрозділ
Приоритет|Приоритет|Пріоритет
Сделка|Сделка|Угода
СкидкиРассчитаны|Скидки рассчитаны|Знижки розраховано
Склад|Склад|Склад
Согласован|Согласован|Погоджено
Соглашение|Соглашение|Угода з клієнтом
Статус|Статус|Статус
СтоимостьПоддонов|Стоимость поддонов|Вартість піддонів
СтоимостьСтикера|Стоимость стикера|Вартість стікера
СуммаАвансаДоОбеспечения|Сумма аванса до обеспечения|Сума авансу до забезпечення
СуммаДокумента|Сумма документа|Сума документа
СуммаПредоплатыДоОтгрузки|Сумма предоплаты до отгрузки|Сума передоплати до відвантаження
ТипПродажи|Тип продажи|Тип продажу
ТорговаяТочка|Торговая точка|Торгова точка
ТранспортныеРасходы|Транспортные расходы|Транспортні витрати
ФлВесПоддонов|Фл вес поддонов|Прапорець ваги піддонів
ФормаОплаты|Форма оплаты|Форма оплати
ХозяйственнаяОперация|Операция|Операція
ЦенаВключаетНДС|Цена включает НДС|Ціна включає ПДВ
ЯзыкНаименования|Язык наименования|Мова найменування'''
CALC = '''АдресТорговойТочки|Адрес торговой точки|Адреса торгової точки
МаршрутныйЛист|Маршрутный лист|Маршрутний лист
МаршрутныйЛистПроведен|Маршрутный лист проведен|Маршрутний лист проведено
МаршрутныйЛистСтатус|Маршрутный лист статус|Маршрутний лист статус
ДатаОтгрузкиМЛ|Дата отгрузки МЛ|Дата відвантаження МЛ
ДеньОтгрузки|День отгрузки|День відвантаження
ОтветственныйЗаГруз|Ответственный за груз|Відповідальний за вантаж
Накладная|Накладная|Накладна
ВидДоставки|Вид доставки|Вид доставки
ВесБрутто|Вес брутто|Вага брутто
СтоимостьПеревозкиСНДС|Стоимость перевозки с НДС|Вартість перевезення з ПДВ'''
doc = [l.split('|') for l in DOC.split('\n')]
calc = [l.split('|') for l in CALC.split('\n')]

# Видимі колонки — ті самі й у тому самому порядку, що в списку звіту РеестрЗаказов
STD = {'Date': 'Дата', 'Number': 'Номер', 'Ref': 'Ссылка', 'DeletionMark': 'ПометкаУдаления', 'Posted': 'Проведен', 'DefaultPicture': None}
form = rd(R, 'erf', 'РеестрЗаказов', 'src', 'РеестрЗаказов', 'Forms', 'ФормаОтчета', 'Ext', 'Form.xml')
COLS = []
for m in re.finditer(r'<(LabelField|CheckBoxField) name="Заказы\w+" id="\d+">(.*?)</\1>', form, re.S):
    f = re.search(r'<DataPath>Заказы\.(\w+)</DataPath>', m.group(2)).group(1)
    if '<Visible>false</Visible>' not in m.group(2) and STD.get(f, f):
        COLS.append(STD.get(f, f))
known = {x[0] for x in doc + calc}
assert not set(COLS) - known, set(COLS) - known

DATES = {'ДатаОтгрузки', 'ДатаОтгрузкиМЛ', 'ДатаПоДаннымКлиента', 'ДатаСогласования'}
MONEY = {'СуммаДокумента', 'СтоимостьПеревозкиСНДС'}
WIDTH = {'Комментарий': 30, 'ДополнительнаяИнформация': 30, 'АдресДоставки': 30, 'АдресТорговойТочки': 30, 'Номер': 13, 'Валюта': 8,
         'ДеньОтгрузки': 10, 'Дата': 18, 'ВесБрутто': 14}


def ml(ru, uk):
    return {'ru': ru, 'uk': uk}


fields = []
for n, ru, uk in doc + calc:
    a = {}
    if n in DATES: a['Формат'] = ml('ДФ=dd.MM.yyyy', 'ДФ=dd.MM.yyyy')
    if n in MONEY: a['Формат'] = ml('ЧДЦ=2', 'ЧДЦ=2')
    if n == 'ВесБрутто': a['Формат'] = ml('ЧДЦ=3', 'ЧДЦ=3')
    w = WIDTH.get(n, 12 if n in DATES else 15 if n in MONEY else 22)
    a['МинимальнаяШирина'] = a['МаксимальнаяШирина'] = str(w)
    if n in ('ДополнительнаяИнформация', 'Комментарий'): a['МаксимальнаяВысота'] = '60'  # у пунктах; довгий текст розтягував рядок на пів екрана
    fields.append({'field': n, 'title': ml(ru, uk), 'appearance': a})

definition = {
    'dataSets': [{'name': 'НаборДанныхЗаказы', 'query': '@zapros.gen.txt', 'fields': fields}],
    # Ресурсів немає навмисно: поля-ресурси СКД виводить у кінці таблиці й порушує порядок колонок
    'parameters': [
        {'name': 'Период', 'title': ml('Период', 'Період'), 'type': 'StandardPeriod', 'value': 'Last7Days', 'autoDates': True},
        {'name': 'ОтборЗаказов', 'title': ml('Отбор заказов', 'Відбір замовлень'), 'type': 'decimal(1,0)', 'value': 0, 'use': 'Always',
         # denyIncompleteValues не ставити: 0 («Все заказы») платформа вважає незаповненим і не формує звіт
         'availableAsField': False, 'availableValues': [
            {'value': 0, 'presentation': ml('Все заказы', 'Усі замовлення')},
            {'value': 1, 'presentation': ml('Заказы, не включенные в маршрутный лист', 'Замовлення, не включені до маршрутного листа')},
            {'value': 2, 'presentation': ml('Заказы, содержащиеся в маршрутных листах', 'Замовлення, що містяться в маршрутних листах')}]},
    ],
    'settingsVariants': [{
        'name': 'Основной', 'title': ml(T_RU, T_UK),
        'settings': {
            'selection': COLS,
            'filter': ['Организация = _ @off @user @quickAccess'],
            'order': ['Дата', 'Номер'],
            'dataParameters': ['Период = Last7Days @user @quickAccess', 'ОтборЗаказов = 0 @user @quickAccess'],
            'conditionalAppearance': [
                {'filter': ['МаршрутныйЛист filled'], 'appearance': {'ЦветТекста': 'web:Green'},
                 'presentation': ml('Имеется маршрутный лист', 'Є маршрутний лист')},
                {'filter': ['МаршрутныйЛистСтатус = Перечисление.СтатусыЗаказовКлиентов.Закрыт'], 'appearance': {'ЦветФона': 'web:LightGray'},
                 'presentation': ml('Маршрутный лист закрыт', 'Маршрутний лист закрито')}],
            'outputParameters': {'Заголовок': ml('Реестр заказов', 'Реєстр замовлень')},
            'structure': 'details'}}],
}
q = rd(HERE, 'zapros.txt').replace('%ПОЛЯ%', '\n'.join('\tДокументЗаказКлиента.%s КАК %s,' % (d[0], d[0]) for d in doc))
gen = os.path.join(R, 'tmp', 'skd_gen')
os.makedirs(gen, exist_ok=True)
open(os.path.join(gen, 'zapros.gen.txt'), 'w', encoding='utf-8').write(q)
open(os.path.join(gen, 'skd.json'), 'w', encoding='utf-8').write(json.dumps(definition, ensure_ascii=False, indent=1))

SKD = 'ОсновнаяСхемаКомпоновкиДанных'
out = os.path.join(OBJ, 'Templates', SKD, 'Ext', 'Template.xml')
os.makedirs(os.path.dirname(out), exist_ok=True)
subprocess.run([sys.executable, os.path.join(R, '.claude/skills/skd-compile/scripts/skd-compile.py'),
                '-DefinitionFile', os.path.join(gen, 'skd.json'), '-OutputPath', out], check=True)

# Сталі ідентифікатори: інакше після перезбирання збережені налаштування користувачів губляться
x = rd(out)
ids = iter('3e6b8e0c-5b0d-4a0b-9c55-1f0a7f5b2c1%d' % k for k in range(3))
x = re.sub(r'(<dcsset:userSettingID>)[^<]+', lambda m: m.group(1) + next(ids), x)
assert next(ids, None) is None
for ru, uk in (('Начало периода', 'Початок періоду'), ('Конец периода', 'Кінець періоду')):
    a = f'<v8:content>{ru}</v8:content>\n\t\t\t</v8:item>\n'
    assert x.count(a) == 1
    x = x.replace(a, a + f'\t\t\t<v8:item>\n\t\t\t\t<v8:lang>uk</v8:lang>\n\t\t\t\t<v8:content>{uk}</v8:content>\n\t\t\t</v8:item>\n')
wr(x, out)

# --- метадані
HEAD = re.match(r'.*?<MetaDataObject[^>]*>\n', rd(R, 'erf', 'РеестрЗаказов', 'src', 'РеестрЗаказов.xml'), re.S).group(0)


def syn(ru, uk, ind):
    t = '\t' * ind
    return '\n'.join(f'{t}<v8:item>\n{t}\t<v8:lang>{l}</v8:lang>\n{t}\t<v8:content>{c}</v8:content>\n{t}</v8:item>' for l, c in (('ru', ru), ('uk', uk)))


wr(f'''{HEAD}	<ExternalReport uuid="3e6b8e0c-5b0d-4a0b-9c55-1f0a7f5b2c01">
		<InternalInfo>
			<xr:ContainedObject>
				<xr:ClassId>e41aff26-25cf-4bb6-b6c1-3f478a75f374</xr:ClassId>
				<xr:ObjectId>3e6b8e0c-5b0d-4a0b-9c55-1f0a7f5b2c02</xr:ObjectId>
			</xr:ContainedObject>
			<xr:GeneratedType name="ExternalReportObject.{NAME}" category="Object">
				<xr:TypeId>3e6b8e0c-5b0d-4a0b-9c55-1f0a7f5b2c03</xr:TypeId>
				<xr:ValueId>3e6b8e0c-5b0d-4a0b-9c55-1f0a7f5b2c04</xr:ValueId>
			</xr:GeneratedType>
		</InternalInfo>
		<Properties>
			<Name>{NAME}</Name>
			<Synonym>
{syn(T_RU, T_UK, 4)}
			</Synonym>
			<Comment/>
			<DefaultForm>ExternalReport.{NAME}.Form.ФормаОтчета</DefaultForm>
			<AuxiliaryForm/>
			<MainDataCompositionSchema>ExternalReport.{NAME}.Template.{SKD}</MainDataCompositionSchema>
			<DefaultSettingsForm/>
			<AuxiliarySettingsForm/>
			<DefaultVariantForm/>
			<VariantsStorage/>
			<SettingsStorage/>
		</Properties>
		<ChildObjects>
			<Form>ФормаОтчета</Form>
			<Template>{SKD}</Template>
		</ChildObjects>
	</ExternalReport>
</MetaDataObject>
''', SRC, NAME + '.xml')
wr(f'''{HEAD}	<Template uuid="3e6b8e0c-5b0d-4a0b-9c55-1f0a7f5b2c05">
		<Properties>
			<Name>{SKD}</Name>
			<Synonym>
{syn('Основная схема компоновки данных', 'Основна схема компонування даних', 4)}
			</Synonym>
			<Comment/>
			<TemplateType>DataCompositionSchema</TemplateType>
		</Properties>
	</Template>
</MetaDataObject>
''', OBJ, 'Templates', SKD + '.xml')
fm = rd(R, 'erf', 'РеестрЗаказов', 'src', 'РеестрЗаказов', 'Forms', 'ФормаОтчета.xml')
fm = re.sub(r'<Form uuid="[^"]+"', '<Form uuid="3e6b8e0c-5b0d-4a0b-9c55-1f0a7f5b2c06"', fm)
fm = re.sub(r'<Synonym>.*?</Synonym>', lambda _: '<Synonym>\n' + syn('Форма отчета', 'Форма звіту', 4) + '\n\t\t\t</Synonym>', fm, flags=re.S)
wr(fm, OBJ, 'Forms', 'ФормаОтчета.xml')

# --- форма: типова форма звіту СКД конфігурації
f = rd(R, 'src', 'ut', 'Reports', 'АнализЦенПоставщиков', 'Forms', 'ФормаОтчета', 'Ext', 'Form.xml')
f = f.replace('cfg:ReportObject.АнализЦенПоставщиков', 'cfg:ExternalReportObject.' + NAME)
f = f.replace('\t<CommandBarLocation>None</CommandBarLocation>\n', '\t<Title>\n' + syn(T_RU, T_UK, 2) + '\n\t</Title>\n\t<AutoTitle>false</AutoTitle>\n\t<CommandBarLocation>None</CommandBarLocation>\n', 1)
f = f.replace('<ReportResult>Результат</ReportResult>\n', '<ReportResult>Результат</ReportResult>\n\t<DetailsData>ДанныеРасшифровки</DetailsData>\n')
f = f.replace('\t</AutoCommandBar>\n\t<ChildItems>', '\t</AutoCommandBar>\n\t<Events>\n\t\t<Event name="OnLoadVariantAtServer">ПриЗагрузкеВариантаНаСервере</Event>\n\t</Events>\n\t<ChildItems>', 1)
for ru, uk in (('Вариант отчета', 'Варіант звіту'), ('Результат', 'Результат')):
    a = f'<v8:content>{ru}</v8:content>\n\t\t\t\t</v8:item>\n'
    assert f.count(a) == 1
    f = f.replace(a, a + f'\t\t\t\t<v8:item>\n\t\t\t\t\t<v8:lang>uk</v8:lang>\n\t\t\t\t\t<v8:content>{uk}</v8:content>\n\t\t\t\t</v8:item>\n')
assert f.count('OnLoadVariantAtServer') == 1 and f.count('<DetailsData>') == 1 and f.count('<AutoTitle>') == 1
wr(f, OBJ, 'Forms', 'ФормаОтчета', 'Ext', 'Form.xml')
wr(rd(HERE, 'Module.bsl'), OBJ, 'Forms', 'ФормаОтчета', 'Ext', 'Form', 'Module.bsl')
print('колонок:', len(COLS), 'полів:', len(fields))
