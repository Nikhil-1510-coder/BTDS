"""
utils/logger.py
Sets up file + console logging for the BTDS system.
"""

import os
import logging
from logging.handlers import RotatingFileHandler


def setup_logger(log_path: str = "logs/btds.log") -> logging.Logger:
    """
    Configure root logger with:
    - Console handler (INFO)
    - Rotating file handler (DEBUG, max 5 MB × 3 backups)

    Returns the root logger.
    """
    os.makedirs(os.path.dirname(log_path), exist_ok=True)

    root = logging.getLogger()
    if root.handlers:
        return root  # already configured

    root.setLevel(logging.DEBUG)
    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)-8s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    # Console
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    root.addHandler(ch)

    # File (rotating)
    fh = RotatingFileHandler(log_path, maxBytes=5 * 1024 * 1024, backupCount=3)
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    root.addHandler(fh)

    return root
