import json
import xml.etree.ElementTree as ET
from pathlib import Path
import cv2
import numpy as np
import pandas as pd
import tensorflow as tf
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.utils.class_weight import compute_class_weight

BASE_DIR = Path(__file__).resolve().parent.parent.parent
KAGGLE_SIGNS_DIR = BASE_DIR / "ai" / "dataset" / "raw" / "kaggle_signs"
GTSRB_DIR_1 = BASE_DIR / "ai" / "dataset" / "raw" / "GTSRB" / "GTSRB" / "Final_Training" / "Images"
GTSRB_DIR_2 = BASE_DIR / "ai" / "dataset" / "raw" / "kaggle_gtsrb" / "Train"
CUSTOM_DIR = BASE_DIR / "ai" / "dataset" / "custom"

MODEL_DIR = BASE_DIR / "ai" / "models"
EVAL_DIR = BASE_DIR / "ai" / "evaluation"
MODEL_DIR.mkdir(parents=True, exist_ok=True)
EVAL_DIR.mkdir(parents=True, exist_ok=True)

MODEL_PATH = MODEL_DIR / "orion_rover_first_cnn.keras"
LABELS_PATH = MODEL_DIR / "orion_rover_first_labels.json"
REPORT_PATH = EVAL_DIR / "rapport_evaluation_hybride_6classes.txt"

CLASSES = ["STOP", "LEFT", "RIGHT", "SLOW", "ARRIVAL", "NO_SIGN"]
IMAGE_SIZE = 128
BATCH_SIZE = 32
EPOCHS = 28

np.random.seed(42)
tf.random.set_seed(42)

def apply_clahe_rgb(rgb_img):
    lab = cv2.cvtColor(rgb_img, cv2.COLOR_RGB2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l = clahe.apply(l)
    return cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2RGB)

def load_kaggle_road_signs():
    images, labels = [], []
    annot_dir = KAGGLE_SIGNS_DIR / "annotations"
    img_dir = KAGGLE_SIGNS_DIR / "images"
    if not annot_dir.exists() or not img_dir.exists():
        return images, labels
    label_map = {"stop": "STOP", "speedlimit": "SLOW", "crosswalk": "NO_SIGN", "trafficlight": "NO_SIGN"}
    counts = {c: 0 for c in CLASSES}
    for xml_file in sorted(annot_dir.glob("*.xml")):
        root = ET.parse(xml_file).getroot()
        img = cv2.imread(str(img_dir / root.findtext("filename")))
        if img is None:
            continue
        h, w = img.shape[:2]
        for obj in root.findall("object"):
            raw_name = (obj.findtext("name") or "").strip().lower()
            if raw_name not in label_map:
                continue
            target_cls = label_map[raw_name]
            bnd = obj.find("bndbox")
            x1, y1 = max(0, int(float(bnd.findtext("xmin")))), max(0, int(float(bnd.findtext("ymin"))))
            x2, y2 = min(w, int(float(bnd.findtext("xmax")))), min(h, int(float(bnd.findtext("ymax"))))
            crop = img[y1:y2, x1:x2]
            if crop.shape[0] < 16 or crop.shape[1] < 16:
                continue
            crop = cv2.resize(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB), (IMAGE_SIZE, IMAGE_SIZE))
            images.append(apply_clahe_rgb(crop))
            labels.append(CLASSES.index(target_cls))
            counts[target_cls] += 1
    for k, v in counts.items():
        if v > 0:
            print(f"[KAGGLE_SIGNS] {k:<8} : {v} panneaux extraits (CLAHE)")
    return images, labels
def load_gtsrb_all():
    images, labels = [], []
    gtsrb_groups = {
        "STOP": (14,), "LEFT": (34,), "RIGHT": (33,),
        "SLOW": (0, 1, 2, 18), "ARRIVAL": (6, 32),
        "NO_SIGN": (9, 10, 12, 13, 15, 17, 25, 35, 38)
    }
    if GTSRB_DIR_2.exists():
        for cls_name, ids in gtsrb_groups.items():
            cls_idx = CLASSES.index(cls_name)
            per_id = max(60, 450 // len(ids))
            loaded = 0
            for gid in ids:
                folder = GTSRB_DIR_2 / str(gid)
                if not folder.exists():
                    continue
                files = sorted(folder.glob("*.png")) or sorted(folder.glob("*.jpg"))
                rng = np.random.RandomState(42)
                chosen = rng.choice(files, size=per_id, replace=False) if len(files) > per_id else files
                for p in chosen:
                    img = cv2.imread(str(p))
                    if img is None:
                        continue
                    img = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), (IMAGE_SIZE, IMAGE_SIZE))
                    images.append(apply_clahe_rgb(img))
                    labels.append(cls_idx)
                    loaded += 1
            print(f"[KAGGLE_GTSRB] {cls_name:<8} : {loaded} images chargees (CLAHE)")
    return images, labels

