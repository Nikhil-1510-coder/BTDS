# BLUEPRINT.md - BTDS System Architecture & Logic Flow

## 1. APPLICATION STARTUP

```
app.py execution:
  FIX unicode encoding for Windows platform
  ADD project root to sys.path
  config logging (suppress werkzeug warnings, parse DevelopmentServerFilter)
  PRINT banner
  CALL create_app() from core/server.py
    -> create Flask instance
    -> set static_folder = "./web"
    -> enable CORS
    -> init SystemState() singleton
    -> register blueprints:
       - system routes: /api/system
       - video routes: /api
       - alerts routes: /api/detection
       - email routes: /api/email
  SPAWN browser_thread daemon (sleep 1.5s, open http://127.0.0.1:5000)
  RUN Flask dev server at 0.0.0.0:5000, debug=False, threaded=True
  TRAP KeyboardInterrupt -> log & exit(0)
  TRAP Exception -> log stack trace & exit(1)
```

## 2. SYSTEMSTATE SINGLETON (Shared Runtime Hub)

```
SystemState (thread-safe state container):
  __init__:
    lock = threading.Lock()
    is_running = False
    demo_mode = False
    start_time = None
    current_frame = None
    fps = 0.0
    frame_count = 0
    persons_count = 0
    threats_count = 0
    intrusions_count = 0
    alert_history = []  # max 200 rolling
  
  set_frame(frame_ndarray):
    WITH lock:
      current_frame = frame_ndarray
      frame_count += 1
  
  get_frame():
    WITH lock:
      RETURN copy of current_frame
  
  add_alert(alert_dict):
    WITH lock:
      IF len(alert_history) >= 200:
        POP oldest
      APPEND alert_dict (with timestamp)
  
  get_alerts(limit=50):
    WITH lock:
      RETURN alert_history[-limit:] reversed
  
  get_metrics():
    WITH lock:
      uptime = current_time - start_time IF is_running ELSE 0
      RETURN dict with all counters + uptime
```

## 3. STREAM INITIALIZATION (VIDEO INPUT)

```
CASE stream_url:
  
  CASE: stream_url == 0 OR stream_url == 1 (USB camera):
    TRY:
      vs = VideoStream(stream_url, frame_width, frame_height)
      vs.start() -> spawn frame reader thread, sleep 3s for first frame
      IF no frame after timeout:
        FALLBACK to DemoStream
    EXCEPT:
      FALLBACK to DemoStream
  
  CASE: stream_url is string (rtsp/http/file):
    TRY:
      vs = VideoStream(stream_url, frame_width, frame_height)
      vs.start()
      IF no frame after timeout:
        FALLBACK to DemoStream
    EXCEPT:
      FALLBACK to DemoStream
  
  FALLBACK DemoStream:
    vs = DemoStream(frame_width, frame_height)
    vs.start() -> spawn synthetic frame generator
    set demo_mode = True
```

## 4. STREAM READER THREAD (VideoStream)

```
VideoStream._update_thread (daemon):
  WHILE is_reading:
    frame = cap.read()
    IF frame is None:
      IF reconnect_attempts > 0:
        SLEEP reconnect_delay
        RESTART cap (re-open stream)
        reconnect_attempts -= 1
      ELSE:
        BREAK
    ELSE:
      RESIZE frame to (frame_width, frame_height)
      SET self.frame = frame (thread-safe)
      
  WHEN thread stops:
    cap.release()
```

## 5. DEMO STREAM GENERATOR

```
DemoStream._update_thread (daemon):
  LOOP 60 FPS:
    CREATE blank frame (dark gray #121618)
    DRAW animated scanning line:
      x = (tick * 3) % width
      x coords: drawing green vertical line
    
    DRAW person_1 (synthetic green safe):
      center_x = width * 0.3
      center_y = height * 0.5 + sin(tick/20) * 30
      DRAW person silhouette (green, 60x120 bbox)
      LABEL "Safe"
    
    DRAW person_2 (synthetic red threat):
      IF tick % 3 != 0:  SKIP (appears 2 out of 3 cycles)
        CONTINUE
      center_x = width * 0.7
      center_y = height * 0.5 + sin(tick/15) * 20
      DRAW person silhouette (red, 60x120 bbox)
      LABEL "RUNNING_DETECTED" OR "AGGRESSION_DETECTED" (alternating)
    
    SET self.frame = frame
    SLEEP 1/60
```

## 6. DETECTION ENGINE LIFECYCLE

