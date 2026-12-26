"""
TeknoCeri - Hedef Tespit Modulu (HSV + Raspberry Pi AI / YOLO-NCNN)
TEKNOFEST Uluslararasi IHA (Sabit Kanat) Gorev 2:
- Mavi hedef (4x4 m) -> Kirmizi yuk birakilir
- Kirmizi hedef (2x2 m) -> Mavi yuk birakilir
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List

import cv2
import numpy as np


PAYLOAD_MATCH = {
    "blue": "KIRMIZI YUK",  # 4x4 m mavi hedefe kirmizi yuk
    "red": "MAVI YUK",      # 2x2 m kirmizi hedefe mavi yuk
}


@dataclass
class Detection:
    target_type: str        # "red" veya "blue"
    payload_label: str      # "MAVI YUK" veya "KIRMIZI YUK"
    x: int
    y: int
    w: int
    h: int
    cx: int
    cy: int
    dx: int                 # Ekran merkezinden yatay sapma (+ sagda, - solda)
    dy: int                 # Ekran merkezinden dikey sapma (+ asagida, - yukarida)
    area: float
    confidence: float
    method: str             # "hsv" veya "yolo"


class HSVTargetDetector:
    """Morfolojik filtreli ve alan/oran dogrulamali cift renk (Kirmizi & Mavi) hedef dedektoru."""

    def __init__(self, cfg: Dict[str, Any]) -> None:
        self.min_area = float(cfg.get("min_area", 500))
        self.min_aspect = float(cfg.get("min_aspect_ratio", 0.4))
        self.max_aspect = float(cfg.get("max_aspect_ratio", 2.5))

        k = int(cfg.get("morph_kernel", 5))
        self.kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))

        hsv_cfg = cfg.get("hsv", {})
        red = hsv_cfg.get("red", {})
        blue = hsv_cfg.get("blue", {})

        self.red_low1 = np.array(red.get("lower1", [0, 120, 70]), dtype=np.uint8)
        self.red_high1 = np.array(red.get("upper1", [10, 255, 255]), dtype=np.uint8)
        self.red_low2 = np.array(red.get("lower2", [170, 120, 70]), dtype=np.uint8)
        self.red_high2 = np.array(red.get("upper2", [180, 255, 255]), dtype=np.uint8)

        self.blue_low = np.array(blue.get("lower", [100, 120, 70]), dtype=np.uint8)
        self.blue_high = np.array(blue.get("upper", [135, 255, 255]), dtype=np.uint8)

    def _clean_mask(self, mask: np.ndarray) -> np.ndarray:
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self.kernel)
        return mask

    def _extract_best(
        self, mask: np.ndarray, target_type: str, center_x: int, center_y: int
    ) -> List[Detection]:
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        best_det = None
        best_area = 0.0

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < self.min_area:
                continue
            x, y, w, h = cv2.boundingRect(cnt)
            aspect = w / max(float(h), 1.0)
            if not (self.min_aspect <= aspect <= self.max_aspect):
                continue
            if area > best_area:
                best_area = area
                cx = x + w // 2
                cy = y + h // 2
                fill_ratio = min(area / max(float(w * h), 1.0), 1.0)
                best_det = Detection(
                    target_type=target_type,
                    payload_label=PAYLOAD_MATCH[target_type],
                    x=x,
                    y=y,
                    w=w,
                    h=h,
                    cx=cx,
                    cy=cy,
                    dx=cx - center_x,
                    dy=cy - center_y,
                    area=area,
                    confidence=round(fill_ratio, 2),
                    method="hsv",
                )

        return [best_det] if best_det is not None else []

    def detect(self, frame: np.ndarray) -> List[Detection]:
        fh, fw = frame.shape[:2]
        center_x, center_y = fw // 2, fh // 2

        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        red_mask = cv2.bitwise_or(
            cv2.inRange(hsv, self.red_low1, self.red_high1),
            cv2.inRange(hsv, self.red_low2, self.red_high2),
        )
        red_mask = self._clean_mask(red_mask)

        blue_mask = cv2.inRange(hsv, self.blue_low, self.blue_high)
        blue_mask = self._clean_mask(blue_mask)

        detections: List[Detection] = []
        detections.extend(self._extract_best(red_mask, "red", center_x, center_y))
        detections.extend(self._extract_best(blue_mask, "blue", center_x, center_y))
        return detections


class YOLONCNNDetector:
    """
    Raspberry Pi AI (Ultralytics YOLO / NCNN) hedef dedektoru.
    Kullanim:
      1. Modeli egitip NCNN formatina cevirin: model.export(format='ncnn', imgsz=320)
      2. config/mission_config.yaml icinde detector.mode = 'yolo' yapin.
    """

    def __init__(self, cfg: Dict[str, Any]) -> None:
        try:
            from ultralytics import YOLO
        except ImportError as exc:
            raise ImportError(
                "YOLO modu icin 'ultralytics' kurulu olmalidir: pip install ultralytics"
            ) from exc

        yolo_cfg = cfg.get("yolo", {})
        self.model_path = yolo_cfg.get("model_path", "models/best_ncnn_model")
        self.imgsz = int(yolo_cfg.get("imgsz", 320))
        self.conf = float(yolo_cfg.get("conf_threshold", 0.45))
        self.class_map: Dict[str, str] = yolo_cfg.get(
            "class_map", {"red_target": "red", "blue_target": "blue"}
        )
        self.model = YOLO(self.model_path, task="detect")

    def detect(self, frame: np.ndarray) -> List[Detection]:
        fh, fw = frame.shape[:2]
        center_x, center_y = fw // 2, fh // 2

        results = self.model.predict(
            frame, imgsz=self.imgsz, conf=self.conf, verbose=False
        )
        detections: List[Detection] = []
        if not results:
            return detections

        res = results[0]
        names = res.names or {}
        for box in res.boxes:
            cls_id = int(box.cls[0])
            raw_name = str(names.get(cls_id, cls_id))
            target_type = self.class_map.get(raw_name)
            if target_type not in PAYLOAD_MATCH:
                continue

            x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
            w, h = max(x2 - x1, 1), max(y2 - y1, 1)
            cx, cy = x1 + w // 2, y1 + h // 2
            detections.append(
                Detection(
                    target_type=target_type,
                    payload_label=PAYLOAD_MATCH[target_type],
                    x=x1,
                    y=y1,
                    w=w,
                    h=h,
                    cx=cx,
                    cy=cy,
                    dx=cx - center_x,
                    dy=cy - center_y,
                    area=float(w * h),
                    confidence=round(float(box.conf[0]), 2),
                    method="yolo",
                )
            )
        return detections


def create_detector(cfg: Dict[str, Any]):
    """Yapilandirmaya gore HSV veya YOLO-NCNN dedektorunu dondurur."""
    mode = str(cfg.get("mode", "hsv")).lower()
    if mode == "yolo":
        return YOLONCNNDetector(cfg)
    return HSVTargetDetector(cfg)
