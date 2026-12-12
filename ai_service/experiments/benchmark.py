import argparse
import json
import os
import platform
import sys
import time

import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from core import config
from core.hybrid_extractor import BACKBONES, _strip_head
from core.unet import build_unet


def timed(fn, repeats, warmup):
    for _ in range(warmup):
        fn()
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        times.append(1000 * (time.perf_counter() - t0))
    times = np.array(times)
    return {'mean_ms': float(times.mean()), 'p50_ms': float(np.percentile(times, 50)),
            'p95_ms': float(np.percentile(times, 95))}


def size_mb(model):
    return sum(p.numel() * p.element_size() for p in model.state_dict().values()) / 2 ** 20


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', required=True)
    ap.add_argument('--repeats', type=int, default=30)
    ap.add_argument('--warmup', type=int, default=5)
    ap.add_argument('--threads', type=int, default=None, help='Số luồng CPU của PyTorch (mặc định của máy)')
    ap.add_argument('--device', default='cpu', choices=['cpu', 'cuda'])
    ap.add_argument('--archs', nargs='+', default=list(BACKBONES))
    args = ap.parse_args()
    if args.threads:
        torch.set_num_threads(args.threads)
    device = torch.device(args.device)
    if device.type == 'cuda' and not torch.cuda.is_available():
        raise SystemExit('Không có CUDA.')
    sync = torch.cuda.synchronize if device.type == 'cuda' else (lambda: None)
    calls = len(config.ROTATION_SHIFTS) + 1
    rows = []
    x = torch.randn(1, 3, 224, 224, device=device)
    for arch in args.archs:
        factory, _, dim = BACKBONES[arch]
        model = _strip_head(factory(weights=None), arch).eval().to(device)

        def run():
            with torch.no_grad():
                model(x)
            sync()
        r = timed(run, args.repeats, args.warmup)
        rows.append({'model': arch, 'dim': dim, 'params_M': sum(p.numel() for p in model.parameters()) / 1e6,
                     'size_MB': size_mb(model), **r, 'per_verify_ms': r['mean_ms'] * calls})
        print(f"{arch:20s} {dim:5d}-D  {rows[-1]['params_M']:.2f}M  {r['mean_ms']:.1f} ms (P95 {r['p95_ms']:.1f})")
    unet = build_unet(base=16, classes=3).eval().to(device)
    xu = torch.randn(1, 1, 256, 256, device=device)

    def run_unet():
        with torch.no_grad():
            unet(xu)
        sync()
    r = timed(run_unet, args.repeats, args.warmup)
    rows.append({'model': 'unet_base16_3class', 'dim': None, 'params_M': sum(p.numel() for p in unet.parameters()) / 1e6,
                 'size_MB': size_mb(unet), **r, 'per_verify_ms': r['mean_ms']})
    print(f"U-Net base16 3 lớp      {rows[-1]['params_M']:.2f}M  {r['mean_ms']:.1f} ms (P95 {r['p95_ms']:.1f})")

    os.makedirs(args.out, exist_ok=True)
    env = {'device': args.device, 'cpu': platform.processor(), 'threads': torch.get_num_threads(),
           'torch': torch.__version__, 'repeats': args.repeats,
           'gpu': torch.cuda.get_device_name(0) if device.type == 'cuda' else None}
    with open(os.path.join(args.out, 'benchmark.json'), 'w', encoding='utf-8') as f:
        json.dump({'env': env, 'rows': rows}, f, ensure_ascii=False, indent=2)
    lines = ['# Tốc độ suy luận các mô hình', '',
             f"- Thiết bị: {args.device} ({env['gpu'] or env['cpu']}), {env['threads']} luồng, PyTorch {env['torch']}, "
             f'{args.repeats} lần đo sau {args.warmup} lần khởi động',
             f'- "Mỗi mắt khi xác minh" = {calls} lần gọi CNN cho một mắt ({len(config.ROTATION_SHIFTS)} bản xoay của dải, '
             'gồm bản gốc, + vùng quanh mắt); U-Net 1 lần/mắt; kiosk xử lý tối đa 2 mắt', '',
             '| Mô hình | Số chiều | Tham số (triệu) | Dung lượng (MB) | Trung bình (ms) | P95 (ms) | Mỗi mắt khi xác minh (ms) |',
             '|---|---|---|---|---|---|---|']
    for row in rows:
        lines.append(f"| {row['model']} | {row['dim'] or '—'} | {row['params_M']:.2f} | {row['size_MB']:.1f} | "
                     f"{row['mean_ms']:.1f} | {row['p95_ms']:.1f} | {row['per_verify_ms']:.0f} |")
    lines += ['', 'Ghi chú: chỉ đo tốc độ (trọng số khởi tạo ngẫu nhiên); độ chính xác xem finetune_report.md.']
    with open(os.path.join(args.out, 'benchmark.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