```
POST /api/system/start:
  LOCK global state
  IF is_running:
    RETURN 400 already running
  
  LOAD config/settings.yaml
  stream_url = body.stream_url OR config.camera.stream_url
  
  TRY:
    INIT VideoStream or DemoStream (per section 3)
    LAZY-LOAD YOLOv8n-pose model
    LAZY-LOAD background subtractor (MOG2)
    
    INIT detectors:
      person_detector = PersonDetector(model)
      motion_detector = MotionDetector()
      behavior_analyzer = BehaviorAnalyzer()
      intrusion_detector = IntrusionDetector(zones=[])
      abandoned_detector = AbandonedObjectDetector()
    
    INIT managers:
      alert_manager = AlertManager()
      email_manager = EmailAlertManager(config)
    
    INIT visualizer = Visualizer()
    
    SET is_running = True
    SET start_time = time.time()
    SET frame_count = 0, persons_count = 0, threats_count = 0
    
    engine_thread = DetectionEngine(state, managers, detectors, visualizer)
    engine_thread.daemon = True
    engine_thread.start()
    
    RETURN 200 "System started"
  
  EXCEPT Exception as e:
    RETURN 500 error message

POST /api/system/stop:
  IF NOT is_running:
    RETURN 400 not running
  
  SET is_running = False (signals engine thread to exit)
  SLEEP 0.1 (let engine finish iteration)
  
  vs.stop() -> stop frame reader thread
  vs.release()
  
  SET current_frame = None
  SET frame_count = 0, persons_count = 0, threats_count = 0, intrusions_count = 0
  alert_history = []
  
  RETURN 200 "System stopped"

GET /api/system/status:
  WITH state.lock:
    RETURN dict:
      is_running: boolean
      demo_mode: boolean
      stream_connected: vs.stream_connected if vs else False
      has_frame: current_frame is not None
      fps: fps
      uptime: time.time() - start_time IF is_running ELSE 0
      persons_count, threats_count, intrusions_count
      frame_count
```

## 7. DETECTION ENGINE MAIN LOOP

```
DetectionEngine._loop (daemon thread):
  frame_times = [] (rolling 30-frame buffer for FPS)
  skip_count = 0
  skip_interval = 3 (adaptively updated)
  
  INFINITE LOOP:
    IF NOT is_running:
      BREAK
    
    tick_start = time.time()
    
    frame = vs.read()
    IF frame is None:
      SLEEP 0.033 (33ms)
      CONTINUE
    
    IF demo_mode:
      SET SystemState.current_frame = frame
      SLEEP 0.016 (16.7ms for 60 FPS)
      CONTINUE
    
    skip_count += 1
    should_detect = (skip_count >= skip_interval)
    
    IF should_detect:
      skip_count = 0
      
      persons_list = []
      
      IF config.enable_motion:
        motion_mask = motion_detector.detect(frame)  # MOG2 mask
      
      IF config.enable_pose:
        detections = person_detector.detect(frame, conf_thresh)
        # detections = [{bbox, conf, keypoints}, ...]
        
        persons_list = behavior_analyzer.analyze(
          detections, 
          prev_persons_list,
          motion_mask IF motion_enabled ELSE None
        )
        # persons_list = [{id, bbox, center, threats[], speed, keypoints}, ...]
      
      intrusions_detected = []
      IF config.enable_intrusion:
        FOR intrusion_zone in config.intrusion_zones:
          FOR person in persons_list:
            IF point_in_rect(person.center, intrusion_zone):
              intrusions_detected.APPEND(person.id)
      
      abandoned_objects = []
      IF config.enable_abandoned_object:
        abandoned_objects = abandoned_detector.detect(
          frame,
          motion_mask IF available ELSE None
        )
        # abandoned_objects = [{bbox, duration}, ...]
      
      PROCESS ALERTS:
        FOR person in persons_list:
          FOR threat in person.threats:
            alert = create_alert(threat, person.id, SEVERITY_MAP[threat])
            SystemState.add_alert(alert)
            alert_manager.trigger(threat, "person", severity)
            
            risk_score = calculate_risk(threat)
            IF risk_score >= email_risk_threshold:
              should_attach = risk_score >= email_high_risk_threshold
              email_manager.send_alert_async(
                threat, risk_score, person.id, frame IF should_attach
              )
        
        FOR intrusion_id in intrusions_detected:
          alert = create_alert("INTRUSION_DETECTED", intrusion_id, "CRITICAL")
          SystemState.add_alert(alert)
          alert_manager.trigger("INTRUSION_DETECTED", "zone", "CRITICAL")
          email_manager.send_alert_async("INTRUSION_DETECTED", 0.95, intrusion_id, frame)
        
        FOR abandoned in abandoned_objects:
          alert = create_alert("ABANDONED_OBJECT", "N/A", "HIGH")
          SystemState.add_alert(alert)
          alert_manager.trigger("ABANDONED_OBJECT", "object", "HIGH")
          IF abandoned.duration > 60s:
            email_manager.send_alert_async("ABANDONED_OBJECT", 0.80, "N/A", frame)
        
        CROWD_COUNT = len(persons_list)
        IF CROWD_COUNT >= CROWD_THRESHOLD:
          alert = create_alert("CROWD_ALERT", "N/A", "HIGH")
          alert_manager.trigger("CROWD_ALERT", "crowd", "HIGH")
          email_manager.send_alert_async("CROWD_ALERT", 0.70, "N/A", None)
      
      UPDATE SystemState:
        persons_count = len(persons_list)
        threats_count = TODO: count(person.threats FOR person IN persons_list)
        intrusions_count = len(intrusions_detected)
      
      ANNOTATE FRAME:
        frame_copy = frame.copy()
        
        FOR person in persons_list:
          color = RED if person.threats ELSE GREEN
          DRAW bbox(person.bbox, color=color, thickness=2)
          DRAW keypoints(person.keypoints, color=GREEN, radius=3)
          LABEL f"#{person.id}" or threat label IF threats
        
        FOR intrusion_zone in config.intrusion_zones:
          DRAW rect(intrusion_zone, color=RED, fill_alpha=0.3)
          LABEL zone name
        
        FOR abandoned in abandoned_objects:
          DRAW bbox(abandoned.bbox, color=PURPLE, thickness=2)
          LABEL f"Abandoned {abandoned.duration}s"
        
        DRAW HUD (top overlay, semi-transparent):
          TEXT f"FPS: {fps:.1f}"
          TEXT f"Persons: {persons_count}"
          TEXT f"Alerts: {alert_manager.count_active()}" (RED if > 0)
          TEXT f"Time: {datetime.now().strftime('%H:%M:%S')}"
        
        active_alerts = alert_manager.get_active_alerts()
        DRAW alert strip (bottom, max 3 visible):
          FOR alert in active_alerts[:3]:
            TEXT f"[{alert.severity}] {alert.type}"
      
      SET SystemState.current_frame = frame_copy
    
    ELSE:
      IF frame not annotated yet:
        SET SystemState.current_frame = frame (no detection this frame)
    
    CALCULATE FPS:
      tick_end = time.time()
      tick_time = tick_end - tick_start
      frame_times.APPEND(tick_time)
      IF len(frame_times) > 30:
        frame_times.POP(0)
      avg_frame_time = mean(frame_times)
      fps = 1.0 / avg_frame_time IF avg_frame_time > 0 ELSE 0
      SET SystemState.fps = fps
    
    ADAPTIVE FRAME SKIP:
      IF fps < 15:
        skip_interval = 6
      ELSE IF fps < 25:
        skip_interval = 4
      ELSE:
        skip_interval = 3
    
    SLEEP to maintain ~30 FPS:
      elapsed = time.time() - tick_start
      target_frame_time = 0.033  (30 FPS)
      IF elapsed < target_frame_time:
        SLEEP(target_frame_time - elapsed)
```

