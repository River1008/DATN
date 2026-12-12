import argparse
import json
import os
import pickle
import random
import sys

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.hybrid_extractor import BACKBONES, FINETUNED_WEIGHTS, HybridIrisFeatureExtractor, build_backbone
from experiments import metrics
from experiments.dataset import Sample, split_by_subject

MEAN = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
STD = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
DEVICE = torch.device('cpu')


def pick_device(choice):
    if choice == 'cuda' and not torch.cuda.is_available():
        raise SystemExit('PyTorch không thấy GPU CUDA (bản cài là bản CPU hoặc thiếu driver).')
    if choice == 'cpu' or not torch.cuda.is_available():
        return torch.device('cpu')
    return torch.device('cuda')


def default_save_path(arch):
    if arch == 'mobilenet_v2':
        return FINETUNED_WEIGHTS
    return os.path.join(os.path.dirname(FINETUNED_WEIGHTS), f'iris_{arch}_finetuned.pt')


def prepare(strip, mask, augment, rng):
    strip = HybridIrisFeatureExtractor.apply_mask(strip, mask).astype(np.float32)
    if augment:
        strip = np.roll(strip, rng.randint(-16, 16), axis=1)
        strip = np.clip(strip * rng.uniform(0.85, 1.15) + rng.uniform(-15, 15), 0, 255)
    strip = strip[int(strip.shape[0] * 0.25):]
    t = torch.from_numpy(strip / 255.0).float()[None, None]
    t = F.interpolate(t, size=(224, 224), mode='bilinear', align_corners=False).repeat(1, 3, 1, 1)
    return ((t - MEAN) / STD)[0]


def embed(model, strips, masks, batch=32):
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(strips), batch):
            x = torch.stack([prepare(s, m, False, None) for s, m in zip(strips[i:i + batch], masks[i:i + batch])])
            out.append(F.normalize(model(x.to(DEVICE)), dim=1).cpu().numpy())
    return np.concatenate(out)


def eer_of(model, strips, masks, labels):
    e = embed(model, strips, masks)
    raw, cent = metrics.cosine_matrices(e)
    g, i = metrics.pair_scores(metrics.combine(raw, cent), labels)
    return metrics.verification_metrics(g, i)[0]


def batch_hard_triplet(emb, labels, margin):
    dist = torch.cdist(emb, emb)
    same = labels[:, None] == labels[None, :]
    hardest_pos = (dist * same.float()).max(dim=1).values
    hardest_neg = (dist + same.float() * 1e6).min(dim=1).values
    return F.relu(hardest_pos - hardest_neg + margin).mean()


