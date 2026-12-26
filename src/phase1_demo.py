"""
TeknoCeri - Faz 1 Calistirilabilir Demo
Kamera (Picamera2 / OpenCV / Synthetic) -> Kirmizi & Mavi Hedef Tespiti -> HUD -> Canli Yayin.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

import cv2
import yaml

# Proje kokunu sys.path'e ekle (python src/phase1_demo.py ile dogrudan calismasi icin)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.camera import CameraSource, VideoRecorder
from src.detector import create_detector
from src.streamer import MJPEGStreamServer, UDPH264Streamer, draw_hud


def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def parse_args() -> argparse.Namespace:
    default_cfg = os.path.join(PROJECT_ROOT, "config", "mission_config.yaml")
    p = argparse.ArgumentParser(description="TeknoCeri IHA - Faz 1 Goruntu Isleme ve Yayin Demosu")
    p.add_argument("--config", default=default_cfg, help="YAML yapilandirma dosyasi")
    p.add_argument("--source", default=None, help="Kamera kaynagi: auto, opencv, synthetic veya video yolu")
    p.add_argument("--synthetic", action="store_true", help="Kamera olmadan sentetik hedef testi")
    p.add_argument("--headless", action="store_true", help="Pencere acmadan calis (RPi SSH modu)")
    p.add_argument("--record", action="store_true", help="Goruntuyu MP4 olarak kaydet")
    p.add_argument("--no-stream", action="store_true", help="HTTP/UDP yayinini kapat")
    p.add_argument("--max-frames", type=int, default=0, help="Test icin N kare sonra cik (0 = sinirsiz)")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    cfg = load_config(args.config)

    cam_cfg = cfg.get("camera", {})
    det_cfg = cfg.get("detector", {})
    str_cfg = cfg.get("streamer", {})

    source = "synthetic" if args.synthetic else (args.source or cam_cfg.get("source", "auto"))
    cam = CameraSource(
        source=source,
        device_index=int(cam_cfg.get("device_index", 0)),
        width=int(cam_cfg.get("width", 640)),
        height=int(cam_cfg.get("height", 480)),
        fps=int(cam_cfg.get("fps", 30)),
    )
    backend = cam.open()
    detector = create_detector(det_cfg)
    det_mode = str(det_cfg.get("mode", "hsv"))

    recorder = None
    if args.record or cam_cfg.get("record_enabled", False):
        rec_dir = os.path.join(PROJECT_ROOT, cam_cfg.get("record_dir", "recordings"))
        recorder = VideoRecorder(output_dir=rec_dir, fps=float(cam_cfg.get("fps", 25)))

    mjpeg = None
    udp = None
    if not args.no_stream:
        mjpeg_cfg = str_cfg.get("mjpeg", {})
        if mjpeg_cfg.get("enabled", True):
            mjpeg = MJPEGStreamServer(
                host=str(mjpeg_cfg.get("host", "0.0.0.0")),
                port=int(mjpeg_cfg.get("port", 8080)),
                jpeg_quality=int(mjpeg_cfg.get("jpeg_quality", 75)),
            )
            mjpeg.start()

        udp_cfg = str_cfg.get("udp_h264", {})
        if udp_cfg.get("enabled", False):
            udp = UDPH264Streamer(
                target_host=str(udp_cfg.get("target_host", "127.0.0.1")),
                target_port=int(udp_cfg.get("target_port", 5600)),
                width=int(cam_cfg.get("width", 640)),
                height=int(cam_cfg.get("height", 480)),
                fps=int(cam_cfg.get("fps", 25)),
                bitrate=str(udp_cfg.get("bitrate", "1500k")),
            )
            udp.start()

    print(f"[Main] Baslatildi (backend={backend}, detector={det_mode}, headless={args.headless})")
    if not args.headless:
        print("[Main] Cikmak icin pencere aktifken 'q' tusuna basin.")

    prev_t = time.monotonic()
    fps = 30.0
    frame_count = 0

    try:
        while True:
            ret, frame = cam.read()
            if not ret or frame is None:
                break

            now = time.monotonic()
            fps = fps * 0.85 + (1.0 / max(now - prev_t, 1e-4)) * 0.15
            prev_t = now

            detections = detector.detect(frame)
            hud_frame = draw_hud(frame, detections, fps, backend, det_mode)

            if mjpeg is not None:
                mjpeg.update_frame(hud_frame)
            if udp is not None:
                udp.update_frame(hud_frame)
            if recorder is not None:
                recorder.write(hud_frame)

            frame_count += 1
            if args.max_frames > 0 and frame_count >= args.max_frames:
                print(
                    f"[Main] {frame_count} kare islendi. Son karede {len(detections)} hedef tespit edildi: "
                    + ", ".join(f"{d.target_type}(dx={d.dx:+d},dy={d.dy:+d})" for d in detections)
                )
                break

            if not args.headless:
                cv2.imshow("TeknoCeri IHA - Faz 1", hud_frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        print("\n[Main] Kullanici tarafindan durduruldu.")
    finally:
        if mjpeg is not None:
            mjpeg.stop()
        if udp is not None:
            udp.stop()
        if recorder is not None:
            recorder.close()
        cam.close()
        if not args.headless:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
