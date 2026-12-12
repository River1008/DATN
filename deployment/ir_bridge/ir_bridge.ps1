param([int]$Port = 8765, [int]$IdleSeconds = 5, [switch]$List)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Capture.MediaCapture, Windows.Media.Capture, ContentType = WindowsRuntime]
$null = [Windows.Media.Capture.Frames.MediaFrameSourceGroup, Windows.Media.Capture, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]

$ext = [System.WindowsRuntimeSystemExtensions].GetMethods()
$asTaskOp  = ($ext | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
$asTaskAct = ($ext | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' })[0]
function Wait-Task($t) { try { $t.Wait(-1) | Out-Null } catch { $e = $_.Exception; while ($e.InnerException) { $e = $e.InnerException }; throw ("{0} (0x{1:X8})" -f $e.Message, $e.HResult) } }
function Wait-Op($op, [Type]$type) { $t = $asTaskOp.MakeGenericMethod($type).Invoke($null, @($op)); Wait-Task $t; $t.Result }
function Wait-Act($act) { $t = $asTaskAct.Invoke($null, @($act)); Wait-Task $t }

function Find-IrGroup {
    $groups = Wait-Op ([Windows.Media.Capture.Frames.MediaFrameSourceGroup]::FindAllAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Media.Capture.Frames.MediaFrameSourceGroup]])
    $pick = $null; $pickInfo = $null
    foreach ($g in $groups) {
        $ir = $g.SourceInfos | Where-Object { $_.SourceKind -eq [Windows.Media.Capture.Frames.MediaFrameSourceKind]::Infrared } | Select-Object -First 1
        if ($ir -and ((-not $pick) -or @($g.SourceInfos).Count -lt @($pick.SourceInfos).Count)) { $pick = $g; $pickInfo = $ir }
    }
    if ($pick) { return @{ Group = $pick; Info = $pickInfo } }
    return $null
}

if ($List) {
    $groups = Wait-Op ([Windows.Media.Capture.Frames.MediaFrameSourceGroup]::FindAllAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Media.Capture.Frames.MediaFrameSourceGroup]])
    foreach ($g in $groups) {
        "Nhom: " + $g.DisplayName
        foreach ($s in $g.SourceInfos) { "    kind=" + $s.SourceKind + " stream=" + $s.MediaStreamType }
    }
    return
}

$script:mc = $null; $script:reader = $null; $script:running = $false
$script:err = ''; $script:device = ''; $script:fmt = ''; $script:w = 0; $script:h = 0; $script:frames = 0
$script:lastRequest = [DateTime]::MinValue

function Stop-Ir {
    $script:running = $false
    try { if ($script:reader) { Wait-Act ($script:reader.StopAsync()); $script:reader.Dispose() } } catch { }
    try { if ($script:mc) { $script:mc.Dispose() } } catch { }
    $script:reader = $null; $script:mc = $null
}

function Start-Ir {
    if ($script:running) { return }
    $script:err = ''
    $found = Find-IrGroup
    if (-not $found) { $script:err = 'Windows khong thay camera hong ngoai (kind=Infrared).'; return }
    $script:device = $found.Group.DisplayName
    try {
        $mc = New-Object Windows.Media.Capture.MediaCapture
        $st = New-Object Windows.Media.Capture.MediaCaptureInitializationSettings
        $st.SourceGroup = $found.Group
        $st.SharingMode = [Windows.Media.Capture.MediaCaptureSharingMode]::ExclusiveControl
        $st.MemoryPreference = [Windows.Media.Capture.MediaCaptureMemoryPreference]::Cpu
        $st.StreamingCaptureMode = [Windows.Media.Capture.StreamingCaptureMode]::Video
        Wait-Act ($mc.InitializeAsync($st))
        $script:mc = $mc
        $src = (@($mc.FrameSources) | Select-Object -First 1).Value
        if (-not $src) { throw 'Khong tim thay nguon IR trong MediaCapture.' }
        $l8 = @($src.SupportedFormats) | Where-Object { $_.Subtype -eq 'L8' -and $_.VideoFormat.Width -le 700 } | Select-Object -First 1
        if ($l8) { try { Wait-Act ($src.SetFormatAsync($l8)) } catch { } }
        $reader = Wait-Op ($mc.CreateFrameReaderAsync($src)) ([Windows.Media.Capture.Frames.MediaFrameReader])
        $reader.AcquisitionMode = [Windows.Media.Capture.Frames.MediaFrameReaderAcquisitionMode]::Realtime
        $status = Wait-Op ($reader.StartAsync()) ([Windows.Media.Capture.Frames.MediaFrameReaderStartStatus])
        if ($status -ne [Windows.Media.Capture.Frames.MediaFrameReaderStartStatus]::Success) {
            $script:err = "Khong bat duoc luong IR: $status (camera dang duoc ung dung khac dung? Quyen camera cho ung dung may tinh?)"
            $script:reader = $reader; Stop-Ir; return
        }
        $script:reader = $reader
        $script:running = $true
        Write-Host ("[{0}] Da bat camera IR: {1}" -f (Get-Date -Format HH:mm:ss), $script:device)
    } catch {
        $script:err = $_.Exception.Message
        Stop-Ir
    }
}

