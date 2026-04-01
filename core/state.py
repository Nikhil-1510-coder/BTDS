"""
core/state.py
Single source of truth for runtime system state.
All threads read/write through this object; mutations use self.lock.
"""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:
    import numpy as np


class SystemState:
    """Thread-safe container for all live system data."""

    def __init__(self):
        self.lock = threading.Lock()

        self.is_running: bool = False
        self.demo_mode: bool = False
        self.start_time: Optional[float] = None

        self.current_frame: Optional[np.ndarray] = None
        self.fps: float = 0.0
        self.frame_count: int = 0

        self.persons_count: int = 0
        self.threats_count: int = 0
        self.intrusions_count: int = 0
        self.alert_history: List[Dict[str, Any]] = []
        self.MAX_ALERTS = 200

        self.stream = None
        self.detection_thread: Optional[threading.Thread] = None

        self.config: Dict[str, Any] = {}
        self.stream_source: Optional[str] = None
        self.stream_backend: Optional[str] = None
        self.stream_backend_id: Optional[int] = None
        self.last_stream_error: Optional[str] = None

    def set_frame(self, frame: "np.ndarray"):
        with self.lock:
            self.current_frame = frame

    def get_frame(self) -> "Optional[np.ndarray]":
        with self.lock:
            return self.current_frame.copy() if self.current_frame is not None else None

    def set_stream_diagnostics(
        self,
        *,
        source: Optional[str] = None,
        backend: Optional[str] = None,
        backend_id: Optional[int] = None,
        error: Optional[str] = None,
    ):
        with self.lock:
            self.stream_source = source
            self.stream_backend = backend
            self.stream_backend_id = backend_id
            self.last_stream_error = error

    def reset_runtime(self):
        """Clear per-session runtime values while preserving config and alerts."""
        with self.lock:
            self.is_running = False
            self.demo_mode = False
            self.start_time = None
            self.current_frame = None
            self.fps = 0.0
            self.frame_count = 0
            self.persons_count = 0
            self.threats_count = 0
            self.intrusions_count = 0
            self.stream = None
            self.stream_source = None
            self.stream_backend = None
            self.stream_backend_id = None
            self.last_stream_error = None

    def add_alert(self, alert: Dict[str, Any]):
        with self.lock:
            self.alert_history.append(alert)
            if len(self.alert_history) > self.MAX_ALERTS:
                self.alert_history = self.alert_history[-self.MAX_ALERTS:]

    def get_alerts(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self.lock:
            return list(reversed(self.alert_history[-limit:]))

    def get_metrics(self) -> Dict[str, Any]:
        uptime = round(time.time() - self.start_time, 1) if self.start_time else 0
        return {
            "is_running": self.is_running,
            "demo_mode": self.demo_mode,
            "fps": round(self.fps, 1),
            "frame_count": self.frame_count,
            "persons_count": self.persons_count,
            "threats_count": self.threats_count,
            "intrusions_count": self.intrusions_count,
            "alert_count": len(self.alert_history),
            "uptime_seconds": uptime,
            "stream_source": self.stream_source,
            "stream_backend": self.stream_backend,
            "last_stream_error": self.last_stream_error,
        }
