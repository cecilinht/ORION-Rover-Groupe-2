import json
from pathlib import Path
import cv2
import numpy as np
import pandas as pd
import tensorflow as tf
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.utils.class_weight import compute_class_weight

BASE_DIR = Path(__file__).resolve().parent.parent.parent
GTSRB_DIR = BASE_DIR / "ai" / "dataset" / "raw" / "GTSRB" / "GTSRB" / "Final_Training" / "Images"
CUSTOM_DIR = BASE_DIR / "ai" / "dataset" / "custom"
MODEL_DIR = BASE_DIR / "ai" / "models"
EVAL_DIR = BASE_DIR / "ai" / "evaluation"
MODEL_DIR.mkdir(parents=True, exist_ok=True)
EVAL_DIR.mkdir(parents=True, exist_ok=True)

MODEL_PATH = MODEL_DIR / "orion_rover_first_cnn.keras"
LABELS_PATH = MODEL_DIR / "orion_rover_first_labels.json"
REPORT_PATH = EVAL_DIR / "rapport_evaluation_hybride_6classes.txt"

CLASSES = ["STOP", "LEFT", "RIGHT", "SLOW", "ARRIVAL", "NO_SIGN"]
GTSRB_MAP = {
    "STOP": 14,
    "LEFT": 34,
    "RIGHT": 33,
    "SLOW": 18
}
# Autres classes GTSRB utilisees comme contre-exemples negatifs dans NO_SIGN
GTSRB_NEGATIVE_IDS = (0, 1, 2, 12, 13, 17, 25, 35, 38)

MAX_GTSRB_PER_CLASS = 300
IMAGE_SIZE = 128
BATCH_SIZE = 16
EPOCHS = 18

np.random.seed(42)
tf.random.set_seed(42)

def read_gtsrb_folder(gtsrb_id, limit):
    imgs = []
    folder = GTSRB_DIR / f"{gtsrb_id:05d}"
    csv_path = folder / f"GT-{gtsrb_id:05d}.csv"
    if not folder.exists() or not csv_path.exists():
        return imgs
    df = pd.read_csv(csv_path, sep=";").sample(frac=1, random_state=42).head(limit)
    for _, row in df.iterrows():
        img = cv2.imread(str(folder / row["Filename"]))
        if img is None:
            continue
        h, w = img.shape[:2]
        x1 = max(0, min(int(row["Roi.X1"]), w - 1))
        x2 = max(x1 + 1, min(int(row["Roi.X2"]), w))
        y1 = max(0, min(int(row["Roi.Y1"]), h - 1))
        y2 = max(y1 + 1, min(int(row["Roi.Y2"]), h))
        crop = img[y1:y2, x1:x2]
        if crop.size == 0:
            continue
        crop = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        crop = cv2.resize(crop, (IMAGE_SIZE, IMAGE_SIZE))
        imgs.append(crop)
    return imgs

def load_gtsrb_subset():
    images, labels = [], []
    if not GTSRB_DIR.exists():
        return images, labels

    for class_name, gtsrb_id in GTSRB_MAP.items():
        class_idx = CLASSES.index(class_name)
        imgs = read_gtsrb_folder(gtsrb_id, MAX_GTSRB_PER_CLASS)
        images.extend(imgs)
        labels.extend([class_idx] * len(imgs))
        print(f"[GTSRB]  {class_name:<8} : {len(imgs)} images chargees")

    # Enrichir NO_SIGN avec des contre-exemples GTSRB
    no_sign_idx = CLASSES.index("NO_SIGN")
    neg_count = 0
    for neg_id in GTSRB_NEGATIVE_IDS:
        imgs = read_gtsrb_folder(neg_id, 35)
        images.extend(imgs)
        labels.extend([no_sign_idx] * len(imgs))
        neg_count += len(imgs)
    print(f"[GTSRB]  NO_SIGN  : {neg_count} contre-exemples charges")
    return images, labels

