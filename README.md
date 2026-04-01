# BTDS — Behavioral Threat Detection System v2.0

> One command. One dashboard. Real-time AI threat detection.

---

## Requirements

- **Python**: 3.8 or higher
- **OS**: Windows, macOS, Linux
- **RAM**: 4GB minimum (8GB recommended)
- **Disk Space**: 500MB for models and logs
- **Camera**: USB webcam or IP camera (optional — demo mode available)
- **GPU**: Optional (NVIDIA CUDA for acceleration; CPU-viable without)

---

## Quick Start

### Windows (PowerShell)

```powershell
powershell -ExecutionPolicy Bypass -File START.ps1
```

### Linux / macOS

```bash
bash start.sh
```

Then open **http://localhost:5000** and click **▶ Start System**.

---

## How It Works — Theory & Architecture

**BTDS** applies computer vision and machine learning to real-time behavioral threat detection. Here's the foundation:

### Core Detection Pipeline

1. **Real-time Video Capture**
   - Streams from webcams, IP cameras (RTSP/HTTP), or demo synthetic feed
   - Frames processed at 30 FPS in a background thread

2. **Person & Pose Detection (YOLOv8-Nano)**
   - Lightweight neural network detects human bodies and joint positions
   - Enables skeleton-based pose analysis without GPU requirements
   - Runs on CPU efficiently; optional GPU acceleration available

3. **Multi-layer Threat Classification**
   - **Motion Detection**: Background subtraction identifies unusual movement
   - **Pose Analysis**: Joint angles detect abnormal postures (falling, crouching, running)
   - **Intrusion Detection**: Zone violation flags unauthorized area access
   - **Abandoned Object Detection**: Monitors scene for left items or loitering

4. **Intelligent Alerts**
   - Real-time email notifications for high-confidence threats
   - Cooldown mechanism prevents alert fatigue
   - Dashboard displays live metrics, alert history, and detection confidence

### Why This Approach?

- **Privacy-First**: Only processes human pose data; no facial recognition or biometric storage
- **Lightweight**: YOLOv8-Nano runs on modest hardware (CPU-viable)
- **No GPU Required**: Works in environments without specialized ML accelerators
- **Explainable**: Each detection rule is interpretable (specific poses, zones, motion patterns)
- **Scalable**: Stateless API design supports multi-camera deployments

---

## Key Features

-  **Real-time Pose-Based Detection** — Detects human postures and abnormal behaviors
-  **Fall Detection** — Identifies falls and sudden drops using pose analysis
-  **Intrusion Detection** — Virtual zone monitoring with configurable boundaries
-  **Motion Anomaly Detection** — Background subtraction identifies unusual movement patterns
-  **Abandoned Object Detection** — Alerts on loitering or stationary items
-  **Live Email Alerts** — Real-time notifications with cooldown to prevent spam
-  **Web Dashboard** — Real-time metrics, alert history, and live video feed
-  **Demo Mode** — Synthetic video stream for testing without hardware
-  **Multi-Stream Support** — USB cameras, IP cameras (RTSP/HTTP), and webcams
-  **Lightweight ML Model** — YOLOv8-Nano (80MB) runs efficiently on CPU

---

## Tech Stack

| Component       | Technology          | Purpose                                  |
|-----------------|---------------------|------------------------------------------|
| **Backend**     | Flask 2.x           | RESTful API and MJPEG streaming          |
| **ML/Vision**   | YOLOv8-Nano         | Human pose and object detection          |
| **Image Proc.** | OpenCV 4.x          | Frame processing, background subtraction |
| **Frontend**    | HTML5 + JavaScript  | Real-time dashboard                      |
| **Threading**   | Python threading    | Async detection loop & video streaming   |
| **Logging**     | Python logging      | Rotating file logs for audition          |
| **Email**       | SMTP (Gmail)        | Alert notifications                      |
| **Config**      | YAML                | Settings management                      |

---

## Use Cases & Applications

### Security & Surveillance
- **Retail Stores**: Detect shoplifting, falls, or unauthorized zone access
- **Factories**: Monitor restricted areas, detect falls or unsafe postures
- **Event Venues**: Crowd anomaly detection, intrusion alerts

### Healthcare & Elderly Care
- **Care Facilities**: Automatic fall detection and alert staff
- **Hospitals**: Zone monitoring in restricted areas

### Infrastructure
- **Parking Lots**: Loitering detection, abandoned object alerts
- **Warehouses**: Behavior monitoring, intrusion detection

---

## Manual Setup

```bash
# 1. Create virtual environment
python -m venv venv
source venv/bin/activate         # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure email (optional)
cp .env.example .env
# Edit .env and fill in Gmail credentials

# 4. Create directories
mkdir -p logs alerts models

# 5. Verify everything
python verify_setup.py

# 6. Run
python app.py
```

---

## Project Structure

