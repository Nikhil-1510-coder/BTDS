#!/usr/bin/env python
"""Smoke-check the configured live camera + YOLO pipeline."""

import json
import time

from core.server import create_app


def main():
    app = create_app()
    with app.test_client() as client:
        start = client.post("/api/system/start", json={})
        print("START", start.status_code)
        print(json.dumps(start.get_json(), indent=2))

        if start.status_code != 200:
            return 1

        time.sleep(3)

        status = client.get("/api/system/status")
        metrics = client.get("/api/detection/metrics")
        frame = client.get("/api/video-frame")

        print("STATUS")
        print(json.dumps(status.get_json(), indent=2))
        print("METRICS")
        print(json.dumps(metrics.get_json(), indent=2))
        print("FRAME", frame.status_code, frame.content_type, len(frame.data))

        stop = client.post("/api/system/stop")
        print("STOP", stop.status_code)
        print(json.dumps(stop.get_json(), indent=2))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
