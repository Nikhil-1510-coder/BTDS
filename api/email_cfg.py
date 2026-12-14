"""
api/email_cfg.py
Email configuration & test endpoints.
"""

import logging
import os
import time

from flask import Blueprint, current_app, jsonify, request

logger = logging.getLogger("BTDS.api.email")
email_bp = Blueprint("email", __name__)


def _get_email_manager():
    engine = getattr(current_app, "_engine", None)
    return engine.email_alert_manager if engine else None


@email_bp.route("/config", methods=["GET"])
def get_config():
    return jsonify(
        {
            "sender_email": os.getenv("SENDER_EMAIL", ""),
            "recipient_emails": os.getenv("RECIPIENT_EMAILS", "").split(","),
            "risk_threshold": float(os.getenv("EMAIL_RISK_THRESHOLD", "0.6")),
            "cooldown_minutes": int(os.getenv("EMAIL_COOLDOWN_MINUTES", "5")),
        }
    ), 200


@email_bp.route("/config", methods=["POST"])
def update_config():
    data = request.get_json(silent=True) or {}
    try:
        os.environ["SENDER_EMAIL"] = data.get("sender_email", "")
        os.environ["SENDER_PASSWORD"] = data.get("sender_password", "")
        recipients = data.get("recipient_emails", [])
        if isinstance(recipients, list):
            os.environ["RECIPIENT_EMAILS"] = ",".join(recipients)
        else:
            os.environ["RECIPIENT_EMAILS"] = str(recipients)

        mgr = _get_email_manager()
        if mgr:
            mgr.reload_from_env()

        return jsonify({"success": True, "message": "Email configuration updated."}), 200
    except Exception:
        logger.exception("Error updating email config.")
        return jsonify({"success": False, "message": "Failed to update email configuration."}), 500


@email_bp.route("/test", methods=["POST"])
def test_email():
    mgr = _get_email_manager()
    if mgr is None:
        return jsonify({"success": False, "message": "System not running - start it first."}), 400

    if not mgr.enabled:
        return jsonify(
            {"success": False, "message": "Email not configured. Add credentials first."}
        ), 400

    try:
        ok = mgr.send_test_email(
            message="This is a test alert from BTDS.",
            risk_score=0.9,
            threat_type="TEST_ALERT",
            details={"timestamp": time.strftime("%Y-%m-%d %H:%M:%S")},
        )
        if ok:
            return jsonify({"success": True, "message": "Test email sent successfully."}), 200
        return jsonify({"success": False, "message": "Email send failed - check credentials."}), 500
    except Exception:
        logger.exception("Error sending test email.")
        return jsonify({"success": False, "message": "Failed to send test email."}), 500
