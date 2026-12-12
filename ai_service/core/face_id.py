import json
import threading
from pathlib import Path

import cv2
import numpy as np
import torch

from core.inception_resnet_v1 import InceptionResnetV1

MODELS = Path(__file__).resolve().parents[1] / 'models'
DIM = 512


class FaceRecognizer:
    def __init__(self, observer):
        info = json.loads((MODELS / 'face_model.json').read_text(encoding='utf-8'))
        self.threshold = float(info['threshold'])
        state = torch.load(MODELS / info['weights'], map_location='cpu', weights_only=True)
        self.model = InceptionResnetV1().eval()
        self.model.load_state_dict({k: v for k, v in state.items() if not k.startswith('logits.')})
        self.observer = observer
        self.lock = threading.Lock()

    def embed(self, frame):
        with self.lock:
            points = self.observer.mesh_points(frame)
            if points is None:
                return None
            height, width = frame.shape[:2]
            x0, y0 = np.clip(points.min(axis=0), 0, [width - 1, height - 1]).astype(int)
            x1, y1 = np.clip(points.max(axis=0), 0, [width, height]).astype(int)
            if x1 - x0 < 60 or y1 - y0 < 60:
                return None
            face = cv2.resize(frame[y0:y1, x0:x1], (160, 160), interpolation=cv2.INTER_AREA)
            rgb = cv2.cvtColor(face, cv2.COLOR_BGR2RGB).astype(np.float32)
            tensor = torch.from_numpy((rgb - 127.5) / 128.0).permute(2, 0, 1)[None]
            with torch.inference_mode():
                return self.model(tensor)[0].numpy()


def best_similarity(probe, templates):
    scores = [float(np.dot(probe, stored)) for stored in templates
              if stored is not None and len(stored) == DIM]
    return max(scores) if scores else None
