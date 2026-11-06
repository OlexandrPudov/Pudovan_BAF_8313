# Індекс XML-вигрузки 1С для навичок 1c-config-index / 1c-query-validate / 1c-bsl-validate.
#
# Один прохід по вигрузці → .cache\<id>-index.json. Індекс читають
# 1c-query-validate (імена таблиць і полів у запитах) та 1c-bsl-validate (виклики
# загальних модулів, lint по каталогу дефектів).
#
# Приклади:
#   .\tools\rebuild-index.ps1                       # перебудувати, якщо конфігурація новіша
#   .\tools\rebuild-index.ps1 -Force                # перебудувати завжди
#   .\tools\rebuild-index.ps1 -Find "НДФЛ"          # FQN за підрядком (без перебудови)
#   .\tools\rebuild-index.ps1 -Object "Catalog.Номенклатура"
param(
	[string]$ConfigPath = "P:\o.pudov\1С8313\src\acc",
	[string]$OutFile = ".cache\acc-index.json",
	[switch]$Force,
	[string]$Find,
	[string]$Object
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8

# Корінь проєкту — найближчий каталог з .v8-project.json угору від цього скрипта.
$root = $PSScriptRoot
while ($root -and -not (Test-Path (Join-Path $root ".v8-project.json"))) {
	$parent = Split-Path $root -Parent
	if ($parent -eq $root) { break }
	$root = $parent
}
if (-not $root -or -not (Test-Path (Join-Path $root ".v8-project.json"))) {
	throw "Не знайдено .v8-project.json — запускати з теки проєкту"
}

$script = Join-Path $root "skills\1c-config-index\scripts\config-index.ps1"
if (-not (Test-Path $script)) {
	throw "Немає $script — навичка 1c-config-index не встановлена (див. 1C-SETUP.md, розділ 1.1)"
}

$indexPath = [IO.Path]::GetFullPath((Join-Path $root $OutFile))

# Режим запиту: індекс уже має бути на диску, нічого не перебудовується.
if ($Find -or $Object) {
	if (-not (Test-Path $indexPath)) { throw "Індексу немає: $indexPath — спершу запусти без -Find/-Object" }
	$q = @("-IndexPath", $indexPath)
	if ($Find) { $q += @("-Find", $Find) }
	if ($Object) { $q += @("-Object", $Object) }
	& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $script @q
	exit $LASTEXITCODE
}

# Перебудова: пропускаємо, якщо індекс свіжіший за Configuration.xml.
$cfgXml = Join-Path $ConfigPath "Configuration.xml"
if (-not (Test-Path $cfgXml)) { throw "Немає $cfgXml — перевір -ConfigPath" }
if (-not $Force -and (Test-Path $indexPath)) {
	$idxTime = (Get-Item $indexPath).LastWriteTimeUtc
	$newest = Get-ChildItem $ConfigPath -Recurse -File -Filter "*.xml" -ErrorAction SilentlyContinue |
		Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
	if ($newest -and $newest.LastWriteTimeUtc -le $idxTime) {
		"Індекс актуальний: {0} ({1:N0} KB, {2:yyyy-MM-dd HH:mm})" -f $OutFile, ((Get-Item $indexPath).Length / 1024), (Get-Item $indexPath).LastWriteTime
		"Перебудувати примусово: -Force"
		exit 0
	}
}

$dir = Split-Path $indexPath -Parent
if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }

$sw = [Diagnostics.Stopwatch]::StartNew()
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $script -ConfigPath $ConfigPath -OutFile $indexPath -Detailed
$code = $LASTEXITCODE
$sw.Stop()
if ($code -ne 0) { throw "config-index завершився з кодом $code" }
"Готово: {0} — {1:N0} KB за {2:N1} с" -f $OutFile, ((Get-Item $indexPath).Length / 1024), $sw.Elapsed.TotalSeconds
exit 0
