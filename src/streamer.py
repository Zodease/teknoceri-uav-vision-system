"""
TeknoCeri - Canli Video Yayini ve HUD Modulu
- Non-blocking HTTP MJPEG sunucusu (tarayici + Python GCS icin sifir kurulum).
- Opsiyonel UDP H.264 yayini (FFmpeg uzerinden QGroundControl / Mission Planner HUD uyumlu).
- Ag yavaslasa bile kare dusurerek hedef tespit dongusunu asla kilitlemez.
"""

from __future__ import annotations

import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional

import cv2
import numpy as np

from src.detector import Detection


COLORS_BGR = {
    "red": (40, 40, 245),
    "blue": (245, 140, 40),
}


def draw_hud(
    frame: np.ndarray,
    detections: List[Detection],
    fps: float,
    source_name: str,
    detector_mode: str,
    telemetry: Optional[Dict[str, Any]] = None,
) -> np.ndarray:
    """Kare uzerine nisangah, hedef kutulari, dx/dy ve durum HUD bilgisini cizer."""
    out = frame.copy()
    fh, fw = out.shape[:2]
    cx0, cy0 = fw // 2, fh // 2

    # Merkez nisangahi
    cv2.drawMarker(out, (cx0, cy0), (190, 255, 190), cv2.MARKER_CROSS, 22, 2)

    # Tespit edilen hedefler
    for det in detections:
        color = COLORS_BGR.get(det.target_type, (0, 255, 255))
        cv2.rectangle(out, (det.x, det.y), (det.x + det.w, det.y + det.h), color, 2)
        cv2.circle(out, (det.cx, det.cy), 5, color, -1)
        cv2.line(out, (cx0, cy0), (det.cx, det.cy), color, 1, cv2.LINE_AA)

        label = (
            f"{det.target_type.upper()} -> {det.payload_label} "
            f"dx:{det.dx:+d} dy:{det.dy:+d} ({det.confidence:.2f})"
        )
        ty = max(det.y - 8, 22)
        cv2.putText(
            out, label, (det.x, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2, cv2.LINE_AA
        )

    # Ust durum seridi
    cv2.rectangle(out, (0, 0), (fw, 32), (20, 20, 24), -1)
    header = f"TeknoCeri IHA | FPS: {fps:4.1f} | Cam: {source_name} | Det: {detector_mode.upper()}"
    cv2.putText(
        out, header, (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (235, 240, 245), 1, cv2.LINE_AA
    )

    # Alt telemetri seridi (Faz 2'de Cube Orange verileriyle dolacak)
    if telemetry:
        alt = telemetry.get("alt", 0.0)
        gs = telemetry.get("groundspeed", 0.0)
        mode = telemetry.get("mode", "N/A")
        bar = f"MOD: {mode} | ALT: {alt:.1f}m | GS: {gs:.1f}m/s"
        cv2.rectangle(out, (0, fh - 28), (fw, fh), (20, 20, 24), -1)
        cv2.putText(
            out, bar, (10, fh - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (160, 240, 180), 1, cv2.LINE_AA
        )

    return out


class MJPEGStreamServer:
    """Tarayici ve Python GCS icin non-blocking HTTP MJPEG sunucusu."""

    def __init__(self, host: str = "0.0.0.0", port: int = 8080, jpeg_quality: int = 75) -> None:
        self.host = host
        self.port = port
        self.jpeg_quality = jpeg_quality
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._latest_jpeg: Optional[bytes] = None
        self._running = False
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def update_frame(self, frame: np.ndarray) -> None:
        ok, buf = cv2.imencode(
            ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality]
        )
        if not ok:
            return
        with self._cond:
            self._latest_jpeg = buf.tobytes()
            self._cond.notify_all()

    def start(self) -> None:
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args) -> None:
                return  # Konsolu HTTP loglariyla kirletme

            def do_GET(self) -> None:
                if self.path in ("/", "/index.html"):
                    html = (
                        "<!doctype html><html><head><meta charset='utf-8'>"
                        "<title>TeknoCeri IHA Canli Yayin</title>"
                        "<style>body{margin:0;background:#111;color:#eee;font-family:sans-serif;"
                        "display:flex;flex-direction:column;align-items:center;padding:16px;}"
                        "img{max-width:100%;border:2px solid #333;border-radius:8px;}</style></head>"
                        "<body><h3>TeknoCeri Sabit Kanat IHA - Canli Goruntu Akisi</h3>"
                        "<img src='/video' /></body></html>"
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html)))
                    self.end_headers()
                    self.wfile.write(html)
                    return

                if self.path == "/video":
                    self.send_response(200)
                    self.send_header(
                        "Content-Type", "multipart/x-mixed-replace; boundary=frame"
                    )
                    self.end_headers()
                    try:
                        while parent._running:
                            with parent._cond:
                                parent._cond.wait(timeout=0.5)
                                data = parent._latest_jpeg
                            if not data:
                                continue
                            self.wfile.write(
                                b"--frame\r\nContent-Type: image/jpeg\r\n"
                                + f"Content-Length: {len(data)}\r\n\r\n".encode("ascii")
                                + data
                                + b"\r\n"
                            )
                    except (BrokenPipeError, ConnectionResetError, OSError):
                        pass
                    return

                self.send_error(404)

        self._running = True
        self._server = ThreadingHTTPServer((self.host, self.port), Handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        print(f"[Streamer] HTTP MJPEG aktif -> http://localhost:{self.port}/  (akisi: /video)")

    def stop(self) -> None:
        self._running = False
        with self._cond:
            self._cond.notify_all()
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


class UDPH264Streamer:
    """FFmpeg kullanarak QGC / Mission Planner HUD uyumlu non-blocking UDP H.264 yayini."""

    def __init__(
        self,
        target_host: str = "127.0.0.1",
        target_port: int = 5600,
        width: int = 640,
        height: int = 480,
        fps: int = 25,
        bitrate: str = "1500k",
    ) -> None:
        self.target_host = target_host
        self.target_port = target_port
        self.width = width
        self.height = height
        self.fps = fps
        self.bitrate = bitrate
        self._proc: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._latest: Optional[np.ndarray] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self) -> bool:
        if shutil.which("ffmpeg") is None:
            print("[Streamer] Uyari: 'ffmpeg' bulunamadi, UDP H.264 yayini atlandi.")
            return False

        cmd = [
            "ffmpeg",
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "bgr24",
            "-s", f"{self.width}x{self.height}",
            "-r", str(self.fps),
            "-i", "-",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-tune", "zerolatency",
            "-b:v", self.bitrate,
            "-f", "mpegts",
            f"udp://{self.target_host}:{self.target_port}?pkt_size=1316",
        ]
        self._proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        self._running = True
        self._thread = threading.Thread(target=self._writer_loop, daemon=True)
        self._thread.start()
        print(f"[Streamer] UDP H.264 aktif -> udp://{self.target_host}:{self.target_port}")
        return True

    def update_frame(self, frame: np.ndarray) -> None:
        if not self._running:
            return
        with self._lock:
            self._latest = frame

    def _writer_loop(self) -> None:
        while self._running and self._proc and self._proc.stdin:
            with self._lock:
                frame = self._latest
                self._latest = None
            if frame is None:
                threading.Event().wait(0.01)
                continue
            try:
                if frame.shape[1] != self.width or frame.shape[0] != self.height:
                    frame = cv2.resize(frame, (self.width, self.height))
                self._proc.stdin.write(frame.tobytes())
            except OSError:
                break

    def stop(self) -> None:
        self._running = False
        if self._proc is not None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
                self._proc.terminate()
            except OSError:
                pass
            self._proc = None
