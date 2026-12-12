[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$SourceDirectory,
    [Parameter(Mandatory=$true)][string]$Destination,
    [switch]$ApplyOnly
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$utf8 = New-Object Text.UTF8Encoding($false)
try { [Console]::OutputEncoding = $utf8 } catch { }
$lock = $null
$backup = $null
$applied = New-Object System.Collections.Generic.List[object]
$migratedConfig = $false
$copyComplete = $false
$currentRelative = $null
$unchanged = 0
function Info($message) { Write-Output "[IRIS] $message" }
function Json-Write($path, $value) { [IO.File]::WriteAllText($path, ($value | ConvertTo-Json -Depth 12), $utf8) }
function Set-CodeWritable($path) {
    $attributes = [IO.File]::GetAttributes($path)
    if ($attributes -band [IO.FileAttributes]::ReadOnly) {
        [IO.File]::SetAttributes($path, ($attributes -band (-bnot [IO.FileAttributes]::ReadOnly)))
    }
}
function Restore-CodeAttributes($path, $attributes) {
    if ([int][IO.File]::GetAttributes($path) -ne [int]$attributes) {
        [IO.File]::SetAttributes($path, [IO.FileAttributes]$attributes)
    }
}
function Publish-CodeFile($from, $pending, $to, $existed, $expectedHash, $relative) {
    $lastFailure = $null
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        try {
            if ($existed) {
                Set-CodeWritable $to
                try {
                    [IO.File]::Replace($pending, $to, [NullString]::Value)
                } catch {
                    [IO.File]::Copy($from, $to, $true)
                    Info "Ghi de noi dung da sao luu (khong xoa/doi ten tep): $relative"
                }
            } else {
                [IO.File]::Move($pending, $to)
            }
            if ((Get-FileHash -LiteralPath $to -Algorithm SHA256).Hash -ne $expectedHash) {
                throw "SHA256 khong khop sau khi ghi: $relative"
            }
            return
        } catch {
            $lastFailure = $_.Exception.GetBaseException()
            if ($attempt -lt 3) { Start-Sleep -Milliseconds (200 * $attempt) }
        }
    }
    $nativeCode = $lastFailure.HResult -band 0xffff
    throw "Khong ghi duoc tep '$relative' (Win32 $nativeCode): $($lastFailure.Message). Dong AI/web va ung dung dang mo tep nay roi thu lai. Neu thieu quyen ghi, chay bo cai bang Run as administrator. Khong xoa database hoac du lieu de sua loi nay."
}
function Check-PlainPath($path) {
    $item = $path
    while ($item) {
        if ((Test-Path -LiteralPath $item) -and ((Get-Item -LiteralPath $item -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Khong cap nhat qua shortcut/junction/symlink: $item"
        }
        $parent = Split-Path $item -Parent
        if ($parent -eq $item) { break }
        $item = $parent
    }
}
function Resolve-Child($root, $relative) {
    if (!$relative -or $relative.Contains('\') -or $relative -match '(^/|:|(^|/)\.\.?(/|$))') { throw "Duong dan goi cai khong hop le: $relative" }
    $full = [IO.Path]::GetFullPath((Join-Path $root $relative.Replace('/', '\')))
    if (!$full.StartsWith($root.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'File vuot ra ngoai thu muc cai dat.' }
    return $full
}
function Check-CodePath($relative) {
    $allowed = $relative -match '^(index\.php|requirements\.txt|release\.json|(?:CAI_DAT_VA_CHAY|KIEM_TRA_MOI_TRUONG|START_SYSTEM|START_AI_SERVER|START_WEB_ADMIN)\.bat)$' -or
        $relative -match '^ai_service/(main|gemini_helper)\.py$' -or
        $relative -match '^ai_service/core/[A-Za-z0-9_]+\.py$' -or
        $relative -match '^ai_service/models/(face_mesh_192\.onnx|face_mesh_(LICENSE|SOURCE)\.txt)$' -or
        $relative -match '^web_admin/(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.(php|js|css|png|jpg|jpeg|svg|ico|woff2?)$' -or
        $relative -match '^deployment/[A-Za-z0-9_.-]+\.(ps1|php|py|sql|json|txt|md)$'
    if (!$allowed -or $relative -match '(^|/)(uploads?|backups?|data|tests)(/|$)' -or $relative -match 'iris_database') {
        throw "Goi cai chua file khong duoc phep ghi de: $relative"
    }
}
function Stop-ProjectServices($root) {
    $stopped = @()
    $escaped = [regex]::Escape($root.TrimEnd('\')) + '[\\/]'
    foreach ($p in @(Get-CimInstance Win32_Process -ErrorAction Stop)) {
        if (!$p.CommandLine -or !$p.ExecutablePath) { continue }
        $isAI = $p.Name -match '^python(?:w)?\.exe$' -and $p.CommandLine -match 'ai_service[\\/]main\.py'
        $isWeb = $p.Name -eq 'php.exe' -and $p.CommandLine -match '(?:^|\s)-S\s'
        if (($isAI -or $isWeb) -and ($p.CommandLine -match $escaped -or $p.ExecutablePath -match $escaped)) {
            Info "Dung dich vu cua thu muc dich (PID $($p.ProcessId))."
            Stop-Process -Id $p.ProcessId -ErrorAction Stop
            $stopped += [int]$p.ProcessId
        }
    }
    foreach ($idToWait in $stopped) { Wait-Process -Id $idToWait -Timeout 15 -ErrorAction SilentlyContinue }
}
try {
    $source = [IO.Path]::GetFullPath($SourceDirectory).TrimEnd('\')
    $target = [IO.Path]::GetFullPath($Destination).TrimEnd('\')
    if ($target -eq [IO.Path]::GetPathRoot($target).TrimEnd('\') -or $target -eq $source -or
        $target.StartsWith($source + '\', [StringComparison]::OrdinalIgnoreCase) -or
        $source.StartsWith($target + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Hay chon thu muc du an rieng, khong chon o dia goc/thu muc bo cai.' }
    Check-PlainPath $target
    if ((Test-Path -LiteralPath $target) -and !(Test-Path -LiteralPath $target -PathType Container)) { throw 'Dich cai dat phai la thu muc.' }
    if ((Test-Path -LiteralPath $target) -and @(Get-ChildItem -LiteralPath $target -Force).Count -gt 0 -and
        !(Test-Path -LiteralPath "$target\web_admin\login.php") -and !(Test-Path -LiteralPath "$target\ai_service\main.py")) {
        throw 'Thu muc nay co du lieu nhung khong phai thu muc goc IRIS. Chon thu muc chua web_admin va ai_service, hoac thu muc moi rong.'
    }
    $manifestFile = Join-Path $source 'install-manifest.json'
    $manifest = Get-Content -LiteralPath $manifestFile -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($manifest.application -ne 'iris-lab-security' -or $manifest.format -ne 1 -or
        $manifest.version -notmatch '^[A-Za-z0-9._-]{1,64}$' -or @($manifest.files).Count -lt 10) { throw 'Manifest bo cai khong hop le.' }
    $seen = @{}
    foreach ($entry in $manifest.files) {
        $relative = [string]$entry.path
        Check-CodePath $relative
        if ($seen.ContainsKey($relative)) { throw "Trung duong dan goi cai: $relative" }
        $seen[$relative] = $true
        $from = Resolve-Child $source $relative
        $to = Resolve-Child $target $relative
        Check-PlainPath $from
        Check-PlainPath $to
        if (!(Test-Path -LiteralPath $from -PathType Leaf) -or $entry.sha256 -notmatch '^[a-fA-F0-9]{64}$' -or
            (Get-FileHash -LiteralPath $from -Algorithm SHA256).Hash -ne $entry.sha256) { throw "File bi thieu/chep hong: $relative. Hay chep lai bo cai day du." }
        if ((Test-Path -LiteralPath $to) -and !(Test-Path -LiteralPath $to -PathType Leaf)) { throw "Duong dan file dang la thu muc: $to" }
    }
    foreach ($required in @('ai_service/main.py','ai_service/core/active_liveness.py','ai_service/models/face_mesh_192.onnx','ai_service/models/face_mesh_LICENSE.txt','ai_service/models/face_mesh_SOURCE.txt','web_admin/login.php','web_admin/assets/js/active_liveness.js','web_admin/assets/js/enrollment_capture.js','deployment/Setup.ps1','deployment/Verify-Installation.ps1','deployment/Service-Control.ps1','release.json')) {
        if (!$seen.ContainsKey($required)) { throw "Bo cai thieu thanh phan bat buoc: $required" }
    }
    $release = Get-Content -LiteralPath (Join-Path $source 'release.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($release.version -ne $manifest.version) { throw 'Phien ban manifest va ung dung khong khop.' }
    Check-PlainPath "$target\.runtime"
    Check-PlainPath "$target\.runtime\backups"
    Check-PlainPath "$target\.runtime\config.json"
    New-Item -ItemType Directory -Path "$target\.runtime" -Force | Out-Null
    $lock = [IO.File]::Open("$target\.runtime\update.lock", [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    $stamp = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0,8)
    $backup = "$target\.runtime\backups\$stamp"
    New-Item -ItemType Directory -Path "$backup\files" -Force | Out-Null
    Info "Cai/cap nhat ban $($manifest.version) vao: $target"
    Info "Giu nguyen database, mau mong mat, .env va moi truong Python/PHP. Sao luu code: $backup"

    $localConfig = "$target\.runtime\config.json"
    $legacySettings = @{}
    if (!(Test-Path -LiteralPath $localConfig) -and (Test-Path -LiteralPath "$target\web_admin\config.php")) {
        $legacy = Get-Content -LiteralPath "$target\web_admin\config.php" -Raw -Encoding UTF8
        $pattern = 'define\s*\(\s*[''"](?<key>DB_HOST|DB_PORT|DB_USER|DB_PASS|DB_NAME)[''"]\s*,\s*(?:''(?<single>(?:\\.|[^''\\])*)''|"(?<double>(?:\\.|[^"\\])*)"|(?<number>\d+))\s*\)'
        foreach ($match in [regex]::Matches($legacy, $pattern)) {
            $value = $match.Groups['number'].Value
            if ($match.Groups['single'].Success) { $value = $match.Groups['single'].Value.Replace("\'", "'").Replace('\\', '\') }
            if ($match.Groups['double'].Success) {
                $value = $match.Groups['double'].Value
                if ($value -match '[$\\]') { throw 'Cau hinh PHP cu co bieu thuc dac biet. Chuyen DB_* sang .runtime/config.json truoc khi cap nhat.' }
            }
            $legacySettings[$match.Groups['key'].Value] = $value
        }
        $defines = [regex]::Matches($legacy, 'define\s*\(\s*[''"](?<key>DB_HOST|DB_PORT|DB_USER|DB_PASS|DB_NAME)[''"]')
        if ($defines.Count -ne $legacySettings.Count) { throw 'Khong doc duoc het cau hinh database cu; dung cap nhat de giu nguyen cau hinh.' }
    }
    Stop-ProjectServices $target
    if ($legacySettings.Count) { Json-Write $localConfig $legacySettings; $migratedConfig = $true; Info 'Da giu cau hinh DB cu trong .runtime/config.json.' }
    foreach ($entry in $manifest.files) {
        $relative = [string]$entry.path
        $currentRelative = $relative
        $from = Resolve-Child $source $relative
        $to = Resolve-Child $target $relative
        $saved = Resolve-Child "$backup\files" $relative
        $existed = Test-Path -LiteralPath $to
        if ($existed -and (Get-FileHash -LiteralPath $to -Algorithm SHA256).Hash -eq $entry.sha256) {
            $unchanged++
            continue
        }
        $originalAttributes = if ($existed) { [int][IO.File]::GetAttributes($to) } else { $null }
        if ($existed) {
            New-Item -ItemType Directory -Path (Split-Path $saved -Parent) -Force | Out-Null
            [IO.File]::Copy($to, $saved, $false)
        }
        $originalHash = if ($existed) { (Get-FileHash -LiteralPath $saved -Algorithm SHA256).Hash } else { $null }
        $record = [pscustomobject]@{ path=$relative; existed=$existed; sha256=$entry.sha256; original_sha256=$originalHash; original_attributes=$originalAttributes }
        $applied.Add($record)
        Json-Write "$backup\restore-manifest.json" @{version=$manifest.version; files=@($applied.ToArray()); migrated_config=$migratedConfig}
        New-Item -ItemType Directory -Path (Split-Path $to -Parent) -Force | Out-Null
        $pending = $to + '.iris-update-' + [guid]::NewGuid().ToString('N')
        try {
            [IO.File]::Copy($from, $pending, $false)
            Publish-CodeFile $from $pending $to $existed $entry.sha256 $relative
        } finally {
            if ($existed -and (Test-Path -LiteralPath $to)) { Restore-CodeAttributes $to $originalAttributes }
            if (Test-Path -LiteralPath $pending) { Remove-Item -LiteralPath $pending -Force }
        }
    }
    $currentRelative = $null
    $copyComplete = $true
    Json-Write "$target\.runtime\installed-release.json" @{version=$manifest.version; installed_at=(Get-Date).ToString('o'); backup=$backup; state='code_installed'}
    Info "Da kiem SHA256: cap nhat $($applied.Count) file, giu nguyen $unchanged file da dung phien ban."
    if (!$ApplyOnly) {
        Info 'Kiem tra/cai moi truong con thieu va khoi dong ban moi. Lan dau co the can Internet va vai phut.'
        $ps = "$env:WINDIR\System32\WindowsPowerShell\v1.0\powershell.exe"
        & $ps -NoProfile -ExecutionPolicy Bypass -File "$target\deployment\Setup.ps1" -NoBrowser
        if ($LASTEXITCODE -ne 0) {
            Json-Write "$target\.runtime\installed-release.json" @{version=$manifest.version; backup=$backup; state='startup_failed'}
            Info 'Code da cap nhat; he thong CHUA khoi dong dat. Xem loi phia tren va .runtime\logs\setup.log. Du lieu cu van duoc giu.'
            exit 2
        }
        Json-Write "$target\.runtime\installed-release.json" @{version=$manifest.version; backup=$backup; state='startup_verified'}
    }
    Info 'HOAN TAT. Mo CAI_DAT_VA_CHAY.bat trong thu muc da chon cho nhung lan su dung sau.'
    exit 0
} catch {
    $detail = $_.Exception.Message
    if ($currentRelative) { Write-Output "[LOI] Tep '$currentRelative': $detail" }
    else { Write-Output "[LOI] $detail" }
    if (!$copyComplete -and $applied.Count) {
        Info 'Dang phuc hoi code ve truoc lan cap nhat...'
        $restoreFailed = $false
        for ($i = $applied.Count - 1; $i -ge 0; $i--) {
            $entry = $applied[$i]
            try {
                $to = Resolve-Child $target $entry.path
                if ($entry.existed) {
                    if (!(Test-Path -LiteralPath $to) -or (Get-FileHash -LiteralPath $to -Algorithm SHA256).Hash -ne $entry.original_sha256) {
                        if (Test-Path -LiteralPath $to) { Set-CodeWritable $to }
                        [IO.File]::Copy((Resolve-Child "$backup\files" $entry.path), $to, $true)
                    }
                    Restore-CodeAttributes $to $entry.original_attributes
                }
                elseif (Test-Path -LiteralPath $to) { Remove-Item -LiteralPath $to -Force }
            } catch { $restoreFailed=$true; Write-Output "[LOI PHUC HOI] $($_.Exception.Message)" }
        }
        if (!$restoreFailed) { Info 'Da phuc hoi code cu. Hay chay lai CAI_DAT_VA_CHAY.bat de mo lai dich vu cu neu can.' }
        else { Info "Chua phuc hoi day du; giu nguyen thu muc sao luu: $backup" }
    }
    if (!$copyComplete -and $migratedConfig) { Remove-Item -LiteralPath $localConfig -Force -ErrorAction SilentlyContinue }
    exit 1
} finally { if ($lock) { $lock.Dispose() } }
