"""
TeknoCeri - Ozel Yer Kontrol Istasyonu (Python GCS)
- Raspberry Pi'dan gelen canli HTTP MJPEG video akisini gosterir (non-blocking).
- Cube Orange / ArduPlane SITL veya Mock telemetrisini canli izler.
- Gorev 2 yuk birakma servolarini (Kirmizi & Mavi yuk) takip ve test eder.
- Mission Planner ile ayni anda calisabilir.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
import urllib.request
from datetime import datetime
from typing import Optional

import cv2
import numpy as np
import tkinter as tk
from PIL import Image, ImageTk

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.mavlink_bridge import MavlinkBridge, MockMavlinkBridge


BG_DARK = "#12151c"
BG_CARD = "#1b202b"
FG_TEXT = "#e6edf3"
FG_MUTED = "#8b949e"
ACCENT_BLUE = "#3b82f6"
ACCENT_GREEN = "#22c55e"
ACCENT_RED = "#ef4444"
ACCENT_AMBER = "#f59e0b"


class MJPEGClient:
    """Non-blocking HTTP MJPEG istemcisi (UI thread'ini asla dondurmaz)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._latest_rgb: Optional[np.ndarray] = None
        self._running = False
        self._connected = False
        self._thread: Optional[threading.Thread] = None
        self.status_text = "Bagli degil"

    def start(self, url: str) -> None:
        self.stop()
        self._running = True
        self.status_text = "Baglaniliyor..."
        self._thread = threading.Thread(target=self._loop, args=(url,), daemon=True)
        self._thread.start()

    def _loop(self, url: str) -> None:
        while self._running:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "TeknoCeri-GCS/1.0"})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    self._connected = True
                    self.status_text = "Canli akis aktif"
                    buf = bytearray()
                    while self._running:
                        chunk = resp.read(4096)
                        if not chunk:
                            break
                        buf.extend(chunk)
                        start = buf.find(b"\xff\xd8")
                        end = buf.find(b"\xff\xd9", start + 2) if start != -1 else -1
                        if start != -1 and end != -1:
                            jpg = bytes(buf[start : end + 2])
                            del buf[: end + 2]
                            arr = np.frombuffer(jpg, dtype=np.uint8)
                            bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                            if bgr is not None:
                                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                                with self._lock:
                                    self._latest_rgb = rgb
            except Exception as exc:
                self._connected = False
                self.status_text = f"Yeniden baglaniliyor ({type(exc).__name__})"
                time.sleep(1.5)

    def get_frame(self) -> Optional[np.ndarray]:
        with self._lock:
            return self._latest_rgb

    def stop(self) -> None:
        self._running = False
        self._connected = False
        self.status_text = "Durduruldu"


