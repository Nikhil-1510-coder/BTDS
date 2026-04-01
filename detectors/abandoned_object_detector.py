"""
detectors/abandoned_object_detector.py
Detects stationary foreground objects using background subtraction.
An object is flagged as "abandoned" after it remains static for
`time_threshold` seconds.
"""

import time
import cv2
import numpy as np
import logging
from typing import List, Dict, Any

logger = logging.getLogger("BTDS.detector.abandoned")


class AbandonedObjectDetector:
    def __init__(self, time_threshold: int = 30, min_area: int = 1200):
        self.time_threshold = time_threshold
        self.min_area       = min_area
        self._subtractor    = cv2.createBackgroundSubtractorMOG2(
            history=500, varThreshold=60, detectShadows=False
        )
        self._kernel  = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        self._objects: Dict[int, Dict] = {}   # id → {bbox, first_seen}
        self._next_id = 0

    def detect(self, frame: np.ndarray) -> List[Dict[str, Any]]:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (7, 7), 0)
        mask = self._subtractor.apply(gray)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN,  self._kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self._kernel)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        now = time.time()
        current_bboxes = []

        for c in contours:
            if cv2.contourArea(c) >= self.min_area:
                x, y, w, h = cv2.boundingRect(c)
                current_bboxes.append([x, y, x + w, y + h])

        # Match to existing tracked objects (IoU-based)
        matched_ids = set()
        for bbox in current_bboxes:
            oid = self._match(bbox)
            matched_ids.add(oid)

        # Remove unmatched (object moved away)
        stale = [k for k in self._objects if k not in matched_ids]
        for k in stale:
            del self._objects[k]

        # Return objects that have been static long enough
        abandoned = []
        for oid, obj in self._objects.items():
            duration = now - obj["first_seen"]
            if duration >= self.time_threshold:
                abandoned.append({
                    "id":       oid,
                    "bbox":     obj["bbox"],
                    "duration": duration,
                })
        return abandoned

    def _match(self, bbox: List[int]) -> int:
        """Find existing object or create new one. Returns object ID."""
        best_id   = None
        best_iou  = 0.3   # minimum IoU threshold

        for oid, obj in self._objects.items():
            iou = _iou(bbox, obj["bbox"])
            if iou > best_iou:
                best_iou = iou
                best_id  = oid

        now = time.time()
        if best_id is None:
            best_id = self._next_id
            self._next_id += 1
            self._objects[best_id] = {"bbox": bbox, "first_seen": now}
        else:
            # Update position slightly (object may drift)
            self._objects[best_id]["bbox"] = bbox

        return best_id


def _iou(a: List[int], b: List[int]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1 = max(ax1, bx1); iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2); iy2 = min(ay2, by2)
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    if inter == 0:
        return 0.0
    area_a = (ax2 - ax1) * (ay2 - ay1)
    area_b = (bx2 - bx1) * (by2 - by1)
    return inter / (area_a + area_b - inter)