## 8. PERSON DETECTOR (YOLOV8)

```
PersonDetector:
  __init__(model_path):
    model = YOLO(model_path)  # YOLOv8n-pose
  
  detect(frame, confidence_threshold):
    results = model.predict(frame, conf=confidence_threshold, verbose=False)
    detections = []
    
    FOR result in results:
      FOR box, conf, keypoints in result:
        IF conf < confidence_threshold:
          CONTINUE
        
        x1, y1, x2, y2 = box
        
        keypoints_list = None
        IF keypoints available:
          keypoints_list = [[x, y, conf] FOR x,y,conf IN keypoints]
        
        detection = {
          bbox: [x1, y1, x2, y2],
          conf: conf,
          keypoints: keypoints_list
        }
        detections.APPEND(detection)
    
    RETURN detections
```

## 9. MOTION DETECTOR (MOG2)

```
MotionDetector:
  __init__():
    mog2 = cv2.createBackgroundSubtractorMOG2(
      detectShadows=True,
      varThreshold=16
    )
  
  detect(frame):
    mask = mog2.apply(frame)
    mask = morphologyEx(mask, OPEN, kernel=5x5)  # remove noise
    mask = morphologyEx(mask, CLOSE, kernel=5x5)  # fill holes
    RETURN mask (binary image, foreground=255, background=0)
```

## 10. BEHAVIOR ANALYZER