def load_custom_dataset():
    images, labels = [], []
    for class_idx, class_name in enumerate(CLASSES):
        folder = CUSTOM_DIR / class_name
        if not folder.exists():
            continue
        files = sorted(folder.glob("*.jpg"))
        mult = 6 if class_name in ("SLOW", "ARRIVAL") else 3
        for img_path in files:
            img = cv2.imread(str(img_path))
            if img is None:
                continue
            enh = apply_clahe_rgb(cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), (IMAGE_SIZE, IMAGE_SIZE)))
            for _ in range(mult):
                images.append(enh)
                labels.append(class_idx)
        print(f"[CUSTOM_ROVER] {class_name:<8} : {len(files)} images reelles (poids x{mult})")
    return images, labels

print("=== ENTRAINEMENT COMPLET MULTI-DATASETS (KAGGLE + GTSRB + CUSTOM) ===")
X1, y1 = load_kaggle_road_signs()
X2, y2 = load_gtsrb_all()
X3, y3 = load_custom_dataset()
X = np.array(X1 + X2 + X3, dtype=np.uint8)
y = np.array(y1 + y2 + y3, dtype=np.int32)
print(f"\nTotal combine : {len(X)} images pretraitees CLAHE")

X_train, X_temp, y_train, y_temp = train_test_split(X, y, test_size=0.20, random_state=42, stratify=y)
X_val, X_test, y_val, y_test = train_test_split(X_temp, y_temp, test_size=0.50, random_state=42, stratify=y_temp)
weights = compute_class_weight(class_weight="balanced", classes=np.unique(y_train), y=y_train)
class_weights = {int(i): float(w) for i, w in enumerate(weights)}

model = tf.keras.Sequential([
    tf.keras.layers.Input(shape=(IMAGE_SIZE, IMAGE_SIZE, 3)),
    tf.keras.layers.Rescaling(1.0 / 255),
    tf.keras.layers.RandomRotation(0.05),
    tf.keras.layers.RandomZoom(0.10),
    tf.keras.layers.RandomContrast(0.15),
    tf.keras.layers.Conv2D(32, (3, 3), padding="same", activation="relu"),
    tf.keras.layers.BatchNormalization(),
    tf.keras.layers.MaxPooling2D((2, 2)),
    tf.keras.layers.Conv2D(64, (3, 3), padding="same", activation="relu"),
    tf.keras.layers.BatchNormalization(),
    tf.keras.layers.MaxPooling2D((2, 2)),
    tf.keras.layers.Conv2D(128, (3, 3), padding="same", activation="relu"),
    tf.keras.layers.BatchNormalization(),
    tf.keras.layers.MaxPooling2D((2, 2)),
    tf.keras.layers.Conv2D(256, (3, 3), padding="same", activation="relu"),
    tf.keras.layers.BatchNormalization(),
    tf.keras.layers.GlobalAveragePooling2D(),
    tf.keras.layers.Dense(128, activation="relu"),
    tf.keras.layers.Dropout(0.35),
    tf.keras.layers.Dense(len(CLASSES), activation="softmax")
])
model.compile(optimizer=tf.keras.optimizers.Adam(learning_rate=0.001), loss="sparse_categorical_crossentropy", metrics=["accuracy"])
callbacks = [
    tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=5, restore_best_weights=True),
    tf.keras.callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=2, min_lr=1e-5)
]
model.fit(X_train, y_train, validation_data=(X_val, y_val), epochs=EPOCHS, batch_size=BATCH_SIZE, class_weight=class_weights, callbacks=callbacks, verbose=1)

test_loss, test_acc = model.evaluate(X_test, y_test, verbose=0)
preds = np.argmax(model.predict(X_test, batch_size=BATCH_SIZE, verbose=0), axis=1)
report_txt = classification_report(y_test, preds, target_names=CLASSES, digits=4, zero_division=0)
cm = confusion_matrix(y_test, preds)
summary = f"=== EVALUATION CNN MULTI-DATASETS ===\nTest Accuracy : {test_acc * 100:.2f}%\nTest Loss : {test_loss:.4f}\n\n{report_txt}\n{cm}\n"
print("\n" + summary)
REPORT_PATH.write_text(summary, encoding="utf-8")
model.save(MODEL_PATH)
LABELS_PATH.write_text(json.dumps({str(i): name for i, name in enumerate(CLASSES)}, indent=4, ensure_ascii=False), encoding="utf-8")
print("Modele sauvegarde :", MODEL_PATH)
