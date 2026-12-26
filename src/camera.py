"""
TeknoCeri - Kamera ve Yerel Video Kayit Modulu
- Raspberry Pi uzerinde Picamera2 varsa CSI kamerayi kullanir (RGB888 -> dogrudan BGR).
- Picamera2 yoksa veya CSI kamera takili degilse otomatik OpenCV USB/Webcam'e duser.
- Kamera olmadan test icin 'synthetic' (hareketli kirmizi & mavi hedef) modu destekler.
"""

from __future__ import annotations

import math
import os
import time
from datetime import datetime
from typing import Optional, Tuple

import cv2
import numpy as np

try:
    from picamera2 import Picamera2

    HAS_PICAMERA2 = True
except ImportError:
    HAS_PICAMERA2 = False


class SyntheticCamera:
    """Kamera olmadan hedef tespiti ve yayini test etmek icin sentetik kare uretici."""

    def __init__(self, width: int = 640, height: int = 480) -> None:
        self.width = width
        self.height = height
        self._start_t = time.monotonic()

    def read(self) -> Tuple[bool, np.ndarray]:
        t = time.monotonic() - self._start_t
        # Yesil/toprak tonlarinda basit zemin simule edilir
        frame = np.full((self.height, self.width, 3), (45, 78, 52), dtype=np.uint8)

        # Izgara cizgileri (yer dokusu hissi icin)
        for gx in range(0, self.width, 64):
            cv2.line(frame, (gx, 0), (gx, self.height), (52, 86, 60), 1)
        for gy in range(0, self.height, 64):
            cv2.line(frame, (0, gy), (self.width, gy), (52, 86, 60), 1)

        # Hareketli Mavi Hedef (4x4 m -> daha buyuk kare)
        bx = int(self.width * 0.35 + math.sin(t * 0.9) * 120)
        by = int(self.height * 0.50 + math.cos(t * 0.7) * 90)
        cv2.rectangle(frame, (bx - 55, by - 55), (bx + 55, by + 55), (225, 85, 25), -1)

        # Hareketli Kirmizi Hedef (2x2 m -> daha kucuk kare)
        rx = int(self.width * 0.65 + math.cos(t * 1.1) * 110)
        ry = int(self.height * 0.45 + math.sin(t * 0.8) * 95)
        cv2.rectangle(frame, (rx - 32, ry - 32), (rx + 32, ry + 32), (25, 30, 230), -1)

        time.sleep(0.02)  # ~50 FPS ust sinir
        return True, frame

    def release(self) -> None:
        pass


class CameraSource:
    """Picamera2, OpenCV (USB/Webcam/Video) ve Synthetic kamera icin tek arayuz."""

    def __init__(
        self,
        source: str = "auto",
        device_index: int = 0,
        width: int = 640,
        height: int = 480,
        fps: int = 30,
    ) -> None:
        self.source_req = source
        self.device_index = device_index
        self.width = width
        self.height = height
        self.fps = fps
        self.backend = "none"
        self._cam = None

    def open(self) -> str:
        if self.source_req == "synthetic":
            self._cam = SyntheticCamera(self.width, self.height)
            self.backend = "synthetic"
            return self.backend

        if self.source_req == "auto" and HAS_PICAMERA2:
            try:
                cam = Picamera2()
                cfg = cam.create_video_configuration(
                    main={"size": (self.width, self.height), "format": "RGB888"}
                )
                cam.configure(cfg)
                cam.start()
                self._cam = cam
                self.backend = "picamera2"
                return self.backend
            except Exception as exc:
                print(f"[Camera] Picamera2 acilamadi ({exc}), OpenCV'ye dusuluyor...")

        # Video dosya yolu veya OpenCV cihaz indeksi
        if self.source_req not in ("auto", "opencv") and os.path.exists(self.source_req):
            cap = cv2.VideoCapture(self.source_req)
            self.backend = f"video:{os.path.basename(self.source_req)}"
        else:
            cap = cv2.VideoCapture(self.device_index)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            cap.set(cv2.CAP_PROP_FPS, self.fps)
            self.backend = f"opencv:{self.device_index}"

        if not cap.isOpened():
            cap.release()
            raise RuntimeError(
                f"Kamera/video kaynagi acilamadi (source={self.source_req}, index={self.device_index}). "
                "Kamera olmadan test icin '--source synthetic' kullanabilirsiniz."
            )

        self._cam = cap
        return self.backend

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        if self._cam is None:
            return False, None

        if self.backend == "picamera2":
            # Picamera2 'RGB888' formati bellekte OpenCV'nin BGR sirasiyla gelir; donusum gerekmez.
            frame = self._cam.capture_array()
            return True, frame

        ret, frame = self._cam.read()
        if not ret and self.backend.startswith("video:"):
            # Video testinde basa sar
            self._cam.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ret, frame = self._cam.read()
        return ret, frame

    def close(self) -> None:
        if self._cam is None:
            return
        if self.backend == "picamera2":
            self._cam.stop()
        else:
            self._cam.release()
        self._cam = None


class VideoRecorder:
    """Ucus ve test goruntulerini yerel diske / SD karta MP4 olarak kaydeder."""

    def __init__(self, output_dir: str = "recordings", fps: float = 25.0) -> None:
        self.output_dir = output_dir
        self.fps = fps
        self._writer: Optional[cv2.VideoWriter] = None
        self.filepath: Optional[str] = None

    def write(self, frame: np.ndarray) -> None:
        if self._writer is None:
            os.makedirs(self.output_dir, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.filepath = os.path.join(self.output_dir, f"flight_{ts}.mp4")
            h, w = frame.shape[:2]
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            self._writer = cv2.VideoWriter(self.filepath, fourcc, self.fps, (w, h))
        self._writer.write(frame)

    def close(self) -> None:
        if self._writer is not None:
            self._writer.release()
            self._writer = None