```
BehaviorAnalyzer:
  __init__():
    person_history = {}  # {person_id: {center, timestamp, threats, speed}}
    next_person_id = 0
  
  analyze(detections, prev_persons_list, motion_mask):
    current_persons = []
    
    MATCH/TRACK:
      unmatched_detections = detections.copy()
      
      FOR prev_person in prev_persons_list:
        best_match = None
        best_distance = 80  # threshold
        
        FOR detection in unmatched_detections:
          bbox = detection.bbox
          center = ((bbox[0] + bbox[2])/2, (bbox[1] + bbox[3])/2)
          distance = euclidean(prev_person.center, center)
          
          IF distance < best_distance:
            best_distance = distance
            best_match = detection
        
        IF best_match:
          unmatched_detections.REMOVE(best_match)
          person_id = prev_person.id
        ELSE:
          person_id = SKIP (person lost)
      
      FOR detection in unmatched_detections:
        person_id = next_person_id++
    
    CLASSIFY THREATS:
      FOR person_id, detection in matched:
        bbox = detection.bbox
        center = ((bbox[0] + bbox[2])/2, (bbox[1] + bbox[3])/2)
        keypoints = detection.keypoints
        
        threats = []
        
        FALLEN CHECK:
          IF keypoints available:
            nose = keypoints[0]  # COCO pose, index 0
            l_hip = keypoints[11]
            r_hip = keypoints[12]
            hip_y_avg = (l_hip.y + r_hip.y) / 2
            
            IF nose.y > hip_y_avg:  # nose below hips (inverted)
              threats.APPEND("PERSON_FALLEN")
        
        AGGRESSION CHECK:
          IF keypoints available:
            l_wrist = keypoints[9]
            r_wrist = keypoints[10]
            l_shoulder = keypoints[5]
            r_shoulder = keypoints[6]
            
            IF (l_wrist.y < l_shoulder.y) AND (r_wrist.y < r_shoulder.y):
              threats.APPEND("AGGRESSION_DETECTED")
        
        RUNNING CHECK:
          prev_center = person_history[person_id].center IF exists
          IF prev_center:
            speed = euclidean(prev_center, center)  # pixels per frame
            IF speed > 25:
              threats.APPEND("RUNNING_DETECTED")
          ELSE:
            speed = 0
        
        STORE HISTORY:
          person_history[person_id] = {
            center: center,
            timestamp: now,
            threats: threats,
            speed: speed,
            keypoints: keypoints,
            bbox: bbox
          }
        
        current_person = {
          id: person_id,
          bbox: bbox,
          center: center,
          threats: threats,
          speed: speed,
          keypoints: keypoints
        }
        current_persons.APPEND(current_person)
    
    GARBAGE COLLECT:
      FOR person_id IN person_history:
        IF person_id NOT IN current_persons:
          IF time.time() - person_history[person_id].timestamp > 5s:
            DELETE person_history[person_id]
    
    RETURN current_persons
```

## 11. INTRUSION DETECTOR

```
IntrusionDetector:
  detect(persons_list, zones):
    intrusions = []
    
    FOR zone in zones:
      x1, y1, x2, y2 = zone
      
      FOR person in persons_list:
        cx, cy = person.center
        
        IF cx >= x1 AND cx <= x2 AND cy >= y1 AND cy <= y2:
          intrusions.APPEND(person.id)
    
    RETURN intrusions
```

## 12. ABANDONED OBJECT DETECTOR

```
AbandonedObjectDetector:
  __init__():
    object_history = {}  # {object_id: {bbox, first_seen, last_seen, area}}
    next_obj_id = 0
  
  detect(frame, motion_mask):
    current_frame_objects = []
    
    IF motion_mask available:
      contours, _ = findContours(motion_mask, CV_RETR_EXTERNAL)
      
      FOR contour in contours:
        area = contourArea(contour)
        IF area < 1200:  # min area threshold
          CONTINUE
        
        x, y, w, h = boundingRect(contour)
        bbox = [x, y, x+w, y+h]
        center = (x + w/2, y + h/2)
        
        MATCH to previous objects:
          best_match = None
          best_distance = 100
          
          FOR obj_id, obj in object_history:
            prev_center = obj.center
            distance = euclidean(center, prev_center)
            
            IF distance < best_distance:
              best_distance = distance
              best_match = obj_id
        
        IF best_match:
          object_history[best_match].last_seen = now
          current_obj = {
            id: best_match,
            bbox: bbox,
            duration: now - object_history[best_match].first_seen
          }
        ELSE:
          new_id = next_obj_id++
          object_history[new_id] = {
            bbox: bbox,
            center: center,
            first_seen: now,
            last_seen: now,
            area: area
          }
          current_obj = {
            id: new_id,
            bbox: bbox,
            duration: 0
          }
        
        current_frame_objects.APPEND(current_obj)
    
    GARBAGE COLLECT:
      FOR obj_id IN object_history:
        IF now - object_history[obj_id].last_seen > 30s:
          DELETE object_history[obj_id]
    
    RETURN current_frame_objects
```

## 13. ALERT MANAGER (In-Process TTL Store)

