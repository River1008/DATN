import cv2
import numpy as np

from core import config


class IrisNormalizer:
    def __init__(self, polar_height=config.NORM_HEIGHT, polar_width=config.NORM_WIDTH, use_clahe=True):
        self.polar_height = polar_height
        self.polar_width = polar_width
        self.use_clahe = use_clahe
        self.clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))

    def _grid(self, pupil_circle, iris_circle):
        xp, yp, rp = pupil_circle
        xi, yi, ri = iris_circle
        theta = np.linspace(0, 2 * np.pi, self.polar_width, endpoint=False)
        radius = np.linspace(0, 1, self.polar_height)
        T, R = np.meshgrid(theta, radius)
        x_pupil, y_pupil = xp + rp * np.cos(T), yp + rp * np.sin(T)
        x_iris, y_iris = xi + ri * np.cos(T), yi + ri * np.sin(T)
        X = (1 - R) * x_pupil + R * x_iris
        Y = (1 - R) * y_pupil + R * y_iris
        return X.astype(np.float32), Y.astype(np.float32)

    def normalize(self, image, pupil_circle, iris_circle):
        if image.ndim == 3:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        X, Y = self._grid(pupil_circle, iris_circle)
        normalized_iris = cv2.remap(image, X, Y, cv2.INTER_LINEAR)
        if self.use_clahe and normalized_iris is not None and normalized_iris.size > 0:
            normalized_iris = self.clahe.apply(normalized_iris)
        return normalized_iris

    def normalize_mask(self, mask, pupil_circle, iris_circle):
        X, Y = self._grid(pupil_circle, iris_circle)
        strip_mask = cv2.remap(mask, X, Y, cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        return (strip_mask > 127).astype(np.uint8) * 255
