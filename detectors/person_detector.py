"""
detectors/person_detector.py
YOLOv8-pose person detector.
Replace or extend this with your existing implementation.
The interface contract that DetectionEngine expects:

    detect(frame: np.ndarray) -> List[Dict]

Each dict must contain at minimum:
    {
      "bbox":      [x1, y1, x2, y2],
      "conf":      float,
      "keypoints": [[x, y, conf], ...] or None,
    }
"""

import logging
import numpy as np
from typing import List, Dict, Any, Optional

logger = logging.getLogger("BTDS.detector.person")


class PersonDetector:
    def __init__(self, model_path: str, conf: float = 0.5, iou: float = 0.45):
        self.conf = conf
        self.iou  = iou
        self._model = None
        self._load(model_path)

    def _load(self, model_path: str):
        try:
            from ultralytics import YOLO
            self._model = YOLO(model_path)
            logger.info(f"PersonDetector: loaded {model_path}")
        except Exception as exc:
            logger.error(f"PersonDetector: failed to load model — {exc}")
            self._model = None

    def detect(self, frame: np.ndarray) -> List[Dict[str, Any]]:
        if self._model is None:
            return []
        try:
            results = self._model(
                frame,
                conf=self.conf,
                iou=self.iou,
                verbose=False,
                classes=[0],  # person only
            )
            return self._parse(results[0])
        except Exception as exc:
            logger.warning(f"PersonDetector.detect error: {exc}")
            return []

    @staticmethod
    def _parse(result) -> List[Dict[str, Any]]:
        detections = []
        boxes = result.boxes
        kpts  = result.keypoints

        if boxes is None:
            return detections

        for i, box in enumerate(boxes):
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            conf = float(box.conf[0])

            keypoints = None
            if kpts is not None and i < len(kpts.data):
                keypoints = kpts.data[i].cpu().numpy().tolist()

            detections.append({
                "bbox":      [x1, y1, x2, y2],
                "conf":      conf,
                "keypoints": keypoints,
            })

        return detections
