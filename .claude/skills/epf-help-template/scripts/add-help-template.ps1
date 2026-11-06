param(
	[Parameter(Mandatory = $true)][string]$ObjectXml,
	[Parameter(Mandatory = $true)][string]$RuHtml,
	[Parameter(Mandatory = $true)][string]$UkHtml,
	[string]$HelpFormName = 'ФормаСправки',
	[string]$CommandName = 'Справка',
	[string]$CommandTitleRu = 'Справка',
	[string]$CommandTitleUk = 'Довідка',
	[string]$ButtonName = 'КнопкаСправка',
	[string]$HelpFormTitleRu = '',
	[string]$HelpFormTitleUk = '',
	[string]$TemplatePrefix = 'Справка',
	[string]$MainFormXml,
	[switch]$Force
)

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
#   .\add-help-template.ps1 -ObjectXml "src\МояОбработка.xml" `
#       -RuHtml "help\ru.html" -UkHtml "help\uk.html" `
#       -MainFormXml "src\МояОбработка\Forms\Форма\Ext\Form.xml"

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$NsHeader = 'xmlns="http://v8.1c.ru/8.3/MDClasses" xmlns:app="http://v8.1c.ru/8.2/managed-application/core" xmlns:cfg="http://v8.1c.ru/8.1/data/enterprise/current-config" xmlns:cmi="http://v8.1c.ru/8.2/managed-application/cmi" xmlns:ent="http://v8.1c.ru/8.1/data/enterprise" xmlns:lf="http://v8.1c.ru/8.2/managed-application/logform" xmlns:style="http://v8.1c.ru/8.1/data/ui/style" xmlns:sys="http://v8.1c.ru/8.1/data/ui/fonts/system" xmlns:v8="http://v8.1c.ru/8.1/data/core" xmlns:v8ui="http://v8.1c.ru/8.1/data/ui" xmlns:web="http://v8.1c.ru/8.1/data/ui/colors/web" xmlns:win="http://v8.1c.ru/8.1/data/ui/colors/windows" xmlns:xen="http://v8.1c.ru/8.3/xcf/enums" xmlns:xpr="http://v8.1c.ru/8.3/xcf/predef" xmlns:xr="http://v8.1c.ru/8.3/xcf/readable" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="2.7"'
$FormNsHeader = 'xmlns="http://v8.1c.ru/8.3/xcf/logform" xmlns:app="http://v8.1c.ru/8.2/managed-application/core" xmlns:cfg="http://v8.1c.ru/8.1/data/enterprise/current-config" xmlns:dcscor="http://v8.1c.ru/8.1/data-composition-system/core" xmlns:dcsset="http://v8.1c.ru/8.1/data-composition-system/settings" xmlns:ent="http://v8.1c.ru/8.1/data/enterprise" xmlns:lf="http://v8.1c.ru/8.2/managed-application/logform" xmlns:style="http://v8.1c.ru/8.1/data/ui/style" xmlns:sys="http://v8.1c.ru/8.1/data/ui/fonts/system" xmlns:v8="http://v8.1c.ru/8.1/data/core" xmlns:v8ui="http://v8.1c.ru/8.1/data/ui" xmlns:web="http://v8.1c.ru/8.1/data/ui/colors/web" xmlns:win="http://v8.1c.ru/8.1/data/ui/colors/windows" xmlns:xr="http://v8.1c.ru/8.3/xcf/readable" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="2.7"'

$Utf8Bom = New-Object Text.UTF8Encoding($true)
$Utf8NoBom = New-Object Text.UTF8Encoding($false)

function New-Guid { [guid]::NewGuid().ToString() }

function Save-Text([string]$Path, [string]$Text, [bool]$Bom = $false) {
	$dir = Split-Path -Parent $Path
	if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
	$Text = $Text -replace "`r?`n", "`r`n"
	if ($Bom) { [IO.File]::WriteAllText($Path, $Text, $Utf8Bom) }
	else { [IO.File]::WriteAllText($Path, $Text, $Utf8NoBom) }
}

# ---------------------------------------------------------------- HTML -> макет

$Css = @'
<style type="text/css">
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
</style>
'@

