# Налаштування середовища 1С8313 під платформу 8.3.13 і бази Acc_copy / UT_copy.
#
# Що робить (кожен крок можна пропустити ключем):
#   1. знаходить платформу 8.3.13 і прописує реальний шлях у конфіги, v8shim.json і скрипти;
#   2. прописує фактичний корінь проєкту (якщо папку перейменовано чи перенесено);
#   3. перевіряє набір навичок (.claude\skills — єдине джерело, без дублів vendor/);
#   4. перевіряє Python, v8unpack, Pillow, pwsh, git, node і COM-з'єднувач x86;
#      з -Install ставить відсутні Python / PowerShell 7 / Git через winget;
#   5. копіює shcntx_ru.hbk з 8.3.13 і будує офлайн-довідку API (tools\platform-api-83);
#   6. вивантажує обидві бази в XML (src\acc, src\ut) через 1cv8 DESIGNER;
#   7. читає версію формату, режим сумісності й режим запуску і перемикає генератори навичок;
#   8. рахує звичайні й керовані форми і пише звіт docs\env-8313.md.
#
# Запуск (звичайний користувач; права адміністратора потрібні лише для -RegisterCom):
#   powershell -NoProfile -ExecutionPolicy Bypass -File P:\o.pudov\1С8313\tools\setup-8313.ps1 `
#       -AccUser "Администратор" -UtUser "Администратор"
#
# Паролі передавати через -AccPassword / -UtPassword (не зберігаються ніде, крім пам'яті процесу).
param(
	[string]$AccBase = "P:\o.pudov\Acc_copy",
	[string]$UtBase = "P:\o.pudov\UT_copy",
	[string]$AccUser = "",
	[string]$AccPassword = "",
	[string]$UtUser = "",
	[string]$UtPassword = "",
	[string]$PlatformDir = "",      # напр. "C:\Program Files (x86)\1cv8\8.3.13.1690" — якщо автопошук не знайшов
	[switch]$Install,              # поставити відсутні Python / pwsh / Git через winget
	[switch]$RegisterCom,          # зареєструвати comcntr.dll (x86) — потрібні права адміністратора
	[switch]$SkipDump,
	[switch]$SkipApiIndex
)

$ErrorActionPreference = "Stop"
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$root = Split-Path $PSScriptRoot -Parent
$report = New-Object System.Collections.Generic.List[string]
function Say([string]$text, [string]$color = "Gray") { Write-Host $text -ForegroundColor $color; $report.Add($text) }
function Ok([string]$t)   { Say "  [OK]   $t" "Green" }
function Warn([string]$t) { Say "  [WARN] $t" "Yellow" }
function Bad([string]$t)  { Say "  [FAIL] $t" "Red" }

function Read-Utf8([string]$path) {
	$bytes = [IO.File]::ReadAllBytes($path)
	$bom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
	$text = if ($bom) { [Text.Encoding]::UTF8.GetString($bytes, 3, $bytes.Length - 3) } else { [Text.Encoding]::UTF8.GetString($bytes) }
	return @{ Text = $text; Bom = $bom }
}
function Write-Utf8([string]$path, [string]$text, [bool]$bom) {
	$enc = New-Object System.Text.UTF8Encoding($bom)
	[IO.File]::WriteAllText($path, $text, $enc)
}
function Replace-InProject([string]$old, [string]$new, [string[]]$include) {
	if ($old -eq $new) { return 0 }
	$count = 0
	$files = Get-ChildItem -Path $root -Recurse -File -Include $include -ErrorAction SilentlyContinue |
		Where-Object { $_.FullName -notmatch '\\(node_modules|\.git|src|tmp|\.cache)\\' }
	foreach ($f in $files) {
		$c = Read-Utf8 $f.FullName
		if ($c.Text.Contains($old)) {
			Write-Utf8 $f.FullName ($c.Text.Replace($old, $new)) $c.Bom
			$count++
		}
	}
	return $count
}

Say "== 1C8313: налаштування середовища ($(Get-Date -Format 'yyyy-MM-dd HH:mm'))" "Cyan"
Say "корінь проєкту: $root"