def load_custom_dataset():
    images, labels = [], []
    for class_idx, class_name in enumerate(CLASSES):
        folder = CUSTOM_DIR / class_name
        files = sorted(folder.glob("*.jpg"))
        count = 0
        for img_path in files:
            img = cv2.imread(str(img_path))
            if img is None:
                continue
            img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            img = cv2.resize(img, (IMAGE_SIZE, IMAGE_SIZE))
            # Dupliquer 2x vos photos locales pour leur donner un poids fort
            images.append(img)
            labels.append(class_idx)
            images.append(img)
            labels.append(class_idx)
            count += 1
        print(f"[CUSTOM] {class_name:<8} : {count} images reelles (x2 poids)")
    return images, labels

print("=== ENTRAINEMENT TRANSFER LEARNING MOBILENETV2 (6 CLASSES) ===")
X_g, y_g = load_gtsrb_subset()
X_c, y_c = load_custom_dataset()

X = np.array(X_g + X_c, dtype=np.uint8)
y = np.array(y_g + y_c, dtype=np.int32)
print(f"\nTotal combine : {len(X)} images")

X_train, X_temp, y_train, y_temp = train_test_split(
    X, y, test_size=0.25, random_state=42, stratify=y
)
X_val, X_test, y_val, y_test = train_test_split(
    X_temp, y_temp, test_size=0.50, random_state=42, stratify=y_temp
)

weights = compute_class_weight(class_weight="balanced", classes=np.unique(y_train), y=y_train)
class_weights = {int(i): float(w) for i, w in enumerate(weights)}

# Base pre-entrainee MobileNetV2 (memoire visuelle 1.4M images ImageNet)
base_model = tf.keras.applications.MobileNetV2(
    input_shape=(IMAGE_SIZE, IMAGE_SIZE, 3),
    include_top=False,
    weights="imagenet"
)
base_model.trainable = False

inputs = tf.keras.Input(shape=(IMAGE_SIZE, IMAGE_SIZE, 3))
x = tf.keras.layers.RandomRotation(0.05)(inputs)
x = tf.keras.layers.RandomZoom(0.10)(x)
x = tf.keras.layers.RandomBrightness(0.20, value_range=(0.0, 255.0))(x)
x = tf.keras.layers.RandomContrast(0.20)(x)
x = tf.keras.applications.mobilenet_v2.preprocess_input(x)
x = base_model(x, training=False)
x = tf.keras.layers.GlobalAveragePooling2D()(x)
x = tf.keras.layers.Dense(128, activation="relu")(x)
x = tf.keras.layers.Dropout(0.35)(x)
outputs = tf.keras.layers.Dense(len(CLASSES), activation="softmax")(x)

model = tf.keras.Model(inputs, outputs)
model.compile(
    optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
    loss="sparse_categorical_crossentropy",
    metrics=["accuracy"]
)

callbacks = [
    tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=4, restore_best_weights=True),
    tf.keras.callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=2, min_lr=1e-5)
]

model.fit(
    X_train, y_train,
    validation_data=(X_val, y_val),
    epochs=EPOCHS,
    batch_size=BATCH_SIZE,
    class_weight=class_weights,
    callbacks=callbacks,
    verbose=1
)

test_loss, test_acc = model.evaluate(X_test, y_test, verbose=0)
preds = np.argmax(model.predict(X_test, batch_size=BATCH_SIZE, verbose=0), axis=1)

report_txt = classification_report(y_test, preds, target_names=CLASSES, digits=4, zero_division=0)
cm = confusion_matrix(y_test, preds)

summary = (
    f"=== EVALUATION MOBILENETV2 ORION-ROVER (6 CLASSES) ===\n"
    f"Test Accuracy : {test_acc * 100:.2f}%\n"
    f"Test Loss     : {test_loss:.4f}\n\n"
    f"Rapport par classe :\n{report_txt}\n"
    f"Matrice de confusion (ordre: {CLASSES}) :\n{cm}\n"
)

print("\n" + summary)
REPORT_PATH.write_text(summary, encoding="utf-8")

model.save(MODEL_PATH)
LABELS_PATH.write_text(
    json.dumps({str(i): name for i, name in enumerate(CLASSES)}, indent=4, ensure_ascii=False),
    encoding="utf-8"
)
print(f"Modele MobileNetV2 sauvegarde : {MODEL_PATH}")
