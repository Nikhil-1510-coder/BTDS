"""
detectors/behavior_analyzer.py
Analyses per-person detection results and assigns threat labels.
"""

import logging
import time
from typing import Any, Dict, List, Tuple

import numpy as np

logger = logging.getLogger("BTDS.detector.behavior")


class BehaviorAnalyzer:
    def __init__(self, config: dict):
        self.crowd_threshold = config.get("crowd_threshold", 5)
        self._history: Dict[int, Dict[str, Any]] = {}
        self._next_id = 0
        self._last_time = time.time()

    def analyze(
        self, detections: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], bool, int]:
        """Return (person_results, crowd_alert, person_count)."""
        now = time.time()
        dt = max(now - self._last_time, 1e-3)
        self._last_time = now

        person_results = []
        matched_ids = set()
        for index, detection in enumerate(detections):
            person_id = self._match_or_create(detection, index, matched_ids)
            matched_ids.add(person_id)

            bbox = detection.get("bbox", [0, 0, 0, 0])
            cx = (bbox[0] + bbox[2]) / 2
            cy = (bbox[1] + bbox[3]) / 2
            threats = self._classify(detection, person_id, cx, cy, dt)

            person_results.append(
                {
                    "id": person_id,
                    "bbox": bbox,
                    "center": [cx, cy],
                    "threats": threats,
                    "speed": self._history.get(person_id, {}).get("speed", 0),
                    "keypoints": detection.get("keypoints"),
                }
            )

        crowd_alert = len(person_results) >= self.crowd_threshold
        return person_results, crowd_alert, len(person_results)

    def _match_or_create(self, det, fallback_idx: int, matched_ids: set[int]) -> int:
        """Simple nearest-centroid ID assignment without reusing an ID in one frame."""
        bbox = det.get("bbox", [0, 0, 0, 0])
        cx = (bbox[0] + bbox[2]) / 2
        cy = (bbox[1] + bbox[3]) / 2

        best_id = None
        best_dist = 80

        for pid, hist in self._history.items():
            if pid in matched_ids:
                continue
            dx = cx - hist.get("cx", 0)
            dy = cy - hist.get("cy", 0)
            distance = (dx**2 + dy**2) ** 0.5
            if distance < best_dist:
                best_dist = distance
                best_id = pid

        if best_id is None:
            best_id = self._next_id
            self._next_id += 1

        prev = self._history.get(best_id, {})
        speed = ((cx - prev.get("cx", cx)) ** 2 + (cy - prev.get("cy", cy)) ** 2) ** 0.5
        self._history[best_id] = {"cx": cx, "cy": cy, "speed": speed, "last_seen_idx": fallback_idx}
        return best_id

    def _classify(self, det, pid, cx, cy, dt) -> List[str]:
        threats = []
        kpts = det.get("keypoints")
        speed = self._history.get(pid, {}).get("speed", 0)

        if kpts is not None:
            arr = np.array(kpts)
            if arr.shape[0] >= 17 and arr.shape[1] >= 2:
                nose_y = arr[0, 1]
                left_hip_y = arr[11, 1] if arr.shape[0] > 11 else 0
                right_hip_y = arr[12, 1] if arr.shape[0] > 12 else 0
                avg_hip_y = (left_hip_y + right_hip_y) / 2
                if avg_hip_y > 0 and nose_y > avg_hip_y * 1.1:
                    threats.append("PERSON_FALLEN")

                l_wrist = arr[9, 1] if arr.shape[0] > 9 else 0
                r_wrist = arr[10, 1] if arr.shape[0] > 10 else 0
                l_shoulder = arr[5, 1] if arr.shape[0] > 5 else 9999
                r_shoulder = arr[6, 1] if arr.shape[0] > 6 else 9999
                if l_wrist < l_shoulder * 0.85 and r_wrist < r_shoulder * 0.85:
                    threats.append("AGGRESSION_DETECTED")

        if speed > 25:
            threats.append("RUNNING_DETECTED")

        return threats
