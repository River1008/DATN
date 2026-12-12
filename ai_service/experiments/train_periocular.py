import argparse
import json
import os
import random
import sys

import cv2
import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.hybrid_extractor import BACKBONES, build_backbone
from experiments import metrics
from experiments.finetune import CosineClassifier, pick_device

MEAN = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
STD = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
SIZE = (96, 224)


def load_people(root, min_images):
    people = {}
    for name in sorted(os.listdir(root)):
        folder = os.path.join(root, name)
        if os.path.isdir(folder):
            files = [os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.lower().endswith('.png')]
            if len(files) >= min_images:
                people[name] = files
    return people


def to_tensor(image, augment, rng):
    img = image
    if augment:
        if rng.random() < 0.6:
            f = rng.uniform(0.4, 0.9)
            small = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
            img = cv2.resize(small, (image.shape[1], image.shape[0]), interpolation=cv2.INTER_LINEAR)
        if rng.random() < 0.4:
            img = cv2.GaussianBlur(img, (0, 0), rng.uniform(0.5, 1.5))
        dx, dy = rng.randint(-6, 6), rng.randint(-4, 4)
        img = np.roll(np.roll(img, dx, axis=1), dy, axis=0)
        img = np.clip(img.astype(np.float32) * rng.uniform(0.7, 1.3) + rng.uniform(-25, 25), 0, 255)
    img = cv2.resize(np.asarray(img, dtype=np.float32), (SIZE[1], SIZE[0]), interpolation=cv2.INTER_LINEAR)
    t = torch.from_numpy(img[:, :, ::-1].copy() / 255.0).float().permute(2, 0, 1)[None]
    return ((t - MEAN) / STD)[0]


def embed(model, images, device, batch=64):
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(images), batch):
            x = torch.stack([to_tensor(im, False, None) for im in images[i:i + batch]]).to(device)
            out.append(F.normalize(model(x), dim=1).cpu().numpy())
    return np.concatenate(out)


