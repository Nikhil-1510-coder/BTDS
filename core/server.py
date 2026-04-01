"""Flask app factory and static file wiring."""

import os

from dotenv import load_dotenv
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS

from api.routes import register_routes
from core.state import SystemState

load_dotenv()

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(ROOT_DIR, "web")


def create_app() -> Flask:
    """Create and configure the Flask application."""
    app = Flask(
        __name__,
        static_folder=os.path.join(WEB_DIR, "static"),
        static_url_path="/static",
    )

    CORS(app)
    app.state = SystemState()
    register_routes(app)

    @app.route("/")
    def index():
        return send_from_directory(WEB_DIR, "index.html")

    @app.errorhandler(404)
    def not_found(_):
        return jsonify({"error": "Endpoint not found"}), 404

    return app
