# Рендер диапазона листа XLSX в PNG через Excel (для визуальной проверки макетов 1С).
#
# Пример:
#   .\tools\preview-xlsx.ps1 -Xlsx "work\ОтчетОстаткиПоДням\test\variant1-macket.xlsx" `
#     -Range "A1:E45" -Out "work\ОтчетОстаткиПоДням\test\preview-top.png"
param(
	[Parameter(Mandatory = $true)][string]$Xlsx,
	[Parameter(Mandatory = $true)][string]$Out,
	[string]$Range = "A1:E45",
	[int]$Sheet = 1
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$src = (Resolve-Path $Xlsx).Path
$png = [IO.Path]::GetFullPath((Join-Path (Get-Location).Path $Out))
$pngDir = Split-Path $png -Parent
if (-not (Test-Path $pngDir)) { New-Item -ItemType Directory -Path $pngDir | Out-Null }
if (Test-Path $png) { Remove-Item $png -Force }

$excel = New-Object -ComObject Excel.Application
$excel.Visible = $false
$excel.DisplayAlerts = $false
try {
	$wb = $excel.Workbooks.Open($src)
	$ws = $wb.Worksheets.Item($Sheet)
	$rng = $ws.Range($Range)
	# 1 = xlScreen, 2 = xlBitmap
	$rng.CopyPicture(1, 2) | Out-Null
	$chartObject = $ws.ChartObjects().Add(0, 0, [double]$rng.Width, [double]$rng.Height)
	$chartObject.Chart.Paste()
	$chartObject.Chart.Export($png, "PNG") | Out-Null
	$chartObject.Delete() | Out-Null
	$wb.Close($false)
}
finally {
	$excel.Quit()
	[void][Runtime.InteropServices.Marshal]::ReleaseComObject($excel)
}

Write-Host ("[OK] " + $png)