class TeknoCeriGCS:
    def __init__(self, root: tk.Tk, video_url: str, mav_conn: str) -> None:
        self.root = root
        self.root.title("TeknoCeri IHA - Yer Kontrol Istasyonu (GCS)")
        self.root.configure(bg=BG_DARK)
        self.root.geometry("1180x700")
        self.root.minsize(980, 620)

        self.video_client = MJPEGClient()
        self.mav_bridge = None
        self._photo_ref = None

        self.video_url_var = tk.StringVar(value=video_url)
        self.mav_conn_var = tk.StringVar(value=mav_conn)
        self.video_status_var = tk.StringVar(value="Video: Hazir")
        self.mav_status_var = tk.StringVar(value="MAVLink: Bagli degil")

        self.telem_vars = {
            "mode": tk.StringVar(value="---"),
            "armed": tk.StringVar(value="---"),
            "alt": tk.StringVar(value="0.0 m"),
            "gs": tk.StringVar(value="0.0 m/s"),
            "as": tk.StringVar(value="0.0 m/s"),
            "hdg": tk.StringVar(value="0 deg"),
            "att": tk.StringVar(value="R: +0.0 / P: +0.0"),
            "gps": tk.StringVar(value="0.00000, 0.00000 (0 uydu)"),
            "bat": tk.StringVar(value="0.0 V (---%)"),
        }
        self.red_payload_var = tk.StringVar(value="HAZIR (Kilitli)")
        self.blue_payload_var = tk.StringVar(value="HAZIR (Kilitli)")

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Otomatik baglan
        self._connect_mavlink()
        self._connect_video()
        self._ui_tick()

    def _build_ui(self) -> None:
        # Ust kontrol cubugu
        top = tk.Frame(self.root, bg=BG_CARD, padx=12, pady=8)
        top.pack(fill=tk.X, padx=10, pady=(10, 6))

        tk.Label(
            top, text="TeknoCeri GCS", bg=BG_CARD, fg=FG_TEXT, font=("Segoe UI", 13, "bold")
        ).pack(side=tk.LEFT, padx=(0, 16))

        tk.Label(top, text="Video URL:", bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 9)).pack(
            side=tk.LEFT
        )
        tk.Entry(
            top, textvariable=self.video_url_var, width=32, bg=BG_DARK, fg=FG_TEXT,
            insertbackground=FG_TEXT, relief=tk.FLAT
        ).pack(side=tk.LEFT, padx=6, ipady=3)
        tk.Button(
            top, text="Video Baglan", command=self._connect_video, bg=ACCENT_BLUE, fg="white",
            relief=tk.FLAT, padx=10, pady=2
        ).pack(side=tk.LEFT, padx=(0, 16))

        tk.Label(top, text="MAVLink:", bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 9)).pack(
            side=tk.LEFT
        )
        tk.Entry(
            top, textvariable=self.mav_conn_var, width=22, bg=BG_DARK, fg=FG_TEXT,
            insertbackground=FG_TEXT, relief=tk.FLAT
        ).pack(side=tk.LEFT, padx=6, ipady=3)
        tk.Button(
            top, text="MAVLink Baglan", command=self._connect_mavlink, bg=ACCENT_GREEN, fg="white",
            relief=tk.FLAT, padx=10, pady=2
        ).pack(side=tk.LEFT)

        # Ana govde: Sol Video + Sag Telemetri/Yuk
        body = tk.Frame(self.root, bg=BG_DARK)
        body.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)

        # Sol Video Paneli
        left = tk.Frame(body, bg=BG_CARD, padx=8, pady=8)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        tk.Label(
            left, textvariable=self.video_status_var, bg=BG_CARD, fg=FG_MUTED,
            font=("Segoe UI", 9), anchor="w"
        ).pack(fill=tk.X, pady=(0, 6))

        self.video_label = tk.Label(
            left, bg="#090b0f", fg=FG_MUTED,
            text="Raspberry Pi canli goruntu bekleniyor...\n(Test icin: python src/phase1_demo.py --synthetic)",
            font=("Segoe UI", 11)
        )
        self.video_label.pack(fill=tk.BOTH, expand=True)

        # Sag Panel (Telemetri + Gorev 2 Yuk + Log)
        right = tk.Frame(body, bg=BG_DARK, width=370)
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)

        # Telemetri Karti
        telem_card = tk.Frame(right, bg=BG_CARD, padx=12, pady=10)
        telem_card.pack(fill=tk.X, pady=(0, 8))

        tk.Label(
            telem_card, text="Ucus Telemetrisi (Cube Orange)", bg=BG_CARD, fg=FG_TEXT,
            font=("Segoe UI", 11, "bold")
        ).pack(anchor="w")
        tk.Label(
            telem_card, textvariable=self.mav_status_var, bg=BG_CARD, fg=ACCENT_AMBER,
            font=("Segoe UI", 9)
        ).pack(anchor="w", pady=(0, 8))

        rows = [
            ("Ucus Modu", "mode"),
            ("Arm Durumu", "armed"),
            ("Irtifa (Rel)", "alt"),
            ("Yer Hizi (GS)", "gs"),
            ("Hava Hizi (AS)", "as"),
            ("Yonelim (HDG)", "hdg"),
            ("Roll / Pitch", "att"),
            ("GPS Konum", "gps"),
            ("Batarya", "bat"),
        ]
        for label_text, key in rows:
            row = tk.Frame(telem_card, bg=BG_CARD)
            row.pack(fill=tk.X, pady=2)
            tk.Label(
                row, text=f"{label_text}:", bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 9), width=14, anchor="w"
            ).pack(side=tk.LEFT)
            tk.Label(
                row, textvariable=self.telem_vars[key], bg=BG_CARD, fg=FG_TEXT,
                font=("Consolas", 9, "bold"), anchor="w"
            ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Gorev 2 Yuk Kontrol Karti
        payload_card = tk.Frame(right, bg=BG_CARD, padx=12, pady=10)
        payload_card.pack(fill=tk.X, pady=(0, 8))

        tk.Label(
            payload_card, text="Gorev 2 - Faydali Yuk Kontrolu", bg=BG_CARD, fg=FG_TEXT,
            font=("Segoe UI", 11, "bold")
        ).pack(anchor="w", pady=(0, 8))

        # Yuk 1: Kirmizi Yuk (Mavi Hedefe)
        p1 = tk.Frame(payload_card, bg=BG_CARD)
        p1.pack(fill=tk.X, pady=4)
        tk.Label(
            p1, text="Yuk 1 (Kirmizi -> Mavi 4x4):", bg=BG_CARD, fg=FG_TEXT, font=("Segoe UI", 9)
        ).pack(anchor="w")
        p1_row = tk.Frame(p1, bg=BG_CARD)
        p1_row.pack(fill=tk.X, pady=2)
        tk.Label(
            p1_row, textvariable=self.red_payload_var, bg=BG_CARD, fg=ACCENT_GREEN,
            font=("Consolas", 9, "bold")
        ).pack(side=tk.LEFT)
        tk.Button(
            p1_row, text="Birak (Ch 9)", command=lambda: self._release_payload("red"),
            bg=ACCENT_RED, fg="white", relief=tk.FLAT, padx=10, pady=2
        ).pack(side=tk.RIGHT)

        # Yuk 2: Mavi Yuk (Kirmizi Hedefe)
        p2 = tk.Frame(payload_card, bg=BG_CARD)
        p2.pack(fill=tk.X, pady=4)
        tk.Label(
            p2, text="Yuk 2 (Mavi -> Kirmizi 2x2):", bg=BG_CARD, fg=FG_TEXT, font=("Segoe UI", 9)
        ).pack(anchor="w")
        p2_row = tk.Frame(p2, bg=BG_CARD)
        p2_row.pack(fill=tk.X, pady=2)
        tk.Label(
            p2_row, textvariable=self.blue_payload_var, bg=BG_CARD, fg=ACCENT_GREEN,
            font=("Consolas", 9, "bold")
        ).pack(side=tk.LEFT)
        tk.Button(
            p2_row, text="Birak (Ch 10)", command=lambda: self._release_payload("blue"),
            bg=ACCENT_BLUE, fg="white", relief=tk.FLAT, padx=10, pady=2
        ).pack(side=tk.RIGHT)

        tk.Button(
            payload_card, text="Tum Servolari Kilitle (Reset)", command=self._lock_payloads,
            bg="#334155", fg="white", relief=tk.FLAT, pady=4
        ).pack(fill=tk.X, pady=(8, 0))

        # Olay Gunlugu
        log_card = tk.Frame(right, bg=BG_CARD, padx=10, pady=8)
        log_card.pack(fill=tk.BOTH, expand=True)
        tk.Label(
            log_card, text="Olay Gunlugu", bg=BG_CARD, fg=FG_TEXT, font=("Segoe UI", 10, "bold")
        ).pack(anchor="w", pady=(0, 4))
        self.log_box = tk.Text(
            log_card, height=6, bg=BG_DARK, fg=FG_MUTED, font=("Consolas", 8),
            relief=tk.FLAT, state=tk.DISABLED
        )
        self.log_box.pack(fill=tk.BOTH, expand=True)

    def _log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_box.configure(state=tk.NORMAL)
        self.log_box.insert(tk.END, f"[{ts}] {msg}\n")
        self.log_box.see(tk.END)
        self.log_box.configure(state=tk.DISABLED)

    def _connect_video(self) -> None:
        url = self.video_url_var.get().strip()
        if not url:
            return
        self.video_client.start(url)
        self._log(f"Video baglantisi baslatildi: {url}")

    def _connect_mavlink(self) -> None:
        if self.mav_bridge is not None:
            self.mav_bridge.close()

        conn = self.mav_conn_var.get().strip()
        if conn.lower() == "mock":
            self.mav_bridge = MockMavlinkBridge()
            self.mav_bridge.connect()
            self.mav_status_var.set("MAVLink: MOCK (Simule Sabit Kanat)")
            self._log("Mock MAVLink telemetrisi aktif.")
            return

        self.mav_status_var.set(f"MAVLink: Baglaniliyor ({conn})...")
        self._log(f"MAVLink baglantisi deneniyor: {conn}")

        def worker() -> None:
            bridge = MavlinkBridge(connection=conn)
            ok = bridge.connect(timeout=5.0)
            if ok:
                self.mav_bridge = bridge
                self.root.after(0, lambda: self.mav_status_var.set(f"MAVLink: BAGLI ({conn})"))
                self.root.after(0, lambda: self._log(f"MAVLink baglandi: {conn}"))
            else:
                self.root.after(0, lambda: self.mav_status_var.set("MAVLink: Heartbeat alinamadi"))
                self.root.after(0, lambda: self._log("MAVLink baglanti zaman asimi!"))

        threading.Thread(target=worker, daemon=True).start()

    def _release_payload(self, color: str) -> None:
        if self.mav_bridge is None:
            self._log("HATA: Once MAVLink baglantisi kurun.")
            return
        self.mav_bridge.release_payload(color)
        if color == "red":
            self.red_payload_var.set("BIRAKILDI")
            self._log("Yuk 1 (Kirmizi Yuk - Ch 9) birakma komutu gonderildi!")
        else:
            self.blue_payload_var.set("BIRAKILDI")
            self._log("Yuk 2 (Mavi Yuk - Ch 10) birakma komutu gonderildi!")

    def _lock_payloads(self) -> None:
        if self.mav_bridge is None:
            return
        self.mav_bridge.lock_payloads()
        self.red_payload_var.set("HAZIR (Kilitli)")
        self.blue_payload_var.set("HAZIR (Kilitli)")
        self._log("Tum yuk servolari kilitlendi (Reset).")

    def _ui_tick(self) -> None:
        # Video guncelle
        self.video_status_var.set(f"Video: {self.video_client.status_text}")
        rgb = self.video_client.get_frame()
        if rgb is not None:
            lw = max(self.video_label.winfo_width(), 320)
            lh = max(self.video_label.winfo_height(), 240)
            h, w = rgb.shape[:2]
            scale = min(lw / w, lh / h)
            nw, nh = max(int(w * scale), 1), max(int(h * scale), 1)
            resized = cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_AREA)
            img = ImageTk.PhotoImage(Image.fromarray(resized))
            self._photo_ref = img
            self.video_label.configure(image=img, text="")

        # Telemetri guncelle
        if self.mav_bridge is not None:
            t = self.mav_bridge.get_telemetry()
            self.telem_vars["mode"].set(t.mode)
            self.telem_vars["armed"].set("ARMED" if t.armed else "DISARMED")
            self.telem_vars["alt"].set(f"{t.alt_rel:.1f} m")
            self.telem_vars["gs"].set(f"{t.groundspeed:.1f} m/s")
            self.telem_vars["as"].set(f"{t.airspeed:.1f} m/s")
            self.telem_vars["hdg"].set(f"{t.heading:.0f} deg")
            self.telem_vars["att"].set(f"R: {t.roll_deg:+.1f} / P: {t.pitch_deg:+.1f}")
            self.telem_vars["gps"].set(f"{t.lat:.5f}, {t.lon:.5f} ({t.satellites} uydu)")
            self.telem_vars["bat"].set(f"{t.battery_v:.1f} V ({t.battery_pct}%)")

        self.root.after(40, self._ui_tick)  # ~25 Hz UI yenileme

    def _on_close(self) -> None:
        self.video_client.stop()
        if self.mav_bridge is not None:
            self.mav_bridge.close()
        self.root.destroy()


def main() -> None:
    p = argparse.ArgumentParser(description="TeknoCeri Ozel Python GCS")
    p.add_argument("--video", default="http://localhost:8080/video", help="MJPEG video URL")
    p.add_argument("--mavlink", default="mock", help="mock veya udp:127.0.0.1:14550 / COMx")
    args = p.parse_args()

    root = tk.Tk()
    TeknoCeriGCS(root, video_url=args.video, mav_conn=args.mavlink)
    root.mainloop()


if __name__ == "__main__":
    main()
