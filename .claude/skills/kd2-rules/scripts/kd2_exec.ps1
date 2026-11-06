<#
.SYNOPSIS
	execute_code к toolkit КД 2.0 — Windows/PowerShell-версія kd31_exec.sh.

.DESCRIPTION
	Серверний контекст: результат — через змінну `Результат`.
	Тіло BSL читається UTF-8 і передається JSON-файлом.

.PARAMETER BslPath
	Шлях до файлу з BSL-кодом.

.PARAMETER Out
	Файл для відповіді. Без нього відповідь іде в stdout.

.PARAMETER Port
	Порт toolkit. Типово 6003 або $env:KD2_PORT (у проєктах часто 7003).

.PARAMETER Channel
	Канал toolkit (кілька баз на одному проксі). Типово conv21 або $env:KD2_CHANNEL.

.PARAMETER PayloadOnly
	Не робити запит — лише показати JSON-payload.

.EXAMPLE
	.\kd2_exec.ps1 .\inspect.bsl out.json
#>
param(
	[Parameter(Mandatory = $true, Position = 0)][string]$BslPath,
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
if (-not (Test-Path $BslPath)) { throw "Немає файлу: $BslPath" }

$code = [IO.File]::ReadAllText((Resolve-Path $BslPath), [Text.Encoding]::UTF8)
$payload = @{ code = $code } | ConvertTo-Json -Compress
$tmp = [IO.Path]::GetTempFileName()
[IO.File]::WriteAllText($tmp, $payload, (New-Object Text.UTF8Encoding($false)))

try {
	if ($PayloadOnly) { Get-Content $tmp -Raw -Encoding UTF8; return }

	$url = "http://localhost:$Port/api/execute_code$channelQuery"
	$hdr = "Content-Type: application/json; charset=utf-8"
	if ($Out) {
		& curl.exe -s --max-time 60 -X POST $url -H $hdr --data-binary "@$tmp" -o $Out
		if ($LASTEXITCODE -ne 0) { throw "curl.exe код $LASTEXITCODE (toolkit на порту $Port живий?)" }
		"saved -> $Out (читати через Read: термінал псує кирилицю)"
	}
	else {
		& curl.exe -s --max-time 60 -X POST $url -H $hdr --data-binary "@$tmp"
		if ($LASTEXITCODE -ne 0) { throw "curl.exe код $LASTEXITCODE (toolkit на порту $Port живий?)" }
		""
	}
}
finally {
	Remove-Item $tmp -Force -ErrorAction SilentlyContinue
}
