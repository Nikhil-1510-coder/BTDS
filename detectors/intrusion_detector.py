"""
detectors/intrusion_detector.py
Detects persons inside configurable rectangular zones.
Zones are defined in config/settings.yaml as:
  intrusion_zones: [[x1,y1,x2,y2], ...]
"""

import cv2
import numpy as np
import logging
from typing import List, Dict, Any

logger = logging.getLogger("BTDS.detector.intrusion")


class IntrusionDetector:
    def __init__(self, zones: List[List[int]]):
        # zones: list of [x1, y1, x2, y2] in pixels
        self.zones = [
            {"coords": z, "name": f"Zone-{i+1}"}
            for i, z in enumerate(zones)
        ]
        if self.zones:
            logger.info(f"IntrusionDetector: {len(self.zones)} zone(s) loaded.")

    def detect(self, persons: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Return list of intrusion events for persons inside any zone."""
        intrusions = []
        for person in persons:
            cx, cy = person.get("center", [0, 0])
            violated = []
            for zone in self.zones:
                x1, y1, x2, y2 = zone["coords"]
                if x1 <= cx <= x2 and y1 <= cy <= y2:
                    violated.append(zone["name"])
            if violated:
                intrusions.append({
                    "person_id": person["id"],
                    "center":    [cx, cy],
                    "zones":     violated,
                })
        return intrusions

    def draw_zones(self, frame: np.ndarray) -> np.ndarray:
        """Draw zone outlines on the frame."""
        for zone in self.zones:
            x1, y1, x2, y2 = zone["coords"]
            # Semi-transparent fill
            overlay = frame.copy()
            cv2.rectangle(overlay, (x1, y1), (x2, y2), (0, 0, 180), -1)
            cv2.addWeighted(overlay, 0.15, frame, 0.85, 0, frame)
            # Border
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 220), 2)
            cv2.putText(
                frame, zone["name"],
                (x1 + 4, y1 + 18),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 220), 1, cv2.LINE_AA,
            )
        return frame
