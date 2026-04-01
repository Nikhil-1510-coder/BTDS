"""
utils/stream.py
Threaded video stream reader with automatic reconnect.
Supports USB webcams (int index), IP cameras (http/rtsp URLs),
and local video files.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Optional, Union

import cv2
import numpy as np

logger = logging.getLogger("BTDS.stream")


class VideoStream:
    """
    Non-blocking video capture with reconnect support.

    Parameters
    ----------
    url : int | str
        Camera index or stream URL.
    reconnect_attempts : int
        How many times to retry on connection loss.
    reconnect_delay : float
        Seconds between retries.
    frame_width, frame_height : int
        Requested resolution.
    """

    def __init__(
        self,
        url: Union[int, str] = 0,
        reconnect_attempts: int = 3,
        reconnect_delay: float = 2.0,
        frame_width: int = 960,
        frame_height: int = 540,
    ):
        self.url = str(url)
        self.reconnect_attempts = reconnect_attempts
        self.reconnect_delay = reconnect_delay
        self.frame_width = frame_width
        self.frame_height = frame_height

        self._cap: Optional[cv2.VideoCapture] = None
        self._frame: Optional[np.ndarray] = None
        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._connected = False
        self._backend_label: Optional[str] = None
        self._backend_id: Optional[int] = None
        self._last_error: Optional[str] = None

    def start(self) -> bool:
        """Open the stream; return True if a first frame arrives within timeout."""
        if not self._open():
            return False

        self._running = True
        self._thread = threading.Thread(target=self._reader, daemon=True, name="VideoStream")
        self._thread.start()

        deadline = time.time() + 3.0
        while self._frame is None and time.time() < deadline:
            time.sleep(0.05)

        if self._frame is None:
            self._last_error = "No frame received within timeout."
            logger.warning("VideoStream: no frame received within timeout.")
            self.stop()
            return False

        logger.info(f"VideoStream: connected to {self.url}")
        return True

    def read(self) -> Optional[np.ndarray]:
        with self._lock:
            return self._frame.copy() if self._frame is not None else None

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
            self._thread = None
        if self._cap:
            self._cap.release()
            self._cap = None
        self._connected = False
        self._frame = None
        logger.info("VideoStream stopped.")

    def is_connected(self) -> bool:
        return self._connected and self._running

    def get_source(self) -> str:
        return self.url

    def get_backend_name(self) -> Optional[str]:
        return self._backend_label

    def get_backend_id(self) -> Optional[int]:
        return self._backend_id

    def get_last_error(self) -> Optional[str]:
        return self._last_error

    def _open(self) -> bool:
        source = int(self.url) if self.url.isdigit() else self.url

        for label, cap in self._iter_capture_candidates(source):
            if cap.isOpened():
                self._configure_capture(cap)
                self._cap = cap
                self._backend_label = label
                self._backend_id = int(cap.get(cv2.CAP_PROP_BACKEND))
                self._last_error = None
                logger.info(f"VideoStream: opened source {self.url} via {label}.")
                return True
            cap.release()

        self._backend_label = None
        self._backend_id = None
        self._last_error = f"Could not open source {self.url}."
        logger.warning(f"VideoStream: cannot open source: {self.url}")
        return False

    def _iter_capture_candidates(self, source):
        if isinstance(source, int):
            if os.name == "nt":
                yield "CAP_DSHOW", cv2.VideoCapture(source, cv2.CAP_DSHOW)
                yield "CAP_MSMF", cv2.VideoCapture(source, cv2.CAP_MSMF)
            yield "default", cv2.VideoCapture(source)
            return

        yield "default", cv2.VideoCapture(source)

    def _configure_capture(self, cap):
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.frame_width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.frame_height)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    def _reader(self):
        fails = 0
        while self._running:
            if self._cap is None or not self._cap.isOpened():
                self._connected = False
                if not self._reconnect():
                    break
                continue

            ok, frame = self._cap.read()
            if not ok or frame is None:
                fails += 1
                if fails >= 10:
                    self._last_error = "Repeated frame read failures."
                    logger.warning("VideoStream: repeated read failures; reconnecting.")
                    self._connected = False
                    self._cap.release()
                    self._cap = None
                    fails = 0
                time.sleep(0.05)
                continue

            fails = 0
            self._connected = True
            self._last_error = None
            with self._lock:
                self._frame = frame

        self._connected = False
        logger.info("VideoStream reader thread exited.")

    def _reconnect(self) -> bool:
        for attempt in range(1, self.reconnect_attempts + 1):
            logger.info(f"VideoStream: reconnect attempt {attempt}/{self.reconnect_attempts}.")
            time.sleep(self.reconnect_delay)
            if self._open():
                logger.info("VideoStream: reconnected.")
                return True
        logger.error("VideoStream: all reconnect attempts failed.")
        return False