function Convert-HelpHtml([string]$HtmlPath, [string]$Title) {
	if (-not (Test-Path $HtmlPath)) { throw "Не найден файл справки: $HtmlPath" }
	$html = [IO.File]::ReadAllText($HtmlPath, [Text.Encoding]::UTF8)
	# Тело документа берём из <body>; если это фрагмент без обёртки - используем весь текст.
	$bodyMatch = [regex]::Match($html, '(?s)<body[^>]*>(.*)</body>')
	if ($bodyMatch.Success) { $body = $bodyMatch.Groups[1].Value } else { $body = $html }
	$body = $body -replace '<table width="100%" bgcolor="#ffefd5">', '<table class="section">'
	$body = $body -replace '<table border="1" cellpadding="4" cellspacing="0" width="100%">', '<table class="grid">'
	return "<!DOCTYPE html>`r`n<html>`r`n<head>`r`n<meta charset=""utf-8"">`r`n<title>$Title</title>`r`n$Css</head>`r`n<body>$body</body>`r`n</html>"
}

# ---------------------------------------------------------------- разбор объекта

$objectText = [IO.File]::ReadAllText($ObjectXml, [Text.Encoding]::UTF8)

if ($objectText -match '<ExternalDataProcessor\s') { $kind = 'ВнешняяОбработка' }
elseif ($objectText -match '<ExternalReport\s') { $kind = 'Отчет' }
else { throw "Не удалось определить вид объекта (ожидался ExternalDataProcessor или ExternalReport): $ObjectXml" }

$nameMatch = [regex]::Match($objectText, '<Name>([^<]+)</Name>')
if (-not $nameMatch.Success) { throw "В $ObjectXml не найдено имя объекта" }
$objectName = $nameMatch.Groups[1].Value

# В выгрузке внешней обработки/отчёта исходники лежат в подкаталоге с именем объекта:
#   src\<Имя>.xml  +  src\<Имя>\Forms, src\<Имя>\Templates
$srcDir = Join-Path (Split-Path -Parent (Resolve-Path $ObjectXml).Path) $objectName
# Тип объекта нужен для основного реквизита формы справки: без него в модуле формы
# внешней обработки недоступен ПолучитьМакет().
if ($kind -eq 'ВнешняяОбработка') { $objectTypeName = 'ExternalDataProcessorObject.' + $objectName }
else { $objectTypeName = 'ExternalReportObject.' + $objectName }

"объект: $kind.$objectName"
"каталог исходников: $srcDir"

# ---------------------------------------------------------------- макеты справки

$templates = @(
	@{ Code = 'ru'; Html = $RuHtml; Title = 'Справка' },
	@{ Code = 'uk'; Html = $UkHtml; Title = 'Довідка' }
)

