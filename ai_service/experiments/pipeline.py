import time

import cv2
import numpy as np

from core import config, iriscode, model_registry
from core.hybrid_extractor import HybridIrisFeatureExtractor
from core.noise_mask import eye_noise_mask
from core.normalization import IrisNormalizer
from core.segmentation import IrisSegmenter


def to_eye_crop(image, size=256):
    h, w = image.shape[:2]
    side = max(h, w)
    top, left = (side - h) // 2, (side - w) // 2
    squared = cv2.copyMakeBorder(image, top, side - h - top, left, side - w - left, cv2.BORDER_REPLICATE)
    scale = size / float(side)
    return cv2.resize(squared, (size, size), interpolation=cv2.INTER_CUBIC), (left, top, scale)


def _sha(path):
    return model_registry.sha256_file(path) if path else None


class ExperimentPipeline:

    def __init__(self, weights_path='default', arch=None, unet_path='default'):
        active = model_registry.load_active(verify_hash=False)
        if unet_path == 'default':
            seg = active['segmentation']
            unet_path = seg.get('path') if seg.get('type') == 'unet' else None
        unet_path = None if unet_path in (None, 'none') else unet_path
        if weights_path == 'default':
            weights_path, arch = active['embedding'].get('path'), arch or active['embedding']['arch']
        weights_path = None if weights_path in (None, 'none') else weights_path
        self.segmenter = IrisSegmenter(unet_model_path=unet_path or '')
        self.norm_clahe = IrisNormalizer(use_clahe=True)
        self.norm_raw = IrisNormalizer(use_clahe=False)
        self.extractor = HybridIrisFeatureExtractor(weights_path=weights_path, arch=arch)
        self.binding = model_registry.binding_of(_sha(unet_path), self.extractor.model.arch, _sha(weights_path))

    def segment(self, image):
        color = image if image.ndim == 3 else cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        crop_color, transform = to_eye_crop(color)
        crop_enhanced = self.segmenter.clahe.apply(cv2.cvtColor(crop_color, cv2.COLOR_BGR2GRAY))
        result = self.segmenter.segment_single_hd(crop_enhanced, (0, 0, 256, 256))
        if result is None:
            return None
        pupil, iris = result[0], result[1]
        return {'crop_enhanced': crop_enhanced, 'pupil': tuple(int(v) for v in pupil),
                'iris': tuple(int(v) for v in iris), 'transform': transform,
                'iris_method': self.segmenter.last_segment_info.get('iris_method'),
                'seg_info': dict(self.segmenter.last_segment_info)}

    def process(self, image):
        t0 = time.perf_counter()
        seg = self.segment(image)
        t_seg = time.perf_counter() - t0
        if seg is None:
            return None
        crop, pupil, iris = seg['crop_enhanced'], seg['pupil'], seg['iris']
        ex = self.extractor

        t1 = time.perf_counter()
        strip = self.norm_clahe.normalize(crop, pupil, iris)
        strip_raw = self.norm_raw.normalize(crop, pupil, iris)
        noise, mask_info = eye_noise_mask(crop, pupil, iris, seg['seg_info'])
        strip_mask = self.norm_clahe.normalize_mask(noise, pupil, iris)
        t_norm = time.perf_counter() - t1

        t2 = time.perf_counter()
        rotations = ex.extract_cnn_rotations(strip, strip_mask, config.ROTATION_SHIFTS)
        cnn = rotations[list(config.ROTATION_SHIFTS).index(0)] if 0 in config.ROTATION_SHIFTS \
            else ex.extract_cnn_features(strip, strip_mask)
        record = {
            'pupil': pupil, 'iris': iris, 'transform': seg['transform'],
            'iris_method': seg['iris_method'], 'mask_valid_fraction': mask_info['valid_fraction'],
            'cnn': cnn,
            'cnn_rotations': np.stack(rotations),
            'cnn_nomask': ex.extract_cnn_features(strip, None),
            'cnn_noclahe': ex.extract_cnn_features(strip_raw, strip_mask),
            'cnn_notopcut': ex.extract_cnn_features(strip, strip_mask, top_cut=0.0),
            'periocular': ex.extract_periocular_features(crop),
            'gabor': ex.extract_gabor_features(ex.apply_mask(strip, strip_mask)),
        }
        t_feat = time.perf_counter() - t2

        t3 = time.perf_counter()
        record['iriscode'] = iriscode.encode(strip_raw, strip_mask)
        record['iriscode_nomask'] = iriscode.encode(strip_raw, None)
        t_code = time.perf_counter() - t3
        record['timing_ms'] = {'segmentation': 1000 * t_seg, 'normalization_mask': 1000 * t_norm,
                               'cnn_features': 1000 * t_feat, 'iriscode': 1000 * t_code}
        record['strip'] = strip
        record['strip_mask'] = strip_mask
        return record
