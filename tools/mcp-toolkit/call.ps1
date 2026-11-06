<#
.SYNOPSIS
    Вызов REST API 1C MCP Toolkit (прокси-режим) из PowerShell 5.1.

.DESCRIPTION
    Обёртка над http://localhost:<port>/api/<endpoint>?channel=<channel>.
    Решает три проблемы PS 5.1, из-за которых «просто curl» не работает:

      * `curl` — алиас на Invoke-WebRequest, а не curl.exe;
      * ответ сервера приходит в UTF-8 без charset, и PowerShell читает его
        как Latin-1 (кириллица превращается в «Ð¢Ð¸Ð¿»), поэтому тело
        декодируется вручную из сырых байт;
      * JSON тела запроса с кириллицей нужно отправлять байтами UTF-8,
        иначе 1С получает искажённый текст.

    Сервер должен быть запущен (см. AGENTS.md, раздел про MCP-toolkit):
        python -m onec_mcp_toolkit_proxy   (PORT=6003)

.PARAMETER Channel
    Идентификатор канала 1С-сессии: conv21 (КД 2.1), conv30 (КД 3.x), ...

.PARAMETER Endpoint
    Имя метода API: get_metadata, execute_query, execute_code, get_event_log,
    get_object_by_link, get_link_of_object, find_references_to_object,
    get_access_rights, get_bsl_syntax_help, restart_1c_session, close_1c_session.

.PARAMETER Body
    Хэш-таблица параметров; при наличии выполняется POST с JSON-телом.

.PARAMETER Query
    Хэш-таблица параметров строки запроса (для GET-методов).

.PARAMETER BaseUrl
    Адрес прокси, по умолчанию http://localhost:6003.

.PARAMETER Raw
    Вернуть ответ как текст, без разбора JSON и без вывода data.

.EXAMPLE
    .\tools\mcp-toolkit\call.ps1 -Channel conv21 -Endpoint get_metadata

.EXAMPLE
    .\tools\mcp-toolkit\call.ps1 -Channel conv21 -Endpoint get_metadata `
        -Query @{ meta_type = 'Справочник'; limit = 5 }

.EXAMPLE
    .\tools\mcp-toolkit\call.ps1 -Channel conv21 -Endpoint execute_query `
        -Body @{ query = 'ВЫБРАТЬ ПЕРВЫЕ 3 Ссылка, Наименование ИЗ Справочник.Конвертации' }
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$Channel,

    [Parameter(Mandatory = $true)]
    [string]$Endpoint,

    [hashtable]$Body,
    [hashtable]$Query,

    [string]$BaseUrl = 'http://localhost:6003',
    [int]$TimeoutSec = 180,

    [switch]$Raw
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$url = "$BaseUrl/api/${Endpoint}?channel=$([uri]::EscapeDataString($Channel))"
if ($Query) {
    foreach ($k in $Query.Keys) {
        $v = $Query[$k]
        if ($null -eq $v) { continue }
        $url += "&$([uri]::EscapeDataString($k))=$([uri]::EscapeDataString([string]$v))"
    }
}

$params = @{
    Uri             = $url
    UseBasicParsing = $true
    TimeoutSec      = $TimeoutSec
}

if ($Body) {
    $json = $Body | ConvertTo-Json -Compress -Depth 20
    $params.Method = 'Post'
    $params.Body = [Text.Encoding]::UTF8.GetBytes($json)
    $params.ContentType = 'application/json; charset=utf-8'
}

$resp = Invoke-WebRequest @params
$text = [Text.Encoding]::UTF8.GetString($resp.RawContentStream.ToArray())

if ($Raw) {
    return $text
}

try {
    $obj = $text | ConvertFrom-Json
} catch {
    # Не JSON (например, текст ошибки прокси) — отдаём как есть.
    return $text
}

if ($obj.PSObject.Properties.Name -contains 'success' -and -not $obj.success) {
    $err = $obj.error
    Write-Error ("Ошибка 1С: " + $(if ($err) { $err } else { $text }))
    exit 2
}

if ($obj.PSObject.Properties.Name -contains 'data' -and $obj.data -is [string]) {
    # data в формате TOON — это уже человекочитаемый текст, печатаем как есть.
    if ($obj.configuration) { $obj.configuration | ConvertTo-Json -Depth 6 }
    return $obj.data
}

$obj | ConvertTo-Json -Depth 12