```
AlertManager:
  __init__():
    alerts = {}  # {alert_type: {type, source, severity, timestamp, expires_at}}
    lock = threading.Lock()
    ttl_config = {
      "CRITICAL": 30,
      "HIGH": 20,
      "MEDIUM": 15,
      "LOW": 8
    }
  
  trigger(alert_type, source, severity):
    WITH lock:
      expires_at = time.time() + ttl_config[severity]
      alerts[alert_type] = {
        type: alert_type,
        source: source,
        severity: severity,
        timestamp: now,
        expires_at: expires_at
      }
  
  get_active_alerts():
    WITH lock:
      REMOVE expired:
        FOR alert_type IN alerts.keys():
          IF time.time() > alerts[alert_type].expires_at:
            DELETE alerts[alert_type]
      
      RETURN list(alerts.values())
  
  count_active():
    WITH lock:
      RETURN len([a FOR a IN alerts IF time.time() < a.expires_at])
```

## 14. EMAIL ALERT MANAGER

```
EmailAlertManager:
  __init__(config):
    LOAD from env vars:
      sender_email = env.SENDER_EMAIL
      sender_password = env.SENDER_PASSWORD
      recipient_emails = env.RECIPIENT_EMAILS.split(",")
      email_risk_threshold = env.EMAIL_RISK_THRESHOLD OR 0.60
      email_high_risk_threshold = env.EMAIL_HIGH_RISK_THRESHOLD OR 0.80
      cooldown_minutes = env.EMAIL_COOLDOWN_MINUTES OR 5
    
    THREAT_RISK_MAP = {
      "PERSON_FALLEN": 0.95,
      "AGGRESSION_DETECTED": 0.90,
      "RUNNING_DETECTED": 0.75,
      "INTRUSION_DETECTED": 0.95,
      "ABANDONED_OBJECT": 0.80,
      "CROWD_ALERT": 0.70
    }
    
    cooldown_tracker = {}  # {threat_type: last_email_time}
  
  send_alert_async(threat_type, risk_score, person_id, frame_attach):
    SPAWN daemon thread:
      send_email_internal(threat_type, risk_score, person_id, frame_attach)
  
  send_email_internal(threat_type, risk_score, person_id, frame_attach):
    RATE LIMIT:
      last_email = cooldown_tracker.GET(threat_type, 0)
      elapsed_minutes = (now - last_email) / 60
      IF elapsed_minutes < cooldown_minutes:
        RETURN (skip due to cooldown)
      
      cooldown_tracker[threat_type] = now
    
    RISK CHECK:
      IF risk_score < email_risk_threshold:
        RETURN (skip due to low risk)
    
    BUILD EMAIL:
      subject = f"[BTDS ALERT] {threat_type}"
      body_html = ""
      body_html += f"<h2>Alert: {threat_type}</h2>"
      body_html += f"<p>Risk Score: {risk_score:.2f}</p>"
      body_html += f"<p>Person ID: {person_id}</p>"
      body_html += f"<p>Timestamp: {datetime.now()}</p>"
      
      IF risk_score >= email_high_risk_threshold:
        body_html += "<p><em>High risk: screenshot attached</em></p>"
    
    ATTACH FRAME IF NEEDED:
      attachments = []
      IF frame_attach is not None AND risk_score >= email_high_risk_threshold:
        _, buffer = cv2.imencode('.jpg', frame_attach)
        attachment = {
          filename: f"alert_{threat_type}_{timestamp}.jpg",
          data: buffer.tobytes(),
          mime: "image/jpeg"
        }
        attachments.APPEND(attachment)
    
    SEND VIA SMTP:
      TRY:
        msg = EmailMessage()
        msg['Subject'] = subject
        msg['From'] = sender_email
        msg['To'] = recipient_emails
        msg.set_content(body_html, subtype='html')
        
        FOR attachment in attachments:
          msg.add_attachment(
            attachment.data,
            maintype='image',
            subtype='jpeg',
            filename=attachment.filename
          )
        
        WITH smtplib.SMTP('smtp.gmail.com', 587) AS server:
          server.starttls()
          server.login(sender_email, sender_password)
          server.send_message(msg)
        
        LOG: Email sent for {threat_type}
      
      EXCEPT Exception as e:
        LOG ERROR: Failed to send email: {e}
```

## 15. API ENDPOINTS

