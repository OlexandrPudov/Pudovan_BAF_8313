<#
.SYNOPSIS
    Запуск Python-прокси 1C MCP Toolkit отдельным (detached) процессом.

.DESCRIPTION
    Поднимает `python -m onec_mcp_toolkit_proxy` из локальной копии репозитория
    в фоне, с логом в tools\mcp-toolkit\proxy.log, и ждёт /health.

    Зачем отдельный скрипт: `start-1c.ps1` умеет только встроенный сервер
    (native-компонента MCPHttp), который на этой машине (платформа 8.3.19.1150)
    не загружается. Прокси-режим работает без компоненты, но его процесс должен
    жить дольше сессии агента — поэтому Start-Process, а не фоновая команда.

    Требования: venv в C:\Tools\1c-mcp-toolkit\.venv (fastapi, uvicorn, mcp,
    pydantic, spacy, pyahocorasick, toon-format).

.PARAMETER Port
    Порт прокси. По умолчанию 6003.

.PARAMETER TimeoutSec
    Сколько ждать /health. По умолчанию 60 секунд.

.EXAMPLE
    .\tools\mcp-toolkit\start-proxy.ps1

.EXAMPLE
    .\tools\mcp-toolkit\start-proxy.ps1 -Port 6004
#>
param(
    [int]$Port = 6003,
    [int]$TimeoutSec = 60,

    [string]$SourceDir = 'C:\Tools\1c-mcp-toolkit\1c-mcp-toolkit-main',
    [string]$Python = 'C:\Tools\1c-mcp-toolkit\.venv\Scripts\python.exe',
    [string]$LogFile = (Join-Path $PSScriptRoot 'proxy.log')
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

function Test-Health([int]$p) {
    try {
        $r = Invoke-WebRequest "http://localhost:$p/health" -UseBasicParsing -TimeoutSec 3
        return ($r.StatusCode -eq 200)
    } catch {
        return $false
    }
}

if (Test-Health $Port) {
    "Прокси уже запущен на порту $Port."
    exit 0
}

if (-not (Test-Path $Python)) { throw "Не найден python venv: $Python" }
if (-not (Test-Path (Join-Path $SourceDir 'onec_mcp_toolkit_proxy'))) { throw "Не найден пакет прокси в $SourceDir" }

$env:PORT = [string]$Port
$env:PYTHONIOENCODING = 'utf-8'
$env:ANONYMIZATION_ENABLED = 'false'

$errFile = [IO.Path]::ChangeExtension($LogFile, '.err.log')
$proc = Start-Process -FilePath $Python `
    -ArgumentList '-m', 'onec_mcp_toolkit_proxy' `
    -WorkingDirectory $SourceDir `
    -WindowStyle Hidden `
    -RedirectStandardOutput $LogFile `
    -RedirectStandardError $errFile `
    -PassThru

"Запущен прокси, PID $($proc.Id), порт $Port."
"  лог:    $LogFile"
"  ошибки: $errFile"

$elapsed = 0
while ($elapsed -lt $TimeoutSec) {
    Start-Sleep -Seconds 2
    $elapsed += 2
    if (Test-Health $Port) {
        "Прокси готов: http://localhost:$Port/health (за $elapsed сек)."
        exit 0
    }
}

Write-Error "Прокси не ответил на /health за $TimeoutSec сек. Смотри $errFile"
exit 1
