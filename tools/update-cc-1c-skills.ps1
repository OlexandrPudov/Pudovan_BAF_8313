# Точечное обновление вендорного набора cc-1c-skills (ветка port-opencode).
#
# Что делает:
#   1) копирует из свежего ZIP-а (--Sources) только те файлы, которые отличаются;
#   2) повторно применяет ЛОКАЛЬНЫЙ патч 1 (корень проекта в web-*) к четырём web-скриптам;
#   3) не трогает наши добавленные навыки (1c-client-test, db-query) и junction-ы.
#
# Порядок:
#   Invoke-WebRequest "https://codeload.github.com/Nikolay-Shirokov/cc-1c-skills/zip/refs/heads/port-opencode" -OutFile tmp\po.zip
#   Expand-Archive tmp\po.zip tmp -Force     # даст tmp\cc-1c-skills-port-opencode
#   powershell -NoProfile -File tools\update-cc-1c-skills.ps1 -Sources tmp\cc-1c-skills-port-opencode\.claude\skills -DryRun
#   powershell -NoProfile -File tools\update-cc-1c-skills.ps1 -Sources tmp\cc-1c-skills-port-opencode\.claude\skills
#
# После обновления: перепроверить парсинг (Parser::ParseFile / py_compile) и прогнать
# cf-info, meta-info, web-info, db-query — см. LOCAL-PATCHES.md.

[CmdletBinding()]
param(
	[string]$Sources = '',
	[string]$Target = '',
	[switch]$DryRun
)

[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'

if (-not $Target) { $Target = Join-Path $PSScriptRoot '..\.opencode\vendor\cc-1c-skills-port-opencode\.claude\skills' }
if (-not $Sources) { throw 'Укажите -Sources <каталог .claude\skills из распакованного ZIP>' }
if (-not (Test-Path $Sources)) { throw "Нет каталога-источника: $Sources" }
if (-not (Test-Path $Target)) { throw "Нет целевого каталога: $Target" }

$src = (Resolve-Path $Sources).Path
$dst = (Resolve-Path $Target).Path

$patchedSkills = @('web-info', 'web-publish', 'web-stop', 'web-unpublish')
$patchAnchor = @'
if (-not $ApachePath) {
    $projectRoot = (Get-Item $PSScriptRoot).Parent.Parent.Parent.Parent.FullName
    $ApachePath = Join-Path $projectRoot "tools\apache24"
}
'@

$patchReplacement = @'
if (-not $ApachePath) {
    # Project root: nearest ancestor holding .v8-project.json (fallback: vendored layout)
    $projectRoot = $null
    $d = (Get-Location).Path
    for ($i = 0; $i -lt 20 -and $d; $i++) {
        if (Test-Path (Join-Path $d ".v8-project.json")) { $projectRoot = $d; break }
        $p = [System.IO.Path]::GetDirectoryName($d)
        if ($p -eq $d) { break }
        $d = $p
    }
    if (-not $projectRoot) { $projectRoot = (Get-Item $PSScriptRoot).Parent.Parent.Parent.Parent.FullName }
    $ApachePath = Join-Path $projectRoot "tools\apache24"
}
'@

function Test-SameFile($a, $b) {
	$ba = [IO.File]::ReadAllBytes($a)
	$bb = [IO.File]::ReadAllBytes($b)
	if ($ba.Length -ne $bb.Length) { return $false }
	for ($i = 0; $i -lt $ba.Length; $i++) {
		if ($ba[$i] -ne $bb[$i]) { return $false }
	}
	return $true
}

$updated = 0
$added = 0

Get-ChildItem $src -Recurse -File | Where-Object { $_.FullName -notmatch '\\node_modules\\' } | ForEach-Object {
	$rel = $_.FullName.Substring($src.Length + 1)
	$out = Join-Path $dst $rel
	$exists = Test-Path $out
	if ($exists -and (Test-SameFile $_.FullName $out)) { return }

	if ($DryRun) {
		Write-Host ('[dry] ' + $(if ($exists) { 'update' } else { 'add' }) + " $rel")
		return
	}

	$dir = Split-Path $out -Parent
	if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
	Copy-Item $_.FullName $out -Force
	if ($exists) { $script:updated++ } else { $script:added++ }
}

if ($DryRun) { exit 0 }

Write-Host "Обновлено файлов: $updated, новых: $added"

foreach ($skill in $patchedSkills) {
	$file = Join-Path $dst "$skill\scripts\$skill.ps1"
	if (-not (Test-Path $file)) { Write-Host "Нет файла: $file"; continue }
	$text = [IO.File]::ReadAllText($file)
	if ($text.Contains($patchReplacement)) { Write-Host "Патч 1 уже на месте: $skill"; continue }
	if (-not $text.Contains($patchAnchor)) { Write-Host "ЯКОРЬ ПАТЧА 1 НЕ НАЙДЕН: $skill"; continue }
	[IO.File]::WriteAllText($file, $text.Replace($patchAnchor, $patchReplacement), (New-Object Text.UTF8Encoding($true)))
	Write-Host "Патч 1 применён: $skill"
}