def eer_of(model, images, labels, device):
    e = embed(model, images, device)
    raw, cent = metrics.cosine_matrices(e)
    g, i = metrics.pair_scores(metrics.combine(raw, cent), np.asarray(labels))
    return metrics.verification_metrics(g, i)[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--data', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--arch', default='mobilenet_v3_large', choices=list(BACKBONES))
    ap.add_argument('--min-images', type=int, default=4)
    ap.add_argument('--epochs', type=int, default=40)
    ap.add_argument('--patience', type=int, default=8)
    ap.add_argument('--ids-per-batch', type=int, default=24)
    ap.add_argument('--images-per-id', type=int, default=4)
    ap.add_argument('--lr', type=float, default=1e-4)
    ap.add_argument('--head-lr', type=float, default=1e-2)
    ap.add_argument('--scale', type=float, default=30.0)
    ap.add_argument('--cos-margin', type=float, default=0.2)
    ap.add_argument('--val-fraction', type=float, default=0.15)
    ap.add_argument('--test-fraction', type=float, default=0.25)
    ap.add_argument('--seed', type=int, default=7)
    ap.add_argument('--device', default='auto', choices=['auto', 'cpu', 'cuda'])
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    rng = random.Random(args.seed)
    torch.manual_seed(args.seed)
    device = pick_device(args.device)

    people = load_people(args.data, args.min_images)
    names = sorted(people)
    rng.shuffle(names)
    n_test, n_val = int(len(names) * args.test_fraction), int(len(names) * args.val_fraction)
    test_n, val_n, train_n = names[:n_test], names[n_test:n_test + n_val], names[n_test + n_val:]
    if len(val_n) < 2 or len(test_n) < 2:
        raise SystemExit('Cần ít nhất 2 người mỗi tập validation/test.')
    with open(os.path.join(args.out, 'holdout_people.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(sorted(test_n)) + '\n')

    read = lambda path: cv2.imread(path)
    def pack(group):
        images, labels = [], []
        for name in group:
            for p in people[name]:
                images.append(read(p)); labels.append(name)
        return images, labels
    val_x, val_l = pack(val_n)
    test_x, test_l = pack(test_n)
    train_imgs = {n: [read(p) for p in people[n]] for n in train_n}
    print(f'Người: train {len(train_n)}, validation {len(val_n)}, test {len(test_n)} | ảnh test {len(test_x)} | thiết bị {device}')

    model, _ = build_backbone(None, args.arch)
    dim = model.embedding_dim
    model.to(device)
    before_test = eer_of(model, test_x, test_l, device)
    before_val = eer_of(model, val_x, val_l, device)
    print(f"ImageNet: EER val {100 * before_val['EER']:.2f}%, EER test {100 * before_test['EER']:.2f}%")

    ids = list(train_imgs)
    lab_index = {n: k for k, n in enumerate(ids)}
    head = CosineClassifier(dim, len(ids), args.scale, args.cos_margin).to(device)
    optimizer = torch.optim.AdamW([{'params': model.parameters(), 'lr': args.lr},
                                   {'params': head.parameters(), 'lr': args.head_lr}], weight_decay=1e-4)
    per_batch = max(2, min(args.ids_per_batch, len(ids)))
    best, stale, history = None, 0, []
    for epoch in range(1, args.epochs + 1):
        model.train()
        rng.shuffle(ids)
        losses = []
        for start in range(0, len(ids) - per_batch + 1, per_batch):
            xs, ys = [], []
            for n in ids[start:start + per_batch]:
                for img in rng.choices(train_imgs[n], k=args.images_per_id):
                    xs.append(to_tensor(img, True, rng)); ys.append(lab_index[n])
            loss = head(model(torch.stack(xs).to(device)), torch.tensor(ys, device=device))
            optimizer.zero_grad(); loss.backward(); optimizer.step()
            losses.append(float(loss.detach()))
        val = eer_of(model, val_x, val_l, device)
        history.append({'epoch': epoch, 'loss': float(np.mean(losses)), 'val_EER': val['EER']})
        print(f"epoch {epoch}: loss {history[-1]['loss']:.4f}, EER validation {100 * val['EER']:.2f}%", flush=True)
        if best is None or val['EER'] < best[0]:
            best = (val['EER'], {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}, epoch)
            stale = 0
        else:
            stale += 1
            if stale >= args.patience:
                print('Dừng sớm.')
                break
    model.load_state_dict(best[1])
    after_test = eer_of(model, test_x, test_l, device)
    save = os.path.join(args.out, f'periocular_{args.arch}.pt')
    torch.save({'backbone': model.state_dict(), 'meta': {'arch': args.arch, 'task': 'periocular', 'size': list(SIZE),
                                                         'epoch': best[2], 'train_people': len(train_n)}}, save)
    report = ['# Embedding vùng quanh mắt (LFW)', '',
              f'- Người: huấn luyện {len(train_n)}, validation {len(val_n)}, test {len(test_n)} (không chung người)',
              f'- Kiến trúc {args.arch}, CosFace s={args.scale} m={args.cos_margin}, epoch chọn trên validation: {best[2]}', '',
              '| | EER validation | EER test |', '|---|---|---|',
              f"| ImageNet (trước) | {100 * before_val['EER']:.2f}% | {100 * before_test['EER']:.2f}% |",
              f"| Sau huấn luyện | {100 * best[0]:.2f}% | {100 * after_test['EER']:.2f}% |", '',
              f"d' test sau huấn luyện: {after_test['d_prime']:.2f}. Trọng số: `{save}` (chưa kích hoạt).",
              '', 'Lưu ý: ảnh LFW là ảnh mặt báo chí đã căn giữa, KHÔNG phải webcam của hệ thống; số đo này chỉ cho thấy '
              'khả năng phân biệt người của embedding, chưa phải EER trên camera thật.']
    with open(os.path.join(args.out, 'train_report.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(report) + '\n')
    with open(os.path.join(args.out, 'history.json'), 'w') as f:
        json.dump(history, f)
    print('\n'.join(report))


if __name__ == '__main__':
    main()
