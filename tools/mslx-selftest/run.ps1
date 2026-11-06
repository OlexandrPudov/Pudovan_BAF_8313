<#
.SYNOPSIS
	Самоперевірка інспектора .mslx (навичка cleverence-mslx) на фікстурах.

.DESCRIPTION
	Реальних .mslx на цій машині немає (Mobile SMARTS не встановлено), тому
	інспектор перевіряється на форматних фікстурах у цьому каталозі:

	  good\*.mslx - коректний граф: усі переходи резолвляться, меню збалансоване;
	                очікується exit 0 і "OK:";
	  bad\*.mslx  - по одному дефекту (підвішений перехід, розсинхрон кнопок);
	                очікується exit 1 і конкретне повідомлення.

	Скрипт не робить нічого з реальними даними - лише читає фікстури.

.EXAMPLE
	.\tools\mslx-selftest\run.ps1

.EXAMPLE
	.\tools\mslx-selftest\run.ps1 -Verbose
#>
param(
	[switch]$Verbose
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONIOENCODING = 'utf-8'

$root = $PSScriptRoot
$inspector = Join-Path $root '..\..\.claude\skills\cleverence-mslx\scripts\mslx_inspect.py'
$inspector = (Resolve-Path $inspector).Path

if (-not (Test-Path $inspector)) { throw "Не знайдено інспектор: $inspector" }

# очікування: шлях -> [exit code, обов'язкові підрядки]
$cases = @(
	@{ File = Join-Path $root 'good\CL_ПрийманняТовару.mslx'; Exit = 0; Expect = @('OK: XML valid') },
	@{ File = Join-Path $root 'bad\CL_ПереходВНикуда.mslx'; Exit = 1; Expect = @('DANGLING', 'ЭкранКоличества') },
	@{ File = Join-Path $root 'bad\CL_МенюКнопки.mslx'; Exit = 1; Expect = @('BUTTON IMBALANCE', 'DANGLING', 'УдалитьСтроку') }
)

$fail = 0
foreach ($c in $cases) {
	$name = Split-Path $c.File -Leaf
	$out = (& python $inspector $c.File --validate 2>&1 | Out-String)
	$code = $LASTEXITCODE

	$problems = @()
	if ($code -ne $c.Exit) { $problems += "exit $code, очікувався $($c.Exit)" }
	foreach ($e in $c.Expect) {
		if ($out -notmatch [regex]::Escape($e)) { $problems += "немає очікуваного тексту: $e" }
	}

	if ($problems.Count -eq 0) {
		"PASS  $name"
	}
	else {
		$fail++
		"FAIL  $name"
		foreach ($p in $problems) { "      - $p" }
		if ($Verbose) { $out -split "`n" | ForEach-Object { "      | $_" } }
	}
}

""
if ($fail -eq 0) {
	"OK: фікстури $($cases.Count)/$($cases.Count) - інспектор працює як задокументовано."
	exit 0
}
else {
	"ПРОВАЛ: $fail з $($cases.Count) фікстур."
	exit 1
}
