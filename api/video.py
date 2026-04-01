"""
api/video.py
Video stream endpoints - both MJPEG and single JPEG frame.
"""

from __future__ import annotations


import time
import logging
import cv2
import numpy as np
from flask import Blueprint, Response, jsonify, current_app
from base64 import b64encode

logger = logging.getLogger("BTDS.api.video")
video_bp = Blueprint("video", __name__)

# Placeholder frame shown when system is not running
_OFFLINE_FRAME: np.ndarray | None = None


def _make_offline_frame(w=960, h=540) -> np.ndarray:
    frame = np.zeros((h, w, 3), dtype=np.uint8)
    frame[:] = (18, 22, 30)
    cv2.putText(frame, "SYSTEM OFFLINE", (w // 2 - 180, h // 2 - 10),
                cv2.FONT_HERSHEY_SIMPLEX, 1.4, (60, 60, 80), 2, cv2.LINE_AA)
    cv2.putText(frame, "Click  \"Start System\"  to begin",
                (w // 2 - 200, h // 2 + 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.65, (100, 100, 120), 1, cv2.LINE_AA)
    return frame


def _get_frame_jpeg() -> tuple[bytes, int] | tuple[None, None]:
    """Get current frame as JPEG bytes. Returns (data, length) or (None, None)."""
    global _OFFLINE_FRAME
    if _OFFLINE_FRAME is None:
        _OFFLINE_FRAME = _make_offline_frame()

    state = current_app.state
    frame = state.get_frame() if state.is_running else None

    if frame is None:
        frame = _OFFLINE_FRAME

    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
    if not ok:
        return None, None
    
    return buf.tobytes(), len(buf)


@video_bp.route("/video-frame")
def video_frame():
    """Return single JPEG frame (for canvas streaming)."""
    data, length = _get_frame_jpeg()
    if data is None:
        return jsonify({"error": "Could not encode frame"}), 500
    
    return Response(data, mimetype="image/jpeg")


@video_bp.route("/video-frame-b64")
def video_frame_b64():
    """Return single frame as base64 JSON (for JavaScript fetch)."""
    data, length = _get_frame_jpeg()
    if data is None:
        return jsonify({"error": "Could not encode frame"}), 500
    
    b64_data = b64encode(data).decode("utf-8")
    return jsonify({"frame": f"data:image/jpeg;base64,{b64_data}"})


def _frame_generator():
    """Yield MJPEG boundary frames indefinitely."""
    global _OFFLINE_FRAME
    if _OFFLINE_FRAME is None:
        _OFFLINE_FRAME = _make_offline_frame()

    while True:
        state = current_app.state
        frame = state.get_frame() if state.is_running else None

        if frame is None:
            frame = _OFFLINE_FRAME

        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
        if not ok:
            time.sleep(0.0167)
            continue

        data = buf.tobytes()
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n"
            b"Content-Length: " + str(len(data)).encode() + b"\r\n\r\n"
            + data + b"\r\n"
        )
        time.sleep(0.033)   # ~30 FPS cap


@video_bp.route("/video-feed")
def video_feed():
    """MJPEG stream — consumed by browsers or Stream-compatible clients."""
    return Response(
        _frame_generator(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )
