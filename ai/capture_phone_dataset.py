import os
import time
import urllib.request
import numpy as np
import cv2

PHONE_SHOT_URL = "http://10.58.213." + "59" + ":8080/shot.jpg"
DATASET_DIR = "ai/dataset/raw"
CLASSES = ("NO_SIGN", "STOP", "LEFT", "RIGHT", "SLOW", "ARRIVAL")

def grab_phone_frame():
    req = urllib.request.urlopen(PHONE_SHOT_URL, timeout=3.0)
    arr = np.asarray(bytearray(req.read()), dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    h, w = img.shape[:2]
    side = int(min(h, w) * 0.72)
    y1, x1 = (h - side) // 2, (w - side) // 2
    crop = img[y1:y1 + side, x1:x1 + side]
    return cv2.resize(crop, (128, 128))

print("=== CAPTURE RAPIDE DATASET DEPUIS CAMERA TELEPHONE ===")
for idx, cls in enumerate(CLASSES, 1):
    print(f"{idx}. {cls}")

choice = input("Choisissez le numero de la classe a enrichir (1-6) : ").strip()
cls_name = CLASSES[int(choice) - 1]
count = int(input("Combien de photos capturer (ex: 40) ? ").strip() or "40")

save_dir = os.path.join(DATASET_DIR, cls_name)
os.makedirs(save_dir, exist_ok=True)
print(f"Preparation de {count} captures pour {cls_name} dans 3 secondes... Bougez legerement le panneau/telephone !")
time.sleep(3)

for i in range(count):
    frame = grab_phone_frame()
    fname = os.path.join(save_dir, f"phone_{int(time.time()*1000)}_{i}.jpg")
    cv2.imwrite(fname, frame)
    print(f"  [{i+1}/{count}] Enregistre : {fname}")
    time.sleep(0.15)

print("Capture terminee avec succes !")
