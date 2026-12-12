import os

import cv2
import numpy as np
import torch
import torch.nn as nn
import torchvision.models as models
import torchvision.transforms as transforms

from core import config, iriscode
from core.scoring import cosine_pair, _split_legacy, _present, component_scores

FINETUNED_WEIGHTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                 'models', 'iris_mobilenetv2_finetuned.pt')


BACKBONES = {
    'mobilenet_v2': (models.mobilenet_v2, models.MobileNet_V2_Weights.DEFAULT, 1280),
    'resnet18': (models.resnet18, models.ResNet18_Weights.DEFAULT, 512),
    'mobilenet_v3_large': (models.mobilenet_v3_large, models.MobileNet_V3_Large_Weights.DEFAULT, 960),
    'mobilenet_v3_small': (models.mobilenet_v3_small, models.MobileNet_V3_Small_Weights.DEFAULT, 576),
}


def _strip_head(model, arch):
    if arch == 'resnet18':
        model.fc = nn.Identity()
    else:
        model.classifier = nn.Identity()
    return model


def build_backbone(weights_path=None, arch=None):
    state = None
    if weights_path and os.path.isfile(weights_path):
        state = torch.load(weights_path, map_location='cpu')
        arch = (state.get('meta') or {}).get('arch', arch) if isinstance(state, dict) else arch
    arch = arch or 'mobilenet_v2'
    if arch not in BACKBONES:
        raise ValueError(f'Backbone không hỗ trợ: {arch} (chọn: {", ".join(BACKBONES)})')
    factory, imagenet, dim = BACKBONES[arch]
    if state is not None:
        model = _strip_head(factory(weights=None), arch)
        model.load_state_dict(state.get('backbone', state))
        source = 'finetuned'
    else:
        model = _strip_head(factory(weights=imagenet), arch)
        source = 'imagenet'
    model.arch, model.embedding_dim = arch, dim
    model.eval()
    return model, source


def _l2(vector):
    vector = np.asarray(vector, dtype=np.float32).flatten()
    norm = np.linalg.norm(vector)
    return vector / norm if norm > 0 else vector


