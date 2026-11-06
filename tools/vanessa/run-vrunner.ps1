<#
.SYNOPSIS
    Прогін BDD-сценаріїв (Vanessa-ADD) через vanessa-runner (`vrunner test vanessa`).

.DESCRIPTION
    Обгортка над `vrunner test vanessa`: підставляє шляхи проєкту, складає звіт
    jUnit у tmp\vanessa\, друкує зведення (скільки тестів / падінь) і повертає
    код виходу 1, якщо є падіння.

    Потрібні: OneScript 2.2.0 (`P:\o.pudov\1С8313\tools\oscript-2.2.0\bin` у PATH),
    пакети `vanessa-runner` 3.0.2 і `add` (ставляться `opm install`).
    Кроки Gherkin — з бібліотек ADD (`lib\add\features\libraries`).

.EXAMPLE
    .\run-vrunner.ps1 -DryRun

.EXAMPLE
    .\run-vrunner.ps1 -Base 'P:\o.pudov\Acc_copy' -User '' -Tags smoke
#>
[CmdletBinding()]
param(
    # Каталог файлової бази (або рядок з'єднання /S…)
    [string]$Base = 'P:\o.pudov\Acc_copy',

    # Повне ім'я користувача бази; порожньо — без --db-user
    [string]$User = '',

    [string]$Password = '',

    # Каталог з .feature-файлами
    [string]$FeaturePath = (Join-Path $PSScriptRoot 'features'),

    # Фільтр за тегами (--tags-filter)
    [string]$Tags = '',

    # Куди писати jUnit; типово tmp\vanessa\vrunner-<мітка часу>
    [string]$OutputDir = '',

    [string]$V8Version = '8.3.13',

    # bddRunner.epf; порожньо — взяти ADD 6.9.5 (з українськими підписами),
    # далі ADD, встановлений через opm
    [string]$BddRunnerPath = '',

    [int]$TimeoutSec = 900,

    # Тільки показати команду
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

$oscriptBin = 'P:\o.pudov\1С8313\tools\oscript-2.2.0\bin'
$vrunner = Join-Path $oscriptBin 'vrunner.bat'
if (-not (Test-Path -LiteralPath $vrunner)) { throw "Не знайдено vrunner: $vrunner" }

$env:Path = $oscriptBin + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')

if (-not (Test-Path -LiteralPath $FeaturePath)) { throw "Не знайдено каталог фіч: $FeaturePath" }
if ($Base -like '/*' -or $Base -like '/S*') {
    $connection = $Base
} else {
    $connection = '/F' + $Base
    if (-not (Test-Path -LiteralPath (Join-Path $Base '1Cv8.1CD'))) {
        throw "Не схоже на файлову базу (немає 1Cv8.1CD): $Base"
    }
}

if (-not $BddRunnerPath) {
    # Спершу ADD 6.9.5 із P:\o.pudov\1С8313\tools\add: це робочий bddRunner, до того ж із
    # українськими підписами (див. tools\vanessa\build-bddrunner-uk.ps1).
    # bddRunner із пакета opm (lib\add, ADD 6.8.0) дає порожній прогін.
    $candidates = @(
        'P:\o.pudov\1С8313\tools\add\6.9.5\content\bddRunner.epf'
        (Join-Path (Split-Path -Parent $oscriptBin) 'lib\add\bddRunner.epf')
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) { $BddRunnerPath = $candidate; break }
    }
    if (-not $BddRunnerPath) {
        throw "Не знайдено bddRunner.epf, перевірені шляхи: $($candidates -join '; ')"
    }
}

if (-not $OutputDir) { $OutputDir = Join-Path $PSScriptRoot ('..\..\tmp\vanessa\vrunner-' + (Get-Date -Format 'yyyyMMdd-HHmmss')) }
$OutputDir = [IO.Path]::GetFullPath($OutputDir)
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
$logFile = Join-Path $OutputDir 'vrunner.log'

# --- аргументи ----------------------------------------------------------------------
$argList = @(
    'test', 'vanessa'
    '--feature-path', ('"' + [IO.Path]::GetFullPath($FeaturePath) + '"')
    '--ibconnection', ('"' + $connection + '"')
    '--v8version', $V8Version
    '--workspace', ('"' + [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..')) + '"')
    '--report-format', 'jUnit'
    '--report-path', ('"' + $OutputDir + '"')
)
if ($User)     { $argList += @('--db-user', ('"' + $User + '"')) }
if ($Password) { $argList += @('--db-pwd', ('"' + $Password + '"')) }
if ($Tags)     { $argList += @('--tags-filter', ('"' + $Tags + '"')) }
if ($BddRunnerPath) { $argList += @('--bddrunner-path', ('"' + $BddRunnerPath + '"')) }

$commandLine = ($argList -join ' ')
Write-Host '--- vrunner ---' -ForegroundColor Cyan
Write-Host $commandLine

if ($DryRun) {
    [pscustomobject]@{
        DryRun    = $true
        VRunner   = $vrunner
        Arguments = $commandLine
        OutputDir = $OutputDir
    } | Format-List
    return
}

# --- запуск -------------------------------------------------------------------------
$sw = [Diagnostics.Stopwatch]::StartNew()
$proc = Start-Process -FilePath $vrunner -ArgumentList $commandLine -PassThru -NoNewWindow `
    -RedirectStandardOutput $logFile -RedirectStandardError ($logFile + '.err')
if (-not $proc.WaitForExit($TimeoutSec * 1000)) {
    Write-Warning "vrunner не завершився за $TimeoutSec с — зупиняю процес $($proc.Id)"
    try { $proc.Kill() } catch { }
    $timedOut = $true
} else {
    $timedOut = $false
}
$sw.Stop()

$junit = Get-ChildItem $OutputDir -Filter 'junit*.xml' -ErrorAction SilentlyContinue | Select-Object -First 1
$summary = [ordered]@{
    TimedOut  = $timedOut
    ExitCode  = if ($timedOut) { $null } else { $proc.ExitCode }
    Duration  = ('{0:N1} с' -f $sw.Elapsed.TotalSeconds)
    OutputDir = $OutputDir
    Log       = $logFile
    JUnit     = if ($junit) { $junit.FullName } else { $null }
}

if ($junit) {
    try {
        [xml]$x = Get-Content $junit.FullName -Raw -Encoding UTF8
        $suite = if ($x.testsuites) { $x.testsuites.testsuite } else { $x.testsuite }
        if ($suite -is [array]) {
            $summary['Tests']    = ($suite | Measure-Object -Property tests -Sum).Sum
            $summary['Failures'] = ($suite | Measure-Object -Property failures -Sum).Sum
            $summary['Errors']   = ($suite | Measure-Object -Property errors -Sum).Sum
            $summary['Skipped']  = ($suite | Measure-Object -Property skipped -Sum).Sum
        } else {
            $summary['Tests']    = [int]$suite.tests
            $summary['Failures'] = [int]$suite.failures
            $summary['Errors']   = [int]$suite.errors
            $summary['Skipped']  = [int]$suite.skipped
        }
    } catch {
        Write-Warning "jUnit не розібрано: $($_.Exception.Message)"
    }
}

[pscustomobject]$summary | Format-List

if ($timedOut) { exit 1 }
if ($summary['Failures'] -gt 0 -or $summary['Errors'] -gt 0) { exit 1 }
if ($proc.ExitCode -ne 0) { exit $proc.ExitCode }
