"""
core/demo_stream.py
Synthetic video stream for demo / testing when no camera is available.
Produces animated frames that visually mimic detection output.
"""

from __future__ import annotations


import threading
import time
import math
import cv2
import numpy as np


class DemoStream:
    """Generates synthetic animated frames at ~30 FPS."""

    def __init__(self, width: int = 960, height: int = 540):
        self.width = width
        self.height = height
        self._running = False
        self._frame: np.ndarray | None = None
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._tick = 0

    def start(self) -> bool:
        self._running = True
        self._thread = threading.Thread(target=self._generate, daemon=True, name="DemoStream")
        self._thread.start()
        # Wait for first frame
        deadline = time.time() + 2.0
        while self._frame is None and time.time() < deadline:
            time.sleep(0.05)
        return True

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)

    def read(self) -> np.ndarray | None:
        with self._lock:
            return self._frame.copy() if self._frame is not None else None

    def is_connected(self) -> bool:
        return self._running

    # ── Frame generation ──────────────────────────────────────────────────────

    def _generate(self):
        while self._running:
            frame = self._render(self._tick)
            with self._lock:
                self._frame = frame
            self._tick += 1
            time.sleep(1 / 60)

    def _render(self, t: int) -> np.ndarray:
        W, H = self.width, self.height
        frame = np.zeros((H, W, 3), dtype=np.uint8)

        # ── Dark grid background ──────────────────────────────────────────────
        frame[:] = (18, 22, 30)
        grid_color = (30, 38, 50)
        for x in range(0, W, 60):
            cv2.line(frame, (x, 0), (x, H), grid_color, 1)
        for y in range(0, H, 60):
            cv2.line(frame, (0, y), (W, y), grid_color, 1)

        # ── Animated scanning line ────────────────────────────────────────────
        scan_y = int((t * 3) % H)
        cv2.line(frame, (0, scan_y), (W, scan_y), (0, 220, 120), 1)

        # ── Demo person silhouette (bouncing) ─────────────────────────────────
        px = int(W * 0.35 + 60 * math.sin(t * 0.03))
        py = H // 2
        # Body rectangle
        bx1, by1, bx2, by2 = px - 30, py - 80, px + 30, py + 80
        cv2.rectangle(frame, (bx1, by1), (bx2, by2), (0, 200, 80), 2)
        # "Head"
        cv2.circle(frame, (px, by1 - 20), 20, (0, 200, 80), 2)
        # Label
        cv2.putText(frame, "Person #1  SAFE", (bx1, by1 - 45),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 80), 1, cv2.LINE_AA)

        # ── Second (threat) person ────────────────────────────────────────────
        if (t // 60) % 3 != 0:          # appears 2 out of every 3 cycles
            px2 = int(W * 0.65 + 30 * math.cos(t * 0.05))
            py2 = H // 2
            bx1b, by1b, bx2b, by2b = px2 - 30, py2 - 80, px2 + 30, py2 + 80
            threat_color = (0, 60, 220)
            cv2.rectangle(frame, (bx1b, by1b), (bx2b, by2b), threat_color, 2)
            cv2.circle(frame, (px2, by1b - 20), 20, threat_color, 2)
            label = "Person #2  ⚠ RUNNING" if (t // 30) % 2 == 0 else "Person #2  ⚠ AGGRESSION"
            cv2.putText(frame, label, (bx1b, by1b - 45),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, threat_color, 1, cv2.LINE_AA)

        # ── Corner HUD ────────────────────────────────────────────────────────
        cv2.putText(frame, "DEMO MODE — Connect a camera to enable live detection",
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (180, 180, 60), 1, cv2.LINE_AA)
        cv2.putText(frame, f"Simulated FPS: 30   Frame: {t}",
                    (10, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (120, 120, 120), 1, cv2.LINE_AA)

        # ── Timestamp watermark ───────────────────────────────────────────────
        ts = time.strftime("%Y-%m-%d  %H:%M:%S")
        cv2.putText(frame, ts, (W - 230, H - 12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (100, 100, 100), 1, cv2.LINE_AA)

        return frame
