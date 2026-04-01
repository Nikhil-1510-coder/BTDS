"""BTDS application entry point."""

import io
import logging
import os
import sys
import threading
import webbrowser

from core.server import create_app

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s [%(levelname)-5s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("BTDS")

werkzeug_logger = logging.getLogger("werkzeug")
werkzeug_logger.setLevel(logging.WARNING)


class DevelopmentServerFilter(logging.Filter):
    def filter(self, record):
        return "production" not in record.getMessage().lower()


werkzeug_logger.addFilter(DevelopmentServerFilter())

BANNER = """
============================================================
     BEHAVIORAL THREAT DETECTION SYSTEM  v2.0
     Integrated Web Dashboard + AI Detection
============================================================
"""


def open_browser():
    """Open the dashboard after the development server starts."""
    import time

    time.sleep(1.5)
    webbrowser.open("http://127.0.0.1:5000")
    logger.info("Opened web browser")


if __name__ == "__main__":
    print(BANNER)
    try:
        app = create_app()
        browser_thread = threading.Thread(target=open_browser, daemon=True)
        browser_thread.start()
        app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
    except KeyboardInterrupt:
        logger.info("Server stopped by user.")
        sys.exit(0)
    except Exception as exc:
        logger.exception(f"Failed to start server: {exc}")
        import traceback

        traceback.print_exc()
        sys.exit(1)
