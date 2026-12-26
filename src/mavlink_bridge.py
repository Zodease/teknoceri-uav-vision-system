"""
TeknoCeri - Cube Orange (ArduPlane) MAVLink 2 Koprusu
- Cube Orange TELEM2 (/dev/serial0), USB (COMx / /dev/ttyACM0) veya ArduPlane SITL (udp:127.0.0.1:14550) destekler.
- Arka plan thread'i ile ana goruntu isleme dongusunu kilitlemeden telemetri okur.
- Gorev 2 yuk birakma servolarini (MAV_CMD_DO_SET_SERVO) guvenli sekilde tetikler.
- Donanim/SITL yokken test icin MockMavlinkBridge icerir.
"""

from __future__ import annotations

import math
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional

from pymavlink import mavutil


@dataclass
class TelemetryState:
    connected: bool = False
    mode: str = "UNKNOWN"
    armed: bool = False
    lat: float = 0.0
    lon: float = 0.0
    alt_rel: float = 0.0          # Metre (kalkis noktasina gore)
    groundspeed: float = 0.0      # m/s
    airspeed: float = 0.0         # m/s
    heading: float = 0.0          # Derece (0-360)
    roll_deg: float = 0.0
    pitch_deg: float = 0.0
    yaw_deg: float = 0.0
    battery_v: float = 0.0
    battery_pct: int = -1
    gps_fix: int = 0
    satellites: int = 0
    last_heartbeat: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class MavlinkBridge:
    """Cube Orange / ArduPlane SITL ile non-blocking MAVLink 2 haberlesmesi."""

    def __init__(
        self,
        connection: str = "udp:127.0.0.1:14550",
        baudrate: int = 921600,
        red_payload_ch: int = 9,
        blue_payload_ch: int = 10,
        pwm_locked: int = 1100,
        pwm_release: int = 1900,
    ) -> None:
        self.connection_str = connection
        self.baudrate = baudrate
        self.red_payload_ch = red_payload_ch
        self.blue_payload_ch = blue_payload_ch
        self.pwm_locked = pwm_locked
        self.pwm_release = pwm_release

        self._mav = None
        self._lock = threading.Lock()
        self._state = TelemetryState()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._payload_released = {"red": False, "blue": False}

    def connect(self, timeout: float = 5.0) -> bool:
        """MAVLink baglantisini acar, ilk heartbeat'i bekler ve okuma thread'ini baslatir."""
        self._mav = mavutil.mavlink_connection(self.connection_str, baud=self.baudrate)
        hb = self._mav.wait_heartbeat(timeout=timeout)
        if hb is None:
            self.close()
            return False

        with self._lock:
            self._state.connected = True
            self._state.last_heartbeat = time.monotonic()

        self._request_data_streams()
        self._running = True
        self._thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._thread.start()
        return True

    def _request_data_streams(self) -> None:
        if self._mav is None:
            return
        try:
            self._mav.mav.request_data_stream_send(
                self._mav.target_system,
                self._mav.target_component,
                mavutil.mavlink.MAV_DATA_STREAM_ALL,
                10,  # 10 Hz
                1,
            )
        except Exception:
            pass

    def _reader_loop(self) -> None:
        while self._running and self._mav is not None:
            try:
                msg = self._mav.recv_match(blocking=True, timeout=0.5)
            except Exception:
                time.sleep(0.1)
                continue

            now = time.monotonic()
            with self._lock:
                if msg is None:
                    if now - self._state.last_heartbeat > 3.0:
                        self._state.connected = False
                    continue

                mtype = msg.get_type()
                if mtype == "HEARTBEAT":
                    self._state.connected = True
                    self._state.last_heartbeat = now
                    self._state.armed = bool(
                        msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED
                    )
                    try:
                        self._state.mode = mavutil.mode_string_v10(msg)
                    except Exception:
                        pass
                elif mtype == "GLOBAL_POSITION_INT":
                    self._state.lat = msg.lat / 1e7
                    self._state.lon = msg.lon / 1e7
                    self._state.alt_rel = msg.relative_alt / 1000.0
                    if msg.hdg != 65535:
                        self._state.heading = msg.hdg / 100.0
                elif mtype == "VFR_HUD":
                    self._state.airspeed = float(msg.airspeed)
                    self._state.groundspeed = float(msg.groundspeed)
                    self._state.heading = float(msg.heading)
                elif mtype == "ATTITUDE":
                    self._state.roll_deg = math.degrees(msg.roll)
                    self._state.pitch_deg = math.degrees(msg.pitch)
                    self._state.yaw_deg = math.degrees(msg.yaw) % 360.0
                elif mtype == "SYS_STATUS":
                    if msg.voltage_battery != 65535:
                        self._state.battery_v = msg.voltage_battery / 1000.0
                    self._state.battery_pct = int(msg.battery_remaining)
                elif mtype == "GPS_RAW_INT":
                    self._state.gps_fix = int(msg.fix_type)
                    self._state.satellites = int(msg.satellites_visible)

    def get_telemetry(self) -> TelemetryState:
        with self._lock:
            return TelemetryState(**self._state.to_dict())

    def set_servo(self, channel: int, pwm: int) -> bool:
        """MAV_CMD_DO_SET_SERVO komutu gonderir."""
        if self._mav is None:
            return False
        self._mav.mav.command_long_send(
            self._mav.target_system,
            self._mav.target_component,
            mavutil.mavlink.MAV_CMD_DO_SET_SERVO,
            0,
            float(channel),
            float(pwm),
            0, 0, 0, 0, 0,
        )
        return True

    def release_payload(self, payload_color: str) -> bool:
        """'red' (mavi hedefe) veya 'blue' (kirmizi hedefe) yuk servosunu acar."""
        key = payload_color.lower()
        ch = self.red_payload_ch if key == "red" else self.blue_payload_ch
        ok = self.set_servo(ch, self.pwm_release)
        if ok:
            self._payload_released[key] = True
        return ok

    def lock_payloads(self) -> None:
        """Her iki yuk servosunu kilitli konuma getirir."""
        self.set_servo(self.red_payload_ch, self.pwm_locked)
        self.set_servo(self.blue_payload_ch, self.pwm_locked)
        self._payload_released = {"red": False, "blue": False}

    def get_payload_status(self) -> Dict[str, bool]:
        return dict(self._payload_released)

    def close(self) -> None:
        self._running = False
        if self._mav is not None:
            try:
                self._mav.close()
            except Exception:
                pass
            self._mav = None


