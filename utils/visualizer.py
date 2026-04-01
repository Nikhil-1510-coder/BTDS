"""
utils/visualizer.py
Draws person bounding boxes, threat overlays, HUD, intrusion
indicators, and abandoned-object markers onto frames.
No cv2.imshow() — only returns annotated frames.
"""

import time
import logging
import cv2
import numpy as np
from typing import List, Dict, Any, Optional

logger = logging.getLogger("BTDS.visualizer")

# ── Colour palette (BGR) ──────────────────────────────────────────────────────
COL_SAFE      = (57, 211, 83)     # green
COL_WARN      = (65, 179, 227)    # yellow-ish (BGR)
COL_THREAT    = (73, 81, 248)     # red
COL_INTRUSION = (0, 0, 220)       # red
COL_ABANDONED = (210, 80, 255)    # purple
COL_TEXT      = (200, 200, 200)
COL_HUD_BG    = (22, 27, 34)


class Visualizer:
    """Annotates OpenCV frames with detection results."""

    def __init__(self, config: dict):
        self.cfg       = config
        self._fps_buf  = []
        self._last_t   = time.perf_counter()

    # ── FPS ───────────────────────────────────────────────────────────────────

    def compute_fps(self) -> float:
        now = time.perf_counter()
        self._fps_buf.append(now - self._last_t)
        self._last_t = now
        if len(self._fps_buf) > 30:
            self._fps_buf.pop(0)
        avg = sum(self._fps_buf) / len(self._fps_buf)
        return 1.0 / avg if avg > 0 else 0.0

    # ── Person ────────────────────────────────────────────────────────────────

    def draw_person(self, frame: np.ndarray, person: Dict[str, Any]) -> np.ndarray:
        bbox    = person.get("bbox")
        pid     = person.get("id", "?")
        threats = person.get("threats", [])
        color   = COL_THREAT if threats else COL_SAFE

        if bbox and len(bbox) == 4:
            x1, y1, x2, y2 = [int(v) for v in bbox]
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

            label = f"#{pid}"
            if threats:
                label += f"  ⚠ {threats[0]}"
            _put_label(frame, label, (x1, y1 - 6), color)

            # Keypoints (if present)
            kpts = person.get("keypoints")
            if kpts is not None:
                _draw_keypoints(frame, kpts, color)

        return frame

    # ── Intrusions ────────────────────────────────────────────────────────────

    def draw_intrusions(self, frame: np.ndarray, intrusions: List[Dict]) -> np.ndarray:
        for intr in intrusions:
            center = intr.get("center")
            if center:
                cx, cy = int(center[0]), int(center[1])
                cv2.circle(frame, (cx, cy), 18, COL_INTRUSION, 3)
                _put_label(frame, "INTRUSION", (cx - 40, cy - 24), COL_INTRUSION)
        return frame

    # ── Abandoned objects ─────────────────────────────────────────────────────

    def draw_abandoned(self, frame: np.ndarray, objects: List[Dict]) -> np.ndarray:
        for obj in objects:
            bbox = obj.get("bbox")
            if bbox and len(bbox) == 4:
                x1, y1, x2, y2 = [int(v) for v in bbox]
                cv2.rectangle(frame, (x1, y1), (x2, y2), COL_ABANDONED, 2)
                dur = int(obj.get("duration", 0))
                _put_label(frame, f"Abandoned {dur}s", (x1, y1 - 6), COL_ABANDONED)
        return frame

    # ── HUD ───────────────────────────────────────────────────────────────────

    def draw_hud(
        self,
        frame: np.ndarray,
        fps: float,
        person_count: int,
        active_alerts: List[Dict],
    ) -> np.ndarray:
        h, w = frame.shape[:2]

        # Semi-transparent top bar
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (w, 36), COL_HUD_BG, -1)
        cv2.addWeighted(overlay, 0.65, frame, 0.35, 0, frame)

        # FPS
        cv2.putText(
            frame, f"FPS: {fps:.1f}",
            (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, COL_TEXT, 1, cv2.LINE_AA,
        )
        # Person count
        cv2.putText(
            frame, f"Persons: {person_count}",
            (110, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, COL_TEXT, 1, cv2.LINE_AA,
        )
        # Alert count
        n_alerts = len(active_alerts)
        alert_col = COL_THREAT if n_alerts else COL_SAFE
        cv2.putText(
            frame, f"Alerts: {n_alerts}",
            (240, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, alert_col, 1, cv2.LINE_AA,
        )
        # Timestamp
        ts = time.strftime("%H:%M:%S")
        cv2.putText(
            frame, ts,
            (w - 80, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (100, 100, 100), 1, cv2.LINE_AA,
        )

        # Active alert labels (bottom strip)
        for i, alert in enumerate(active_alerts[:3]):
            y = h - 10 - i * 20
            cv2.putText(
                frame,
                f"! {alert['type']}  [{alert['severity']}]",
                (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.45, COL_THREAT, 1, cv2.LINE_AA,
            )

        return frame

    # ── Resize ────────────────────────────────────────────────────────────────

    def resize(self, frame: np.ndarray) -> np.ndarray:
        tw = self.cfg.get("resize_width",  960)
        th = self.cfg.get("resize_height", 540)
        if frame.shape[1] != tw or frame.shape[0] != th:
            frame = cv2.resize(frame, (tw, th))
        return frame


# ── Private helpers ───────────────────────────────────────────────────────────

def _put_label(frame, text, pos, color, scale=0.48, thickness=1):
    (tw, th), bl = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness)
    x, y = pos
    # Background pill
    cv2.rectangle(frame, (x - 2, y - th - 3), (x + tw + 2, y + bl), (15, 20, 28), -1)
    cv2.putText(frame, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, thickness, cv2.LINE_AA)


POSE_CONNECTIONS = [
    (5, 6), (5, 7), (7, 9), (6, 8), (8, 10),   # arms
    (5, 11), (6, 12), (11, 12),                  # torso
    (11, 13), (13, 15), (12, 14), (14, 16),      # legs
]

def _draw_keypoints(frame, kpts, color):
    """Draw skeleton from COCO 17-keypoint array [[x,y,conf], ...]."""
    try:
        arr = np.array(kpts)
        if arr.ndim != 2 or arr.shape[1] < 2:
            return
        pts = arr[:, :2].astype(int)
        confs = arr[:, 2] if arr.shape[1] > 2 else np.ones(len(arr))

        for i, (px, py) in enumerate(pts):
            if confs[i] > 0.3 and px > 0 and py > 0:
                cv2.circle(frame, (px, py), 3, color, -1)

        for a, b in POSE_CONNECTIONS:
            if (a < len(pts) and b < len(pts)
                    and confs[a] > 0.3 and confs[b] > 0.3
                    and all(pts[a] > 0) and all(pts[b] > 0)):
                cv2.line(frame, tuple(pts[a]), tuple(pts[b]), color, 1, cv2.LINE_AA)
    except Exception:
        pass  # keypoints malformed — skip silently
