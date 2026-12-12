import argparse
import subprocess
import sys
import tempfile
import time
import urllib.request
import winsound
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.best_frames import pupil_diameter

PORT = 8766
BURST = r"""
                '/burst' {
                    $script:lastRequest = (Get-Date).ToUniversalTime()
                    Start-Ir
                    $all = New-Object IO.MemoryStream; $times = @(); $last = ''; $fw = 0; $fh = 0
                    $sw = [Diagnostics.Stopwatch]::StartNew()
                    while ($times.Count -lt 40 -and $sw.Elapsed.TotalSeconds -lt 5) {
                        $f = $script:reader.TryAcquireLatestFrame()
                        if ($f) {
                            try {
                                $stamp = [string]$f.SystemRelativeTime
                                $sb = $f.VideoMediaFrame.SoftwareBitmap
                                if ($sb -and $stamp -ne $last -and [string]$sb.BitmapPixelFormat -eq 'Gray8') {
                                    $last = $stamp
                                    $copy = [Windows.Graphics.Imaging.SoftwareBitmap]::Copy($sb)
                                    $fw = $copy.PixelWidth; $fh = $copy.PixelHeight
                                    $buf = New-Object Windows.Storage.Streams.Buffer ([uint32]($fw * $fh))
                                    $copy.CopyToBuffer($buf)
                                    $bytes = [System.Runtime.InteropServices.WindowsRuntime.WindowsRuntimeBufferExtensions]::ToArray($buf)
                                    $all.Write($bytes, 0, $bytes.Length)
                                    $times += [int]$sw.Elapsed.TotalMilliseconds
                                    $copy.Dispose()
                                }
                            } finally { if ($f -is [IDisposable]) { $f.Dispose() } }
                        }
                        Start-Sleep -Milliseconds 2
                    }
                    $res.AddHeader('X-Size', "$fw,$fh")
                    $res.AddHeader('X-Times', ($times -join ','))
                    Send-Bytes $res 200 'application/octet-stream' ($all.ToArray())
                }
"""


