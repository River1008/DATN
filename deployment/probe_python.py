import argparse
import importlib
import json
import os
import sys
from urllib.parse import urlparse

parser = argparse.ArgumentParser()
parser.add_argument('--prepare', action='store_true')
args = parser.parse_args()
errors = []
versions = {}
if not ((3, 10) <= sys.version_info[:2] <= (3, 12)):
    errors.append('Requires Python 3.10-3.12 x64')
if sys.maxsize <= 2**32:
    errors.append('Requires 64-bit Python')
for name in ('fastapi', 'uvicorn', 'numpy', 'cv2', 'onnxruntime', 'torch', 'torchvision',
             'google.generativeai', 'multipart', 'dotenv', 'PIL'):
    try:
        module = importlib.import_module(name)
        versions[name] = getattr(module, '__version__', 'available')
    except Exception as exc:
        errors.append(f'{name}: {exc}')
if not errors:
    try:
        import torch
        from torchvision import models
        weights = models.MobileNet_V2_Weights.DEFAULT
        checkpoint = os.path.join(torch.hub.get_dir(), 'checkpoints', os.path.basename(urlparse(weights.url).path))
        if args.prepare:
            models.mobilenet_v2(weights=weights).eval()
        elif not os.path.isfile(checkpoint):
            errors.append('MobileNetV2 weights not cached; run setup with Internet')
        else:
            models.mobilenet_v2(weights=weights).eval()
        eye = os.path.join(importlib.import_module('cv2').data.haarcascades, 'haarcascade_eye.xml')
        if not os.path.isfile(eye):
            errors.append('OpenCV eye cascade missing')
    except Exception as exc:
        errors.append(f'Model: {exc}')
print(json.dumps({'python': sys.version.split()[0], 'modules': versions, 'errors': errors}))
sys.exit(1 if errors else 0)
