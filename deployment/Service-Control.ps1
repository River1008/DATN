function Start-IrisBackgroundProcess {
    param([string]$Root, [string]$Exe, [string]$Arguments, [string]$Label)
    if ($Label -notmatch '^[a-z0-9_-]+$') { throw 'Nhan dich vu khong hop le.' }
    $runtime = Join-Path $Root '.runtime'
    New-Item -ItemType Directory -Force -Path "$runtime\logs" | Out-Null
    $ticket = Join-Path $runtime ('launch-' + [guid]::NewGuid().ToString('N') + '.json')
    $settings = @{root=$Root; exe=$Exe; arguments=$Arguments; result=$ticket; stdout="$runtime\logs\$Label.out.log"; stderr="$runtime\logs\$Label.err.log"}
    $data = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($settings | ConvertTo-Json -Compress)))
    $helper = @'
$ErrorActionPreference='Stop'
$s=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('__SETTINGS__')) | ConvertFrom-Json
$utf8=New-Object Text.UTF8Encoding($false)
try {
    $p=Start-Process -FilePath $s.exe -ArgumentList $s.arguments -WorkingDirectory $s.root -WindowStyle Hidden -PassThru -RedirectStandardOutput $s.stdout -RedirectStandardError $s.stderr
    [IO.File]::WriteAllText($s.result, (@{pid=$p.Id} | ConvertTo-Json -Compress), $utf8)
} catch {
    [IO.File]::WriteAllText($s.result, (@{error=$_.Exception.Message} | ConvertTo-Json -Compress), $utf8)
    exit 1
}
'@
    $helper = $helper.Replace('__SETTINGS__', $data)
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($helper))
    $powershell = "$env:WINDIR\System32\WindowsPowerShell\v1.0\powershell.exe"
    $environment = [string[]]@([Environment]::GetEnvironmentVariables().GetEnumerator() | Sort-Object Key | ForEach-Object { '{0}={1}' -f $_.Key,$_.Value })
    $startup = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ShowWindow=[uint16]0; CreateFlags=[uint32]0x08000400; EnvironmentVariables=$environment}
    $created = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine=('"' + $powershell + '" -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand ' + $encoded); CurrentDirectory=$Root; ProcessStartupInformation=$startup}
    if ($created.ReturnValue -ne 0) { throw "Khong tao duoc dich vu nen $Label (Windows/WMI $($created.ReturnValue))." }
    try {
        $deadline = (Get-Date).AddSeconds(15)
        do {
            if (Test-Path -LiteralPath $ticket) {
                try { $result = Get-Content -LiteralPath $ticket -Raw -Encoding UTF8 | ConvertFrom-Json } catch { $result = $null }
                if ($result) {
                    if ($result.error) { throw "Khong khoi dong duoc $Label : $($result.error)" }
                    [int]$serviceId = $result.pid
                    $serviceId | Set-Content (Join-Path $runtime "$Label.pid")
                    $process = Get-Process -Id $serviceId -ErrorAction SilentlyContinue
                    if (!$process) { throw "Dich vu $Label da thoat. Xem $runtime\logs\$Label.err.log." }
                    return $process
                }
            }
            Start-Sleep -Milliseconds 150
        } while ((Get-Date) -lt $deadline)
        throw "Het thoi gian khoi dong dich vu nen $Label."
    } finally { if (Test-Path -LiteralPath $ticket) { Remove-Item -LiteralPath $ticket -Force } }
}

function Get-IrisInstallationId([string]$Root) {
    $normalized = [IO.Path]::GetFullPath($Root).TrimEnd('\').Replace('\','/').ToLowerInvariant()
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($normalized)))).Replace('-','').ToLowerInvariant() }
    finally { $sha.Dispose() }
}