```
GET /api/video-frame:
  RETURN SystemState.get_frame() as jpeg binary stream
  headers: Content-Type: image/jpeg

GET /api/video-frame-b64:
  frame = SystemState.get_frame()
  IF frame is None:
    RETURN {error: "No frame available"}
  
  _, buffer = cv2.imencode('.jpg', frame)
  b64 = base64.b64encode(buffer).decode()
  RETURN {frame: f"data:image/jpeg;base64,{b64}"}

GET /api/stream:
  MJPEG multipart stream (not used by dashboard)
  LOOP:
    frame = SystemState.get_frame()
    IF frame None: CONTINUE
    _, buffer = cv2.imencode('.jpg', frame)
    SEND boundary + Content-Length + buffer

GET /api/detection/metrics:
  WITH SystemState.lock:
    uptime = now - start_time IF is_running ELSE 0
    alert_count = len(alert_history)
    
  RETURN dict:
    fps: SystemState.fps
    persons_count: SystemState.persons_count
    threats_count: SystemState.threats_count
    intrusions_count: SystemState.intrusions_count
    alert_count: alert_count
    frame_count: SystemState.frame_count
    uptime_seconds: uptime
    status: "ONLINE" IF is_running ELSE "OFFLINE"
    demo_mode: SystemState.demo_mode
    timestamp: now.isoformat()

GET /api/detection/alerts?limit=50:
  alerts = SystemState.get_alerts(limit=50)
  RETURN {alerts: alerts, total: len(alerts), timestamp: now}

POST /api/detection/alerts/clear:
  WITH SystemState.lock:
    SystemState.alert_history = []
  RETURN {status: "cleared"}

GET /api/email/config:
  LOAD from env:
    sender_email = env.SENDER_EMAIL OR ""
    sender_password = env.SENDER_PASSWORD OR ""
    recipient_emails = env.RECIPIENT_EMAILS OR ""
    email_risk_threshold = env.EMAIL_RISK_THRESHOLD OR 0.60
    email_cooldown_minutes = env.EMAIL_COOLDOWN_MINUTES OR 5
  
  RETURN dict:
    sender_email, sender_password, recipient_emails
    email_risk_threshold, email_cooldown_minutes

POST /api/email/config:
  body = request.json
  SET env:
    SENDER_EMAIL = body.sender_email
    SENDER_PASSWORD = body.sender_password
    RECIPIENT_EMAILS = body.recipient_emails
    EMAIL_RISK_THRESHOLD = body.email_risk_threshold
    EMAIL_COOLDOWN_MINUTES = body.email_cooldown_minutes
  
  RELOAD EmailAlertManager with new values
  RETURN {status: "updated"}

POST /api/email/test:
  email_manager.send_email_internal(
    threat_type="TEST_ALERT",
    risk_score=1.0,
    person_id="N/A",
    frame_attach=None,
    force_send=True  (bypass cooldown & threshold)
  )
  RETURN {status: "test email sent"}
```

## 16. WEB DASHBOARD POLLING & RENDERING

```
dashboard.js init:
  GET /api/system/status
  IF status.is_running:
    startPolling()
  
  SETUP polling interval (1.5s):
    LOOP:
      Promise.all([
        fetch('/api/detection/metrics'),
        fetch('/api/detection/alerts?limit=50')
      ])
      
      PARSE metrics:
        UPDATE DOM elements:
          #fps-display = metrics.fps.toFixed(1)
          #persons-count = metrics.persons_count
          #threats-count = metrics.threats_count
          #intrusions-count = metrics.intrusions_count
          #alert-count = metrics.alert_count
          #uptime = formatTime(metrics.uptime_seconds)
          #status-badge = metrics.status (color: red/green)
          IF demo_mode: ADD label "(DEMO)"
      
      UPDATE alerts table:
        tbody.innerHTML = ""
        FOR alert in alerts (reverse order, newest first):
          CREATE row:
            <tr>
              <td>{alert.timestamp}</td>
              <td>{alert.type}</td>
              <td>{alert.person_id OR "N/A"}</td>
              <td><span class="severity-{lower(alert.severity)}">{alert.severity}</span></td>
            </tr>
          APPEND to tbody
      
      SLEEP 1500ms
  
  SETUP video frame streaming (33ms loop):
    LOOP:
      fetch('/api/video-frame-b64')
      PARSE response.frame (base64 data URL)
      img = new Image()
      img.onload = () -> {
        canvas = document.getElementById('video-feed')
        ctx = canvas.getContext('2d')
        ctx.drawImage(img, 0, 0, 960, 540)
      }
      img.src = response.frame
      SLEEP 33ms

dashboard.js start button click:
  DISABLE button
  POST /api/system/start with {stream_url}
  TRY:
    response = await fetch
    IF 200:
      logActivity("System started")
      startPolling()
      start_button.textContent = "System Running..."
    ELSE:
      alert error message
  FINALLY:
    ENABLE button

dashboard.js stop button click:
  DISABLE button
  POST /api/system/stop
  TRY:
    response = await fetch
    IF 200:
      logActivity("System stopped")
      stopPolling()
      stop_button.textContent = "Click to start"
      CLEAR alerts table
  FINALLY:
    ENABLE button

dashboard.js email config modal:
  GET /api/email/config -> prefill form
  
  ON test email button click:
    POST /api/email/test
    logActivity("Test email sent")
  
  ON save config button click:
    data = {
      sender_email: input[sender_email].value,
      sender_password: input[sender_password].value,
      recipient_emails: input[recipient_emails].value,
      email_risk_threshold: parseFloat(input[risk_threshold].value),
      email_cooldown_minutes: parseInt(input[cooldown].value)
    }
    
    POST /api/email/config with data
    IF 200:
      logActivity("Email config updated")
      CLOSE modal
    ELSE:
      alert error
```