function Test-DarkFrame($bmp) {
    if ([string]$bmp.BitmapPixelFormat -ne 'Gray8') { return $false }
    $buf = New-Object Windows.Storage.Streams.Buffer ([uint32]($bmp.PixelWidth * $bmp.PixelHeight))
    $bmp.CopyToBuffer($buf)
    $b = [System.Runtime.InteropServices.WindowsRuntime.WindowsRuntimeBufferExtensions]::ToArray($buf)
    $sum = 0; $n = 0
    for ($i = 0; $i -lt $b.Length; $i += 97) { $sum += $b[$i]; $n++ }
    return (($sum / [Math]::Max(1, $n)) -lt 12)
}

function Get-IrJpegOnce {
    if (-not $script:running) { return $null }
    $deadline = (Get-Date).AddSeconds(4); $bmp = $null; $skipped = 0
    while (-not $bmp -and (Get-Date) -lt $deadline) {
        $f = $script:reader.TryAcquireLatestFrame()
        if ($f) {
            try {
                $sb = $f.VideoMediaFrame.SoftwareBitmap
                if ($sb) {
                    $copy = [Windows.Graphics.Imaging.SoftwareBitmap]::Copy($sb)
                    if (($skipped -lt 8) -and (Test-DarkFrame $copy)) { $skipped++; $copy.Dispose() } else { $bmp = $copy }
                }
            } finally { if ($f -is [IDisposable]) { $f.Dispose() } }
        }
        if (-not $bmp) { Start-Sleep -Milliseconds 30 }
    }
    if (-not $bmp) { $script:err = 'Chua nhan duoc khung IR nao trong 4 giay (den IR chua bat hoac camera bi chiem).'; return $null }
    $script:frames++
    $script:w = $bmp.PixelWidth; $script:h = $bmp.PixelHeight; $script:fmt = [string]$bmp.BitmapPixelFormat
    $bgra = [Windows.Graphics.Imaging.SoftwareBitmap]::Convert($bmp, [Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, [Windows.Graphics.Imaging.BitmapAlphaMode]::Ignore)
    $ms = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    $enc = Wait-Op ([Windows.Graphics.Imaging.BitmapEncoder]::CreateAsync([Windows.Graphics.Imaging.BitmapEncoder]::JpegEncoderId, $ms)) ([Windows.Graphics.Imaging.BitmapEncoder])
    $enc.SetSoftwareBitmap($bgra)
    Wait-Act ($enc.FlushAsync())
    $size = [uint32]$ms.Size
    $reader = New-Object Windows.Storage.Streams.DataReader($ms.GetInputStreamAt(0))
    $null = Wait-Op ($reader.LoadAsync($size)) ([uint32])
    $bytes = New-Object byte[] $size
    $reader.ReadBytes($bytes)
    $reader.Dispose(); $ms.Dispose(); $bgra.Dispose(); $bmp.Dispose()
    return , $bytes
}

function Get-IrJpeg {
    $j = Get-IrJpegOnce
    if ($j) { $script:err = '' }
    return , $j
}

function Esc([string]$s) { return ($s -replace '\\', '\\\\' -replace '"', '\"' -replace "[\r\n]+", ' ') }
function Get-StatusJson {
    $dev = $script:device; $avail = [bool]$dev
    if (-not $avail) { try { $f = Find-IrGroup; if ($f) { $dev = $f.Group.DisplayName; $avail = $true } } catch { $script:err = $_.Exception.Message } }
    return ('{{"available":{0},"device":"{1}","running":{2},"width":{3},"height":{4},"format":"{5}","frames":{6},"error":"{7}"}}' -f
        $avail.ToString().ToLower(), (Esc $dev), $script:running.ToString().ToLower(), $script:w, $script:h, (Esc $script:fmt), $script:frames, (Esc $script:err))
}

function Send-Bytes($res, [int]$code, [string]$type, [byte[]]$body) {
    $res.StatusCode = $code; $res.ContentType = $type; $res.ContentLength64 = $body.Length
    $res.OutputStream.Write($body, 0, $body.Length); $res.Close()
}

function Test-LocalOrigin([string]$origin) {
    $u = $null
    if (-not [Uri]::TryCreate($origin, [UriKind]::Absolute, [ref]$u)) { return $false }
    return (($u.Scheme -eq 'http' -or $u.Scheme -eq 'https') -and ($u.Host -eq '127.0.0.1' -or $u.Host -eq 'localhost'))
}

$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add("http://127.0.0.1:$Port/")
try { $listener.Start() } catch { Write-Host "Khong mo duoc cong $Port (da co chuong trinh khac dang dung?): $($_.Exception.Message)"; exit 2 }
Write-Host "Cau noi camera hong ngoai dang chay: http://127.0.0.1:$Port/status"
Write-Host "Dong cua so nay de dung. Camera chi bat khi trang web yeu cau (tu tat sau $IdleSeconds giay)."
try {
    while ($true) {
        $async = $listener.BeginGetContext($null, $null)
        while (-not $async.AsyncWaitHandle.WaitOne(2000)) {
            if ($script:running -and ((Get-Date).ToUniversalTime() - $script:lastRequest).TotalSeconds -ge $IdleSeconds) {
                Stop-Ir; Write-Host ("[{0}] Da tat camera IR (khong con yeu cau)." -f (Get-Date -Format HH:mm:ss))
            }
        }
        $ctx = $listener.EndGetContext($async); $req = $ctx.Request; $res = $ctx.Response
        try {
            $origin = $req.Headers['Origin']
            if ($origin) {
                if (-not (Test-LocalOrigin $origin)) { $res.StatusCode = 403; $res.Close(); continue }
                $res.AddHeader('Access-Control-Allow-Origin', $origin); $res.AddHeader('Vary', 'Origin')
            }
            $res.AddHeader('Cache-Control', 'no-store')
            if ($req.HttpMethod -eq 'OPTIONS') { $res.AddHeader('Access-Control-Allow-Methods', 'GET'); $res.StatusCode = 204; $res.Close(); continue }
            if ($req.HttpMethod -ne 'GET') { $res.StatusCode = 405; $res.Close(); continue }
            switch ($req.Url.AbsolutePath) {
                '/status' { Send-Bytes $res 200 'application/json; charset=utf-8' ([Text.Encoding]::UTF8.GetBytes((Get-StatusJson))) }
                '/frame.jpg' {
                    $script:lastRequest = (Get-Date).ToUniversalTime()
                    Start-Ir
                    $jpg = Get-IrJpeg
                    if ($jpg) { Send-Bytes $res 200 'image/jpeg' $jpg }
                    else { Send-Bytes $res 503 'application/json; charset=utf-8' ([Text.Encoding]::UTF8.GetBytes((Get-StatusJson))) }
                }
                default { Send-Bytes $res 404 'text/plain; charset=utf-8' ([Text.Encoding]::UTF8.GetBytes('not found')) }
            }
        } catch {
            Write-Host ("Loi xu ly yeu cau: " + $_.Exception.Message)
            try { $res.Abort() } catch { }
        }
    }
} finally { Stop-Ir; $listener.Stop() }
