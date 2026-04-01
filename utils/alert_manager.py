"""
utils/alert_manager.py
In-process alert state tracker.
Tracks active alerts with expiry and severity levels.
"""

import time
import threading
import logging
from typing import Dict, List, Any

logger = logging.getLogger("BTDS.alerts")

# Alert TTL in seconds
ALERT_TTL = {
    "CRITICAL": 30,
    "HIGH":     20,
    "MEDIUM":   15,
    "LOW":       8,
}


class AlertManager:
    """
    Keeps a rolling dict of *active* (non-expired) alerts.
    Thread-safe.
    """

    def __init__(self, config: dict):
        self._alerts: Dict[str, Dict[str, Any]] = {}
        self._lock   = threading.Lock()
        self._config = config

    def trigger(self, alert_type: str, source: str, severity: str = "HIGH"):
        """Register or refresh an alert."""
        ttl = ALERT_TTL.get(severity.upper(), 15)
        with self._lock:
            self._alerts[alert_type] = {
                "type":      alert_type,
                "source":    source,
                "severity":  severity.upper(),
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                "expires_at": time.time() + ttl,
            }
        logger.debug(f"Alert triggered: {alert_type} [{severity}] from {source}")

    def get_active_alerts(self) -> List[Dict[str, Any]]:
        """Return all non-expired alerts."""
        now = time.time()
        with self._lock:
            active = {k: v for k, v in self._alerts.items() if v["expires_at"] > now}
            self._alerts = active
            return list(active.values())

    def clear(self):
        with self._lock:
            self._alerts.clear()
