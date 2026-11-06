<#
.SYNOPSIS
    Остановка Python-прокси 1C MCP Toolkit.

.DESCRIPTION
    Находит процессы python, в командной строке которых есть
    `onec_mcp_toolkit_proxy`, и завершает их. 1С-сессии при этом не
    закрываются: они продолжат опрашивать порт и переподключатся, когда
    прокси снова поднимется (в журнале формы — «Контроль сервера»).

.PARAMETER Force
    Завершить процесс принудительно (Stop-Process -Force).

.EXAMPLE
    .\tools\mcp-toolkit\stop-proxy.ps1
#>
param(
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$procs = Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine -match 'onec_mcp_toolkit_proxy' }

if (-not $procs) {
    "Прокси не запущен (процесс с onec_mcp_toolkit_proxy не найден)."
    exit 0
}

foreach ($p in $procs) {
    try {
        if ($Force) { Stop-Process -Id $p.ProcessId -Force } else { Stop-Process -Id $p.ProcessId }
        "Остановлен процесс PID $($p.ProcessId)."
    } catch {
        "Не удалось остановить PID $($p.ProcessId): $($_.Exception.Message)"
    }
}
