import json
from pathlib import Path
import cv2
import numpy as np
import tensorflow as tf

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
MODEL_PATH = BASE_DIR / "ai" / "models" / "orion_rover_first_cnn.keras"
LABELS_PATH = BASE_DIR / "ai" / "models" / "orion_rover_first_labels.json"
IMAGE_SIZE = 128

_model = None
_labels = None

def apply_clahe_rgb(rgb_img):
    lab = cv2.cvtColor(rgb_img, cv2.COLOR_RGB2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l = clahe.apply(l)
    merged = cv2.merge((l, a, b))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2RGB)

def center_crop_square(img):
    h, w = img.shape[:2]
    side = int(min(h, w) * 0.85)
    y1 = max(0, (h - side) // 2)
    x1 = max(0, (w - side) // 2)
    return img[y1:y1 + side, x1:x1 + side]

def load_model():
    global _model, _labels
    if _model is None:
        if not MODEL_PATH.exists():
            raise FileNotFoundError(f"Modele introuvable : {MODEL_PATH}")
        if not LABELS_PATH.exists():
            raise FileNotFoundError(f"Fichier des classes introuvable : {LABELS_PATH}")
        _model = tf.keras.models.load_model(MODEL_PATH)
        with open(LABELS_PATH, "r", encoding="utf-8") as file:
            _labels = json.load(file)
    return _model, _labels

def prepare_image(image_bytes):
    if not image_bytes:
        raise ValueError("Image vide")
    image_array = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Format d'image invalide")

    cropped = center_crop_square(image)
    rgb = cv2.cvtColor(cropped, cv2.COLOR_BGR2RGB)
    resized = cv2.resize(rgb, (IMAGE_SIZE, IMAGE_SIZE))
    enhanced = apply_clahe_rgb(resized)
    batch = np.expand_dims(enhanced.astype(np.float32), axis=0)
    return batch

def predict_sign(image_bytes):
    model, labels = load_model()
    input_tensor = prepare_image(image_bytes)
    probs = model.predict(input_tensor, verbose=0).flatten()
    best_idx = int(np.argmax(probs))
    confidence = round(float(probs.item(best_idx)) * 100.0, 2)
    class_name = labels.get(str(best_idx), "NO_SIGN")

    all_scores = {
        labels[str(i)]: round(float(probs.item(i)) * 100.0, 2)
        for i in range(probs.size)
        if str(i) in labels
    }
    return {
        "class": class_name,
        "confidence": confidence,
        "scores": all_scores
    }
