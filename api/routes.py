"""
api/routes.py
Registers all API blueprints on the Flask app.
"""

from api.system import system_bp
from api.video import video_bp
from api.alerts import alerts_bp
from api.email_cfg import email_bp


def register_routes(app):
    app.register_blueprint(system_bp, url_prefix="/api/system")
    app.register_blueprint(video_bp,  url_prefix="/api")
    app.register_blueprint(alerts_bp, url_prefix="/api/detection")
    app.register_blueprint(email_bp,  url_prefix="/api/email")
