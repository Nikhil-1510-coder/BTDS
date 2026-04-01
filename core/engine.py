"""
core/engine.py
Detection engine that runs the AI pipeline inside background threads.
"""

import logging
import threading
import time
from typing import Optional

import cv2
import numpy as np

logger = logging.getLogger("BTDS.engine")


class DetectionEngine:
    """
    Encapsulates the background detection loop.
    Call start() after all detectors are initialised on SystemState.
    """

    def __init__(
        self,
        state,
        config: dict,
        stream,
        visualizer,
        motion_detector,
        person_detector,
        behavior_analyzer,
        intrusion_detector,
        abandoned_detector,
        alert_manager,
        email_alert_manager,
    ):
        self.state = state
        self.config = config
        self.stream = stream
        self.visualizer = visualizer
        self.motion_detector = motion_detector
        self.person_detector = person_detector
        self.behavior_analyzer = behavior_analyzer
        self.intrusion_detector = intrusion_detector
        self.abandoned_detector = abandoned_detector
        self.alert_manager = alert_manager
        self.email_alert_manager = email_alert_manager

        self._thread: Optional[threading.Thread] = None
        self._inference_thread: Optional[threading.Thread] = None
        self._inference_lock = threading.Lock()

        self._latest_frame: Optional[np.ndarray] = None
        self._latest_persons = []
        self._latest_intrusions = []
        self._latest_abandoned = []

        self._fps_buffer = []
        self._target_frame_interval = 1 / 30

    def start(self):
        self._thread = threading.Thread(target=self._loop, daemon=True, name="DetectionEngine")
        self._thread.start()

        self._inference_thread = threading.Thread(
            target=self._inference_loop, daemon=True, name="InferenceEngine"
        )
        self._inference_thread.start()
        logger.info("Detection engine started.")

    def stop(self):
        if self._thread:
            self._thread.join(timeout=4)
        if self._inference_thread:
            self._inference_thread.join(timeout=4)
        logger.info("Detection engine stopped.")

    def _inference_loop(self):
        det_cfg = self.config.get("detection", {})
        while self.state.is_running:
            try:
                with self._inference_lock:
                    frame = self._latest_frame.copy() if self._latest_frame is not None else None

                if frame is None or self.state.demo_mode:
                    time.sleep(0.033)
                    continue

                persons, intrusions, abandoned = self._run_detection(
                    frame, det_cfg, self._latest_persons
                )

                with self._inference_lock:
                    self._latest_persons = persons
                    self._latest_intrusions = intrusions
                    self._latest_abandoned = abandoned

            except Exception as exc:
                logger.error(f"Inference loop error: {exc}", exc_info=True)
                time.sleep(0.1)

        logger.info("Inference engine loop exited.")

    def _loop(self):
        while self.state.is_running:
            iteration_started = time.perf_counter()
            try:
                frame = self.stream.read()
                if frame is None:
                    time.sleep(0.033)
                    continue

                self.state.frame_count += 1

                if self.state.demo_mode:
                    self.state.set_frame(frame)
                    self.state.fps = 30.0
                    self._sleep_to_frame_budget(iteration_started)
                    continue

                with self._inference_lock:
                    self._latest_frame = frame
                    current_persons = self._latest_persons
                    current_intrusions = self._latest_intrusions
                    current_abandoned = self._latest_abandoned

                display = self._annotate(
                    frame, current_persons, current_intrusions, current_abandoned
                )
                self.state.set_frame(display)

                self._update_fps(iteration_started)
                self._sleep_to_frame_budget(iteration_started)

            except Exception as exc:
                logger.error(f"Engine loop error: {exc}", exc_info=True)
                time.sleep(0.1)

        logger.info("Detection engine loop exited.")

    def _run_detection(self, frame, cfg, prev_persons):
        """Run the full AI pipeline on one frame."""
        now = time.time()

        if cfg.get("enable_motion", True):
            self.motion_detector.detect(frame)

        detections = self.person_detector.detect(frame) if cfg.get("enable_pose", True) else []

        person_results, crowd_alert, person_count = self.behavior_analyzer.analyze(detections)

        intrusions = []
        if cfg.get("enable_intrusion", False):
            intrusions = self.intrusion_detector.detect(person_results)

        abandoned = []
        if cfg.get("enable_abandoned_object", False):
            abandoned = self.abandoned_detector.detect(frame)

        threats_count = sum(len(p.get("threats", [])) for p in person_results)
        self.state.persons_count = len(person_results)
        self.state.threats_count = threats_count
        self.state.intrusions_count = len(intrusions)

        self._process_person_alerts(person_results, frame, now)
        self._process_intrusion_alerts(intrusions, frame, now)
        self._process_abandoned_alerts(abandoned, frame, now)

        if crowd_alert and person_count >= 10:
            self._email_if_enabled(
                message=f"Large crowd: {person_count} persons detected.",
                risk_score=0.70,
                threat_type="CROWD_ALERT",
                frame=frame,
                details={"count": str(person_count)},
            )

        return person_results, intrusions, abandoned

    def _process_person_alerts(self, persons, frame, now):
        for person in persons:
            for threat in person.get("threats", []):
                self.alert_manager.trigger(threat, f"Person {person['id']}", "HIGH")
                alert = {
                    "type": threat,
                    "person_id": person["id"],
                    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "severity": self._severity(threat),
                }
                self.state.add_alert(alert)

                if "FALLEN" in threat:
                    self._email_if_enabled(
                        f"Person {person['id']} has fallen - immediate assistance may be needed.",
                        0.95,
                        "PERSON_FALLEN",
                        frame,
                        {"person_id": str(person["id"]), "bbox": str(person.get("bbox"))},
                    )
                elif "AGGRESSION" in threat:
                    self._email_if_enabled(
                        f"Aggressive behaviour detected - Person {person['id']}.",
                        0.90,
                        "AGGRESSION_DETECTED",
                        frame,
                        {"person_id": str(person["id"])},
                    )
                elif "RUNNING" in threat:
                    self._email_if_enabled(
                        f"Person {person['id']} running at high speed.",
                        0.75,
                        "RUNNING_DETECTED",
                        None,
                        {"person_id": str(person["id"]), "speed": str(person.get("speed", 0))},
                    )

    def _process_intrusion_alerts(self, intrusions, frame, now):
        for intr in intrusions:
            self.alert_manager.trigger("INTRUSION_DETECTED", f"Person {intr['person_id']}", "CRITICAL")
            self.state.add_alert(
                {
                    "type": "INTRUSION_DETECTED",
                    "person_id": intr["person_id"],
                    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "severity": "CRITICAL",
                }
            )
            self._email_if_enabled(
                f"Unauthorised entry - Person {intr['person_id']} in restricted zone(s).",
                0.95,
                "INTRUSION",
                frame,
                {"person_id": str(intr["person_id"]), "zones": str(intr.get("zones"))},
            )

    def _process_abandoned_alerts(self, abandoned, frame, now):
        for obj in abandoned:
            self.alert_manager.trigger("ABANDONED_OBJECT", f"Object {obj['id']}", "MEDIUM")
            if obj.get("duration", 0) > 60:
                self.state.add_alert(
                    {
                        "type": "ABANDONED_OBJECT",
                        "person_id": "N/A",
                        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "severity": "MEDIUM",
                    }
                )
                self._email_if_enabled(
                    f"Suspicious abandoned object - static for {int(obj['duration'])}s.",
                    0.80,
                    "ABANDONED_OBJECT",
                    frame,
                    {"object_id": str(obj['id']), "duration": f"{int(obj['duration'])}s"},
                )

    def _annotate(self, frame, persons, intrusions, abandoned):
        display = frame.copy()
        cfg = self.config.get("detection", {})

        if cfg.get("enable_intrusion", False) and self.intrusion_detector:
            display = self.intrusion_detector.draw_zones(display)

        for person in persons:
            display = self.visualizer.draw_person(display, person)

        if intrusions:
            display = self.visualizer.draw_intrusions(display, intrusions)

        if abandoned:
            display = self.visualizer.draw_abandoned(display, abandoned)

        active_alerts = self.alert_manager.get_active_alerts()
        display = self.visualizer.draw_hud(display, self.state.fps, len(persons), active_alerts)

        return display

    def _update_fps(self, iteration_started):
        elapsed = time.perf_counter() - iteration_started
        self._fps_buffer.append(max(elapsed, self._target_frame_interval))
        if len(self._fps_buffer) > 30:
            self._fps_buffer.pop(0)
        avg = sum(self._fps_buffer) / len(self._fps_buffer)
        self.state.fps = 1.0 / avg if avg > 0 else 0

    def _sleep_to_frame_budget(self, iteration_started):
        remaining = self._target_frame_interval - (time.perf_counter() - iteration_started)
        if remaining > 0:
            time.sleep(remaining)

    def _email_if_enabled(self, message, risk_score, threat_type, frame, details):
        if self.email_alert_manager and self.email_alert_manager.enabled:
            self.email_alert_manager.send_alert_email(
                message=message,
                risk_score=risk_score,
                threat_type=threat_type,
                frame=frame,
                details=details,
            )

    @staticmethod
    def _severity(threat: str) -> str:
        if any(k in threat for k in ("FALLEN", "INTRUSION", "AGGRESSION")):
            return "CRITICAL"
        if any(k in threat for k in ("RUNNING", "CROWD")):
            return "HIGH"
        return "MEDIUM"
