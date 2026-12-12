[CmdletBinding()]
param([string]$Version = (Get-Date -Format 'yyyy.MM.dd.HHmmss'), [string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
if ($Version -notmatch '^[A-Za-z0-9._-]{1,64}$') { throw 'Version chi duoc chua chu, so, dau cham, gach ngang/gach duoi.' }
if (!$OutputDirectory) { $OutputDirectory = Join-Path $root 'dist' }
$out = [IO.Path]::GetFullPath($OutputDirectory)
$work = Join-Path ([IO.Path]::GetTempPath()) ('IrisBuild-' + [guid]::NewGuid().ToString('N'))
$stage = Join-Path $work 'payload'
$utf8 = New-Object Text.UTF8Encoding($false)
$files = New-Object System.Collections.Generic.List[string]
function Add-SourceFile($file) {
    $full = [IO.Path]::GetFullPath($file)
    $relative = $full.Substring($root.Length + 1).Replace('\','/')
    if (!$files.Contains($relative)) { $files.Add($relative) }
}
try {
    New-Item -ItemType Directory -Path $stage -Force | Out-Null
    foreach ($name in @('index.php','requirements.txt','CAI_DAT_VA_CHAY.bat','KIEM_TRA_MOI_TRUONG.bat','START_SYSTEM.bat','START_AI_SERVER.bat','START_WEB_ADMIN.bat')) { Add-SourceFile (Join-Path $root $name) }
    foreach ($file in Get-ChildItem "$root\web_admin" -File -Filter '*.php') { Add-SourceFile $file.FullName }
    foreach ($file in Get-ChildItem "$root\web_admin\includes" -File -Filter '*.php') { Add-SourceFile $file.FullName }
    foreach ($folder in @('css','js')) {
        foreach ($file in Get-ChildItem "$root\web_admin\assets\$folder" -File) {
            if ($file.Extension -in @('.js','.css')) { Add-SourceFile $file.FullName }
        }
    }
    foreach ($name in @('sample_strip.jpg','sample_hough.jpg','sample_crop.jpg')) {
        $file = "$root\web_admin\assets\images\$name"
        if (Test-Path -LiteralPath $file) { Add-SourceFile $file }
    }
    foreach ($name in @('main.py','gemini_helper.py')) { Add-SourceFile "$root\ai_service\$name" }
    foreach ($file in Get-ChildItem "$root\ai_service\core" -File -Filter '*.py') { Add-SourceFile $file.FullName }
    foreach ($name in @('face_mesh_192.onnx','face_mesh_LICENSE.txt','face_mesh_SOURCE.txt')) { Add-SourceFile "$root\ai_service\models\$name" }
    foreach ($name in @('Setup.ps1','Apply-Update.ps1','Verify-Installation.ps1','Service-Control.ps1','database.php','probe_php.php','probe_python.py','router.php','schema-columns.json','schema-fresh.sql','requirements-runtime.txt','HUONG_DAN.md')) {
        Add-SourceFile "$PSScriptRoot\$name"
    }
    foreach ($relative in $files) {
        $to = Join-Path $stage $relative
        New-Item -ItemType Directory -Path (Split-Path $to -Parent) -Force | Out-Null
        [IO.File]::Copy((Join-Path $root $relative), $to, $false)
    }
    [IO.File]::WriteAllText("$stage\release.json", (@{application='iris-lab-security'; version=$Version; built_at=(Get-Date).ToString('o')} | ConvertTo-Json), $utf8)
    $files.Add('release.json')
    $entries = @($files | Sort-Object | ForEach-Object {
        [ordered]@{path=$_; sha256=(Get-FileHash -LiteralPath (Join-Path $stage $_) -Algorithm SHA256).Hash.ToLowerInvariant()}
    })
    [IO.File]::WriteAllText("$stage\install-manifest.json", (@{application='iris-lab-security'; format=1; version=$Version; files=$entries} | ConvertTo-Json -Depth 8), $utf8)
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $payload = Join-Path $work 'payload.zip'
    [IO.Compression.ZipFile]::CreateFromDirectory($stage, $payload, [IO.Compression.CompressionLevel]::Optimal, $false)
    $hash = (Get-FileHash -LiteralPath $payload -Algorithm SHA256).Hash
    $source = (Get-Content "$PSScriptRoot\InstallerLauncher.cs" -Raw -Encoding UTF8).Replace('@@VERSION@@',$Version).Replace('@@PAYLOAD_HASH@@',$hash)
    [IO.File]::WriteAllText("$work\InstallerLauncher.cs", $source, $utf8)
    $compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
    if (!(Test-Path -LiteralPath $compiler)) { $compiler = "$env:WINDIR\Microsoft.NET\Framework\v4.0.30319\csc.exe" }
    if (!(Test-Path -LiteralPath $compiler)) { throw 'May tao bo cai can .NET Framework 4.x (csc.exe).' }
    New-Item -ItemType Directory -Path $out -Force | Out-Null
    $exe = Join-Path $out "IRIS-Setup-$Version.exe"
    if (Test-Path -LiteralPath $exe) { throw "Da co $exe. Hay tang so phien ban, khong ghi de ban da phat hanh." }
    & $compiler /nologo /target:winexe /platform:anycpu /codepage:65001 "/out:$exe" "/resource:$payload,Iris.Payload.zip" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.IO.Compression.dll /reference:System.IO.Compression.FileSystem.dll "$work\InstallerLauncher.cs"
    if ($LASTEXITCODE -ne 0) { throw 'Khong bien dich duoc bo cai EXE.' }
    $check = Join-Path $work 'extracted-check'
    $p = Start-Process -FilePath $exe -ArgumentList @('--extract', ('"' + $check + '"')) -WindowStyle Hidden -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw 'Bo cai EXE khong tu giai nen/kiem tra SHA256 duoc.' }
    foreach ($entry in $entries) {
        if ((Get-FileHash -LiteralPath (Join-Path $check $entry.path) -Algorithm SHA256).Hash -ne $entry.sha256) { throw "Sai noi dung sau dong goi: $($entry.path)" }
    }
    $exeHash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText("$exe.sha256", "$exeHash  $([IO.Path]::GetFileName($exe))`r`n", $utf8)
    [IO.File]::Copy("$PSScriptRoot\InstallerGuide.txt", (Join-Path $out 'HUONG_DAN_CAI_DAT.txt'), $true)
    Write-Output "DA TAO VA KIEM TRA: $exe"
    Write-Output "So file code: $($entries.Count); kich thuoc: $([math]::Round((Get-Item $exe).Length/1MB,2)) MB"
    Write-Output 'Chi can chep file EXE sang may dich, mo va chon thu muc goc du an.'
} finally {
    $tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\') + '\'
    if (!$work.StartsWith($tempRoot, [StringComparison]::OrdinalIgnoreCase) -or (Split-Path $work -Leaf) -notmatch '^IrisBuild-[a-f0-9]{32}$') { throw 'Tu choi xoa thu muc tam khong hop le.' }
    if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force }
}
