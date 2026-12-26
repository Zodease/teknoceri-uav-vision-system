"""
TeknoCeri - Cube Orange / ArduPlane SITL MAVLink Baglanti Test Araci
Kullanim:
  1. Donanimsiz hizli test:
     python tools/sitl_mock_test.py --mock
  2. Mission Planner SITL ile canli test:
     python tools/sitl_mock_test.py --conn udp:127.0.0.1:14550
"""

from __future__ import annotations

import argparse
import os
import sys
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.mavlink_bridge import MavlinkBridge, MockMavlinkBridge


def main() -> None:
    p = argparse.ArgumentParser(description="TeknoCeri MAVLink / SITL Test Araci")
    p.add_argument("--conn", default="udp:127.0.0.1:14550", help="MAVLink baglanti adresi")
    p.add_argument("--baud", type=int, default=921600, help="UART baudrate (serial icin)")
    p.add_argument("--mock", action="store_true", help="Sahte sabit kanat telemetrisi kullan")
    p.add_argument("--steps", type=int, default=5, help="Kac satir telemetri yazdirilacak")
    args = p.parse_args()

    bridge = (
        MockMavlinkBridge()
        if args.mock
        else MavlinkBridge(connection=args.conn, baudrate=args.baud)
    )

    print(f"[Test] Baglaniliyor ({'MOCK' if args.mock else args.conn})...")
    if not bridge.connect(timeout=5.0):
        print("[Test] HATA: Heartbeat alinamadi. Mission Planner SITL veya Cube Orange acik mi?")
        sys.exit(1)

    try:
        for i in range(args.steps):
            t = bridge.get_telemetry()
            print(
                f"[{i+1}/{args.steps}] MOD={t.mode} ARM={t.armed} "
                f"ALT={t.alt_rel:.1f}m GS={t.groundspeed:.1f}m/s "
                f"R/P/Y=({t.roll_deg:+.1f},{t.pitch_deg:+.1f},{t.heading:.0f}) "
                f"GPS=({t.lat:.5f},{t.lon:.5f}) BAT={t.battery_v:.1f}V"
            )
            time.sleep(0.3)

        print("[Test] Servo tetikleme testi yapiliyor...")
        bridge.release_payload("red")
        bridge.release_payload("blue")
        bridge.lock_payloads()
        print("[Test] Basarili!")
    finally:
        bridge.close()


if __name__ == "__main__":
    main()