# ---------- 1. Платформа 8.3.13 ----------
Say "`n[1] Платформа 8.3.13" "Cyan"
if (-not $PlatformDir) {
	$cands = @()
	foreach ($pf in @("${env:ProgramFiles(x86)}\1cv8", "$env:ProgramFiles\1cv8")) {
		if ($pf -and (Test-Path $pf)) {
			$cands += Get-ChildItem $pf -Directory -Filter "8.3.13.*" | Where-Object { Test-Path (Join-Path $_.FullName "bin\1cv8.exe") }
		}
	}
	if ($cands.Count -gt 0) {
		$PlatformDir = ($cands | Sort-Object { [version]$_.Name } | Select-Object -Last 1).FullName
	}
}
if (-not $PlatformDir -or -not (Test-Path (Join-Path $PlatformDir "bin\1cv8.exe"))) {
	Bad "1cv8.exe 8.3.13 не знайдено. Вкажіть -PlatformDir 'C:\Program Files (x86)\1cv8\8.3.13.xxxx'"
	exit 1
}
$bin = Join-Path $PlatformDir "bin"
$x86 = $PlatformDir -like "*(x86)*"
Ok "платформа: $PlatformDir $(if ($x86) {'(x86)'} else {'(x64)'})"

$placeholder = "C:\Program Files (x86)\1cv8\8.3.13.0000"
$n1 = Replace-InProject $placeholder $PlatformDir @("*.ps1", "*.json", "*.md", "*.py", "*.cmd")
$n2 = Replace-InProject $placeholder.Replace("\", "\\") $PlatformDir.Replace("\", "\\") @("*.json")
Ok "шлях до платформи підставлено у файлах: $($n1 + $n2)"

$shimCfg = Join-Path $root "tools\v8shim\v8shim.json"
if (Test-Path $shimCfg) {
	$j = Get-Content $shimCfg -Raw -Encoding UTF8 | ConvertFrom-Json
	$j.real1cv8 = Join-Path $bin "1cv8.exe"
	Write-Utf8 $shimCfg ($j | ConvertTo-Json) $false
	Ok "v8shim.json → $($j.real1cv8)"
}

# ---------- 2. Корінь проєкту ----------
Say "`n[2] Корінь проєкту" "Cyan"
$declared = "P:\o.pudov\1С8313"
if ($root -ne $declared) {
	$n = Replace-InProject $declared $root @("*.ps1", "*.json", "*.md", "*.py", "*.cmd")
	$n += Replace-InProject $declared.Replace("\", "\\") $root.Replace("\", "\\") @("*.json")
	$n += Replace-InProject $declared.Replace("\", "/") $root.Replace("\", "/") @("*.json")
	Warn "проєкт лежить не в $declared — шляхи замінено на $root у $n файлах"
} else { Ok $root }

# ---------- 3. Навички ----------
Say "`n[3] Навички" "Cyan"
$skills = @(Get-ChildItem (Join-Path $root ".claude\skills") -Directory | Where-Object { Test-Path (Join-Path $_.FullName "SKILL.md") })
Ok "навичок у .claude\skills: $($skills.Count) (посилання .claude/skills/... уже переписано на .claude/skills/)"

# ---------- 4. Програми ----------
Say "`n[4] Програми" "Cyan"
function Has([string]$cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
if ($Install -and (Has "winget")) {
	if (-not (Has "python")) { winget install -e --id Python.Python.3.13 --scope user --accept-source-agreements --accept-package-agreements }
	if (-not (Has "pwsh"))   { winget install -e --id Microsoft.PowerShell --accept-source-agreements --accept-package-agreements }
	if (-not (Has "git"))    { winget install -e --id Git.Git --accept-source-agreements --accept-package-agreements }
	Warn "після winget перезапустіть термінал, щоб оновився PATH, і запустіть скрипт ще раз"
}
$py = if (Has "python") { "python" } elseif (Has "py") { "py" } else { $null }
if ($py) {
	Ok ("python: " + (& $py --version 2>&1))
	foreach ($mod in @("v8unpack", "PIL")) {
		& $py -c "import $mod" 2>$null
		if ($LASTEXITCODE -ne 0) {
			$pkg = if ($mod -eq "PIL") { "pillow" } else { $mod }
			Warn "немає Python-пакета $pkg — ставлю: $py -m pip install --user $pkg"
			& $py -m pip install --user $pkg 2>&1 | Select-Object -Last 1 | ForEach-Object { Say "         $_" }
		} else { Ok "python: $mod" }
	}
} else { Bad "Python не знайдено — потрібен для більшості навичок (запустіть з -Install або поставте Python 3.13)" }
if (Has "pwsh") { Ok "pwsh: $(pwsh -NoProfile -Command '$PSVersionTable.PSVersion.ToString()')" } else { Warn "PowerShell 7 (pwsh) не знайдено — частина скриптів навичок вимагає pwsh" }
if (Has "git")  { Ok "git: $(git --version)" } else { Warn "git не знайдено — потрібен лише для db-load-git" }
if (Has "node") { Ok "node: $(node --version)" } else { Warn "Node.js не знайдено — потрібен лише для web-test / Playwright" }
$ep = Get-ExecutionPolicy -Scope CurrentUser
if ($ep -in @("Restricted", "Undefined", "AllSigned")) {
	Set-ExecutionPolicy RemoteSigned -Scope CurrentUser -Force
	Ok "ExecutionPolicy (CurrentUser) → RemoteSigned"
} else { Ok "ExecutionPolicy (CurrentUser): $ep" }

# COM-з'єднувач потрібен db-query; реєструється розрядністю платформи
$comDll = Join-Path $bin "comcntr.dll"
$comOk = $false
try {
	$psCom = if ($x86) { "$env:WINDIR\SysWOW64\WindowsPowerShell\v1.0\powershell.exe" } else { "powershell.exe" }
	$probe = & $psCom -NoProfile -Command "try { New-Object -ComObject V83.COMConnector | Out-Null; 'ok' } catch { 'no' }"
	$comOk = ($probe -eq "ok")
} catch {}
if ($comOk) { Ok "V83.COMConnector зареєстровано" }
elseif ($RegisterCom) {
	$regsvr = if ($x86) { "$env:WINDIR\SysWOW64\regsvr32.exe" } else { "$env:WINDIR\System32\regsvr32.exe" }
	Start-Process $regsvr -ArgumentList "/s `"$comDll`"" -Verb RunAs -Wait
	Ok "comcntr.dll зареєстровано ($regsvr)"
} else {
	$regsvr = if ($x86) { "C:\Windows\SysWOW64\regsvr32.exe" } else { "C:\Windows\System32\regsvr32.exe" }
	Warn "V83.COMConnector не зареєстровано (потрібен для db-query). Від адміністратора: $regsvr `"$comDll`""
}

# ---------- 5. Довідка API 8.3.13 ----------
Say "`n[5] Офлайн-довідка API (Синтакс-Помічник 8.3.13)" "Cyan"
$apiDir = Join-Path $root "tools\platform-api-83"
$hbkDir = Join-Path $apiDir "hbk"
$hbkSrc = Join-Path $bin "shcntx_ru.hbk"
if (Test-Path $hbkSrc) {
	New-Item -ItemType Directory -Force $hbkDir | Out-Null
	Copy-Item $hbkSrc $hbkDir -Force
	$uk = Join-Path $bin "shcntx_uk.hbk"; if (Test-Path $uk) { Copy-Item $uk $hbkDir -Force }
	Ok "скопійовано shcntx_ru.hbk → tools\platform-api-83\hbk"
} else { Warn "немає $hbkSrc (Синтакс-Помічник не встановлено разом із платформою?)" }
if (-not $SkipApiIndex -and $py -and (Test-Path (Join-Path $hbkDir "shcntx_ru.hbk"))) {
	Push-Location $apiDir
	try {
		& $py extract-hbk.py | Select-Object -Last 1 | ForEach-Object { Say "         $_" }
		& $py build-index.py | Select-Object -Last 1 | ForEach-Object { Say "         $_" }
		if (Test-Path "index.json") { Ok "index.json зібрано" } else { Bad "index.json не зібрано" }
	} finally { Pop-Location }
}

# ---------- 6. Вигрузка баз ----------
$bases = @(
	@{ Id = "acc"; Path = $AccBase; User = $AccUser; Pwd = $AccPassword },
	@{ Id = "ut";  Path = $UtBase;  User = $UtUser;  Pwd = $UtPassword }
)
$v8 = Join-Path $bin "1cv8.exe"
if (-not $SkipDump) {
	Say "`n[6] Вигрузка конфігурацій у XML (1cv8 DESIGNER /DumpConfigToFiles)" "Cyan"
	foreach ($b in $bases) {
		if (-not (Test-Path (Join-Path $b.Path "1Cv8.1CD"))) { Bad "$($b.Id): немає $($b.Path)\1Cv8.1CD"; continue }
		$out = Join-Path $root "src\$($b.Id)"
		New-Item -ItemType Directory -Force $out | Out-Null
		$log = Join-Path $root "tmp\dump-$($b.Id).log"
		New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
		$dumpArgs = @("DESIGNER", "/F`"$($b.Path)`"", "/DisableStartupDialogs", "/DisableStartupMessages",
			"/DumpConfigToFiles", "`"$out`"", "-Format", "Hierarchical", "/Out", "`"$log`"")
		if ($b.User) { $dumpArgs += "/N`"$($b.User)`"" }
		if ($b.Pwd)  { $dumpArgs += "/P`"$($b.Pwd)`"" }
		Say "  $($b.Id): вивантажую $($b.Path) → $out (це може тривати 5–20 хв)..."
		$p = Start-Process $v8 -ArgumentList $dumpArgs -Wait -PassThru -WindowStyle Hidden
		$logText = if (Test-Path $log) { Get-Content $log -Raw -Encoding Default } else { "" }
		if ($p.ExitCode -eq 0 -and (Test-Path (Join-Path $out "Configuration.xml"))) { Ok "$($b.Id): вигрузку завершено" }
		else { Bad "$($b.Id): код $($p.ExitCode). Лог: $log`n$logText" }
	}
}

# ---------- 7. Формат, режим сумісності, режим запуску ----------
Say "`n[7] Формат вигрузки і режими" "Cyan"
$facts = @{}
foreach ($b in $bases) {
	$cfg = Join-Path $root "src\$($b.Id)\Configuration.xml"
	if (-not (Test-Path $cfg)) { Warn "$($b.Id): немає вигрузки — пропускаю"; continue }
	$x = (Read-Utf8 $cfg).Text
	$fv = if ($x -match '<MetaDataObject[^>]*\sversion="([^"]+)"') { $Matches[1] } else { "?" }
	$cm = if ($x -match '<CompatibilityMode>([^<]+)</CompatibilityMode>') { $Matches[1] } else { "?" }
	$rm = if ($x -match '<DefaultRunMode>([^<]+)</DefaultRunMode>') { $Matches[1] } else { "?" }
	$nm = if ($x -match '<Name>([^<]+)</Name>') { $Matches[1] } else { "?" }
	$ver = if ($x -match '<Version>([^<]*)</Version>') { $Matches[1] } else { "" }
	$langs = ([regex]::Matches($x, '<Language>([^<]+)</Language>') | ForEach-Object { $_.Groups[1].Value }) -join ", "
	$forms = Get-ChildItem (Join-Path $root "src\$($b.Id)") -Recurse -Filter "*.xml" -File |
		Where-Object { $_.Directory.Name -eq "Forms" } |
		ForEach-Object { if ((Get-Content $_.FullName -Raw -Encoding UTF8) -match '<FormType>(\w+)</FormType>') { $Matches[1] } else { "?" } }
	$ord = @($forms | Where-Object { $_ -eq "Ordinary" }).Count
	$man = @($forms | Where-Object { $_ -eq "Managed" }).Count
	$facts[$b.Id] = @{ Format = $fv; Compat = $cm }
	Ok "$($b.Id): $nm $ver | формат $fv | режим сумісності $cm | запуск $rm | мови: $langs | форм: звичайних $ord, керованих $man"
}
if ($facts.ContainsKey("acc") -and $facts.ContainsKey("ut") -and $facts.acc.Format -ne $facts.ut.Format) {
	Warn "бази вивантажено в різних форматах ($($facts.acc.Format) / $($facts.ut.Format)) — генератори беруть формат із вигрузки, запасне значення — з acc"
}
$srcFor = if ($facts.ContainsKey("acc")) { "acc" } elseif ($facts.ContainsKey("ut")) { "ut" } else { $null }
if ($srcFor -and $py) {
	& $py (Join-Path $root "tools\set-format-version.py") --detect (Join-Path $root "src\$srcFor") | ForEach-Object { Say "  $_" }
	if ($facts[$srcFor].Compat -ne "Version8_2_13") { Warn "режим сумісності $($facts[$srcFor].Compat), а правила 1c-compat-8213 написані під Version8_2_13 — перевірте навичку" }
}

# ---------- 8. Індекси вигрузок і звіт ----------
Say "`n[8] Індекси вигрузок" "Cyan"
foreach ($id in $facts.Keys) {
	try {
		& (Join-Path $root "tools\rebuild-index.ps1") -ConfigPath (Join-Path $root "src\$id") -OutFile ".cache\$id-index.json" -Force | Out-Null
		Ok "$id`: .cache\$id-index.json"
	} catch { Warn "$id`: індекс не зібрано — $($_.Exception.Message)" }
}

$reportPath = Join-Path $root "docs\env-8313.md"
$body = "# Стан середовища 1С8313`n`n" + '```' + "`n" + ($report -join "`n") + "`n" + '```' + "`n"
Write-Utf8 $reportPath $body $true
Say "`nЗвіт: $reportPath" "Cyan"