$templateNames = @()
foreach ($t in $templates) {
	$tplName = $TemplatePrefix + '_' + $t.Code
	$templateNames += $tplName

	$xml = @"
<?xml version="1.0" encoding="UTF-8"?>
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
</MetaDataObject>
"@
	Save-Text (Join-Path $srcDir ('Templates\' + $tplName + '.xml')) $xml

	$doc = Convert-HelpHtml $t.Html $t.Title
	Save-Text (Join-Path $srcDir ('Templates\' + $tplName + '\Ext\Template.txt')) $doc $true
	"макет: $tplName"
}

# ---------------------------------------------------------------- форма справки

$formDir = Join-Path $srcDir ('Forms\' + $HelpFormName)
$formMeta = @"
<?xml version="1.0" encoding="UTF-8"?>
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
</MetaDataObject>
"@
# Заголовок окна формы обязателен: без него платформа показывает пустое имя окна
# (у формы справки нет синонима объекта, на который можно опереться).
if ([string]::IsNullOrWhiteSpace($HelpFormTitleRu)) { $HelpFormTitleRu = $CommandTitleRu }
if ([string]::IsNullOrWhiteSpace($HelpFormTitleUk)) { $HelpFormTitleUk = $CommandTitleUk }
$formTitleXml = @"
	<Title>
		<v8:item>
			<v8:lang>ru</v8:lang>
			<v8:content>$HelpFormTitleRu</v8:content>
		</v8:item>
		<v8:item>
			<v8:lang>uk</v8:lang>
			<v8:content>$HelpFormTitleUk</v8:content>
		</v8:item>
	</Title>
"@
$formXml = @"
<?xml version="1.0" encoding="UTF-8"?>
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
</Form>
"@

$formModule = @"
#Область ОбработчикиСобытийФормы

&НаСервере
Процедура ПриСозданииНаСервере(Отказ, СтандартнаяОбработка)
	
	// Текст справки хранится в макетах самой обработки: $($TemplatePrefix)_ru и $($TemplatePrefix)_uk.
	// ПолучитьМакет() для внешней обработки доступен только в модуле объекта,
	// поэтому текст берётся через экспортную функцию объекта ТекстСправки().
	ОбъектОбработки = РеквизитФормыВЗначение("Объект");
	ТекстHTML = ОбъектОбработки.ТекстСправки(ТекущийЯзык().КодЯзыка);
	
КонецПроцедуры

#КонецОбласти
"@
# ---------------------------------------------------------------- модуль объекта

# ПолучитьМакет() во внешней обработке доступен только в модуле объекта,
# поэтому там появляется экспортная функция, а форма справки вызывает её.
$objectModulePath = Join-Path $srcDir 'Ext\ObjectModule.bsl'
$objectModuleText = ''
if (Test-Path $objectModulePath) { $objectModuleText = [IO.File]::ReadAllText($objectModulePath, [Text.Encoding]::UTF8) }
if ($objectModuleText -notmatch 'Функция\s+ТекстСправки') {
	$nlObj = if ($objectModuleText.Contains("`r`n")) { "`r`n" } else { "`n" }
	$objFunc = @"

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
	
	ИмяМакета = "$($TemplatePrefix)_" + НРег(КодЯзыка);
	
	Попытка
		Возврат ПолучитьМакет(ИмяМакета).ПолучитьТекст();
	Исключение
		Возврат ПолучитьМакет("$($TemplatePrefix)_ru").ПолучитьТекст();
	КонецПопытки;
	
КонецФункции
"@ -replace "`r`n", $nlObj
	$objectModuleText = $objectModuleText.TrimEnd() + $nlObj + $objFunc + $nlObj
	Save-Text $objectModulePath $objectModuleText $true
	"функция ТекстСправки добавлена в модуль объекта"
}

# Форму и её модули не перезаписываем без -Force: в них могут быть ручные правки.
$formMetaPath = Join-Path $srcDir ('Forms\' + $HelpFormName + '.xml')
$formXmlPath = Join-Path $formDir 'Ext\Form.xml'
$formModulePath = Join-Path $formDir 'Ext\Form\Module.bsl'
$writeForm = $Force -or -not ((Test-Path $formMetaPath) -and (Test-Path $formXmlPath) -and (Test-Path $formModulePath))

if ($writeForm) {
	Save-Text $formMetaPath $formMeta
	Save-Text $formXmlPath $formXml
	Save-Text $formModulePath $formModule $true
	"форма справки создана: $HelpFormName"
} else {
	"форма справки уже есть, оставлена как есть: $HelpFormName (перезаписать - с ключом -Force)"
}

# ---------------------------------------------------------------- ChildObjects

# Блок ChildObjects собирается заново: сначала формы, затем макеты, затем прочие
# записи (реквизиты, табличные части, команды). Операция идемпотентна.
if ($objectText -notmatch '<ChildObjects>') {
	$objectText = $objectText -replace '</Properties>', ("</Properties>`r`n`t`t<ChildObjects>`r`n`t`t</ChildObjects>")
}

$coMatch = [regex]::Match($objectText, '(?s)<ChildObjects>(.*?)</ChildObjects>')
if (-not $coMatch.Success) { throw "В $ObjectXml не найден блок ChildObjects" }

$coInner = $coMatch.Groups[1].Value
$existingForms = @([regex]::Matches($coInner, '<Form>([^<]+)</Form>') | ForEach-Object { $_.Groups[1].Value })
$existingTemplates = @([regex]::Matches($coInner, '<Template>([^<]+)</Template>') | ForEach-Object { $_.Groups[1].Value })
$otherEntries = @(($coInner -split "`r?`n") | Where-Object {
	$_.Trim() -ne '' -and $_ -notmatch '<Form>' -and $_ -notmatch '<Template>'
})

$coLines = @()
foreach ($f in (@($existingForms) + $HelpFormName | Select-Object -Unique)) { $coLines += "`t`t`t<Form>$f</Form>" }
foreach ($tp in (@($existingTemplates) + $templateNames | Select-Object -Unique)) { $coLines += "`t`t`t<Template>$tp</Template>" }
$coLines += $otherEntries

$newInner = "`r`n" + ($coLines -join "`r`n") + "`r`n`t`t"
$objectText = $objectText.Substring(0, $coMatch.Index) + '<ChildObjects>' + $newInner + '</ChildObjects>' + $objectText.Substring($coMatch.Index + $coMatch.Length)
Save-Text (Resolve-Path $ObjectXml).Path $objectText
"зарегистрировано в ChildObjects: $($coLines.Count) записей"
# ---------------------------------------------------------------- команда и кнопка

if ($MainFormXml) {
	if (-not (Test-Path $MainFormXml)) { throw "Не найден Form.xml главной формы: $MainFormXml" }
	$formText = [IO.File]::ReadAllText($MainFormXml, [Text.Encoding]::UTF8)
	$handler = 'Команда' + $CommandName

	# Свободные идентификаторы: в форме они уникальны для элементов, реквизитов и команд.
	$ids = [regex]::Matches($formText, 'id="(\d+)"') | ForEach-Object { [int]$_.Groups[1].Value }
	$nextId = 1
	if ($ids.Count -gt 0) { $nextId = ($ids | Measure-Object -Maximum).Maximum + 1 }

	# 1. Команда.
	if ($formText -notmatch ('<Command name="' + [regex]::Escape($CommandName) + '"')) {
		$command = @"
		<Command name="$CommandName" id="$nextId">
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
		</Command>
"@
		if ($formText -match '</Commands>') {
			$formText = $formText -replace '</Commands>', ($command + "`r`n`t</Commands>")
		} elseif ($formText -match '</Attributes>') {
			$formText = $formText -replace '</Attributes>', ("</Attributes>`r`n`t<Commands>`r`n" + $command + "`r`n`t</Commands>")
		} else {
			throw 'Не удалось добавить команду: в Form.xml нет ни </Commands>, ни </Attributes>'
		}
		$nextId = $nextId + 1
	}

	# 2. Кнопка: если кнопка уже есть — меняем команду, иначе добавляем в первую командную панель.
	if ($formText -match ('<Button name="' + [regex]::Escape($ButtonName) + '"')) {
		$formText = [regex]::Replace($formText,
			'(?s)(<Button name="' + [regex]::Escape($ButtonName) + '".*?<CommandName>)[^<]*(</CommandName>)',
			'${1}Form.Command.' + $CommandName + '${2}')
	} else {
		$button = @"
				<Button name="$ButtonName" id="$nextId">
					<Type>CommandBarButton</Type>
					<CommandName>Form.Command.$CommandName</CommandName>
					<ExtendedTooltip name="$($ButtonName)ExtendedTooltip" id="$($nextId + 1)"/>
				</Button>
"@
		$barMatch = [regex]::Match($formText, '(?s)<CommandBar name="[^"]+" id="-?\d+">.*?</CommandBar>')
		if (-not $barMatch.Success) { throw 'Не найдена командная панель формы для кнопки справки' }
		$bar = $barMatch.Value
		if ($bar.Contains('</ChildItems>')) {
			$cut = $bar.LastIndexOf('</ChildItems>')
			$newBar = $bar.Substring(0, $cut) + $button + "`r`n`t`t`t</ChildItems>" + $bar.Substring($cut + 12)
		} else {
			$cut = $bar.LastIndexOf('</CommandBar>')
			$newBar = $bar.Substring(0, $cut) + "`t`t`t<ChildItems>`r`n" + $button + "`r`n`t`t`t</ChildItems>`r`n`t`t" + $bar.Substring($cut)
		}
		$formText = $formText.Substring(0, $barMatch.Index) + $newBar + $formText.Substring($barMatch.Index + $barMatch.Length)
	}
	Save-Text $MainFormXml $formText

	# 3. Обработчик в модуле формы.
	# Модуль формы лежит в Forms\<Форма>\Ext\Form\Module.bsl (рядом с Form.xml в подкаталоге Form).
	$formDir = Split-Path -Parent (Split-Path -Parent $MainFormXml)
	$modulePath = Join-Path $formDir 'Ext\Form\Module.bsl'
	$moduleText = ''
	if (Test-Path $modulePath) { $moduleText = [IO.File]::ReadAllText($modulePath, [Text.Encoding]::UTF8) }
	if ($moduleText -notmatch ('Процедура\s+' + [regex]::Escape($handler) + '\s*\(')) {
		$open = $kind + '.' + $objectName + '.Форма.' + $HelpFormName
		$nl = if ($moduleText.Contains("`r`n")) { "`r`n" } else { "`n" }
		$region = @"
#Область Справка

&НаКлиенте
Процедура $handler(Команда)

	// Справка хранится в макетах самой обработки (Справка_ru / Справка_uk)
	// и показывается в отдельном окне.
	ОткрытьФорму("$open");

КонецПроцедуры

#КонецОбласти
"@ -replace "`r`n", $nl
		$moduleText = $moduleText.TrimEnd() + $nl + $nl + $region + $nl
		Save-Text $modulePath $moduleText $true
	}
	"команда $CommandName и кнопка $ButtonName добавлены в главную форму"
}

"готово"
