import time
import threading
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
        self.running = False
        self.lock = threading.Lock()
        self.latest_frame = None
        self.latest_mjpeg = None
        self.worker_thread = None

    def start_camera(self, source=None):
        if source is not None and str(source).strip() != "":
            src_str = str(source).strip()
            self.camera_source = int(src_str) if src_str.isdigit() else src_str

        self.stop_camera()

        # Cas 1 : URL IP Webcam du telephone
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
                    self._update_cache(test_img)
                    self.running = True
                    self.worker_thread = threading.Thread(target=self._capture_loop, daemon=True)
                    self.worker_thread.start()
                    return True
            except Exception:
                self.is_ip_cam = False
                self.camera_source = 0

        # Cas 2 : Webcam locale du PC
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
                        self._update_cache(frame)
                        self.running = True
                        self.worker_thread = threading.Thread(target=self._capture_loop, daemon=True)
                        self.worker_thread.start()
                        return True
                    cap.release()

        raise RuntimeError("Impossible d'ouvrir la camera telephone ni la webcam PC")

    def _update_cache(self, frame):
        small = cv2.resize(frame, (480, 360))
        ok, buf = cv2.imencode(".jpg", small, [int(cv2.IMWRITE_JPEG_QUALITY), 65])
        with self.lock:
            self.latest_frame = frame
            if ok:
                self.latest_mjpeg = buf.tobytes()

    def _capture_loop(self):
        while self.running:
            try:
                if self.is_ip_cam:
                    req = urllib.request.urlopen(self.shot_url, timeout=1.5)
                    arr = np.asarray(bytearray(req.read()), dtype=np.uint8)
                    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                    if frame is not None:
                        self._update_cache(frame)
                    time.sleep(0.03)
                elif self.camera is not None and self.camera.isOpened():
                    ok, frame = self.camera.read()
                    if ok and frame is not None:
                        self._update_cache(frame)
                    time.sleep(0.02)
                else:
                    time.sleep(0.1)
            except Exception:
                time.sleep(0.08)

    def capture_frame(self):
        with self.lock:
            if self.latest_frame is None:
                raise RuntimeError("Camera non demarree")
            return self.latest_frame.copy()

    def frame_to_base64(self, frame):
        small = cv2.resize(frame, (320, 240))
        success, buffer = cv2.imencode(".jpg", small, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
        if not success:
            raise RuntimeError("Erreur encodage image")
        return base64.b64encode(buffer.tobytes()).decode("utf-8")

    def generate_mjpeg(self):
        while self.running:
            with self.lock:
                jpg = self.latest_mjpeg
            if jpg is not None:
                yield (b"--frame\r\n"
                       b"Content-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n")
            time.sleep(0.04)

    def stop_camera(self):
        self.running = False
        self.is_ip_cam = False
        if self.camera is not None:
            self.camera.release()
            self.camera = None
        with self.lock:
            self.latest_frame = None
            self.latest_mjpeg = None
