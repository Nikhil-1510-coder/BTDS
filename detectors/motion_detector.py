"""
detectors/motion_detector.py
Background subtraction motion detector.
Returns regions of significant motion.
"""

import cv2
import numpy as np
import logging
from typing import List, Tuple, Optional

logger = logging.getLogger("BTDS.detector.motion")


class MotionDetector:
    """
    Uses MOG2 background subtractor to find motion regions.

    Returns
    -------
    regions : List[[x,y,w,h]]  bounding boxes of motion blobs
    fg_mask : np.ndarray        foreground mask (for debug)
    """

    def __init__(self, sensitivity: int = 500):
        self.sensitivity = sensitivity  # minimum contour area
        self._subtractor = cv2.createBackgroundSubtractorMOG2(
            history=200, varThreshold=40, detectShadows=False
        )
        self._kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))

    def detect(
        self, frame: np.ndarray
    ) -> Tuple[List[List[int]], np.ndarray]:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (11, 11), 0)
        mask = self._subtractor.apply(gray)

        # Clean up noise
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN,  self._kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self._kernel)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        regions = []
        for c in contours:
            if cv2.contourArea(c) >= self.sensitivity:
                x, y, w, h = cv2.boundingRect(c)
                regions.append([x, y, w, h])

        return regions, mask
