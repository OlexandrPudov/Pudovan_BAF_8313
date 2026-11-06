<#
.SYNOPSIS
    Запуск Vanessa-Automation проти бази 1С у пакетному режимі.

.DESCRIPTION
    Формує VAParams.json, збирає командний рядок платформи за офіційним
    синтаксисом VA (`/C"StartFeaturePlayer;VAParams=<файл>"`) і повертає
    зведення: код виходу, шляхи логу, jUnit-звіту та Allure.

    Працює без vanessa-runner і без хаба OneScript — потрібні лише
    vanessa-automation-single.epf, платформа 1С і файлова база.

.EXAMPLE
    .\run-vanessa.ps1 -Base 'P:\o.pudov\Acc_copy' -User '' -DryRun

.EXAMPLE
    .\run-vanessa.ps1 -Base 'P:\o.pudov\Acc_copy' -User '' -Tags 'smoke'
#>
[CmdletBinding()]
param(
    # Шлях до файлової бази (каталог з 1Cv8.1CD)
    [Parameter(Mandatory = $true)]
    [string]$Base,

    # Повне ім'я користувача, як у списку користувачів бази; порожньо — без /N
    [string]$User = '',

    [string]$Password = '',

    # Каталог з .feature-файлами
    [string]$FeaturePath = (Join-Path $PSScriptRoot 'features'),

    # Куди складати лог, jUnit і Allure; типово tmp\vanessa\<мітка часу>
    [string]$OutputDir = '',

    # Повний шлях до vanessa-automation-single.epf
    [string]$VaPath = 'P:\o.pudov\1С8313\tools\vanessa-automation\vanessa-automation-single.epf',

    # Готовий VAParams.json (тоді -FeaturePath/-Tags ігноруються)
    [string]$ParamsFile = '',

    # Фільтр за тегами, через кому
    [string]$Tags = '',

    # Який клієнт запускати: 1cv8.exe (товстий) або 1cv8c.exe (тонкий)
    [string]$Client = '1cv8.exe',

    # Каталог bin платформи 1С
    [string]$PlatformBin = 'C:\Program Files (x86)\1cv8\8.3.13.1809\bin',

    # Бібліотеки кроків (features\libraries) з пакета ADD
    [string]$LibrariesPath = 'P:\o.pudov\1С8313\tools\add\6.9.5\content\features\libraries',

    [int]$TimeoutSec = 900,

    # Показати командний рядок і шляхи, нічого не запускаючи
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

function New-DirectoryIfMissing([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) {
        New-Item -ItemType Directory -Force -Path $Path | Out-Null
    }
}

if (-not (Test-Path -LiteralPath $VaPath)) { throw "Не знайдено Vanessa-Automation: $VaPath" }
if (-not $ParamsFile -and -not (Test-Path -LiteralPath $FeaturePath)) { throw "Не знайдено каталог фіч: $FeaturePath" }

if (-not $OutputDir) {
    $OutputDir = Join-Path $PSScriptRoot ("..\..\tmp\vanessa\" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
}
$OutputDir = [IO.Path]::GetFullPath($OutputDir)
New-DirectoryIfMissing $OutputDir
$junitDir = Join-Path $OutputDir 'junit'
$allureDir = Join-Path $OutputDir 'allure'
New-DirectoryIfMissing $junitDir
New-DirectoryIfMissing $allureDir

# --- VAParams.json ------------------------------------------------------------------
if (-not $ParamsFile) {
    $projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
    $vaParams = [ordered]@{
        'КаталогПроекта'                                  = $projectRoot
        'КаталогФич'                                      = ([IO.Path]::GetFullPath($FeaturePath))
        'КаталогиБиблиотек'                               = @($LibrariesPath)
        'ЗагрузитьСценарии'                               = $false
        'ВыполнитьСценарии'                               = $true
        'ЗавершитьРаботуСистемы'                          = $true
        'ЗакрытьTestClientПослеЗапускаСценариев'          = $true
        'ОстановкаПриВозникновенииОшибки'                 = $false
        'ДелатьЛогВыполненияСценариевВТекстовыйФайл'      = $true
        'ИмяФайлаЛогВыполненияСценариев'                  = (Join-Path $OutputDir 'scenarios.log')
        'ДелатьОтчетВФорматеjUnit'                        = $true
        'КаталогOutputjUnit'                              = $junitDir
        'ДелатьОтчетВФорматеАллюр'                        = $true
        'КаталогOutputAllureБазовый'                      = $allureDir
        'СоздаватьПодкаталогВКаталогеAllureДляЭтойСборки' = $true
        'ВыгружатьСтатусВыполненияСценариевВФайл'         = $true
        'ПутьКФайлуДляВыгрузкиСтатусаВыполненияСценариев' = (Join-Path $OutputDir 'status.log')
        'СписокТеговИсключение'                           = @('Ignore', 'Video')
        'КоличествоСекундПоискаОкна'                      = '15'
        'StartFeaturePlayer'                              = $false
    }
    if ($Tags) {
        $vaParams['СписокТеговОтбор'] = @($Tags -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    }
    $ParamsFile = Join-Path $OutputDir 'VAParams.json'
    $json = $vaParams | ConvertTo-Json -Depth 6
    [IO.File]::WriteAllText($ParamsFile, $json, (New-Object Text.UTF8Encoding($false)))
}

# --- командний рядок ----------------------------------------------------------------
$clientPath = Join-Path $PlatformBin $Client
if (-not (Test-Path -LiteralPath $clientPath)) { throw "Не знайдено клієнт: $clientPath" }

$isFileBase = Test-Path -LiteralPath (Join-Path $Base '1Cv8.1CD')
$connectArg = if ($isFileBase) { "/F`"$Base`"" } else { $Base }

$vaArgs = @('ENTERPRISE', $connectArg)
if ($User) { $vaArgs += "/N`"$User`"" }
if ($Password) { $vaArgs += "/P`"$Password`"" }
$vaArgs += @(
    '/DisableStartupDialogs'
    '/Execute'
    "`"$VaPath`""
    '/C'
    "`"StartFeaturePlayer;QuietInstallVanessaExt;VAParams=$ParamsFile`""
    '/Out'
    "`"$(Join-Path $OutputDir 'platform-out.txt')`""
)

Write-Host '--- команда ---' -ForegroundColor Cyan
Write-Host ("`"{0}`" {1}" -f $clientPath, ($vaArgs -join ' '))

if ($DryRun) {
    [pscustomobject]@{
        DryRun    = $true
        Client    = $clientPath
        Arguments = ($vaArgs -join ' ')
        Params    = $ParamsFile
        OutputDir = $OutputDir
    } | Format-List
    return
}

# --- запуск -------------------------------------------------------------------------
$sw = [Diagnostics.Stopwatch]::StartNew()
# Start-Process приймає ОДИН рядок аргументів: масив PowerShell переекрановує лапки
# й ім'я користувача з пробілом («<користувач>») розсипається
$argString = $vaArgs -join ' '
$proc = Start-Process -FilePath $clientPath -ArgumentList $argString -PassThru
if (-not $proc.WaitForExit($TimeoutSec * 1000)) {
    Write-Warning "VA не завершилась за $TimeoutSec с — зупиняю процес $($proc.Id)"
    try { $proc.Kill() } catch { }
    $timedOut = $true
} else {
    $timedOut = $false
}
$sw.Stop()

$junitFile = Get-ChildItem $junitDir -Filter '*.xml' -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
$statusFile = Join-Path $OutputDir 'status.log'
$logFile = Join-Path $OutputDir 'scenarios.log'

$summary = [ordered]@{
    TimedOut  = $timedOut
    ExitCode  = if ($timedOut) { $null } else { $proc.ExitCode }
    Duration  = ('{0:N1} с' -f $sw.Elapsed.TotalSeconds)
    OutputDir = $OutputDir
    Params    = $ParamsFile
    Log       = if (Test-Path $logFile) { $logFile } else { $null }
    Status    = if (Test-Path $statusFile) { (Get-Content $statusFile -Raw).Trim() } else { $null }
    JUnit     = if ($junitFile) { $junitFile.FullName } else { $null }
    Allure    = if (Test-Path $allureDir) { $allureDir } else { $null }
}

# --- витяг підсумку з jUnit ---------------------------------------------------------
if ($junitFile) {
    try {
        [xml]$x = Get-Content $junitFile.FullName -Raw
        $suite = if ($x.testsuites) { $x.testsuites.testsuite } else { $x.testsuite }
        if ($suite -is [array]) { $suite = $suite[0] }
        $summary['Tests']    = [int]$suite.tests
        $summary['Failures'] = [int]$suite.failures
        $summary['Errors']   = [int]$suite.errors
        $summary['Skipped']  = [int]$suite.skipped
    } catch {
        Write-Warning "jUnit не розібрано: $($_.Exception.Message)"
    }
}

# VAParams.json навмисно лишається в OutputDir — це протокол налаштувань прогону
[pscustomobject]$summary | Format-List
if (-not $timedOut -and $summary['Failures'] -gt 0) { exit 1 }
