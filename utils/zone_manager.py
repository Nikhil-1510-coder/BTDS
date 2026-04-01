import numpy as np
import cv2

class ZoneManager:
    def __init__(self, zones):
        self.zones = zones  # list of dicts: {name, points (list of [x,y]), color}

    def point_in_zone(self, point, zone_points):
        pts = np.array(zone_points, dtype=np.int32)
        result = cv2.pointPolygonTest(pts, (float(point[0]), float(point[1])), False)
        return result >= 0

    def get_violated_zones(self, point):
        violated = []
        for zone in self.zones:
            if self.point_in_zone(point, zone["points"]):
                violated.append(zone["name"])
        return violated

    def draw_zones(self, frame):
        for zone in self.zones:
            pts = np.array(zone["points"], dtype=np.int32)
            color = zone.get("color", (0, 255, 255))
            cv2.polylines(frame, [pts], isClosed=True, color=color, thickness=2)
            centroid = pts.mean(axis=0).astype(int)
            cv2.putText(frame, zone["name"], tuple(centroid),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        return frame
