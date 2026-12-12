[CmdletBinding()]
param(
    [string]$Root = '',
    [switch]$SkipWeb,
    [string]$ApiBaseUrl = 'http://127.0.0.1:8000',
    [string]$WebBaseUrl = 'http://127.0.0.1:3000'
)
$ErrorActionPreference = 'Stop'
if (!$Root) { $Root = Split-Path $PSScriptRoot -Parent }
$Root = [IO.Path]::GetFullPath($Root)
. "$PSScriptRoot\Service-Control.ps1"
$required = @('/api/inspect','/api/enroll','/api/enroll_multi','/api/verify','/api/verify_hybrid','/api/liveness/start','/api/liveness/frame')
$health = Invoke-RestMethod "$ApiBaseUrl/health" -TimeoutSec 5
if ($health.status -ne 'healthy' -or !$health.models_loaded -or $health.service -notlike 'Iris Biometrics*') {
    throw 'Cong 8000 khong phai dich vu AI mong mat san sang.'
}
if ($health.installation_id -and $health.installation_id -ne (Get-IrisInstallationId $Root)) {
    throw 'AI dang chay tu thu muc khac voi thu muc vua cai dat.'
}
$schema = Invoke-RestMethod "$ApiBaseUrl/openapi.json" -TimeoutSec 5
$missing = @($required | Where-Object { !$schema.paths.PSObject.Properties[$_] -or !$schema.paths.PSObject.Properties[$_].Value.post })
if ($missing.Count) {
    throw "AI dang chay ban cu/thieu API: $($missing -join ', '). Dong dung AI cu roi chay lai CAI_DAT_VA_CHAY.bat."
}
$releasePath = Join-Path $Root 'release.json'
if (Test-Path -LiteralPath $releasePath) {
    $release = Get-Content -LiteralPath $releasePath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($health.release -ne $release.version) { throw "AI dang chay ban '$($health.release)', can ban '$($release.version)'. Hay dong AI cu roi chay lai." }
}
if (!$SkipWeb) {
    $web = Invoke-WebRequest -UseBasicParsing "$WebBaseUrl/web_admin/login.php" -TimeoutSec 10
    if ($web.StatusCode -ne 200 -or $web.Content -notmatch 'active_liveness\.js') { throw 'Trang dang nhap khong dung ban moi hoac khong san sang.' }
    foreach ($asset in @('active_liveness.js','enrollment_capture.js')) {
        $r = Invoke-WebRequest -UseBasicParsing "$WebBaseUrl/web_admin/assets/js/$asset" -TimeoutSec 5
        if ($r.StatusCode -ne 200 -or $r.Content.Length -lt 100) { throw "Thieu file giao dien $asset" }
    }
    if (Test-Path -LiteralPath $releasePath) {
        $webRelease = Invoke-RestMethod "$WebBaseUrl/web_admin/install_status.php" -TimeoutSec 5
        if ($webRelease.release -ne $release.version) { throw 'Web cong 3000 dang chay thu muc/ban cu. Hay dong dung web cu roi chay lai.' }
    }
}
Write-Host '[IRIS] API quet mat, phien ban AI va file giao dien: DAT.' -ForegroundColor Green
