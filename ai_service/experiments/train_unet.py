import argparse
import json
import os
import random
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.unet import (INPUT_SIZE, UNET_WEIGHTS, build_unet, circles_from_masks, dice_iou,
                       labels_from_masks)
from experiments import dataset as ds

CLASS_NAMES = {1: 'mống mắt', 2: 'đồng tử'}


def _index_masks(masks_dir):
    index = {}
    if masks_dir:
        for base, _, files in os.walk(masks_dir):
            for name in files:
                if name.lower().endswith(ds.IMAGE_EXT):
                    index[os.path.splitext(name)[0].lower()] = os.path.join(base, name)
    return index


def _lookup(index, stem, suffixes):
    for suffix in ('',) + suffixes:
        if stem + suffix in index:
            return index[stem + suffix]
    return None


def pair_files(images_dir, masks_dir, pupil_dir=None):
    masks, pupils = _index_masks(masks_dir), _index_masks(pupil_dir)
    triples = []
    for path in ds._images(images_dir):
        stem = os.path.splitext(os.path.basename(path))[0].lower()
        mask = _lookup(masks, stem, ('_mask', '_iris', '_seg'))
        if mask:
            triples.append((path, mask, _lookup(pupils, stem, ('_pupil', '_inner', '_mask')) if pupils else None))
    return triples


def split(items, images_dir, fraction, seed):
    try:
        samples = {s.path: s for s in ds.load(images_dir)}
        subjects = sorted({samples[t[0]].subject for t in items if t[0] in samples})
    except SystemExit:
        samples, subjects = {}, []
    rng = random.Random(seed)
    if len(subjects) >= 5:
        rng.shuffle(subjects)
        held_subjects = set(subjects[:max(1, int(round(len(subjects) * fraction)))])
        held = [t for t in items if samples.get(t[0]) and samples[t[0]].subject in held_subjects]
        rest = [t for t in items if t not in held]
        return rest, held, f'theo người ({len(held_subjects)}/{len(subjects)} người)'
    shuffled = items[:]
    rng.shuffle(shuffled)
    n = max(1, int(round(len(shuffled) * fraction)))
    return shuffled[n:], shuffled[:n], 'ngẫu nhiên theo file (không nhận ra được người)'


def load_item(triple):
    image_path, mask_path, pupil_path = triple
    img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    iris = cv2.imread(mask_path, cv2.IMREAD_GRAYSCALE)
    pupil = cv2.imread(pupil_path, cv2.IMREAD_GRAYSCALE) if pupil_path else None
    if img is None or iris is None:
        return None
    if pupil is not None and pupil.shape != iris.shape:
        pupil = cv2.resize(pupil, (iris.shape[1], iris.shape[0]), interpolation=cv2.INTER_NEAREST)
    labels = labels_from_masks(iris, pupil)
    img = cv2.resize(img, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_AREA)
    labels = cv2.resize(labels, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_NEAREST)
    return {'path': image_path, 'img': img.astype(np.float32) / 255.0, 'labels': labels}


