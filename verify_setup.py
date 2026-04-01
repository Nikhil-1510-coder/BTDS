"""
verify_setup.py
Checks all system components and reports status.
Run: python verify_setup.py
"""

import os
import sys
import importlib.util

CYAN  = "\033[0;36m"
GREEN = "\033[0;32m"
YELLOW= "\033[1;33m"
RED   = "\033[0;31m"
DIM   = "\033[0;90m"
NC    = "\033[0m"

def ok(msg):   print(f"  {GREEN}[✓]{NC}  {msg}")
def warn(msg): print(f"  {YELLOW}[!]{NC}  {msg}")
def err(msg):  print(f"  {RED}[✗]{NC}  {msg}")
def head(msg): print(f"\n{CYAN}  {msg}{NC}")

print(f"\n{CYAN}  ══════════════════════════════════════════")
print(f"  BTDS System Verification")
print(f"  ══════════════════════════════════════════{NC}\n")

# ── Python version ────────────────────────────────────────────
head("Python")
v = sys.version_info
if v >= (3, 8):
    ok(f"Python {v.major}.{v.minor}.{v.micro}")
else:
    err(f"Python {v.major}.{v.minor} — need 3.8+")

# ── Required packages ─────────────────────────────────────────
head("Python Packages")
packages = [
    ("flask",        "Flask",                    False),
    ("flask_cors",   "Flask-CORS",               False),
    ("dotenv",       "python-dotenv",            False),
    ("yaml",         "PyYAML",                   False),
    ("cv2",          "OpenCV",                   False),
    ("numpy",        "NumPy",                    False),
    ("ultralytics",  "Ultralytics (YOLOv8)",     True),   # Heavy - check without import
    ("torch",        "PyTorch",                  True),   # Heavy - check without import
    ("PIL",          "Pillow",                   False),
]
all_ok = True
for mod, name, is_heavy in packages:
    try:
        if is_heavy:
            # For heavy packages, just check if they're installed without importing
            spec = importlib.util.find_spec(mod)
            if spec is not None:
                ok(name)
            else:
                raise ImportError(f"{name} not found")
        else:
            # For light packages, do the full import
            __import__(mod)
            ok(name)
    except ImportError:
        err(f"{name} — run:  pip install -r requirements.txt")
        all_ok = False
    except KeyboardInterrupt:
        print(f"\n  {YELLOW}[!]{NC}  Verification interrupted by user")
        raise
    except Exception as e:
        err(f"{name} — Error: {type(e).__name__}")
        all_ok = False

# ── Files ─────────────────────────────────────────────────────
head("Project Files")
required_files = [
    "app.py",
    "core/server.py",
    "core/state.py",
    "core/engine.py",
    "core/demo_stream.py",
    "api/routes.py",
    "api/system.py",
    "api/video.py",
    "api/alerts.py",
    "api/email_cfg.py",
    "utils/stream.py",
    "utils/logger.py",
    "utils/alert_manager.py",
    "utils/email_alert_manager.py",
    "utils/visualizer.py",
    "detectors/person_detector.py",
    "detectors/motion_detector.py",
    "detectors/behavior_analyzer.py",
    "detectors/intrusion_detector.py",
    "detectors/abandoned_object_detector.py",
    "web/index.html",
    "web/static/css/dashboard.css",
    "web/static/js/dashboard.js",
    "config/settings.yaml",
]
for f in required_files:
    if os.path.exists(f):
        ok(f)
    else:
        err(f"Missing: {f}")

# ── Directories ───────────────────────────────────────────────
head("Directories")
for d in ["logs", "alerts", "models"]:
    if os.path.isdir(d):
        ok(d + "/")
    else:
        warn(f"{d}/ missing — will be created on first run")

# ── .env ─────────────────────────────────────────────────────
head("Environment Configuration")
if os.path.exists(".env"):
    ok(".env file found")
    from dotenv import load_dotenv
    load_dotenv()
    sender = os.getenv("SENDER_EMAIL", "")
    passwd = os.getenv("SENDER_PASSWORD", "")
    recip  = os.getenv("RECIPIENT_EMAILS", "")
    if sender and "your-email" not in sender:
        ok(f"SENDER_EMAIL: {sender}")
    else:
        warn("SENDER_EMAIL not configured — email alerts disabled")
    if passwd and "xxxx" not in passwd:
        ok("SENDER_PASSWORD: configured")
    else:
        warn("SENDER_PASSWORD not configured")
    if recip:
        ok(f"RECIPIENT_EMAILS: {recip}")
    else:
        warn("RECIPIENT_EMAILS not configured")
else:
    warn(".env not found — copy .env.example to .env")

# ── YOLOv8 model ──────────────────────────────────────────────
head("AI Model")
model_path = "models/yolov8n-pose.pt"
if os.path.exists(model_path):
    size_mb = os.path.getsize(model_path) / 1e6
    ok(f"yolov8n-pose.pt  ({size_mb:.1f} MB)")
else:
    warn("Model not found — will auto-download on first start")

# ── Port check ────────────────────────────────────────────────
head("Network")
import socket
try:
    s = socket.socket()
    s.settimeout(1)
    result = s.connect_ex(("127.0.0.1", 5000))
    s.close()
    if result == 0:
        warn("Port 5000 already in use — stop any running instance first")
    else:
        ok("Port 5000 available")
except Exception:
    ok("Port 5000 available")

# ── Summary ───────────────────────────────────────────────────
print(f"\n{CYAN}  ══════════════════════════════════════════")
if all_ok:
    print(f"  {GREEN}All checks passed — run:  python app.py{NC}")
else:
    print(f"  {YELLOW}Some issues found — fix them before running{NC}")
print(f"{CYAN}  ══════════════════════════════════════════{NC}\n")
