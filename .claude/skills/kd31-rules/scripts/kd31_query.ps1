<#
.SYNOPSIS
	execute_query к toolkit КД 3.1 — Windows/PowerShell-версія kd31_query.sh.

.DESCRIPTION
	Навіщо окремий файл: у PowerShell 5.1 `curl` — це alias на Invoke-WebRequest,
	тому приклади з `curl -sS -X POST ...` у SKILL.md у PowerShell не працюють.
	Тут викликається саме curl.exe, а тіло запиту пишеться UTF-8-файлом
	(кирилиця в аргументах командного рядка б'ється на кодуванні консолі).

.PARAMETER Query
	Текст запиту 1С.

.PARAMETER Out
	Файл для відповіді. Без нього відповідь іде в stdout.

.PARAMETER Port
	Порт toolkit. Типово 6011 або $env:KD31_PORT.

.PARAMETER Channel
	Канал toolkit (кілька баз на одному проксі). Типово conv30 або $env:KD31_CHANNEL.
	У цьому проєкті КД 3.0 живе на спільному проксі :6003, тому:
	-Port 6003 -Channel conv30.

.PARAMETER PayloadOnly
	Не робити запит — лише показати JSON-payload (перевірка кодування).

.EXAMPLE
	.\kd31_query.ps1 "ВЫБРАТЬ КОЛИЧЕСТВО(*) КАК Кол ИЗ Справочник.Конвертации"

.EXAMPLE
	.\kd31_query.ps1 "ВЫБРАТЬ ПЕРВЫЕ 5 Конв.Код ИЗ Справочник.Конвертации КАК Конв" out.json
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
	$Port = if ($env:KD31_PORT) { [int]$env:KD31_PORT } else { 6011 }
}
if (-not $Channel) {
	$Channel = if ($env:KD31_CHANNEL) { $env:KD31_CHANNEL } else { 'conv30' }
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