def augment(img, labels, rng):
    if rng.random() < 0.5:
        img, labels = img[:, ::-1], labels[:, ::-1]
    angle, scale = rng.uniform(-10, 10), rng.uniform(0.9, 1.1)
    m = cv2.getRotationMatrix2D((INPUT_SIZE / 2, INPUT_SIZE / 2), angle, scale)
    m[:, 2] += (rng.uniform(-8, 8), rng.uniform(-8, 8))
    img = cv2.warpAffine(np.ascontiguousarray(img), m, (INPUT_SIZE, INPUT_SIZE), flags=cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_REFLECT)
    labels = cv2.warpAffine(np.ascontiguousarray(labels), m, (INPUT_SIZE, INPUT_SIZE), flags=cv2.INTER_NEAREST,
                            borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    img = np.clip(img * rng.uniform(0.75, 1.25) + rng.uniform(-0.1, 0.1), 0, 1)
    if rng.random() < 0.3:
        img = cv2.GaussianBlur(img, (5, 5), rng.uniform(0.5, 1.5))
    return np.ascontiguousarray(img, dtype=np.float32), np.ascontiguousarray(labels)


def loss_fn(logits, labels, classes, torch, F):
    if classes == 1:
        y = (labels == 1).float()[:, None]
        prob = torch.sigmoid(logits)
        dice = 1 - (2 * (prob * y).sum((2, 3)) + 1) / (prob.sum((2, 3)) + y.sum((2, 3)) + 1)
        return F.binary_cross_entropy_with_logits(logits, y) + dice.mean()
    prob = torch.softmax(logits, dim=1)
    onehot = F.one_hot(labels.long(), classes).permute(0, 3, 1, 2).float()
    inter = (prob * onehot).sum((2, 3))
    dice = 1 - (2 * inter + 1) / (prob.sum((2, 3)) + onehot.sum((2, 3)) + 1)
    return F.cross_entropy(logits, labels.long()) + dice[:, 1:].mean()


def predict_labels(model, img, classes, torch, device):
    with torch.no_grad():
        logits = model(torch.from_numpy(img)[None, None].to(device))[0].cpu()
    if classes == 1:
        return (torch.sigmoid(logits[0]).numpy() >= 0.5).astype(np.uint8)
    return logits.argmax(0).numpy().astype(np.uint8)


def evaluate(model, data, classes, torch, device):
    model.eval()
    rows = []
    for item in data:
        pred = predict_labels(model, item['img'], classes, torch, device)
        row = {'path': item['path'], 'pred': pred}
        for c in ((1,) if classes == 1 else (1, 2)):
            row[c] = dice_iou(pred == c, item['labels'] == c)
        pupil = (pred == 2).astype(np.uint8) * 255 if classes == 3 else None
        row['circle_ok'] = circles_from_masks((pred == 1).astype(np.uint8) * 255, pupil,
                                              gray=(item['img'] * 255).astype(np.uint8)) is not None
        rows.append(row)
    summary = {'n': len(rows), 'circle_fit_rate': float(np.mean([r['circle_ok'] for r in rows])) if rows else 0.0}
    for c in ((1,) if classes == 1 else (1, 2)):
        dices = [r[c][0] for r in rows]
        summary[c] = {'dice': float(np.mean(dices)), 'dice_sd': float(np.std(dices)),
                      'iou': float(np.mean([r[c][1] for r in rows]))}
    summary['select'] = float(np.mean([summary[c]['dice'] for c in summary if isinstance(c, int)]))
    return summary, rows


def save_failure_cases(rows, data, out_dir, count):
    folder = os.path.join(out_dir, 'failure_cases')
    os.makedirs(folder, exist_ok=True)
    by_path = {d['path']: d for d in data}
    worst = sorted(rows, key=lambda r: r[1][0])[:count]
    listed = []
    for rank, row in enumerate(worst, 1):
        item = by_path[row['path']]
        vis = cv2.cvtColor((item['img'] * 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        for labels, color in ((item['labels'], (0, 200, 0)), (row['pred'], (0, 0, 255))):
            for c in (1, 2):
                cnts, _ = cv2.findContours((labels == c).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
                cv2.drawContours(vis, cnts, -1, color, 1)
        name = f'{rank:02d}_dice{row[1][0]:.3f}_{os.path.splitext(os.path.basename(row["path"]))[0]}.png'
        cv2.imwrite(os.path.join(folder, name), vis)
        listed.append((name, row[1][0], row['circle_ok']))
    return listed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--images', required=True)
    ap.add_argument('--masks', required=True, help='Mặt nạ vùng mống mắt (> 127 = mống mắt nhìn thấy)')
    ap.add_argument('--pupil-masks', default=None, help='Mặt nạ hoặc đường biên đồng tử (tùy chọn)')
    ap.add_argument('--test-images', default=None, help='Tập test theo protocol công bố (khuyến nghị)')
    ap.add_argument('--test-masks', default=None)
    ap.add_argument('--test-pupil-masks', default=None)
    ap.add_argument('--out', required=True)
    ap.add_argument('--classes', type=int, default=3, choices=[1, 3],
                    help='3 = nền/mống mắt/đồng tử (đề cương); 1 = chỉ mống mắt')
    ap.add_argument('--epochs', type=int, default=30)
    ap.add_argument('--patience', type=int, default=10, help='Dừng sớm nếu validation không cải thiện')
    ap.add_argument('--batch', type=int, default=8)
    ap.add_argument('--lr', type=float, default=1e-3)
    ap.add_argument('--base', type=int, default=16, help='Số kênh tầng đầu (16 ~ 1,9M tham số)')
    ap.add_argument('--val-fraction', type=float, default=0.1, help='Phần tập huấn luyện làm validation')
    ap.add_argument('--test-fraction', type=float, default=0.2, help='Chỉ dùng khi không có --test-images')
    ap.add_argument('--seed', type=int, default=7)
    ap.add_argument('--save', default=UNET_WEIGHTS)
    ap.add_argument('--max-images', type=int, default=None)
    ap.add_argument('--failure-cases', type=int, default=8)
    ap.add_argument('--device', default='auto', choices=['auto', 'cpu', 'cuda'],
                    help="auto = dùng GPU NVIDIA nếu PyTorch có CUDA, ngược lại CPU")
    args = ap.parse_args()

    import torch
    import torch.nn.functional as F
    torch.manual_seed(args.seed)
    rng = random.Random(args.seed)

    triples = pair_files(args.images, args.masks, args.pupil_masks)
    if args.max_images:
        triples = triples[:args.max_images]
    if len(triples) < 10:
        raise SystemExit(f'Chỉ ghép được {len(triples)} cặp ảnh/mặt nạ (cần >= 10). Kiểm tra tên file.')
    if args.test_images:
        if not args.test_masks:
            raise SystemExit('--test-images cần đi kèm --test-masks')
        test_triples = pair_files(args.test_images, args.test_masks, args.test_pupil_masks)
        pool, test_note = triples, f'protocol cho sẵn ({args.test_images})'
    else:
        pool, test_triples, test_note = split(triples, args.images, args.test_fraction, args.seed)
    train_triples, val_triples, val_note = split(pool, args.images, args.val_fraction, args.seed + 1)
    load = lambda ts: [x for x in (load_item(t) for t in ts) if x]
    train, val, test = load(train_triples), load(val_triples), load(test_triples)
    if not train or not val or not test:
        raise SystemExit('Tập huấn luyện / validation / test rỗng.')
    print(f'Huấn luyện {len(train)}, validation {len(val)} ({val_note}), test {len(test)} ({test_note})')

    if args.device == 'cuda' and not torch.cuda.is_available():
        raise SystemExit('PyTorch không thấy GPU CUDA (bản cài là bản CPU hoặc thiếu driver).')
    device = torch.device('cuda' if args.device != 'cpu' and torch.cuda.is_available() else 'cpu')
    print(f'Thiết bị: {device}' + (f' ({torch.cuda.get_device_name(0)})' if device.type == 'cuda' else ''))
    model = build_unet(base=args.base, classes=args.classes).to(device)
    params = sum(p.numel() for p in model.parameters())
    opt = torch.optim.Adam(model.parameters(), lr=args.lr)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=args.epochs)
    history, best, stale = [], None, 0
    os.makedirs(args.out, exist_ok=True)
    t_start = time.time()
    for epoch in range(1, args.epochs + 1):
        model.train()
        rng.shuffle(train)
        losses = []
        for i in range(0, len(train), args.batch):
            batch = [augment(d['img'], d['labels'], rng) for d in train[i:i + args.batch]]
            x = torch.from_numpy(np.stack([b[0] for b in batch]))[:, None].to(device)
            y = torch.from_numpy(np.stack([b[1] for b in batch]).astype(np.int64)).to(device)
            loss = loss_fn(model(x), y, args.classes, torch, F)
            opt.zero_grad()
            loss.backward()
            opt.step()
            losses.append(float(loss))
        sched.step()
        summary, _ = evaluate(model, val, args.classes, torch, device)
        history.append({'epoch': epoch, 'loss': float(np.mean(losses)), 'val_dice_iris': summary[1]['dice'],
                        'val_iou_iris': summary[1]['iou'],
                        'val_dice_pupil': summary[2]['dice'] if args.classes == 3 else None})
        print(f"epoch {epoch:3d} loss {np.mean(losses):.4f} val Dice mống mắt {summary[1]['dice']:.4f}"
              + (f" đồng tử {summary[2]['dice']:.4f}" if args.classes == 3 else ''))
        if best is None or summary['select'] > best[0]:
            best = (summary['select'], {k: v.detach().cpu().clone() for k, v in model.state_dict().items()},
                    summary, epoch)
            stale = 0
        else:
            stale += 1
            if stale >= args.patience:
                print(f'Dừng sớm: {args.patience} epoch validation không cải thiện.')
                break

    _, state, val_summary, best_epoch = best
    model.load_state_dict(state)
    test_summary, test_rows = evaluate(model, test, args.classes, torch, device)
    failures = save_failure_cases(test_rows, test, args.out, args.failure_cases)
    meta = {'classes': args.classes, 'device': device.type, 'base': args.base, 'input_size': INPUT_SIZE,
            'loss': 'cross_entropy+dice' if args.classes == 3 else 'bce+dice',
            'augment': 'flip, rotate ±10°, scale 0.9-1.1, shift ±8px, brightness/contrast, blur',
            'val_dice': val_summary[1]['dice'], 'val_iou': val_summary[1]['iou'],
            'test_dice': test_summary[1]['dice'], 'test_iou': test_summary[1]['iou'],
            'test_dice_pupil': test_summary[2]['dice'] if args.classes == 3 else None,
            'test_circle_fit_rate': test_summary['circle_fit_rate'], 'best_epoch': best_epoch,
            'train_images': len(train), 'val_images': len(val), 'test_images': len(test),
            'split': {'test': test_note, 'val': val_note},
            'images': os.path.abspath(args.images), 'masks': os.path.abspath(args.masks)}
    os.makedirs(os.path.dirname(os.path.abspath(args.save)), exist_ok=True)
    torch.save({'model': state, 'meta': meta}, args.save)
    with open(os.path.join(args.out, 'unet_history.json'), 'w', encoding='utf-8') as f:
        json.dump({'meta': meta, 'history': history}, f, ensure_ascii=False, indent=2)

    lines = ['# Kết quả huấn luyện U-Net phân vùng mống mắt', '',
             f'- Dữ liệu: `{args.images}` + mặt nạ `{args.masks}`' + (f' + đồng tử `{args.pupil_masks}`' if args.pupil_masks else ''),
             f'- Chia tập: huấn luyện {len(train)}, validation {len(val)} ({val_note}), test {len(test)} ({test_note})',
             f'- Mô hình: U-Net base={args.base}, {params:,} tham số, {args.classes} lớp, đầu vào {INPUT_SIZE}x{INPUT_SIZE} xám',
             f"- Hàm mất mát: {meta['loss']}; Adam lr {args.lr}, cosine; augmentation: {meta['augment']}",
             f'- Epoch tốt nhất (chọn trên validation): {best_epoch}; thời gian {time.time() - t_start:.0f} s; thiết bị {device.type}',
             '', '| Lớp | Dice val | Dice test (± SD) | IoU test |', '|---|---|---|---|']
    for c in ((1,) if args.classes == 1 else (1, 2)):
        lines.append(f"| {CLASS_NAMES[c]} | {val_summary[c]['dice']:.4f} | {test_summary[c]['dice']:.4f} "
                     f"(± {test_summary[c]['dice_sd']:.4f}) | {test_summary[c]['iou']:.4f} |")
    lines += ['', f"Tỉ lệ ảnh test khớp được đường tròn đồng tử/mống mắt từ mặt nạ: "
                  f"{100 * test_summary['circle_fit_rate']:.1f}% (phần còn lại hệ thống quay về Hough/Daugman).",
              '', '## Failure cases (Dice mống mắt thấp nhất trên test)', '',
              '| Ảnh | Dice | Khớp đường tròn |', '|---|---|---|',
              *[f'| failure_cases/{n} | {d:.3f} | {"có" if ok else "không"} |' for n, d, ok in failures],
              '', f'Trọng số: `{args.save}`. Chưa được dùng cho tới khi chạy experiments/activate_model.py.']
    with open(os.path.join(args.out, 'unet_report.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
