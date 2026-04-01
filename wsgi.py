"""
WSGI entry point for production deployment with Gunicorn.
Run: gunicorn -w 4 -b 0.0.0.0:5000 wsgi:app
"""

import os
import sys

# Ensure project root is on sys.path
ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.server import create_app

app = create_app()

if __name__ == "__main__":
    app.run()
