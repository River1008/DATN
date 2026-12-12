import argparse
import datetime
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from core import model_registry as reg

LABELS = {'mobilenet_v2': 'MobileNetV2', 'resnet18': 'ResNet18', 'mobilenet_v3_large': 'MobileNetV3-Large',
          'mobilenet_v3_small': 'MobileNetV3-Small'}


def install(path, prefix):
    digest = reg.sha256_file(path)
    name = f'{prefix}-{digest[:12]}.pt'
    target = os.path.join(reg.MODELS_DIR, name)
    if os.path.abspath(path) != os.path.abspath(target) and not os.path.isfile(target):
        os.makedirs(reg.MODELS_DIR, exist_ok=True)
        shutil.copy2(path, target)
    return name, digest


def check_unet(path):
    from core.unet import load_unet
    import numpy as np
    model, meta = load_unet(path)
    if model is None:
        raise SystemExit(f'Không nạp được U-Net: {path}')
    from core.unet import predict_masks
    predict_masks(model, np.zeros((256, 256), np.uint8))
    if meta.get('val_dice') is None:
        raise SystemExit('Checkpoint U-Net không có Dice validation trong meta (không do train_unet.py tạo?)')
    return meta


def check_embedding(path):
    import numpy as np
    from core.hybrid_extractor import HybridIrisFeatureExtractor
    ex = HybridIrisFeatureExtractor(weights_path=path)
    if ex.backbone_source != 'finetuned':
        raise SystemExit(f'Không nạp được trọng số embedding: {path}')
    vec = ex.extract_cnn_features(np.full((64, 512), 128, np.uint8))
    dim = int(np.asarray(vec).size)
    if dim != reg.EMBEDDING_DIMS[ex.model.arch]:
        raise SystemExit(f'Số chiều {dim} không đúng kiến trúc {ex.model.arch}')
    import torch
    meta = torch.load(path, map_location='cpu').get('meta', {})
    return ex.model.arch, dim, meta


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--unet', default=None, help='Trọng số U-Net (bỏ trống = phân vùng cổ điển)')
    ap.add_argument('--embedding', default=None, help='Trọng số embedding đã huấn luyện (bỏ trống = ImageNet)')
    ap.add_argument('--thresholds', default=None, help='File ngưỡng của select_threshold.py --write --save')
    ap.add_argument('--version', default=None, help='model_version (mặc định tự đặt theo kiến trúc + ngày)')
    ap.add_argument('--notes', default='')
    ap.add_argument('--dry-run', action='store_true', help='Chỉ kiểm tra, không ghi')
    ap.add_argument('--baseline', action='store_true', help='Quay về bản cơ sở (xóa manifest)')
    args = ap.parse_args()

    if args.baseline:
        if os.path.isfile(reg.MANIFEST_PATH):
            if not args.dry_run:
                os.replace(reg.MANIFEST_PATH, reg.MANIFEST_PATH.replace('.json', '.prev.json'))
            print('Đã gỡ manifest: hệ thống về bản cơ sở. Khởi động lại AI rồi chạy php web_admin\\tools\\activate_model.php')
        else:
            print('Hệ thống đang ở bản cơ sở.')
        return
    if not args.thresholds:
        raise SystemExit('Thiếu --thresholds: ngưỡng phải được chọn trên validation cho đúng bộ trọng số này.')
    if not args.unet and not args.embedding:
        raise SystemExit('Cần ít nhất --unet hoặc --embedding (không thì dùng --baseline).')

    seg = {'type': 'classical', 'weights': None,
           'label': 'Hough + toán tử vi tích phân Daugman'}
    seg_sha = None
    if args.unet:
        meta = check_unet(args.unet)
        seg_sha = reg.sha256_file(args.unet)
        seg = {'type': 'unet', 'weights': None, 'sha256': seg_sha, 'classes': int(meta.get('classes', 1)),
               'val_dice': meta.get('val_dice'), 'test_dice': meta.get('test_dice'),
               'test_dice_pupil': meta.get('test_dice_pupil'), 'test_iou': meta.get('test_iou'),
               'label': f"U-Net {meta.get('classes', 1)} lớp (Dice test mống mắt "
                        f"{meta.get('test_dice', meta.get('val_dice', 0)):.3f})"}
    emb = {'arch': 'mobilenet_v2', 'weights': None, 'source': 'imagenet', 'dim': 1280,
           'label': 'MobileNetV2 ImageNet'}
    emb_sha = None
    if args.embedding:
        arch, dim, meta = check_embedding(args.embedding)
        emb_sha = reg.sha256_file(args.embedding)
        emb = {'arch': arch, 'weights': None, 'sha256': emb_sha, 'source': 'finetuned', 'dim': dim,
               'loss': meta.get('loss'), 'val_EER': meta.get('val_EER'), 'test_EER': meta.get('test_EER_after'),
               'label': f"{LABELS[arch]} {dim}-D huấn luyện theo eye_id ({meta.get('loss', '?')})"}

    with open(args.thresholds, encoding='utf-8') as f:
        thresholds = json.load(f)
    expected = reg.binding_of(seg_sha, emb['arch'], emb_sha)
    if thresholds.get('binding') != expected:
        raise SystemExit('Ngưỡng KHÔNG được chọn trên bộ trọng số này.\n'
                         f'  binding trong file ngưỡng: {thresholds.get("binding")}\n  bộ trọng số kích hoạt:    {expected}\n'
                         'Chạy lại evaluate.py --unet/--weights với đúng các file này rồi select_threshold.py.')
    if thresholds.get('decision') not in ('fused', 'iris_only', 'iriscode'):
        raise SystemExit('File ngưỡng thiếu "decision" (tạo bằng select_threshold.py bản mới).')

    version = args.version or '-'.join(['iris', 'unet' if args.unet else 'classical', emb['arch'].replace('_', ''),
                                        emb['source'], datetime.date.today().strftime('%Y%m%d')])
    manifest = {'model_version': version, 'activated_at': datetime.datetime.now().isoformat(timespec='seconds'),
                'segmentation': seg, 'embedding': emb, 'periocular': dict(reg.PERIOCULAR),
                'thresholds': {k: v for k, v in thresholds.items() if k != 'binding'},
                'binding': expected, 'notes': args.notes}
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    if args.dry_run:
        print('\n--dry-run: đã kiểm tra, chưa ghi.')
        return
    if args.unet:
        seg['weights'], _ = install(args.unet, 'iris_unet')
    if args.embedding:
        emb['weights'], _ = install(args.embedding, f"iris_{emb['arch']}")
    path = reg.write_manifest(manifest)
    reg.load_active(path)
    print(f'\nĐã ghi {path}.\nTiếp theo: khởi động lại AI (deployment\\Setup.ps1 -NoBrowser), rồi\n'
          '  C:\\xampp\\php\\php.exe web_admin\\tools\\activate_model.php\n'
          'Nhân viên có mẫu của mô hình cũ phải đăng ký lại (không lưu ảnh gốc nên không trích lại được).')


if __name__ == '__main__':
    main()
