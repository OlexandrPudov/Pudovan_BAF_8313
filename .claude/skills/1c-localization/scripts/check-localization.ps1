<#
check-localization.ps1 — проверка обязательных правил локализации 1С-проекта.

Правила:
  1. Любой многоязычный блок XML (Title / Синоним / подсказка — любые группы <v8:item>)
     обязан содержать обе локали: ru и uk.
  2. Любой текст для пользователя в модулях обязан быть обёрнут в НСтр(...) и содержать
     обе локали: ru и uk.
  3. У каждой формы заполнен заголовок окна: свой <Title> (ru+uk) либо
     АвтоЗаголовок = Истина при непустом синониме объекта. АвтоЗаголовок = Ложь
     без своего <Title> — ошибка (окно остаётся без имени).
  4. Кириллические литералы вне НСтр — либо машинные значения (ключи, имена типов и
     метаданных, тексты запросов, значения перечислений), либо нарушение правила 2.
     Машинные значения перечислены в exceptions.txt; всё остальное выводится на проверку.

Запуск:
  .\check-localization.ps1                       # проверить <проект>\work\*\src
  .\check-localization.ps1 -Path "C:\путь\src"   # конкретный каталог или файл
  .\check-localization.ps1 -Strict               # код возврата 1 и при предупреждениях