## 17. CONFIGURATION LIFECYCLE

```
config/settings.yaml loading:
  yaml_file = open("config/settings.yaml", 'r')
  config = yaml.safe_load(yaml_file)
  
  camera.stream_url defaults to 1 (Camo Studio emulator on Windows)
  camera.reconnect_attempts = 3
  detection.confidence_threshold = 0.50
  detection.enable_motion = True
  detection.enable_pose = True
  detection.enable_intrusion = False (zones managed via API)
  detection.enable_abandoned_object = False
  alerts.email_risk_threshold = 0.60 (env override)
  alerts.email_cooldown_minutes = 5 (env override)

env var overrides:
  IF env.SENDER_EMAIL exists:
    OVERRIDE sender_email from config
  IF env.SENDER_PASSWORD exists:
    OVERRIDE sender_password from config
  IF env.RECIPIENT_EMAILS exists:
    OVERRIDE recipient_emails from config
  IF env.EMAIL_RISK_THRESHOLD exists:
    email_risk_threshold = float(env value)
  IF env.EMAIL_COOLDOWN_MINUTES exists:
    email_cooldown_minutes = int(env value)
```

## 18. VISUALIZER ANNOTATION LOGIC

```
Visualizer.annotate(frame, persons_list, intrusions_list, abandoned_objects_list, active_alerts, fps, person_count):
  frame_copy = frame.copy()
  
  DRAW PERSONS:
    FOR person in persons_list:
      x1, y1, x2, y2 = person.bbox
      color = (0, 0, 255) RED IF person.threats ELSE (0, 255, 0) GREEN
      RECTANGLE(frame_copy, (x1, y1), (x2, y2), color=color, thickness=2)
      
      label = f"#{person.id}"
      IF person.threats:
        label += " " + person.threats[0]  (first threat only for space)
      
      PUT TEXT(frame_copy, label, (x1, y1-10), color=color)
      
      IF person.keypoints:
        FOR keypoint in person.keypoints:
          x, y, conf = keypoint
          IF conf > 0.5:
            CIRCLE(frame_copy, (int(x), int(y)), radius=3, color=(0, 255, 0))
  
  DRAW INTRUSION ZONES:
    FOR zone in intrusion_zones:
      x1, y1, x2, y2 = zone
      RECTANGLE(frame_copy, (x1, y1), (x2, y2), color=(0, 0, 255), thickness=2, alpha=0.3)
      PUT TEXT(frame_copy, "ZONE", (x1, y1-10), color=(0, 0, 255))
  
  DRAW ABANDONED OBJECTS:
    FOR obj in abandoned_objects_list:
      x1, y1, x2, y2 = obj.bbox
      duration = obj.duration
      RECTANGLE(frame_copy, (x1, y1), (x2, y2), color=(255, 0, 255), thickness=2)
      PUT TEXT(frame_copy, f"Abandoned {duration}s", (x1, y1-10), color=(255, 0, 255))
  
  DRAW HUD (top bar, semi-transparent overlay):
    overlay = frame_copy.copy()
    RECTANGLE(overlay, (0, 0), (300, 60), color=(0, 0, 0), fill=True, alpha=0.7)
    
    hud_lines = [
      f"FPS: {fps:.1f}",
      f"Persons: {person_count}",
      f"Alerts: {len(active_alerts)}",
      f"Time: {datetime.now().strftime('%H:%M:%S')}"
    ]
    
    FOR i, line in enumerate(hud_lines):
      PUT TEXT(overlay, line, (10, 20 + i*12))
    
    BLEND overlay into frame_copy (alpha=0.7)
  
  DRAW ALERT STRIP (bottom, max 3 alerts):
    overlay = frame_copy.copy()
    FOR i, alert in enumerate(active_alerts[:3]):
      y = frame_copy.height - 60 + i*20
      alert_text = f"[{alert.severity}] {alert.type}"
      PUT TEXT(overlay, alert_text, (10, y), color=SEVERITY_COLOR[alert.severity])
    
    BLEND overlay into frame_copy
  
  RETURN frame_copy
```

## 19. LOGGER SETUP

