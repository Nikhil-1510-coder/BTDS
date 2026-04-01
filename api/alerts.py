"""
api/alerts.py
Detection metrics & alert history endpoints.
"""

import logging
from flask import Blueprint, jsonify, request, current_app

logger = logging.getLogger("BTDS.api.alerts")
alerts_bp = Blueprint("alerts", __name__)


@alerts_bp.route("/metrics", methods=["GET"])
def metrics():
    return jsonify(current_app.state.get_metrics()), 200


@alerts_bp.route("/alerts", methods=["GET"])
def get_alerts():
    limit = min(int(request.args.get("limit", 50)), 200)
    return jsonify(current_app.state.get_alerts(limit)), 200


@alerts_bp.route("/alerts/clear", methods=["POST"])
def clear_alerts():
    state = current_app.state
    with state.lock:
        state.alert_history.clear()
    return jsonify({"success": True, "message": "Alert history cleared."}), 200
