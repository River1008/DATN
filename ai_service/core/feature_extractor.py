import torch
import torch.nn as nn
import torchvision.models as models
import torchvision.transforms as transforms
import numpy as np
import cv2

class IrisFeatureExtractor:
    def __init__(self):
        weights = models.MobileNet_V2_Weights.DEFAULT
        self.model = models.mobilenet_v2(weights=weights)
        
        self.model.classifier = nn.Identity()
        self.model.eval()
        
        self.preprocess = transforms.Compose([
            transforms.ToPILImage(),
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ])

    def extract_features(self, normalized_iris):
        if len(normalized_iris.shape) == 2:
            img_color = cv2.cvtColor(normalized_iris, cv2.COLOR_GRAY2RGB)
        else:
            img_color = cv2.cvtColor(normalized_iris, cv2.COLOR_BGR2RGB)

        input_tensor = self.preprocess(img_color)
        input_batch = input_tensor.unsqueeze(0)
        
        with torch.no_grad():
            features = self.model(input_batch)
            
        feature_vector = features.numpy().flatten()
        
        norm = np.linalg.norm(feature_vector)
        if norm > 0:
            feature_vector = feature_vector / norm
            
        return feature_vector

    def match(self, feature_vector_1, feature_vector_2, threshold=0.72):
        similarity = float(np.dot(feature_vector_1, feature_vector_2))
        is_matched = bool(similarity >= threshold)
        return is_matched, similarity