```
Logger initialization:
  root_logger = logging.getLogger()
  root_logger.setLevel(logging.DEBUG)
  
  FILE HANDLER:
    file_handler = RotatingFileHandler(
      "logs/btds.log",
      maxBytes=5_000_000,  5MB
      backupCount=3
    )
    file_handler.setLevel(logging.DEBUG)
    formatter = Formatter("%(asctime)s [%(levelname)-8s] %(name)s: %(message)s")
    file_handler.setFormatter(formatter)
  
  CONSOLE HANDLER:
    console_handler = StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
  
  root_logger.addHandler(file_handler)
  root_logger.addHandler(console_handler)
  
  LOG USAGE:
    logger_engine = logging.getLogger("BTDS.engine")
    logger_api = logging.getLogger("BTDS.api")
    logger_detector = logging.getLogger("BTDS.detector.person")
    
    logger_engine.debug("Detection frame #{frame_count}")
    logger_api.info("System started")
    logger_detector.warning("Low confidence detection")
    logger_email.error("SMTP connection failed")
```

## 20. ERROR HANDLING & RECOVERY

```
Stream reconnection:
  IF stream read fails:
    IF reconnect_attempts > 0:
      LOG warning: "Reconnecting... ({attempts} left)"
      SLEEP reconnect_delay seconds
      TRY:
        vs.restart()  (re-open cap)
        reconnect_attempts -= 1
      EXCEPT:
        reconnect_attempts -= 1 immediately
    ELSE:
      LOG error: "Stream reconnection failed, fallback to DEMO"
      vs.release()
      vs = DemoStream()
      SET demo_mode = True

YOLO model loading:
  TRY:
    model = YOLO("models/yolov8n-pose.pt")
  EXCEPT FileNotFoundError:
    LOG error: "Model not found at path"
    RETURN False (system start fails)
  EXCEPT Exception as e:
    LOG error: f"Model load error: {e}"
    RETURN False

Email SMTP failure:
  TRY:
    server = smtplib.SMTP('smtp.gmail.com', 587)
    server.starttls()
    server.login(sender_email, sender_password)
  EXCEPT smtplib.SMTPAuthenticationError:
    LOG error: "Invalid email credentials"
    RETURN False
  EXCEPT smtplib.SMTPException as e:
    LOG error: f"SMTP error: {e}"
    RETURN False
  EXCEPT Exception as e:
    LOG error: f"Unexpected email error: {e}"
    RETURN False

Frame encoding:
  TRY:
    success, buffer = cv2.imencode('.jpg', frame)
    IF NOT success:
      LOG warning: "Frame encoding failed"
      RETURN None
  EXCEPT Exception as e:
    LOG error: f"Encoding exception: {e}"
    RETURN None
```

## 21. PERFORMANCE & RESOURCE MANAGEMENT

```
Frame skipping adaptive algorithm:
  DEFAULT skip_interval = 3
  
  IF current_fps < 15:
    skip_interval = 6  (run detection every 6 frames ~5 FPS detection)
  ELSE IF current_fps < 25:
    skip_interval = 4  (run detection every 4 frames ~7.5 FPS detection)
  ELSE:
    skip_interval = 3  (run detection every 3 frames ~10 FPS detection)
  
  RATIONALE: Maintain video FPS by skipping detection frames under low-FPS conditions

Thread management:
  stream reader: daemon thread (killed on main exit)
  detection engine: daemon thread (killed on main exit)
  email sender: daemon thread (background, non-blocking)
  browser opener: daemon thread (killed on main exit)
  
  All daemon threads have TARGET=function, daemon=True

Memory management:
  alert_history: max 200 rolling (pop oldest when > 200)
  frame_times buffer: max 30 frames for FPS calculation
  person_history: garbage collect after 5s inactivity
  object_history: garbage collect after 30s inactivity
  
Resource cleanup on stop:
  vs.release()  closes video capture
  vs.stop()  stops frame reader thread
  model.to('cpu')  unload from GPU if used
  gc.collect()  force garbage collection
```

## 22. THREAD-SAFE OPERATIONS

```
All SystemState mutations via lock:
  SET is_running:
    WITH lock: is_running = value
  SET current_frame:
    WITH lock: current_frame = frame
  ADD alert:
    WITH lock: alert_history.append(alert)
  GET frame:
    WITH lock: RETURN frame.copy()
  GET alerts:
    WITH lock: RETURN alert_history[-limit:] reversed

AlertManager mutations:
  trigger():
    WITH lock: alerts[key] = value
  get_active_alerts():
    WITH lock: remove expired, RETURN list
  count_active():
    WITH lock: count non-expired

VideoStream frame read:
  _update_thread:
    WITH lock: self.frame = new_frame
  read():
    WITH lock: RETURN frame.copy()
```

---

END BLUEPRINT