function Get-IrisCommandScope($Process, [string]$Root) {
    $command = [string]$Process.CommandLine
    $rootPrefix = [IO.Path]::GetFullPath($Root).TrimEnd('\') + '\'
    $tokens = @([regex]::Matches($command, '"[^"]*"|\S+') | ForEach-Object { $_.Value.Trim('"') })
    $recognized = ($tokens -join ' ') -match '(?i)(?:^|[\s\\/])main\.py(?:\s|$)|(?:^|\s)(?:ai_service\.)?main:app(?:\s|$)|ai_mock_server\.(?:js|php)(?:\s|$)'
    $explicitOther = $false
    $owned = $false
    if ($Process.ExecutablePath -and $Process.ExecutablePath.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) { $owned = $true }
    for ($i = 1; $i -lt $tokens.Count; $i++) {
        $token = $tokens[$i]
        $codePath = $token -match '(?i)\.pyw?$|(?:^|[\\/])ai_mock_server\.(?:js|php)$'
        $appDir = $null
        if ($token -eq '--app-dir' -and $i + 1 -lt $tokens.Count) { $appDir = $tokens[$i+1] }
        elseif ($token.StartsWith('--app-dir=')) { $appDir = $token.Substring(10) }
        if ($appDir) { $token = $appDir; $codePath = $true }
        if ($codePath -and [IO.Path]::IsPathRooted($token)) {
            $full = [IO.Path]::GetFullPath($token).TrimEnd('\')
            if ($full -eq $rootPrefix.TrimEnd('\') -or $full.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) { $owned = $true }
            else { $explicitOther = $true }
        }
    }
    return [pscustomobject]@{ recognized=[bool]$recognized; owned=$owned; explicit_other=$explicitOther }
}

function Write-IrisAIDiagnostic {
    param([string]$Root, [int]$Port, $Health, $Processes, [string]$Decision)
    try {
        $details = @($Processes | ForEach-Object {
            $scope = Get-IrisCommandScope $_ $Root
            [ordered]@{
                pid=[int]$_.ProcessId; parent_pid=[int]$_.ParentProcessId; name=$_.Name
                executable=$_.ExecutablePath; created_at=[string]$_.CreationDate
                command_available=[bool]$_.CommandLine; recognized_entrypoint=$scope.recognized
                executable_or_script_in_target=$scope.owned; explicit_other_script=$scope.explicit_other
            }
        })
        $data = [ordered]@{
            time=(Get-Date).ToString('o'); port=$Port; decision=$Decision
            service=$Health.service; release=$Health.release; installation_id=$Health.installation_id
            processes=$details
        }
        $logs = Join-Path $Root '.runtime\logs'
        New-Item -ItemType Directory -Force -Path $logs | Out-Null
        [IO.File]::WriteAllText((Join-Path $logs 'ai-startup-diagnostic.json'), ($data | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding($false)))
    } catch { Write-Host '[IRIS] Khong ghi duoc nhat ky chan doan AI; tiep tuc xu ly.' }
}

function Ensure-IrisAIReady {
    param([string]$Root, [string]$Python, [int]$Port = 8000, [int]$StartupTimeout = 120, [string]$Arguments = '')
    $base = "http://127.0.0.1:$Port"
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
    if ($listeners.Count) {
        try {
            & "$PSScriptRoot\Verify-Installation.ps1" -Root $Root -SkipWeb -ApiBaseUrl $base
            return
        } catch {
            Write-Host '[IRIS] AI dang chay chua dung ban/API. Dang xac minh tien trinh cu de khoi dong lai...'
            Write-Host "[IRIS] Ly do can khoi dong lai AI: $($_.Exception.Message)"
            Stop-IrisAIListener -Root $Root -Port $Port
        }
    }
    if (!$Arguments) { $Arguments = '"' + (Join-Path $Root 'ai_service\main.py') + '"' }
    $logs = Join-Path $Root '.runtime\logs'
    New-Item -ItemType Directory -Force -Path $logs | Out-Null
    Write-Host "[IRIS] Khoi dong AI moi tu thu muc da cai (cong $Port)."
    $started = Start-IrisBackgroundProcess -Root $Root -Exe $Python -Arguments $Arguments -Label 'ai'
    $deadline = (Get-Date).AddSeconds($StartupTimeout)
    $lastError = 'Chua co phan hoi HTTP'
    do {
        try {
            & "$PSScriptRoot\Verify-Installation.ps1" -Root $Root -SkipWeb -ApiBaseUrl $base
            Write-Host '[IRIS] AI moi da nap du API, dung phien ban va thu muc cai dat.'
            return
        } catch { $lastError = $_.Exception.Message }
        $started.Refresh()
        if ($started.HasExited) { throw "AI moi da thoat (exit $($started.ExitCode)). Xem $logs\ai.err.log. $lastError" }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    throw "AI moi chua san sang sau $StartupTimeout giay. Xem $logs\ai.err.log. $lastError"
}

function Stop-IrisAIListener([string]$Root, [int]$Port = 8000) {
    $base = "http://127.0.0.1:$Port"
    try { $health = Invoke-RestMethod "$base/health" -TimeoutSec 4 }
    catch { throw "Khong xac minh duoc AI tren cong $Port. Khong tu dung tien trinh la. Dong dich vu cu dang giu cong nay roi chay lai." }
    $isReal = $health.status -eq 'healthy' -and $health.service -like 'Iris Biometrics*'
    $isMock = $health.status -eq 'healthy' -and $health.service -like 'Iris AI Mock*'
    if (!$isReal -and !$isMock) { throw "Cong $Port thuoc ung dung khac. Bo cai khong dung ung dung nay." }
    if ($health.installation_id -and $health.installation_id -ne (Get-IrisInstallationId $Root)) {
        throw "AI cong $Port thuoc thu muc IRIS khac. Khong tu dung; hay dong dung AI cu hoac chon lai thu muc cai dat."
    }
    if ($isReal) {
        try { $schema = Invoke-RestMethod "$base/openapi.json" -TimeoutSec 4 }
        catch { throw 'Khong xac minh duoc cac API IRIS cua dich vu cu; khong dung tien trinh.' }
        foreach ($path in @('/api/enroll','/api/verify')) {
            if (!$schema.paths.PSObject.Properties[$path] -or !$schema.paths.PSObject.Properties[$path].Value.post) { throw 'Chu ky API khong dung IRIS; khong dung tien trinh.' }
        }
    }
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction Stop)
    $v4 = @($listeners | Where-Object { $_.LocalAddress -in @('127.0.0.1','0.0.0.0') })
    if ($v4.Count) { $listeners = $v4 }
    else { $listeners = @($listeners | Where-Object { $_.LocalAddress -eq '::' }) }
    $owners = @($listeners | Select-Object -ExpandProperty OwningProcess -Unique)
    if ($owners.Count -ne 1) { throw "Khong xac dinh duy nhat tien trinh AI tren cong $Port. Khong tu dung." }
    $listener = Get-CimInstance Win32_Process -Filter "ProcessId = $($owners[0])" -ErrorAction Stop
    if (!$listener -or $listener.Name -notmatch '^(?i:python(?:w|\d+(?:\.\d+)?)?|uvicorn|node|php)\.exe$') {
        throw "Tien trinh giu cong $Port khong phai AI IRIS da biet; khong tu dung."
    }
    $chain = New-Object System.Collections.Generic.List[object]
    $chain.Add($listener)
    $current = $listener
    for ($depth = 0; $depth -lt 4; $depth++) {
        if (!$current.ParentProcessId) { break }
        $parent = Get-CimInstance Win32_Process -Filter "ProcessId = $($current.ParentProcessId)" -ErrorAction SilentlyContinue
        if (!$parent -or $parent.Name -notmatch '^(?i:python(?:w|\d+(?:\.\d+)?)?|uvicorn)\.exe$' -or $parent.CreationDate -gt $current.CreationDate) { break }
        $scope = Get-IrisCommandScope $parent $Root
        $isSpawnWorker = $current.CommandLine -match 'multiprocessing\.spawn|spawn_main'
        if (!$scope.recognized -and !$scope.owned -and !$isSpawnWorker) { break }
        $chain.Add($parent)
        $current = $parent
    }
    $recognized = $false
    $owned = $false
    foreach ($process in $chain) {
        $scope = Get-IrisCommandScope $process $Root
        if ($scope.explicit_other) {
            Write-IrisAIDiagnostic $Root $Port $health $chain 'refused_explicit_other_installation'
            throw "AI PID $($process.ProcessId) chay ma tu thu muc khac. Khong tu dung; hay dong dung AI cu. Xem .runtime\logs\ai-startup-diagnostic.json."
        }
        if ($scope.recognized) { $recognized = $true }
        if ($scope.owned) { $owned = $true }
        if ($isMock -and $process.CommandLine -notmatch 'ai_mock_server\.(js|php)') { throw 'Khong xac minh duoc lenh chay mock cu; khong tu dung.' }
    }
    $identityMatches = $health.installation_id -and $health.installation_id -eq (Get-IrisInstallationId $Root)
    $legacyPython = $isReal -and !$health.installation_id -and $listener.Name -match '^(?i:python(?:w|\d+(?:\.\d+)?)?|uvicorn)\.exe$'
    if (!$recognized -and !$owned -and !$identityMatches -and !$legacyPython) {
        Write-IrisAIDiagnostic $Root $Port $health $chain 'refused_insufficient_evidence'
        throw "Khong du thong tin de dung AI PID $($listener.ProcessId). Xem .runtime\logs\ai-startup-diagnostic.json."
    }
    $decision = if ($identityMatches) { 'matched_installation_identity' } elseif ($owned) { 'matched_target_path' } elseif ($recognized) { 'matched_entrypoint' } else { 'verified_legacy_iris_python_listener' }
    Write-IrisAIDiagnostic $Root $Port $health $chain $decision
    Write-Host "[IRIS] Da xac minh AI IRIS dang giu cong $Port (PID $($listener.ProcessId)); khoi dong lai dich vu nay."
    $stopOrder = New-Object System.Collections.Generic.List[object]
    $known = @{}
    foreach ($index in (($chain.Count - 1)..0)) {
        $stopOrder.Add($chain[$index])
        $known[[int]$chain[$index].ProcessId] = $chain[$index]
    }
    $snapshot = @(Get-CimInstance Win32_Process -ErrorAction Stop)
    for ($depth = 0; $depth -lt 4; $depth++) {
        $added = $false
        foreach ($child in $snapshot) {
            if ($known.ContainsKey([int]$child.ProcessId) -or !$known.ContainsKey([int]$child.ParentProcessId)) { continue }
            if ($child.CreationDate -lt $known[[int]$child.ParentProcessId].CreationDate) { continue }
            if ($child.Name -notmatch '^(?i:python(?:w|\d+(?:\.\d+)?)?)\.exe$' -or $child.CommandLine -notmatch 'multiprocessing\.(spawn|resource_tracker)|spawn_main') { continue }
            $stopOrder.Add($child)
            $known[[int]$child.ProcessId] = $child
            $added = $true
        }
        if (!$added) { break }
    }
    foreach ($process in $stopOrder) {
        $fresh = Get-CimInstance Win32_Process -Filter "ProcessId = $($process.ProcessId)" -ErrorAction SilentlyContinue
        if (!$fresh) { continue }
        if ($fresh.CreationDate -ne $process.CreationDate) { throw 'PID da doi sang tien trinh khac; dung khoi dong lai de tranh dung nham.' }
        Write-Host "[IRIS] Dung AI cu da xac minh tren cong $Port (PID $($process.ProcessId), $($process.Name))."
        try { Stop-Process -Id $process.ProcessId -ErrorAction Stop }
        catch { throw "Khong dung duoc AI cu PID $($process.ProcessId). Hay dong dung cua so AI hoac mo bo cai bang Run as administrator." }
    }
    $deadline = (Get-Date).AddSeconds(12)
    do {
        if (!(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)) { return }
        Start-Sleep -Milliseconds 250
    } while ((Get-Date) -lt $deadline)
    throw "Cong $Port van bi giu sau khi dung AI cu. Co the co chuong trinh tu khoi dong lai; hay dong chuong trinh do."
}