```
btds/
├── app.py                    ← Entry point: python app.py
│
├── core/
│   ├── server.py             ← Flask app factory
│   ├── state.py              ← Thread-safe system state
│   ├── engine.py             ← AI detection loop (background thread)
│   └── demo_stream.py        ← Synthetic demo when no camera found
│
├── api/
│   ├── routes.py             ← Blueprint registration
│   ├── system.py             ← /api/system/start|stop|status
│   ├── video.py              ← /api/video-feed  (MJPEG)
│   ├── alerts.py             ← /api/detection/metrics|alerts
│   └── email_cfg.py          ← /api/email/config|test
│
├── detectors/
│   ├── person_detector.py    ← YOLOv8 pose detection
│   ├── motion_detector.py    ← Background subtraction
│   ├── behavior_analyzer.py  ← Threat classification
│   ├── intrusion_detector.py ← Zone violation
│   └── abandoned_object_detector.py
│
├── utils/
│   ├── stream.py             ← Threaded video capture
│   ├── logger.py             ← Rotating file + console logger
│   ├── alert_manager.py      ← In-process alert state
│   ├── email_alert_manager.py← SMTP sender with cooldown
│   └── visualizer.py         ← Frame annotation (no imshow)
│
├── web/
│   ├── index.html            ← Dashboard
│   └── static/
│       ├── css/dashboard.css
│       └── js/dashboard.js
│
├── config/settings.yaml      ← Detection & camera settings
├── .env                      ← Email credentials (never commit)
├── requirements.txt
├── START.ps1                 ← Windows launcher
├── start.sh                  ← Linux/Mac launcher
├── verify_setup.py           ← Health check
└── test_email.py             ← Email diagnostic
```

---

## API Reference

| Method | Endpoint                      | Description            |
| ------ | ----------------------------- | ---------------------- |
| POST   | `/api/system/start`           | Start detection engine |
| POST   | `/api/system/stop`            | Stop detection engine  |
| GET    | `/api/system/status`          | System status          |
| GET    | `/api/video-feed`             | MJPEG live stream      |
| GET    | `/api/detection/metrics`      | Live stats             |
| GET    | `/api/detection/alerts`       | Alert history          |
| POST   | `/api/detection/alerts/clear` | Clear alerts           |
| GET    | `/api/email/config`           | Get email config       |
| POST   | `/api/email/config`           | Update email config    |
| POST   | `/api/email/test`             | Send test email        |

---

## Email Alerts Setup

1. Enable **2-Factor Authentication** on your Google account
2. Go to [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)
3. Generate an App Password for "Mail"
4. Edit `.env`:

```ini
SENDER_EMAIL=you@gmail.com
SENDER_PASSWORD=xxxx xxxx xxxx xxxx
RECIPIENT_EMAILS=admin@company.com,security@company.com
```

5. Test: `python test_email.py`

---

## Camera Configuration

Edit `config/settings.yaml`:

```yaml
camera:
  stream_url: 0 # 0 = default webcam
  # stream_url: "rtsp://192.168.1.100:554/stream"   # IP camera
  # stream_url: "http://192.168.1.50:8080/video"    # IP Webcam app
  frame_width: 960
  frame_height: 540
```

If no camera is found, the system automatically switches to **Demo Mode** — an animated synthetic feed so you can evaluate the dashboard without hardware.

---

## Evaluation & Validation

**Verify Installation:**
```bash
python verify_setup.py
```
This validates Python version, dependencies, and pre-downloads the YOLOv8-Nano model.

**Test Email Setup:**
```bash
python test_email.py
```
Sends a test email to verify SMTP credentials and alert delivery.

**Run Demo Mode:**
Start the system without a camera to see synthetic threat scenarios:
1. Launch: `python app.py`
2. Open: http://localhost:5000
3. Click **▶ Start System** (bypasses camera check)
4. Dashboard shows animated demo stream with detection visualization

---

## Limitations & Future Work

### Current Limitations
- **Single Camera**: Current version supports one stream (multi-camera roadmap in progress)
- **Weather Dependency**: Pose detection accuracy decreases in rain/fog
- **Occlusion**: Partial body obstruction can reduce detection confidence
- **Lighting**: Poor lighting may degrade pose estimation accuracy
- **FPS Trade-Off**: Higher resolution reduces FPS; balance needed per use case
- **No Facial Recognition**: By design (privacy-first), though biometric linking possible in future

### Planned Enhancements
- [ ] **Multi-Camera Fusion** — Synchronized alerts across multiple streams
- [ ] **GPU Optimization** — CUDA/TensorRT for 2-3x speed improvement
- [ ] **Custom Model Training** — Fine-tune YOLOv8 on domain-specific poses
- [ ] **Database Integration** — SQLite/PostgreSQL for long-term alert storage
- [ ] **Edge Deployment** — Support for NVIDIA Jetson, Intel Neural Stick
- [ ] **Advanced Filtering** — ML-based false positive reduction
- [ ] **Object Tracking** — Trajectory analysis for suspicious movement patterns
- [ ] **Mobile Dashboard** — iOS/Android app for remote monitoring

---

## Troubleshooting

| Problem             | Fix                                                               |
| ------------------- | ----------------------------------------------------------------- |
| Port 5000 in use    | `kill $(lsof -t -i:5000)` or change port in `app.py`              |
| Black video feed    | Check camera index in `settings.yaml`, try `stream_url: 1`        |
| Email not sending   | Run `python test_email.py` for diagnostics                        |
| Low FPS             | Reduce resolution in `settings.yaml`, or set `enable_pose: false` |
| Model download slow | Place `yolov8n-pose.pt` manually in `models/` folder              |

---

## Security Notes

- Never commit `.env` — it contains your Gmail App Password
- The dashboard is **localhost-only** by default
- For remote access, use nginx with HTTPS as a reverse proxy
- App Passwords can be revoked at any time from your Google account
