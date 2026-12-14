"""System lifecycle endpoints."""

import logging
import os
import time

import yaml
from flask import Blueprint, current_app, jsonify, request

logger = logging.getLogger("BTDS.api.system")
system_bp = Blueprint("system", __name__)


@system_bp.route("/test", methods=["GET"])
def test():
    """Test endpoint to verify HTTP server is working."""
    return jsonify({"success": True, "message": "HTTP server is working"}), 200


@system_bp.route("/start", methods=["POST"])
def start():
    state = current_app.state
    if state.is_running:
        return jsonify({"success": False, "message": "System is already running."}), 400

    try:
        config = _load_config()
        state.config = config

        body = request.get_json(silent=True) or {}
        stream, demo_mode = _create_stream(config, body.get("stream_url"))

        state.stream = stream
        state.demo_mode = demo_mode
        _prepare_runtime_state(state)
        _sync_stream_diagnostics(state, stream)

        engine = _build_engine(state, config, stream)
        engine.start()
        current_app._engine = engine

        message = (
            "System started in DEMO MODE."
            if state.demo_mode
            else "System started with live camera."
        )
        logger.info(message)
        return jsonify(
            {
                "success": True,
                "message": message,
                "demo_mode": state.demo_mode,
                "stream_source": state.stream_source,
                "stream_backend": state.stream_backend,
            }
        ), 200

    except Exception as exc:
        _cleanup_runtime_state(current_app, state)
        logger.exception("Failed to start system.")
        return jsonify(
            {
                "success": False,
                "message": str(exc),
                "error_type": type(exc).__name__,
            }
        ), 500


@system_bp.route("/stop", methods=["POST"])
def stop():
    state = current_app.state
    if not state.is_running:
        return jsonify({"success": False, "message": "System is not running."}), 400

    try:
        _cleanup_runtime_state(current_app, state)
        logger.info("System stopped.")
        return jsonify({"success": True, "message": "System stopped."}), 200
    except Exception as exc:
        logger.exception("Failed to stop system.")
        return (
            jsonify(
                {
                    "success": False,
                    "message": "Failed to stop system due to an internal error.",
                }
            ),
            500,
        )


@system_bp.route("/status", methods=["GET"])
def status():
    state = current_app.state
    connected = state.stream.is_connected() if state.stream else False
    if state.stream:
        _sync_stream_diagnostics(state, state.stream)

    return jsonify(
        {
            "is_running": state.is_running,
            "demo_mode": state.demo_mode,
            "stream_connected": connected,
            "has_frame": state.current_frame is not None,
            "fps": round(state.fps, 1),
            "uptime": round(time.time() - state.start_time, 1) if state.start_time else 0,
            "stream_source": state.stream_source,
            "stream_backend": state.stream_backend,
            "stream_backend_id": state.stream_backend_id,
            "last_stream_error": state.last_stream_error,
        }
    ), 200


def _load_config():
    cfg_path = os.path.join(os.path.dirname(__file__), "..", "config", "settings.yaml")
    with open(cfg_path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _create_stream(config, stream_url_override=None):
    from core.demo_stream import DemoStream
    from utils.stream import VideoStream

    cam_cfg = config["camera"]
    stream_url = stream_url_override or cam_cfg["stream_url"]
    stream = VideoStream(
        url=stream_url,
        reconnect_attempts=cam_cfg["reconnect_attempts"],
        reconnect_delay=cam_cfg["reconnect_delay"],
        frame_width=cam_cfg["frame_width"],
        frame_height=cam_cfg["frame_height"],
    )

    if stream.start():
        return stream, False

    logger.warning("Camera unavailable; switching to demo mode.")
    stream.stop()
    demo_stream = DemoStream(cam_cfg["frame_width"], cam_cfg["frame_height"])
    demo_stream.start()
    return demo_stream, True


def _build_engine(state, config, stream):
    from core.engine import DetectionEngine
    from detectors.abandoned_object_detector import AbandonedObjectDetector
    from detectors.behavior_analyzer import BehaviorAnalyzer
    from detectors.intrusion_detector import IntrusionDetector
    from detectors.motion_detector import MotionDetector
    from detectors.person_detector import PersonDetector
    from utils.alert_manager import AlertManager
    from utils.email_alert_manager import EmailAlertManager
    from utils.logger import setup_logger
    from utils.visualizer import Visualizer

    setup_logger(config["alerts"]["log_path"])
    det_cfg = config["detection"]

    return DetectionEngine(
        state=state,
        config=config,
        stream=stream,
        visualizer=Visualizer(config["display"]),
        motion_detector=MotionDetector(sensitivity=det_cfg["motion_sensitivity"]),
        person_detector=PersonDetector(
            model_path=det_cfg["model_path"],
            conf=det_cfg["confidence_threshold"],
            iou=det_cfg["nms_threshold"],
        ),
        behavior_analyzer=BehaviorAnalyzer(det_cfg),
        intrusion_detector=IntrusionDetector(det_cfg.get("intrusion_zones", [])),
        abandoned_detector=AbandonedObjectDetector(time_threshold=30),
        alert_manager=AlertManager(config["alerts"]),
        email_alert_manager=EmailAlertManager(
            risk_threshold=config["alerts"].get("email_risk_threshold", 0.6),
            cooldown_minutes=config["alerts"].get("email_cooldown_minutes", 5),
            high_risk_threshold=config["alerts"].get("email_high_risk_threshold", 0.8),
        ),
    )


def _prepare_runtime_state(state):
    state.is_running = True
    state.start_time = time.time()
    state.frame_count = 0
    state.current_frame = None
    state.fps = 0.0
    state.persons_count = 0
    state.threats_count = 0
    state.intrusions_count = 0


def _sync_stream_diagnostics(state, stream):
    get_source = getattr(stream, "get_source", None)
    get_backend_name = getattr(stream, "get_backend_name", None)
    get_backend_id = getattr(stream, "get_backend_id", None)
    get_last_error = getattr(stream, "get_last_error", None)

    state.set_stream_diagnostics(
        source=get_source() if callable(get_source) else None,
        backend=get_backend_name() if callable(get_backend_name) else type(stream).__name__,
        backend_id=get_backend_id() if callable(get_backend_id) else None,
        error=get_last_error() if callable(get_last_error) else None,
    )


def _cleanup_runtime_state(app, state):
    state.is_running = False

    engine = getattr(app, "_engine", None)
    if engine:
        engine.stop()
        delattr(app, "_engine")

    stream = state.stream
    if stream:
        stream.stop()

    state.reset_runtime()
