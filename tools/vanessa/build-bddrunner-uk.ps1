<#
.SYNOPSIS
    Збирає bddRunner.epf (Vanessa-ADD) з українськими підписами.

.DESCRIPTION
    Обробка bddRunner від Vanessa-ADD має підписи російською та ще ~18 мовами,
    але української в ній немає. Правки в бінарник не вносяться: джерела
    розбираються (навичка epf-dump), у кожен блок `<v8:item>` з `ru` додається
    парний `uk` зі словника `bddrunner-uk.json` (скрипт
    `patch-bddrunner-uk.py`), після чого обробка збирається назад (навичка
    epf-build) і ставиться на місце з резервною копією `*.orig`.

    Оригінал завжди береться з `*.orig`, тому повторний запуск не накопичує
    правок.

.PARAMETER AddPath
    Каталог із bddRunner.epf (типово ADD 6.9.5).

.PARAMETER V8Path
    Каталог bin платформи 1С.

.PARAMETER Base
    Файлова база для розбору й збірки (потрібна, щоб не втратилися типи).

.PARAMETER User
    Повне ім'я користувача бази.

.PARAMETER WorkDir
    Робочий каталог для джерел і результату збірки.

.PARAMETER Verify
    Після збірки розібрати готовий файл назад і порахувати мовні блоки.

.PARAMETER NoInstall
    Не ставити результат на місце (лише зібрати в WorkDir\build).

.EXAMPLE
    pwsh -NoProfile -File tools\vanessa\build-bddrunner-uk.ps1 -Verify
#>
[CmdletBinding()]
param(
    [string]$AddPath = 'P:\o.pudov\1С8313\tools\add\6.9.5\content',
    [string]$V8Path = 'C:\Program Files (x86)\1cv8\8.3.13.1809\bin',
    [string]$Base = 'P:\o.pudov\Acc_copy',
    [string]$User = '',
    [string]$WorkDir = (Join-Path $PSScriptRoot '..\..\work\bddrunner'),
    [switch]$Verify,
    [switch]$NoInstall
)

$ErrorActionPreference = 'Stop'

$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$WorkDir = [IO.Path]::GetFullPath($WorkDir)
$AddPath = [IO.Path]::GetFullPath($AddPath)

$epfDump = Join-Path $repoRoot '.claude\skills\epf-dump\scripts\epf-dump.ps1'
$epfBuild = Join-Path $repoRoot '.claude\skills\epf-build\scripts\epf-build.ps1'
$patcher = Join-Path $PSScriptRoot 'patch-bddrunner-uk.py'

foreach ($required in @($epfDump, $epfBuild, $patcher)) {
    if (-not (Test-Path -LiteralPath $required)) { throw "Не знайдено: $required" }
}

$target = Join-Path $AddPath 'bddRunner.epf'
$backup = $target + '.orig'
if (-not (Test-Path -LiteralPath $target)) { throw "Не знайдено bddRunner.epf: $target" }

# Оригінал: *.orig, якщо вже є; інакше поточний файл стає резервною копією
if (-not (Test-Path -LiteralPath $backup)) {
    Copy-Item -LiteralPath $target -Destination $backup
    Write-Host "резервна копія оригіналу: $backup"
}
$original = $backup

$srcDir = Join-Path $WorkDir 'src'
$buildDir = Join-Path $WorkDir 'build'
$builtEpf = Join-Path $buildDir 'bddRunner.epf'

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null

# Платформа розбирає лише файли з відомим розширенням: копія *.orig як *.epf
$originalForDump = Join-Path $WorkDir 'bddRunner-original.epf'
Copy-Item -LiteralPath $original -Destination $originalForDump -Force

if (Test-Path -LiteralPath $srcDir) { Remove-Item -LiteralPath $srcDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $srcDir, $buildDir | Out-Null

Write-Host '--- 1. розбір оригіналу ---' -ForegroundColor Cyan
& $epfDump -V8Path $V8Path -InfoBasePath $Base -UserName $User `
    -InputFile $originalForDump -OutputDir $srcDir -Format Hierarchical
if ($LASTEXITCODE -ne 0) { throw "Розбір не вдався (код $LASTEXITCODE)" }

Write-Host '--- 2. українські підписи ---' -ForegroundColor Cyan
& python $patcher --src $srcDir
if ($LASTEXITCODE -ne 0) { throw "Патч не вдався (код $LASTEXITCODE)" }

Write-Host '--- 3. збірка ---' -ForegroundColor Cyan
& $epfBuild -V8Path $V8Path -InfoBasePath $Base -UserName $User `
    -SourceFile (Join-Path $srcDir 'bddRunner.xml') -OutputFile $builtEpf -Checks 'modules,handlers'
if ($LASTEXITCODE -ne 0) { throw "Збірка не вдалася (код $LASTEXITCODE)" }
if (-not (Test-Path -LiteralPath $builtEpf)) { throw "Збірка не створила файл: $builtEpf" }

if ($Verify) {
    Write-Host '--- 4. контрольний розбір ---' -ForegroundColor Cyan
    $verifyDir = Join-Path $WorkDir 'verify'
    if (Test-Path -LiteralPath $verifyDir) { Remove-Item -LiteralPath $verifyDir -Recurse -Force }
    & $epfDump -V8Path $V8Path -InfoBasePath $Base -UserName $User `
        -InputFile $builtEpf -OutputDir $verifyDir -Format Hierarchical
    if ($LASTEXITCODE -ne 0) { throw "Контрольний розбір не вдався (код $LASTEXITCODE)" }

    $xmlFiles = Get-ChildItem -LiteralPath $verifyDir -Recurse -Filter '*.xml'
    $uk = ($xmlFiles | Select-String -Pattern '<v8:lang>uk</v8:lang>' -AllMatches |
        ForEach-Object { $_.Matches.Count } | Measure-Object -Sum).Sum
    $ru = ($xmlFiles | Select-String -Pattern '<v8:lang>ru</v8:lang>' -AllMatches |
        ForEach-Object { $_.Matches.Count } | Measure-Object -Sum).Sum
    Write-Host "у зібраному файлі: ru = $ru, uk = $uk"
    if (-not $uk) { throw 'У зібраному файлі немає українських підписів' }
}

if (-not $NoInstall) {
    Write-Host '--- 5. встановлення ---' -ForegroundColor Cyan
    Copy-Item -LiteralPath $builtEpf -Destination $target -Force
    $artifact = Join-Path $PSScriptRoot 'bin\bddRunner-uk.epf'
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $artifact) | Out-Null
    Copy-Item -LiteralPath $builtEpf -Destination $artifact -Force
    Write-Host "поставлено: $target"
    Write-Host "артефакт:   $artifact"
}

Get-Item -LiteralPath $builtEpf | Select-Object FullName, Length, LastWriteTime | Format-List