def start_bridge():
    source = (ROOT.parent / 'deployment' / 'ir_bridge' / 'ir_bridge.ps1').read_text(encoding='utf-8-sig')
    marker = "                '/status' {"
    if source.count(marker) != 1:
        raise SystemExit('Cầu nối đã đổi cấu trúc, không chèn được /burst.')
    copy = Path(tempfile.gettempdir()) / 'ir_bridge_burst.ps1'
    copy.write_text(source.replace(marker, BURST.strip('\n') + '\n' + marker), encoding='utf-8-sig')
    return subprocess.Popen(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(copy),
                             '-Port', str(PORT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def get(path, timeout=15):
    request = urllib.request.Request(f'http://127.0.0.1:{PORT}{path}', headers={'Origin': 'http://127.0.0.1:3000'})
    return urllib.request.urlopen(request, timeout=timeout)


def capture(force_after):
    for _ in range(40):
        try:
            get('/frame.jpg').read()
            break
        except OSError:
            time.sleep(0.5)
    else:
        raise SystemExit('Không lấy được khung IR (đóng trang web đang dùng camera hồng ngoại rồi chạy lại).')
    cv2.namedWindow('Canh camera', cv2.WINDOW_NORMAL)
    cv2.resizeWindow('Canh camera', 640, 480)
    cv2.setWindowProperty('Canh camera', cv2.WND_PROP_TOPMOST, 1)
    began, good = time.time(), None
    while True:
        with get('/frame.jpg') as response:
            frame = cv2.imdecode(np.frombuffer(response.read(), np.uint8), cv2.IMREAD_COLOR)
        d = pupil_diameter(frame)
        good = (good or time.time()) if d >= 35 else None
        view = frame.copy()
        text = f'con nguoi {d}px - giu yen' if d >= 35 else 'dua camera sat MOT mat (Q: thoat)'
        cv2.putText(view, text, (15, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        cv2.imshow('Canh camera', view)
        if cv2.waitKey(1) & 0xFF == ord('q') or time.time() - began > 120:
            raise SystemExit('Chưa chụp.')
        if (good and time.time() - good > 1.5) or (force_after and time.time() - began > force_after):
            break
    winsound.Beep(700, 200)
    with get('/burst', timeout=30) as response:
        width, height = (int(v) for v in response.headers['X-Size'].split(','))
        times = [int(v) for v in response.headers['X-Times'].split(',') if v]
        data = np.frombuffer(response.read(), np.uint8)
    winsound.Beep(1000, 150)
    winsound.Beep(1000, 150)
    cv2.destroyAllWindows()
    return data.reshape(len(times), height, width), np.array(times)


def analyse(frames, times):
    mean = frames.reshape(len(frames), -1).mean(axis=1)
    middle = (mean.min() + mean.max()) / 2
    lit = mean > middle
    print(f'{len(frames)} khung trong {times[-1] - times[0]} ms; sáng {int(lit.sum())}, tối {int((~lit).sum())}')
    print('độ sáng trung bình: khung sáng %.1f, khung tối %.1f'
          % (mean[lit].mean() if lit.any() else 0, mean[~lit].mean() if (~lit).any() else 0))
    print('thứ tự:', ''.join('S' if v else 't' for v in lit))
    rows = []
    for i in np.flatnonzero(lit):
        near = [j for j in (i - 1, i + 1) if 0 <= j < len(frames) and not lit[j]]
        if not near:
            continue
        diff = cv2.subtract(frames[i], frames[near[0]])
        d = pupil_diameter(cv2.cvtColor(frames[i], cv2.COLOR_GRAY2BGR))
        if not d:
            continue
        gray = cv2.GaussianBlur(frames[i], (5, 5), 0)
        dark = cv2.morphologyEx((gray < 60).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
        spot = (diff > 150) & (dark > 0)
        peak = int(diff[dark > 0].max()) if dark.any() else 0
        around = float(np.median(diff[dark > 0])) if dark.any() else 0.0
        rows.append((int(i), d, peak, around, int(spot.sum()), float(np.median(diff))))
    if not rows:
        print('Không có cặp sáng-tối nào thấy đồng tử.')
        return
    a = np.array(rows, float)
    print(f'{len(rows)} cặp có đồng tử. Trung vị: đường kính {np.median(a[:, 1]):.0f} px; đốm (hiệu sáng-tối) đỉnh '
          f'{np.median(a[:, 2]):.0f}, nền trong đồng tử {np.median(a[:, 3]):.0f}, diện tích đốm {np.median(a[:, 4]):.0f} px; '
          f'hiệu toàn ảnh {np.median(a[:, 5]):.0f}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--name', default=time.strftime('lan_%H%M%S'))
    ap.add_argument('--sau', type=float, default=0, help='tự chụp sau số giây này dù chưa thấy đồng tử (thử ảnh giả)')
    ap.add_argument('--phan-tich', dest='old')
    args = ap.parse_args()
    base = ROOT / 'results' / 'dom_den'
    if args.old:
        saved = np.load(base / args.old / 'khung.npz')
        analyse(saved['frames'], saved['times'])
        return
    bridge = start_bridge()
    try:
        frames, times = capture(args.sau)
    finally:
        bridge.terminate()
    out = base / args.name
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / 'khung.npz', frames=frames, times=times)
    mean = frames.reshape(len(frames), -1).mean(axis=1)
    hi, lo = int(mean.argmax()), int(mean.argmin())
    sheet = np.hstack([frames[hi], frames[lo], cv2.subtract(frames[hi], frames[lo])])
    cv2.imencode('.png', sheet)[1].tofile(str(out / 'sang_toi_hieu.png'))
    analyse(frames, times)
    print('Đã lưu', out)


if __name__ == '__main__':
    main()
