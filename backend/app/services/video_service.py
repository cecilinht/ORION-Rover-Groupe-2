import time
import cv2
import base64


class VideoService:

    def __init__(self, camera_source=0):
        self.camera_source = camera_source
        self.camera = None

    def start_camera(self, source=None):
        if source is not None and str(source).strip() != "":
            src_str = str(source).strip()
            self.camera_source = int(src_str) if src_str.isdigit() else src_str

        self.stop_camera()

        if isinstance(self.camera_source, int):
            self.camera = cv2.VideoCapture(self.camera_source, cv2.CAP_DSHOW)
            if not self.camera.isOpened():
                self.camera = cv2.VideoCapture(self.camera_source)
        else:
            # Flux reseau IP Webcam du smartphone embarque sur le robot
            self.camera = cv2.VideoCapture(self.camera_source)

        if not self.camera.isOpened():
            raise RuntimeError(f"Impossible d'ouvrir la source camera ({self.camera_source})")

        self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self.camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return True

    def capture_frame(self):
        if self.camera is None or not self.camera.isOpened():
            raise RuntimeError("Camera non demarree")

        self.camera.grab()
        success, frame = self.camera.retrieve()
        if not success or frame is None:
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
        while self.camera is not None and self.camera.isOpened():
            try:
                frame = self.capture_frame()
                small = cv2.resize(frame, (480, 360))
                ok, buf = cv2.imencode(".jpg", small, [int(cv2.IMWRITE_JPEG_QUALITY), 70])
                if ok:
                    yield (b"--frame\r\n"
                           b"Content-Type: image/jpeg\r\n\r\n" + buf.tobytes() + b"\r\n")
                time.sleep(0.04)
            except Exception:
                time.sleep(0.1)

    def stop_camera(self):
        if self.camera is not None:
            self.camera.release()
            self.camera = None
