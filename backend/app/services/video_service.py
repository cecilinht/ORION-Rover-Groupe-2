import time
import urllib.request
import numpy as np
import cv2
import base64


class VideoService:

    def __init__(self, camera_source=0):
        self.camera_source = camera_source
        self.camera = None
        self.is_ip_cam = False
        self.shot_url = ""

    def start_camera(self, source=None):
        if source is not None and str(source).strip() != "":
            src_str = str(source).strip()
            self.camera_source = int(src_str) if src_str.isdigit() else src_str

        self.stop_camera()

        # Cas 1 : URL IP Webcam du telephone (ex: http://10.58.213)
        if isinstance(self.camera_source, str) and self.camera_source.startswith("http"):
            base_url = self.camera_source.rstrip("/")
            base_url = base_url.replace("/videofeed", "").replace("/video", "").replace("/shot.jpg", "")
            self.shot_url = base_url + "/shot.jpg"

            try:
                req = urllib.request.urlopen(self.shot_url, timeout=2.0)
                arr = np.asarray(bytearray(req.read()), dtype=np.uint8)
                test_img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if test_img is not None:
                    self.is_ip_cam = True
                    return True
            except Exception:
                # Repli automatique sur la webcam PC (0) si le telephone est inaccessible
                self.is_ip_cam = False
                self.camera_source = 0

        # Cas 2 : Webcam locale du PC (teste DirectShow puis standard, index 0 puis 1)
        self.is_ip_cam = False
        preferred_idx = int(self.camera_source) if str(self.camera_source).isdigit() else 0

        for idx in (preferred_idx, 0, 1):
            for backend in (cv2.CAP_DSHOW, cv2.CAP_ANY):
                cap = cv2.VideoCapture(idx, backend)
                if cap is not None and cap.isOpened():
                    ok, frame = cap.read()
                    if ok and frame is not None:
                        self.camera = cap
                        self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                        self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                        self.camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                        return True
                    cap.release()

        raise RuntimeError("Impossible d'ouvrir la webcam PC ni le telephone (verifiez que Zoom/Camera Windows est ferme)")

    def capture_frame(self):
        if self.is_ip_cam:
            req = urllib.request.urlopen(self.shot_url, timeout=2.0)
            arr = np.asarray(bytearray(req.read()), dtype=np.uint8)
            frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame is None:
                raise RuntimeError("Image telephone invalide")
            return frame

        if self.camera is None or not self.camera.isOpened():
            raise RuntimeError("Camera non demarree")

        success, frame = self.camera.read()
        if not success or frame is None:
            raise RuntimeError("Impossible de capturer une image")
        return frame

    def frame_to_base64(self, frame):
        small = cv2.resize(frame, (400, 300))
        success, buffer = cv2.imencode(".jpg", small, [int(cv2.IMWRITE_JPEG_QUALITY), 65])
        if not success:
            raise RuntimeError("Erreur encodage image")
        return base64.b64encode(buffer.tobytes()).decode("utf-8")

    def generate_mjpeg(self):
        while self.is_ip_cam or (self.camera is not None and self.camera.isOpened()):
            try:
                frame = self.capture_frame()
                small = cv2.resize(frame, (480, 360))
                ok, buf = cv2.imencode(".jpg", small, [int(cv2.IMWRITE_JPEG_QUALITY), 70])
                if ok:
                    yield (b"--frame\r\n"
                           b"Content-Type: image/jpeg\r\n\r\n" + buf.tobytes() + b"\r\n")
                time.sleep(0.05)
            except Exception:
                time.sleep(0.15)

    def stop_camera(self):
        self.is_ip_cam = False
        if self.camera is not None:
            self.camera.release()
            self.camera = None
