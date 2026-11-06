<#
.SYNOPSIS
	execute_query к toolkit КД 2.0 — Windows/PowerShell-версія прикладів curl зі SKILL.md.

.DESCRIPTION
	Навіщо окремий файл: у PowerShell 5.1 `curl` — це alias на Invoke-WebRequest,
	тому приклади `curl -sS -X POST ... -d '{...}'` у SKILL.md у PowerShell не працюють.
	Тут викликається саме curl.exe, а тіло запиту пишеться UTF-8-файлом
	(кирилиця в аргументах командного рядка б'ється на кодуванні консолі).

.PARAMETER Query
	Текст запиту 1С.

.PARAMETER Out
	Файл для відповіді. Без нього відповідь іде в stdout.

.PARAMETER Port
	Порт toolkit. Типово 6003 або $env:KD2_PORT (у проєктах часто 7003).

.PARAMETER Channel
	Канал toolkit (кілька баз на одному проксі). Типово conv21 або $env:KD2_CHANNEL.
	Порожній рядок = канал за замовчуванням проксі.

.PARAMETER PayloadOnly
	Не робити запит — лише показати JSON-payload.

.EXAMPLE
	.\kd2_query.ps1 "ВЫБРАТЬ КОЛИЧЕСТВО(*) КАК Кол ИЗ Справочник.Конвертации"

.EXAMPLE
	$env:KD2_PORT = 7003
	.\kd2_query.ps1 "ВЫБРАТЬ ПЕРВЫЕ 5 ПКО.Наименование ИЗ Справочник.ПравилаКонвертацииОбъектов КАК ПКО" out.json
#>
param(
	[Parameter(Mandatory = $true, Position = 0)][string]$Query,
	[Parameter(Position = 1)][string]$Out,
	[int]$Port = 0,
	[string]$Channel = '',
	[switch]$PayloadOnly
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

if ($Port -le 0) {
	$Port = if ($env:KD2_PORT) { [int]$env:KD2_PORT } else { 6003 }
}
if (-not $Channel) {
	$Channel = if ($env:KD2_CHANNEL) { $env:KD2_CHANNEL } else { 'conv21' }
}
$channelQuery = if ($Channel) { '?channel=' + [uri]::EscapeDataString($Channel) } else { '' }

$payload = @{ query = $Query } | ConvertTo-Json -Compress
$tmp = [IO.Path]::GetTempFileName()
[IO.File]::WriteAllText($tmp, $payload, (New-Object Text.UTF8Encoding($false)))

try {
	if ($PayloadOnly) { Get-Content $tmp -Raw -Encoding UTF8; return }

	$url = "http://localhost:$Port/api/execute_query$channelQuery"
	$hdr = "Content-Type: application/json; charset=utf-8"
	if ($Out) {
		& curl.exe -s --max-time 30 -X POST $url -H $hdr --data-binary "@$tmp" -o $Out
		if ($LASTEXITCODE -ne 0) { throw "curl.exe код $LASTEXITCODE (toolkit на порту $Port живий?)" }
		"saved -> $Out (читати через Read: термінал псує кирилицю)"
	}
	else {
		& curl.exe -s --max-time 30 -X POST $url -H $hdr --data-binary "@$tmp"
		if ($LASTEXITCODE -ne 0) { throw "curl.exe код $LASTEXITCODE (toolkit на порту $Port живий?)" }
		""
	}
}
finally {
	Remove-Item $tmp -Force -ErrorAction SilentlyContinue
}
