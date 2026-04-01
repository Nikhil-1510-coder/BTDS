#!/usr/bin/env python
"""Automated endpoint tests for the BTDS Flask app."""

import logging
import time
import unittest
from unittest.mock import patch

from core.server import create_app


class DummyStream:
    def stop(self):
        pass

    def is_connected(self):
        return False

    def get_source(self):
        return "dummy"

    def get_backend_name(self):
        return "dummy-backend"

    def get_backend_id(self):
        return 0

    def get_last_error(self):
        return None


class DummyEngine:
    def __init__(self, email_alert_manager=None):
        self.email_alert_manager = email_alert_manager

    def stop(self):
        pass


class DummyEmailManager:
    def __init__(self, enabled=True, result=True):
        self.enabled = enabled
        self.result = result

    def send_test_email(self, **_kwargs):
        return self.result

    def reload_from_env(self):
        pass


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()

    def test_basic_get_endpoints(self):
        for endpoint in (
            "/api/system/test",
            "/api/detection/metrics",
            "/api/email/config",
        ):
            response = self.client.get(endpoint)
            self.assertEqual(response.status_code, 200, endpoint)

    def test_stop_clears_runtime_state(self):
        self.app.state.is_running = True
        self.app.state.demo_mode = True
        self.app.state.start_time = time.time() - 5
        self.app.state.stream = DummyStream()
        self.app._engine = DummyEngine()

        stop_response = self.client.post("/api/system/stop")
        self.assertEqual(stop_response.status_code, 200)

        status_response = self.client.get("/api/system/status")
        payload = status_response.get_json()
        self.assertFalse(payload["is_running"])
        self.assertFalse(payload["demo_mode"])
        self.assertEqual(payload["uptime"], 0)

    def test_start_failure_hides_traceback(self):
        logger = logging.getLogger("BTDS.api.system")
        with patch.object(logger, "exception"):
            with patch("api.system._load_config", side_effect=RuntimeError("boom")):
                response = self.client.post("/api/system/start", json={})

        payload = response.get_json()
        self.assertEqual(response.status_code, 500)
        self.assertFalse(payload["success"])
        self.assertNotIn("traceback", payload)
        self.assertEqual(payload["error_type"], "RuntimeError")

    def test_email_test_endpoint_reports_delivery_failure(self):
        self.app._engine = DummyEngine(
            email_alert_manager=DummyEmailManager(enabled=True, result=False)
        )

        response = self.client.post("/api/email/test")

        self.assertEqual(response.status_code, 500)
        self.assertFalse(response.get_json()["success"])

    def test_status_includes_stream_diagnostics(self):
        self.app.state.is_running = True
        self.app.state.stream = DummyStream()

        response = self.client.get("/api/system/status")
        payload = response.get_json()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["stream_source"], "dummy")
        self.assertEqual(payload["stream_backend"], "dummy-backend")
        self.assertEqual(payload["stream_backend_id"], 0)


if __name__ == "__main__":
    unittest.main()