class MockMavlinkBridge:
    """Cube Orange veya SITL olmadan PC'de sabit kanat telemetrisi ve servo testi simule eder."""

    def __init__(self, **kwargs: Any) -> None:
        self.red_payload_ch = int(kwargs.get("red_payload_ch", 9))
        self.blue_payload_ch = int(kwargs.get("blue_payload_ch", 10))
        self.pwm_locked = int(kwargs.get("pwm_locked", 1100))
        self.pwm_release = int(kwargs.get("pwm_release", 1900))
        self._start_t = time.monotonic()
        self._connected = False
        self._payload_released = {"red": False, "blue": False}

    def connect(self, timeout: float = 1.0) -> bool:
        self._connected = True
        self._start_t = time.monotonic()
        return True

    def get_telemetry(self) -> TelemetryState:
        t = time.monotonic() - self._start_t
        heading = (t * 12.0) % 360.0
        rad = math.radians(heading)
        return TelemetryState(
            connected=self._connected,
            mode="AUTO",
            armed=True,
            lat=39.925533 + math.sin(rad) * 0.0012,
            lon=32.866287 + math.cos(rad) * 0.0015,
            alt_rel=30.0 + math.sin(t * 0.5) * 1.8,
            groundspeed=16.5 + math.cos(t * 0.7) * 1.2,
            airspeed=17.2 + math.sin(t * 0.6) * 0.9,
            heading=heading,
            roll_deg=math.sin(t * 0.8) * 14.0,
            pitch_deg=math.cos(t * 0.5) * 3.5,
            yaw_deg=heading,
            battery_v=15.8 - min(t * 0.001, 1.2),
            battery_pct=max(20, 96 - int(t // 20)),
            gps_fix=3,
            satellites=14,
            last_heartbeat=time.monotonic(),
        )

    def set_servo(self, channel: int, pwm: int) -> bool:
        print(f"[MockMAVLink] DO_SET_SERVO -> Kanal {channel} = {pwm} us")
        return True

    def release_payload(self, payload_color: str) -> bool:
        key = payload_color.lower()
        ch = self.red_payload_ch if key == "red" else self.blue_payload_ch
        self.set_servo(ch, self.pwm_release)
        self._payload_released[key] = True
        return True

    def lock_payloads(self) -> None:
        self.set_servo(self.red_payload_ch, self.pwm_locked)
        self.set_servo(self.blue_payload_ch, self.pwm_locked)
        self._payload_released = {"red": False, "blue": False}

    def get_payload_status(self) -> Dict[str, bool]:
        return dict(self._payload_released)

    def close(self) -> None:
        self._connected = False
