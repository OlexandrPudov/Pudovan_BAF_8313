<#
sync-typo-dictionary.ps1 — словарь для диагностики Typo (BSL Language Server).

Зачем: Typo проверяет орфографию словарём LanguageTool и считает слова из
национальных строк (uk=, en= и т.п.) опечатками. Скрипт собирает такие слова
из вызовов НСтр(...) и записывает их в userWordsToIgnore конфигурации сервера.
Текст внутри национальной строки перестаёт быть "ошибкой", а настоящие опечатки
в комментариях и русских строках остаются видны.

Запуск:
  .\sync-typo-dictionary.ps1                  # сухой прогон: что будет записано
  .\sync-typo-dictionary.ps1 -Apply           # записать .bsl-language-server.json
  .\sync-typo-dictionary.ps1 -Path "C:\...\src" -Apply

Повторять после каждого добавления/правки текстов на украинском.
#>
param(
	[string[]]$Path,
	[switch]$Apply,
	[int]$MinWordLength = 3
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

# <проект>\.claude\skills\1c-localization\scripts\sync-typo-dictionary.ps1
$scriptsDir  = $PSScriptRoot
$skillDir    = Split-Path $scriptsDir -Parent
$skillsDir   = Split-Path $skillDir -Parent
$opencodeDir = Split-Path $skillsDir -Parent
$projectRoot = Split-Path $opencodeDir -Parent

if (-not $Path -or $Path.Count -eq 0) {
	# по умолчанию — исходники внешних обработок/отчётов: <проект>\work\*\src
	$srcRoots = @(Get-ChildItem -LiteralPath (Join-Path $projectRoot 'work') -Directory -ErrorAction SilentlyContinue |
		ForEach-Object { Join-Path $_.FullName 'src' } | Where-Object { Test-Path -LiteralPath $_ })
	if ($srcRoots.Count -gt 0) { $Path = $srcRoots } else { $Path = @($projectRoot) }
}
Write-Host ("область: " + ($Path -join '; '))
$configPath = Join-Path $projectRoot '.bsl-language-server.json'

$files = New-Object System.Collections.ArrayList
foreach ($p in $Path) {
	if (-not (Test-Path -LiteralPath $p)) { Write-Host ("пропущено (нет пути): " + $p); continue }
	if (Test-Path -LiteralPath $p -PathType Leaf) { [void]$files.Add((Get-Item -LiteralPath $p)) }
	else {
		Get-ChildItem -LiteralPath $p -Recurse -File -ErrorAction SilentlyContinue |
			Where-Object { $_.Extension -in @('.bsl', '.os') -and $_.FullName -notmatch '\\(backup|build|logs|vendor|\.opencode|\.git)\\' } |
			ForEach-Object { [void]$files.Add($_) }
	}
}
Write-Host ("источников BSL: " + $files.Count)

$dq = [char]34
$sq = [char]39
$rxNstr = [regex]('(?s)НСтр\s*\(\s*"(?<body>(?:[^"]|"")*)"')
$rxLang = [regex]("(?<lang>\w+)\s*=\s*'(?<text>(?:[^']|'')*)'")
$rxWord = [regex]"[A-Za-zА-Яа-яЁёІіЇїЄєҐґ’'ʼ]+"

$ruWords    = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
$otherWords = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)

foreach ($f in $files) {
	$text = [IO.File]::ReadAllText($f.FullName, [Text.Encoding]::UTF8)
	foreach ($m in $rxNstr.Matches($text)) {
		$body = $m.Groups['body'].Value.Replace($dq + $dq, $dq)
		foreach ($lm in $rxLang.Matches($body)) {
			$lang = $lm.Groups['lang'].Value.ToLower()
			$val  = $lm.Groups['text'].Value.Replace($sq + $sq, $sq)
			foreach ($wm in $rxWord.Matches($val)) {
				foreach ($part in ($wm.Value -split "[’'ʼ]")) {
					if ($part.Length -lt $MinWordLength) { continue }
					if ($lang -eq 'ru') { [void]$ruWords.Add($part) } else { [void]$otherWords.Add($part) }
				}
			}
		}
	}
}

# слово, встретившееся и в русской части, считаем русским — в словарь не пишем
$manual = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
$manualPath = Join-Path $scriptsDir 'extra-words.txt'
if (Test-Path -LiteralPath $manualPath) {
	foreach ($line in (Get-Content -LiteralPath $manualPath -Encoding UTF8)) {
		$t = $line.Trim()
		if ($t -eq '' -or $t.StartsWith('#')) { continue }
		[void]$manual.Add($t)
	}
}
$words = @(@($otherWords | Where-Object { -not $ruWords.Contains($_) }) + @($manual) | Sort-Object -Unique)
$dict  = ($words -join ',')

$json = @"
{
	"`$schema": "https://1c-syntax.github.io/bsl-language-server/configuration/schema.json",
	"diagnostics": {
		"parameters": {
			"Typo": {
				"userWordsToIgnore": "$dict",
				"caseInsensitive": true,
				"minWordLength": $MinWordLength
			},
			"MultilingualStringHasAllDeclaredLanguages": {
				"declaredLanguages": "ru,uk"
			},
			"MultilingualStringUsingWithTemplate": {
				"declaredLanguages": "ru,uk"
			}
		}
	}
}
"@

Write-Host ("слов в НСтр: русских " + $ruWords.Count + ", иноязычных " + $otherWords.Count + " -> в словарь Typo " + $words.Count)
if ($words.Count -gt 0) {
	Write-Host ("первые: " + (($words | Select-Object -First 15) -join ', '))
}
if ($Apply) {
	[IO.File]::WriteAllText($configPath, $json, (New-Object Text.UTF8Encoding($false)))
	Write-Host ("записано: " + $configPath)
} else {
	Write-Host ("сухой прогон, ничего не записано. Запись: -Apply  (файл: " + $configPath + ")")
}
