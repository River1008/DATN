[CmdletBinding()]
param([switch]$CheckOnly, [switch]$NoStart, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = New-Object Text.UTF8Encoding($false) } catch { }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Root = Split-Path $PSScriptRoot -Parent
$Runtime = Join-Path $Root '.runtime'
. "$PSScriptRoot\Service-Control.ps1"
Set-Location $Root
$Failures = New-Object System.Collections.Generic.List[string]
function Info($Text) { Write-Host "[IRIS] $Text" -ForegroundColor Cyan }
function Missing($Text) { $Failures.Add($Text); Write-Host "[THIEU/LOI] $Text" -ForegroundColor Yellow }
function Fetch($Url, $Destination, $Sha = '', $Publisher = '') {
    New-Item -ItemType Directory -Force (Split-Path $Destination -Parent) | Out-Null
    if (!(Test-Path $Destination)) {
        Info "Dang tai $(Split-Path $Destination -Leaf)..."
        $part = "$Destination.part"
        Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $part -TimeoutSec 600
        Move-Item -LiteralPath $part -Destination $Destination -Force
    }
    if ($Sha -and (Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash -ne $Sha) {
        Remove-Item -LiteralPath $Destination
        throw 'SHA256 khong khop. Da xoa goi tai; hay chay lai.'
    }
    if ($Publisher) {
        $sig = Get-AuthenticodeSignature -LiteralPath $Destination
        if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notlike "*$Publisher*") {
            throw "Chu ky so khong hop le: $Destination"
        }
    }
}
function Native($Exe, $Arguments) {
    $ErrorActionPreference = 'Continue'
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Lenh that bai (exit $LASTEXITCODE): $Exe" }
}
function Listening($Port) {
    $client = New-Object Net.Sockets.TcpClient
    try { $t = $client.ConnectAsync('127.0.0.1', [int]$Port); return ($t.Wait(600) -and $client.Connected) }
    catch { return $false } finally { $client.Dispose() }
}
function Launch($Exe, $Arguments, $Label) {
    return Start-IrisBackgroundProcess -Root $Root -Exe $Exe -Arguments $Arguments -Label $Label
}
function Wait-Http($Url, $Seconds, $Validate) {
    $end = (Get-Date).AddSeconds($Seconds)
    do {
        try { $r = Invoke-WebRequest -UseBasicParsing $Url -TimeoutSec 3; if (& $Validate $r) { return $true } }
        catch { }
        Start-Sleep -Milliseconds 700
    } while ((Get-Date) -lt $end)
    return $false
}
try {
    if (![Environment]::Is64BitOperatingSystem) { throw 'Can Windows 64-bit.' }
    Info 'Kiem tra moi truong Windows x64 (khong can sua PATH).'
    if ($CheckOnly -and (!(Test-Path "$env:WINDIR\System32\vcruntime140.dll") -or !(Test-Path "$env:WINDIR\System32\msvcp140.dll"))) {
        Missing 'Thieu Microsoft Visual C++ x64 Runtime; chay bo cai de bo sung.'
    }
    if (!$CheckOnly) {
        New-Item -ItemType Directory -Force "$Runtime\logs" | Out-Null
        Start-Transcript -Path "$Runtime\logs\setup.log" -Append | Out-Null
        if (!(Test-Path "$env:WINDIR\System32\vcruntime140.dll") -or !(Test-Path "$env:WINDIR\System32\msvcp140.dll")) {
            $vc = "$Runtime\downloads\vc_redist.x64.exe"
            Fetch 'https://aka.ms/vs/17/release/vc_redist.x64.exe' $vc '' 'Microsoft Corporation'
            $p = Start-Process $vc -ArgumentList '/install /quiet /norestart' -Wait -PassThru
            if ($p.ExitCode -notin @(0,1638,3010)) { throw "VC++ install exit $($p.ExitCode); xem quyen quan tri Windows." }
            if ($p.ExitCode -eq 3010) { throw 'VC++ da cai; khoi dong lai Windows roi chay lai.' }
        }
    }

    $phpPath = Get-Command php.exe -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source
    $Php = $null
    foreach ($candidate in @("$Runtime\php\php.exe", $phpPath, 'C:\xampp\php\php.exe')) {
        if ($candidate -and (Test-Path $candidate)) {
            try {
                $result = & $candidate "$PSScriptRoot\probe_php.php" 2>$null
                if ($LASTEXITCODE -eq 0) { $Php = $candidate; break }
            } catch { }
        }
    }
    if (!$Php -and !$CheckOnly) {
        $manifest = Invoke-RestMethod 'https://windows.php.net/downloads/releases/releases.json' -TimeoutSec 60
        $package = $manifest.'8.3'.'nts-vs16-x64'.zip
        if (!$package.path -or !$package.sha256) { throw 'Khong doc duoc manifest PHP chinh thuc.' }
        $zip = "$Runtime\downloads\$($package.path)"
        Fetch "https://windows.php.net/downloads/releases/$($package.path)" $zip $package.sha256
        Expand-Archive -LiteralPath $zip -DestinationPath "$Runtime\php" -Force
        $Php = "$Runtime\php\php.exe"
        @("extension_dir=`"$Runtime\php\ext`"",'extension=pdo_mysql','extension=curl','extension=mbstring','extension=openssl','extension=fileinfo',
          'upload_max_filesize=20M','post_max_size=25M','memory_limit=256M','date.timezone=Asia/Bangkok') | Set-Content "$Runtime\php\php.ini" -Encoding ASCII
    }
    $phpReady = $false
    if ($Php) {
        $out = & $Php "$PSScriptRoot\probe_php.php" 2>$null
        if ($LASTEXITCODE -eq 0) {
            $probe = $out | ConvertFrom-Json
            $absent = $probe.missing
            if ($probe.ok -and !$absent) { $phpReady = $true; Info "PHP $($probe.version): OK ($Php)" }
            else { Missing "PHP can >=8.1; extension thieu: $($absent -join ', '). Xem huong dan." }
        } else { Missing "Khong chay duoc PHP: $Php" }
    } else { Missing 'Chua co PHP >=8.1 kem pdo_mysql,curl,mbstring,openssl,fileinfo.' }

    $Python = $null
    $pythonErrors = New-Object System.Collections.Generic.List[string]
    $systemPython = Get-Command python.exe -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source
    foreach ($candidate in @("$Root\python\python.exe", "$Runtime\venv\Scripts\python.exe", $systemPython)) {
        if ($candidate -and (Test-Path $candidate) -and $candidate -notlike '*\WindowsApps\*') {
            $ErrorActionPreference = 'Continue'
            $result = & $candidate -W ignore "$PSScriptRoot\probe_python.py" 2>&1
            $probeExit = $LASTEXITCODE
            $ErrorActionPreference = 'Stop'
            if ($probeExit -eq 0) { $Python = $candidate; Info "Python va thu vien/model AI: OK ($candidate)"; break }
            if (!$CheckOnly) {
                try {
                    $detail = ($result | Select-Object -Last 1) | ConvertFrom-Json
                    $missingMeshRuntime = @($detail.errors | Where-Object { $_ -like 'onnxruntime:*' })
                    $nonModel = @($detail.errors | Where-Object { $_ -notlike 'MobileNetV2*' -and $_ -notlike 'Model:*' -and $_ -notlike 'onnxruntime:*' })
                    if ($detail.errors.Count -gt 0 -and $nonModel.Count -eq 0) {
                        if ($missingMeshRuntime.Count -gt 0) {
                            Info 'Bo sung runtime CPU cho chuc nang xac thuc chop mat...'
                            Native $candidate @('-m','pip','install','--disable-pip-version-check','onnxruntime>=1.20,<2','protobuf>=4.25.8,<6')
                        }
                        Native $candidate @('-W','ignore',"$PSScriptRoot\probe_python.py",'--prepare')
                        $Python = $candidate; break
                    }
                } catch { Info 'Model chua san sang; se tao moi truong rieng.' }
            }
            if ($CheckOnly) { $pythonErrors.Add("$candidate : $result") }
        }
    }
    if (!$Python -and !$CheckOnly) {
        $base = "$Runtime\python311\python.exe"
        if (!(Test-Path $base)) {
            $installer = "$Runtime\downloads\python-3.11.9-amd64.exe"
            Fetch 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe' $installer '' 'Python Software Foundation'
            Info 'Cai Python 3.11 rieng cho du an...'
            $p = Start-Process $installer -ArgumentList "/quiet InstallAllUsers=0 TargetDir=`"$Runtime\python311`" Include_pip=1 Include_launcher=0 Include_test=0 PrependPath=0" -Wait -PassThru
            if ($p.ExitCode -notin @(0,3010)) { throw "Python install exit $($p.ExitCode)" }
            if (!(Test-Path $base)) { throw 'Khong tim thay Python sau khi cai.' }
        }
        if (!(Test-Path "$Runtime\venv\Scripts\python.exe")) { Native $base @('-m','venv',"$Runtime\venv") }
        $Python = "$Runtime\venv\Scripts\python.exe"
        Info 'Cai thu vien AI CPU; lan dau can tai PyTorch, co the mat vai phut.'
        Native $Python @('-m','pip','install','--disable-pip-version-check','torch==2.5.1','torchvision==0.20.1','--index-url','https://download.pytorch.org/whl/cpu')
        Native $Python @('-m','pip','install','--disable-pip-version-check','-r',"$PSScriptRoot\requirements-runtime.txt")
        Native $Python @('-W','ignore',"$PSScriptRoot\probe_python.py",'--prepare')
    }
    if (!$Python -and $CheckOnly) { Missing "Chua co Python kem thu vien/model AI hoat dong. $($pythonErrors -join '; ')" }

    $dbHost = '127.0.0.1'; $dbPort = 3306
    if (Test-Path "$Runtime\config.json") {
        $cfg = Get-Content "$Runtime\config.json" -Raw | ConvertFrom-Json
        if ($cfg.DB_HOST) { $dbHost = $cfg.DB_HOST }; if ($cfg.DB_PORT) { $dbPort = [int]$cfg.DB_PORT }
    }
    if ($env:IRIS_DB_HOST) { $dbHost = $env:IRIS_DB_HOST }; if ($env:IRIS_DB_PORT) { $dbPort = [int]$env:IRIS_DB_PORT }
    if ($dbHost -in @('127.0.0.1','localhost') -and !(Listening $dbPort) -and !$CheckOnly) {
        $dbHome = "$Runtime\mariadb"
        $dbExe = "$dbHome\bin\mariadbd.exe"
        if (!(Test-Path $dbExe)) {
            $zip = "$Runtime\downloads\mariadb-11.4.10-winx64.zip"
            Fetch 'https://archive.mariadb.org/mariadb-11.4.10/winx64-packages/mariadb-11.4.10-winx64.zip' $zip 'fb7c76f0804321ee373daa49145f2056d2d88f321b614130adeb05a1644ea003'
            Expand-Archive -LiteralPath $zip -DestinationPath "$Runtime\unpack-db" -Force
            Move-Item -LiteralPath "$Runtime\unpack-db\mariadb-11.4.10-winx64" -Destination $dbHome
        }
        $dataDir = "$Runtime\mysql-data"
        if (!(Test-Path "$dataDir\mysql")) {
            Native "$dbHome\bin\mariadb-install-db.exe" @("--datadir=$dataDir")
        }
        $ini = "$Runtime\my.ini"
        @('[mysqld]', "basedir=$($dbHome.Replace('\','/'))", "datadir=$($dataDir.Replace('\','/'))", "port=$dbPort", 'bind-address=127.0.0.1', 'character-set-server=utf8mb4', 'skip-name-resolve') | Set-Content $ini -Encoding ASCII
        $null = Launch $dbExe "--defaults-file=`"$ini`" --console" 'database'
        $end = (Get-Date).AddSeconds(45)
        while (!(Listening $dbPort) -and (Get-Date) -lt $end) { Start-Sleep -Milliseconds 500 }
    }
    if ($phpReady) {
        $dbArgs = @("$PSScriptRoot\database.php")
        if (!$CheckOnly) { $dbArgs += '--init' }
        $ErrorActionPreference = 'Continue'
        $dbResult = & $Php @dbArgs 2>&1
        $dbExit = $LASTEXITCODE
        $ErrorActionPreference = 'Stop'
        if ($dbExit -eq 0) { Info "MySQL/schema: OK $dbResult" }
        else { Missing "Ket noi/schema MySQL: $dbResult" }
    }
    if ($Failures.Count) { throw ($Failures -join "`n") }
    if ($CheckOnly) {
        Info 'Kiem tra DAT. Khong cai dat, khong sua database, khong khoi dong server.'
        Info 'Chay CAI_DAT_VA_CHAY.bat de kiem tra HTTP va mo he thong.'
    } elseif (!$NoStart) {
        Ensure-IrisAIReady -Root $Root -Python $Python
        if (!(Listening 3000)) { $null = Launch $Php "-S 127.0.0.1:3000 -t `"$Root`" `"$PSScriptRoot\router.php`"" 'web' }
        if (!(Wait-Http 'http://127.0.0.1:3000/web_admin/login.php' 15 { param($r) $r.StatusCode -eq 200 -and $r.Content -match 'name="username"' })) {
            throw 'Web 3000 chua san sang hoac cong dang bi ung dung khac chiem. Xem .runtime\logs\web.err.log.'
        }
        try {
            $irScript = "$PSScriptRoot\ir_bridge\ir_bridge.ps1"
            if ((Test-Path $irScript) -and !(Listening 8765)) {
                $powershellExe = "$env:WINDIR\System32\WindowsPowerShell\v1.0\powershell.exe"
                $null = Launch $powershellExe "-NoProfile -ExecutionPolicy Bypass -File `"$irScript`"" 'irbridge'
                Info 'Da bat cau noi camera hong ngoai (127.0.0.1:8765). Camera chi mo khi trang quet yeu cau.'
            }
        } catch { Info "Khong bat duoc cau noi camera hong ngoai (bo qua): $($_.Exception.Message)" }
        & "$PSScriptRoot\Verify-Installation.ps1" -Root $Root
        Info 'He thong san sang: http://127.0.0.1:3000/web_admin/login.php'
        if (!$NoBrowser) { Start-Process 'http://127.0.0.1:3000/web_admin/login.php' }
    } else { Info 'Cai dat va kiem tra hoan tat (-NoStart). Database portable neu co van chay.' }
    exit 0
} catch {
    Write-Host "[LOI] $($_.Exception.Message)" -ForegroundColor Red
    exit 1
} finally {
    if (!$CheckOnly) { try { Stop-Transcript | Out-Null } catch {} }
}