class CosineClassifier(nn.Module):

    def __init__(self, dim, classes, scale=30.0, margin=0.2):
        super().__init__()
        self.weight = nn.Parameter(torch.randn(classes, dim) * 0.01)
        self.scale, self.margin = scale, margin

    def forward(self, emb, labels):
        cos = F.linear(F.normalize(emb, dim=1), F.normalize(self.weight, dim=1))
        cos = cos - self.margin * F.one_hot(labels, cos.shape[1]).float()
        return F.cross_entropy(self.scale * cos, labels)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--features', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--extra-features', nargs='*', default=[],
                    help='features.pkl bộ khác, CHỈ thêm vào tập huấn luyện (validation/test giữ nguyên)')
    ap.add_argument('--arch', default='resnet18', choices=list(BACKBONES),
                    help='resnet18 = baseline độ chính xác; mobilenet_v3_large/small = nhẹ (đề cương)')
    ap.add_argument('--loss', default='ce', choices=['ce', 'triplet', 'ce+triplet'])
    ap.add_argument('--epochs', type=int, default=30)
    ap.add_argument('--patience', type=int, default=6, help='Dừng sớm khi EER validation không giảm')
    ap.add_argument('--ids-per-batch', type=int, default=16)
    ap.add_argument('--images-per-id', type=int, default=4)
    ap.add_argument('--lr', type=float, default=1e-4)
    ap.add_argument('--head-lr', type=float, default=1e-2)
    ap.add_argument('--scale', type=float, default=30.0)
    ap.add_argument('--cos-margin', type=float, default=0.2)
    ap.add_argument('--margin', type=float, default=0.3, help='Margin triplet')
    ap.add_argument('--val-fraction', type=float, default=0.15)
    ap.add_argument('--test-fraction', type=float, default=0.3)
    ap.add_argument('--seed', type=int, default=7)
    ap.add_argument('--device', default='auto', choices=['auto', 'cpu', 'cuda'],
                    help="auto = dùng GPU NVIDIA nếu PyTorch có CUDA, ngược lại CPU")
    ap.add_argument('--save', default=None, help='Mặc định models/iris_<arch>_finetuned.pt')
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    rng = random.Random(args.seed)
    torch.manual_seed(args.seed)

    with open(args.features, 'rb') as f:
        data = pickle.load(f)
    samples = [Sample(p, l, s) for p, l, s in zip(data['ok_paths'], data['labels'], data['subjects'])]
    train_frac = 1 - args.val_fraction - args.test_fraction
    train_s, val_s, test_s = split_by_subject(samples, (train_frac, args.val_fraction, args.test_fraction),
                                              seed=args.seed)
    index = {p: k for k, p in enumerate(data['ok_paths'])}
    pick = lambda group: [data['records'][index[s.path]] for s in group]
    train_r, val_r, test_r = pick(train_s), pick(val_s), pick(test_s)
    train_l = [s.identity for s in train_s]
    for extra_path in args.extra_features:
        with open(extra_path, 'rb') as f:
            extra = pickle.load(f)
        if set(extra['subjects']) & set(data['subjects']):
            raise SystemExit(f'Mã người trong {extra_path} trùng bộ chính.')
        train_r = train_r + extra['records']
        train_l = train_l + list(extra['labels'])
        print(f"Thêm vào huấn luyện: {extra_path}: {len(set(extra['labels']))} eye_id, {len(extra['records'])} ảnh")
    val_l, test_l = np.array([s.identity for s in val_s]), np.array([s.identity for s in test_s])
    if len(set(val_l)) < 2 or len(set(test_l)) < 2:
        raise SystemExit('Validation và test cần ít nhất 2 eye_id mỗi tập. Dùng bộ dữ liệu lớn hơn.')
    for name, group in (('holdout_subjects.txt', test_s), ('val_subjects.txt', val_s)):
        with open(os.path.join(args.out, name), 'w', encoding='utf-8') as f:
            f.write('\n'.join(sorted({s.subject for s in group})) + '\n')

    args.save = args.save or default_save_path(args.arch)
    global DEVICE
    DEVICE = pick_device(args.device)
    print(f'Thiết bị: {DEVICE}' + (f' ({torch.cuda.get_device_name(0)})' if DEVICE.type == 'cuda' else ''))
    model, _ = build_backbone(None, args.arch)
    dim = model.embedding_dim
    model.to(DEVICE)
    strips = lambda rs: ([r['strip'] for r in rs], [r['strip_mask'] for r in rs])
    val_x, test_x = strips(val_r), strips(test_r)
    before_test = eer_of(model, *test_x, test_l)
    before_val = eer_of(model, *val_x, val_l)
    print(f"ImageNet: EER val {100 * before_val['EER']:.2f}%, EER test {100 * before_test['EER']:.2f}%")

    by_id = {}
    for k, lab in enumerate(train_l):
        by_id.setdefault(lab, []).append(k)
    ids = [i for i, v in by_id.items() if len(v) >= 2]
    lab_index = {lab: n for n, lab in enumerate(ids)}
    head = CosineClassifier(dim, len(ids), args.scale, args.cos_margin).to(DEVICE) if 'ce' in args.loss else None
    groups = [{'params': model.parameters(), 'lr': args.lr}]
    if head is not None:
        groups.append({'params': head.parameters(), 'lr': args.head_lr})
    optimizer = torch.optim.AdamW(groups, weight_decay=1e-4)
    per_batch = max(2, min(args.ids_per_batch, len(ids)))
    history, best, stale = [], None, 0
    for epoch in range(1, args.epochs + 1):
        model.train()
        rng.shuffle(ids)
        losses = []
        for start in range(0, len(ids) - per_batch + 1, per_batch):
            xs, ys = [], []
            for lab in ids[start:start + per_batch]:
                for k in rng.choices(by_id[lab], k=args.images_per_id):
                    xs.append(prepare(train_r[k]['strip'], train_r[k]['strip_mask'], True, rng))
                    ys.append(lab_index[lab])
            y = torch.tensor(ys, device=DEVICE)
            emb = model(torch.stack(xs).to(DEVICE))
            loss = 0.0
            if head is not None:
                loss = loss + head(emb, y)
            if 'triplet' in args.loss:
                loss = loss + batch_hard_triplet(F.normalize(emb, dim=1), y, args.margin)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            losses.append(float(loss))
        val = eer_of(model, *val_x, val_l)
        history.append({'epoch': epoch, 'loss': float(np.mean(losses)) if losses else float('nan'),
                        'val_EER': val['EER'], 'val_d_prime': val['d_prime']})
        print(f"epoch {epoch}: loss {history[-1]['loss']:.4f}, EER validation {100 * val['EER']:.2f}%")
        if best is None or val['EER'] < best[0]:
            best = (val['EER'], {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}, epoch, val)
            stale = 0
        else:
            stale += 1
            if stale >= args.patience:
                print(f'Dừng sớm: {args.patience} epoch EER validation không giảm.')
                break

    if best is None:
        raise SystemExit('Không đủ eye_id có >= 2 ảnh để tạo batch huấn luyện.')
    best_val_eer, state, best_epoch, best_val = best
    model.load_state_dict(state)
    after_test = eer_of(model, *test_x, test_l)
    meta = {'arch': args.arch, 'embedding_dim': dim, 'loss': args.loss, 'scale': args.scale,
            'cos_margin': args.cos_margin, 'triplet_margin': args.margin, 'lr': args.lr, 'best_epoch': best_epoch,
            'features': os.path.abspath(args.features), 'device': DEVICE.type,
            'train_identities': len(ids), 'val_identities': int(len(set(val_l))),
            'test_identities': int(len(set(test_l))),
            'val_EER_before': before_val['EER'], 'val_EER': best_val_eer,
            'test_EER_before': before_test['EER'], 'test_EER_after': after_test['EER']}
    os.makedirs(os.path.dirname(os.path.abspath(args.save)), exist_ok=True)
    torch.save({'backbone': state, 'meta': meta}, args.save)

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.5))
    ax[0].plot([h['epoch'] for h in history], [h['loss'] for h in history])
    ax[0].set_title(f'Hàm mất mát huấn luyện ({args.loss})')
    ax[1].plot([h['epoch'] for h in history], [100 * h['val_EER'] for h in history], label='validation')
    ax[1].axhline(100 * before_val['EER'], ls='--', color='gray', label='ImageNet (validation)')
    ax[1].axvline(best_epoch, ls=':', color='green', label='epoch chọn')
    ax[1].set_title('EER trên người chưa thấy (%)')
    ax[1].legend()
    fig.tight_layout()
    fig.savefig(os.path.join(args.out, 'finetune_curves.png'), dpi=150)
    plt.close(fig)
    loss_text = {'ce': f'Cross-Entropy theo eye_id, bộ phân loại cosine (CosFace s={args.scale}, m={args.cos_margin})',
                 'triplet': f'triplet batch-hard, margin {args.margin}',
                 'ce+triplet': f'CosFace (s={args.scale}, m={args.cos_margin}) + triplet (margin {args.margin})'}[args.loss]
    report = [f'# Huấn luyện embedding {args.arch} ({dim} chiều) theo eye_id', '',
              f'- Chia theo người: huấn luyện {len(ids)} eye_id, validation {len(set(val_l))}, test {len(set(test_l))} '
              '(ba tập không chung người)',
              f'- Hàm mất mát: {loss_text}; AdamW lr {args.lr}; tối đa {args.epochs} epoch, dừng sớm {args.patience}',
              '- Tăng cường: dịch vòng ±16 cột (xoay đầu), độ sáng/tương phản',
              f'- Epoch chọn trên validation: {best_epoch}', '',
              '| | EER validation | EER test |', '|---|---|---|',
              f"| ImageNet (trước) | {100 * before_val['EER']:.2f}% | {100 * before_test['EER']:.2f}% |",
              f"| Sau huấn luyện | {100 * best_val_eer:.2f}% | {100 * after_test['EER']:.2f}% |", '',
              f'Trọng số: `{args.save}` (chưa dùng cho tới khi activate_model.py). Hình: finetune_curves.png',
              'Bước tiếp: evaluate.py --weights <file> --subjects-file holdout_subjects.txt rồi select_threshold.py.']
    with open(os.path.join(args.out, 'finetune_report.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(report) + '\n')
    with open(os.path.join(args.out, 'finetune_history.json'), 'w', encoding='utf-8') as f:
        json.dump({'meta': meta, 'history': history}, f, ensure_ascii=False, indent=2)
    print('\n'.join(report))


if __name__ == '__main__':
    main()