class HybridIrisFeatureExtractor:
    def __init__(self, gabor_scales=config.GABOR_SCALES, gabor_orientations=config.GABOR_ORIENTATIONS,
                 weights_path=None, thresholds=None, arch=None):
        self.model, self.backbone_source = build_backbone(weights_path, arch)
        self.embedding_dim = self.model.embedding_dim
        if self.model.arch == 'mobilenet_v2' and self.backbone_source == 'imagenet':
            self.peri_model = self.model
        else:
            self.peri_model, _ = build_backbone(None, 'mobilenet_v2')
        self.preprocess = transforms.Compose([
            transforms.ToPILImage(),
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ])
        self.gabor_kernels = self._build_gabor_filters(gabor_scales, gabor_orientations)
        self.thresholds = thresholds or config.load_thresholds()

    def _build_gabor_filters(self, scales, orientations):
        filters = []
        ksize = 31
        for scale in range(scales):
            sigma = 1.0 + scale * 0.5
            lambd = 10.0 + scale * 5.0
            for theta in np.arange(0, np.pi, np.pi / orientations):
                kernel = cv2.getGaborKernel((ksize, ksize), sigma, theta, lambd, 0.5, 0, ktype=cv2.CV_32F)
                kernel /= 1.5 * kernel.sum()
                filters.append(kernel)
        return filters

    def extract_gabor_features(self, normalized_iris):
        gray = cv2.cvtColor(normalized_iris, cv2.COLOR_BGR2GRAY) if normalized_iris.ndim == 3 else normalized_iris.copy()
        gray = cv2.resize(gray, (128, 128))
        features = []
        for kernel in self.gabor_kernels:
            filtered = cv2.filter2D(gray, cv2.CV_8UC3, kernel)
            features.append(filtered.mean())
            features.append(filtered.std())
        return _l2(np.array(features, dtype=np.float32))

    def _embed(self, image, model=None):
        img_color = cv2.cvtColor(image, cv2.COLOR_GRAY2RGB) if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        batch = self.preprocess(img_color).unsqueeze(0)
        with torch.no_grad():
            features = (model or self.model)(batch)
        return _l2(features.numpy())

    @staticmethod
    def apply_mask(strip, mask):
        if mask is None:
            return strip
        valid = mask > 0
        if valid.sum() < 0.1 * mask.size:
            return strip
        filled = strip.copy()
        filled[~valid] = int(np.mean(strip[valid]))
        return filled

    @staticmethod
    def crop_top_rows(normalized_iris, fraction=0.25):
        if normalized_iris.ndim >= 2 and normalized_iris.shape[0] >= 32 and fraction > 0:
            h = normalized_iris.shape[0]
            return normalized_iris[int(h * fraction):, :]
        return normalized_iris

    def extract_cnn_features(self, normalized_iris, mask=None, top_cut=0.25):
        strip = self.apply_mask(normalized_iris, mask)
        return self._embed(self.crop_top_rows(strip, top_cut))

    def extract_cnn_rotations(self, normalized_iris, mask=None, shifts=config.ROTATION_SHIFTS, top_cut=0.25):
        strip = self.apply_mask(normalized_iris, mask)
        return [self._embed(self.crop_top_rows(np.roll(strip, shift, axis=1), top_cut)) for shift in shifts]

    def extract_periocular_features(self, eye_crop):
        if eye_crop is None:
            return None
        return self._embed(eye_crop, self.peri_model)

    def extract_features(self, normalized_iris, eye_crop=None, include_gabor=True, mask=None,
                         rotation_shifts=None):
        if rotation_shifts:
            rotations = self.extract_cnn_rotations(normalized_iris, mask, rotation_shifts)
            cnn_vector = rotations[list(rotation_shifts).index(0)] if 0 in rotation_shifts                 else self.extract_cnn_features(normalized_iris, mask)
            result = {'cnn': cnn_vector, 'cnn_rotations': rotations}
        else:
            cnn_vector = self.extract_cnn_features(normalized_iris, mask)
            result = {'cnn': cnn_vector}
        if include_gabor:
            result['gabor'] = self.extract_gabor_features(self.apply_mask(normalized_iris, mask))
        if eye_crop is not None:
            peri_vector = self.extract_periocular_features(eye_crop)
            result['periocular'] = peri_vector
            result['hybrid'] = np.concatenate([peri_vector, cnn_vector])
        else:
            result['periocular'] = None
            result['hybrid'] = cnn_vector
        return result

    def match(self, features_1, features_2, threshold=None, method='hybrid', **_ignored):
        t = self.thresholds
        p_cnn, g_cnn = _split_legacy(features_1)['cnn'], _split_legacy(features_2)['cnn']
        if _present(p_cnn) and _present(g_cnn) and np.asarray(p_cnn).size != np.asarray(g_cnn).size:
            return False, 0.0, {'method': 'model_mismatch_rejected', 'score': 0.0, 'cnn_score': 0.0,
                                'centered_score': 0.0, 'gabor_score': 0.0, 'weighted_hybrid': 0.0,
                                'needs_reenroll': True}
        if t.get('decision') == 'iriscode':
            p_code = features_1.get('iriscode') if isinstance(features_1, dict) else None
            g_code = features_2.get('iriscode') if isinstance(features_2, dict) else None
            limit = t['hamming_max'] if threshold is None else threshold
            hd = iriscode.hamming_packed(p_code, g_code) if _present(p_code) and _present(g_code) else None
            if hd is None:
                return False, 0.0, {'method': 'iriscode_unavailable', 'score': 0.0, 'cnn_score': 0.0,
                                    'centered_score': 0.0, 'gabor_score': 0.0, 'weighted_hybrid': 0.0,
                                    'needs_reenroll': not _present(g_code)}
            similarity = max(0.0, min(1.0, 1.0 - hd))
            return bool(hd <= limit), similarity, {
                'method': 'iriscode_hamming', 'score': similarity, 'hamming': hd, 'hamming_max': limit,
                'cnn_score': 0.0, 'centered_score': 0.0, 'gabor_score': 0.0, 'weighted_hybrid': similarity}
        s = component_scores(features_1, features_2)
        cnn_raw, cnn_cent = s['cnn_raw'], s['cnn_cent']
        if t.get('decision') == 'iris_only':
            iris_threshold = t['cnn_only'] if threshold is None else threshold
            similarity = float(0.6 * cnn_raw + 0.4 * cnn_cent)
            is_matched = bool(similarity >= iris_threshold)
            scores = {'method': 'iris_embedding_cosine', 'score': similarity, 'cnn_score': cnn_raw,
                      'centered_score': cnn_cent, 'periocular_raw': s.get('peri_raw'),
                      'periocular_cent': s.get('peri_cent'), 'gabor_score': s.get('gabor_raw', 0.0),
                      'weighted_hybrid': similarity}
            return is_matched, max(0.0, min(1.0, similarity)), scores
        if 'peri_raw' in s:
            fused_threshold = t['fused'] if threshold is None else threshold
            w = float(t['fusion_weight_periocular'])
            p_score = 0.60 * s['peri_raw'] + 0.40 * s['peri_cent']
            c_score = 0.60 * cnn_raw + 0.40 * cnn_cent
            similarity = max(0.0, min(1.0, float(w * p_score + (1.0 - w) * c_score)))
            is_matched = bool(similarity >= fused_threshold
                              and s['peri_cent'] >= t['periocular_centered']
                              and cnn_raw >= t['cnn_raw_with_periocular'])
            scores = {'method': 'dual_fused_biometric', 'score': similarity, 'cnn_score': cnn_raw,
                      'centered_score': cnn_cent, 'periocular_raw': s['peri_raw'],
                      'periocular_cent': s['peri_cent'], 'gabor_score': s.get('gabor_raw', 0.0),
                      'weighted_hybrid': similarity}
        else:
            similarity = float(0.60 * cnn_raw + 0.40 * cnn_cent) if cnn_cent > 0 else float(cnn_raw * 0.5)
            similarity = max(0.0, min(1.0, similarity))
            is_matched = False
            scores = {'method': 'legacy_cnn_only_rejected', 'score': similarity, 'cnn_score': cnn_raw,
                      'centered_score': cnn_cent, 'gabor_score': s.get('gabor_raw', 0.0),
                      'weighted_hybrid': similarity, 'needs_reenroll': True}
        return is_matched, similarity, scores