Код возврата: 0 — нарушений правил 1-2 нет, 1 — есть ошибки (или предупреждения при -Strict).
#>
param(
	[string[]]$Path,
	[switch]$Strict,
	[switch]$All
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

# <проект>\.claude\skills\1c-localization\scripts\check-localization.ps1
$scriptsDir  = $PSScriptRoot
$skillDir    = Split-Path $scriptsDir -Parent
$skillsDir   = Split-Path $skillDir -Parent
$opencodeDir = Split-Path $skillsDir -Parent
$projectRoot = Split-Path $opencodeDir -Parent
$exceptionsPath = Join-Path $skillDir 'exceptions.txt'

if (-not $Path -or $Path.Count -eq 0) {
	# по умолчанию — исходники внешних обработок/отчётов: <проект>\work\*\src
	$srcRoots = @(Get-ChildItem -LiteralPath (Join-Path $projectRoot 'work') -Directory -ErrorAction SilentlyContinue |
		ForEach-Object { Join-Path $_.FullName 'src' } | Where-Object { Test-Path -LiteralPath $_ })
	if ($srcRoots.Count -gt 0) { $Path = $srcRoots } else { $Path = @($projectRoot) }
}
Write-Host ("область проверки: " + ($Path -join '; '))
$exclude = '\\(backup|build|logs|vendor|\.opencode|\.git)\\'

# короткий путь для отчёта
function ShowPath {
	param([string]$p)
	if ($p.StartsWith($projectRoot, [StringComparison]::OrdinalIgnoreCase)) { return $p.Substring($projectRoot.Length).TrimStart('\') }
	return $p
}

# --- машинные значения: служебные слова, типы, ключи сопоставления -------------------
$knownValues = @(
	'Строка','Число','Булево','Дата','Логическое значение','Платформа','Авто','Excel','ADO',
	'Ошибка','Предупреждение','Документ','Регистр','Действие','Проверка','Загрузка','Шаблон',
	'истина','ложь','да','нет','включено','выключено','Истина','Ложь',
	'Дт','Кт','Дебет','Кредит','активность','Активность','Активен',
	'Массовый','Точечный','УСПЕХ','Файл','Лист','Комментарий','Способ'
)
# ключи сопоставления: синонимы полей регистра и служебные слова из файла Excel
$knownHeaders = @(
	'Дата','Счет дебета','Счет кредита','Счет Дт','Счет Кт','Субконто Дт','Субконто Кт',
	'Субконто Д','Субконто К','Субконто','Кол-во','Количество','Вид расчета','Вид расчёта',
	'Номер строки','Валюта','Сумма','Контрагент','Номенклатура','Организация','Ответственный',
	'Содержание','Документ партии','Сумма регл.','Сумма НУ','Статья затрат',
	'Период','Период движения','Сумма движения','Вид движения','ВидДвижения','Счет','счёт',
	'СчетКредита','Ссылка','Наименование','Код','код','Артикул','артикул','Номер',
	'итого','всего','итог','итого по','обязательное','Первая','Последняя','Приложение','Книга',
	'Регистратор','Движение','Активность','ЕстьРегистратор','ЕстьПериод','ЕстьВидДвижения',
	'измерение','ресурс','реквизит','Массив','Пакет','Описание','Контекст'
)
# имена видов метаданных: сравнения и ключи вида Метаданные[...]
$knownMetadataKinds = @(
	'Справочник','Документ','РегистрБухгалтерии','РегистрНакопления','РегистрСведений',
	'РегистрРасчета','Перечисление','ПланСчетов','ПланВидовХарактеристик','ПланВидовРасчета',
	'ПланОбмена','Константа','Отчет','Обработка','БизнесПроцесс','Задача','ОбщийМодуль'
)

# --- файл исключений ----------------------------------------------------------------
$exceptions = New-Object 'System.Collections.Generic.Dictionary[string,string]' ([StringComparer]::OrdinalIgnoreCase)
$exceptionsLoaded = 0
if (Test-Path -LiteralPath $exceptionsPath) {
	$section = 'исключения'
	foreach ($line in (Get-Content -LiteralPath $exceptionsPath -Encoding UTF8)) {
		$t = $line.Trim()
		if ($t -eq '') { continue }
		if ($t.StartsWith('##')) { $section = $t.Substring(2).Trim(); continue }
		if ($t.StartsWith('#')) { continue }
		if (-not $exceptions.ContainsKey($t)) { $exceptions.Add($t, $section) }
		$exceptionsLoaded++
	}
}

function Get-LiteralCategory {
	param([string]$Value, [string]$Before)
	if ($Value -notmatch '[А-Яа-яЁёІіЇїЄєҐґ]') { return $null }
	$v = $Value.Trim()

	# контекст вызова: машинные имена, а не текст для пользователя
	if ($Before -match '(?i)(ОписаниеОповещения|ПодключитьОбработчикОжидания|ПодключитьОбработчикОжиданияНаСервере|НачатьПомещениеФайла|НачатьПомещениеФайлов|НачатьВыборФайла|НачатьВыборФайлов|НачатьЗаписьФайла)\s*\(\s*$') { return 'имя процедуры-обработчика' }
	if ($Before -match 'Новый\s+(Структура|ФиксированнаяСтруктура)\(\s*$') { return 'ключи структуры' }
	if ($Before -match '\.(Получить|Вставить|Удалить|Свойство|УстановитьПараметр|УстановитьПараметрЗначения)\(\s*$') { return 'ключ доступа (структура/соответствие)' }
	if ($Before -match '\[\s*$') { return 'ключ доступа (индекс)' }
	if ($Before -match '\.Колонки\.(Добавить|Вставить)\(\s*$') { return 'имя колонки таблицы значений' }
	if ($Before -match '(?i)(Тип|ТипЗнч|ОписаниеТипов)\(\s*$') { return 'имя типа платформы' }

	if ($knownValues -contains $v) { return 'служебное значение (тип/перечисление/способ)' }
	if ($knownHeaders -contains $v) { return 'ключ сопоставления (шапка Excel / служебное слово)' }
	if ($knownMetadataKinds -contains $v) { return 'имя вида метаданных' }
	if ($exceptions.ContainsKey($v)) { return $exceptions[$v] }
	if ($v -match '^\[.*\]$') { return 'маркер формата пакетного отчёта' }
	if ($v -match '^,') { return 'фрагмент текста запроса' }
	if ($v -match '[=_|]') { return 'ключ/код/маска/формат' }
	if ($v -cmatch '^[А-ЯЁІЇЄҐ][А-Яа-яЁёІіЇїЄєҐґ0-9]*\.$') { return 'префикс имени метаданных' }
	if ($v -cmatch '\b(ВЫБРАТЬ|ИЗ|ГДЕ|КАК|УПОРЯДОЧИТЬ|СГРУППИРОВАТЬ|ПОМЕСТИТЬ|ОБЪЕДИНИТЬ|ВНУТРЕННЕЕ|ЛЕВОЕ|ВЫРАЗИТЬ|СОЕДИНЕНИЕ)\b') { return 'текст запроса' }
	if ($v -match '^[А-ЯЁІЇЄҐ][А-Яа-яЁёІіЇїЄєҐґ0-9]*(\s*,\s*[А-ЯЁІЇЄҐ][А-Яа-яЁёІіЇїЄєҐґ0-9]*)+$') { return 'список имён/полей (через запятую)' }
	if ($v -cmatch '^[А-ЯЁІЇЄҐ]{3,}$') { return 'ключ/код (верхний регистр)' }
	if ($v -cmatch '^[А-ЯЁІЇЄҐ][а-яёіїєґ]*[А-ЯЁІЇЄҐ][а-яёіїєґА-ЯЁІЇЄҐ0-9]*$') { return 'имя поля/реквизита (CamelCase)' }
	if ($v -match '^[А-Яа-яЁёІіЇїЄєҐґ][А-Яа-яЁёІіЇїЄєҐґ0-9]*(\.[А-Яа-яЁёІіЇїЄєҐґ0-9]+)+\(?\)?$') { return 'имя метаданных/выражение' }
	return 'ПРОВЕРИТЬ'
}

# --- 1. XML: полнота локализации всех блоков <v8:item> ------------------------------
function Test-XmlFile {
	param([string]$File)
	$found = New-Object System.Collections.ArrayList
	$text = [IO.File]::ReadAllText($File, [Text.Encoding]::UTF8)
	if ($text -notmatch '<v8:item') { return $found }
	$settings = New-Object System.Xml.XmlReaderSettings
	$settings.IgnoreComments = $true
	$settings.DtdProcessing = [System.Xml.DtdProcessing]::Ignore
	$reader = $null
	try {
		$reader = [System.Xml.XmlReader]::Create($File, $settings)
		$stack = New-Object System.Collections.Stack
		while ($reader.Read()) {
			if ($reader.NodeType -eq [System.Xml.XmlNodeType]::Element) {
				if ($reader.LocalName -eq 'lang' -and $reader.NamespaceURI -eq 'http://v8.1c.ru/8.1/data/core') {
					$val = $reader.ReadElementContentAsString()
					if ($stack.Count -gt 0) { [void]$stack.Peek().Langs.Add($val.ToLower()) }
					continue
				}
				$line = 0
				$li = $reader -as [System.Xml.IXmlLineInfo]
				if ($li) { $line = $li.LineNumber }
				$frame = [pscustomobject]@{
					Name   = $reader.LocalName
					Line   = $line
					Langs  = (New-Object System.Collections.ArrayList)
					IsItem = ($reader.LocalName -eq 'item' -and $reader.NamespaceURI -eq 'http://v8.1c.ru/8.1/data/core')
				}
				[void]$stack.Push($frame)
			}
			elseif ($reader.NodeType -eq [System.Xml.XmlNodeType]::EndElement) {
				$frame = $stack.Pop()
				if ($frame.IsItem -and $stack.Count -gt 0) {
					$parent = $stack.Peek()
					foreach ($l in $frame.Langs) { if (-not $parent.Langs.Contains($l)) { [void]$parent.Langs.Add($l) } }
				}
				elseif ($frame.Langs.Count -gt 0) {
					foreach ($need in @('ru','uk')) {
						if (-not $frame.Langs.Contains($need)) {
							[void]$found.Add([pscustomobject]@{
								File = $File; Line = $frame.Line; Element = $frame.Name
								Missing = $need; Langs = ($frame.Langs -join ',')
							})
						}
					}
				}
			}
		}
	}
	catch {
		[void]$found.Add([pscustomobject]@{ File = $File; Line = 0; Element = 'XML не прочитан'; Missing = '-'; Langs = $_.Exception.Message })
	}
	finally { if ($reader) { $reader.Close() } }
	return $found
}

# --- 2/3. BSL: НСтр и незавёрнутые литералы -----------------------------------------
function Test-BslFile {
	param([string]$File)
	$result = [pscustomobject]@{
		Problems  = (New-Object System.Collections.ArrayList)
		Unwrapped = (New-Object System.Collections.ArrayList)
	}
	$text = [IO.File]::ReadAllText($File, [Text.Encoding]::UTF8)
	$n = $text.Length
	$i = 0
	$line = 1
	$inComment = $false
	$rxLang = [regex]("(?<lang>\w+)\s*=\s*'((?:[^']|'')*)'")

	while ($i -lt $n) {
		$c = $text[$i]
		if ($inComment) {
			if ($c -eq "`n") { $inComment = $false; $line++ }
			$i++
			continue
		}
		if ($c -eq "`n") { $line++; $i++; continue }
		if ($c -eq '/' -and ($i + 1) -lt $n -and $text[$i + 1] -eq '/') { $inComment = $true; $i += 2; continue }
		if ($c -eq '"') {
			$startLine = $line
			$startIdx = $i
			$val = New-Object System.Text.StringBuilder
			$i++
			while ($i -lt $n) {
				$ch = $text[$i]
				if ($ch -eq '"') {
					if (($i + 1) -lt $n -and $text[$i + 1] -eq '"') { [void]$val.Append('"'); $i += 2; continue }
					$i++
					break
				}
				if ($ch -eq "`n") {
					$line++; [void]$val.Append("`n"); $i++
					while ($i -lt $n -and ($text[$i] -eq ' ' -or $text[$i] -eq "`t")) { $i++ }
					if ($i -lt $n -and $text[$i] -eq '|') { $i++ }
					continue
				}
				[void]$val.Append($ch)
				$i++
			}
			$value = $val.ToString()
			if ($value -notmatch '[А-Яа-яЁёІіЇїЄєҐґ]') { continue }
			$before = $text.Substring(0, $startIdx)
			if ($before -match 'НСтр\s*\(\s*$') {
				$langs = @()
				foreach ($lm in $rxLang.Matches($value)) { $langs += $lm.Groups['lang'].Value.ToLower() }
				foreach ($need in @('ru','uk')) {
					if ($langs -notcontains $need) {
						[void]$result.Problems.Add([pscustomobject]@{
							File = $File; Line = $startLine; Kind = 'НСтр без языка'
							Missing = $need; Detail = (($langs -join ',') + ' :: ' + $value)
						})
					}
				}
				continue
			}
			[void]$result.Unwrapped.Add([pscustomobject]@{
				File = $File; Line = $startLine
				Value = ($value -replace "`n", ' \n ')
				Category = (Get-LiteralCategory -Value $value -Before $before)
			})
			continue
		}
		$i++
	}
	return $result
}

# --- сбор файлов и прогон -----------------------------------------------------------
$bslFiles = New-Object System.Collections.ArrayList
$xmlFiles = New-Object System.Collections.ArrayList
foreach ($p in $Path) {
	if (-not (Test-Path -LiteralPath $p)) { Write-Host ("пропущено (нет пути): " + $p); continue }
	if (Test-Path -LiteralPath $p -PathType Leaf) {
		$it = Get-Item -LiteralPath $p
		if ($it.Extension -in @('.bsl', '.os')) { [void]$bslFiles.Add($it) } else { [void]$xmlFiles.Add($it) }
		continue
	}
	Get-ChildItem -LiteralPath $p -Recurse -File -Include *.bsl,*.os,*.xml -ErrorAction SilentlyContinue |
		Where-Object { $_.FullName -notmatch $exclude } |
		ForEach-Object {
			if ($_.Extension -in @('.bsl', '.os')) { [void]$bslFiles.Add($_) } else { [void]$xmlFiles.Add($_) }
		}
}

$xmlProblems = New-Object System.Collections.ArrayList
foreach ($f in $xmlFiles) { foreach ($pr in (Test-XmlFile $f.FullName)) { [void]$xmlProblems.Add($pr) } }
# --- 4. Заголовок окна формы ---------------------------------------------------------
# АвтоЗаголовок = Ложь и своего <Title> нет -> окно без имени (дефект).
# АвтоЗаголовок = Истина (или не задан) -> заголовок берётся из синонима объекта,
# поэтому синоним обязан быть непустым.
$titleProblems = New-Object System.Collections.ArrayList
foreach ($f in $xmlFiles) {
	if ($f.FullName -notmatch '\\Forms\\[^\\]+\\Ext\\Form\.xml$') { continue }
	$txt = [IO.File]::ReadAllText($f.FullName, [Text.Encoding]::UTF8)
	$auto = 'true'
	if ($txt -match '<AutoTitle>(true|false)</AutoTitle>') { $auto = $matches[1] }
	$hasTitle = ($txt -match '(?s)<Form[^>]*>\s*<Title>')
	if ($auto -eq 'false' -and -not $hasTitle) {
		[void]$titleProblems.Add([pscustomobject]@{ File = $f.FullName; Kind = 'АвтоЗаголовок = Ложь, своего <Title> нет' })
		continue
	}
	if ($hasTitle) { continue }
	# ...\src\<Объект>\Forms\<Форма>\Ext\Form.xml -> ...\src\<Объект>.xml
	$objDir = Split-Path (Split-Path (Split-Path (Split-Path $f.FullName -Parent) -Parent) -Parent) -Parent
	$objectXml = $objDir + '.xml'
	if (-not (Test-Path -LiteralPath $objectXml)) { continue }
	$objTxt = [IO.File]::ReadAllText($objectXml, [Text.Encoding]::UTF8)
	$syn = [regex]::Match($objTxt, '(?s)<Synonym>(.*?)</Synonym>')
	$hasSyn = ($syn.Success -and $syn.Groups[1].Value -match '<v8:content>[^<]+</v8:content>')
	if (-not $hasSyn) {
		[void]$titleProblems.Add([pscustomobject]@{ File = $f.FullName; Kind = 'АвтоЗаголовок, но синоним объекта пуст' })
	}
}

$bslProblems = New-Object System.Collections.ArrayList
$unwrapped   = New-Object System.Collections.ArrayList
foreach ($f in $bslFiles) {
	$r = Test-BslFile $f.FullName
	foreach ($x in $r.Problems) { [void]$bslProblems.Add($x) }
	foreach ($x in $r.Unwrapped) { [void]$unwrapped.Add($x) }
}

Write-Host ("проверено файлов: BSL " + $bslFiles.Count + ", XML " + $xmlFiles.Count + "; исключений в exceptions.txt: " + $exceptionsLoaded)
Write-Host ""

$errors = 0
if ($xmlProblems.Count -gt 0) {
	Write-Host ("ОШИБКИ: заголовки/синонимы без полного набора языков (" + $xmlProblems.Count + "):")
	foreach ($x in $xmlProblems) { Write-Host ("  " + (ShowPath $x.File) + ":" + $x.Line + "  <" + $x.Element + ">  нет языка [" + $x.Missing + "]  есть: " + $x.Langs) }
	$errors += $xmlProblems.Count
}
if ($titleProblems.Count -gt 0) {
	Write-Host ("ОШИБКИ: форма без заголовка окна (" + $titleProblems.Count + "):")
	foreach ($x in $titleProblems) { Write-Host ("  " + (ShowPath $x.File) + "  " + $x.Kind) }
	$errors += $titleProblems.Count
}if ($bslProblems.Count -gt 0) {
	Write-Host ("ОШИБКИ: НСтр без полного набора языков (" + $bslProblems.Count + "):")
	foreach ($x in $bslProblems) { Write-Host ("  " + (ShowPath $x.File) + ":" + $x.Line + "  нет языка [" + $x.Missing + "]  " + $x.Detail) }
	$errors += $bslProblems.Count
}
if ($errors -eq 0) { Write-Host "ОШИБОК нет: все заголовки окон и все НСтр содержат ru и uk." }

$review = @($unwrapped | Where-Object { $_.Category -eq 'ПРОВЕРИТЬ' })
$known  = @($unwrapped | Where-Object { $_.Category -ne 'ПРОВЕРИТЬ' })
Write-Host ""
Write-Host ("ПРЕДУПРЕЖДЕНИЯ: кириллических литералов вне НСтр " + $unwrapped.Count + " (машинных " + $known.Count + ", на проверку " + $review.Count + ")")
if ($review.Count -gt 0) {
	Write-Host "  ТРЕБУЮТ решения: если это текст для пользователя — обернуть в НСтр;"
	Write-Host "  если машинное значение — добавить в exceptions.txt:"
	foreach ($x in ($review | Sort-Object File, Line)) { Write-Host ("    " + (ShowPath $x.File) + ":" + $x.Line + "  [" + $x.Value + "]") }
}
if ($known.Count -gt 0) {
	if ($All) {
		Write-Host "  ВСЕ литералы вне НСтр с категориями:"
		foreach ($x in ($known | Sort-Object Category, File, Line)) { Write-Host ("    [" + $x.Value + "] " + $x.Category + " | " + (Split-Path $x.File -Leaf) + ":" + $x.Line) }
	} else {
		$known | Group-Object Category | Sort-Object Name | ForEach-Object { Write-Host ("  машинное: " + $_.Name + " — " + $_.Count) }
	}
}

if ($errors -gt 0) { exit 1 }
if ($Strict -and $review.Count -gt 0) { exit 1 }
exit 0
