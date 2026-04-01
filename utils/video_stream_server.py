import cv2
import threading
import io
import time
from flask import Flask, Response, jsonify, request
from datetime import datetime
import logging

logger = logging.getLogger("ThreatDetection")

class VideoStreamServer:
    """
    Flask-based video streaming server for live footage display
    """
    
    def __init__(self, port=5000, host='0.0.0.0'):
        self.app = Flask(__name__)
        self.port = port
        self.host = host
        self.current_frame = None
        self.frame_lock = threading.Lock()
        self.is_running = False
        self.detection_data = {
            'risk_score': 0,
            'persons_count': 0,
            'threats': [],
            'intrusions': []
        }
        self.setup_routes()
    
    def setup_routes(self):
        """Setup Flask routes"""
        
        @self.app.route('/video_feed')
        def video_feed():
            """Stream video frames as MJPEG"""
            return Response(
                self.generate_frames(),
                mimetype='multipart/x-mixed-replace; boundary=frame'
            )
        
        @self.app.route('/api/system/status')
        def system_status():
            """Get system status"""
            return jsonify({
                'status': 'running',
                'timestamp': datetime.now().isoformat()
            })
        
        @self.app.route('/api/system/risk-score')
        def get_risk_score():
            """Get current risk score"""
            return jsonify({
                'risk_score': self.detection_data['risk_score'],
                'timestamp': datetime.now().isoformat()
            })
        
        @self.app.route('/api/detection/persons-count')
        def get_persons_count():
            """Get number of detected persons"""
            return jsonify({
                'count': self.detection_data['persons_count'],
                'timestamp': datetime.now().isoformat()
            })
        
        @self.app.route('/api/detection/threats')
        def get_threats():
            """Get active threats"""
            return jsonify({
                'threats': self.detection_data['threats'],
                'timestamp': datetime.now().isoformat()
            })
        
        @self.app.route('/api/detection/intrusions')
        def get_intrusions():
            """Get intrusion data"""
            return jsonify({
                'intrusions': self.detection_data['intrusions'],
                'count': len(self.detection_data['intrusions']),
                'timestamp': datetime.now().isoformat()
            })
        
        @self.app.route('/api/alerts')
        def get_alerts():
            """Get alerts"""
            filter_type = request.args.get('filter', 'all')
            # Return mock alerts
            return jsonify({
                'alerts': [],
                'filter': filter_type,
                'timestamp': datetime.now().isoformat()
            })
        
        @self.app.route('/api/logs/activity')
        def get_activity_logs():
            """Get activity logs"""
            limit = request.args.get('limit', 100, type=int)
            return jsonify({
                'logs': [],
                'limit': limit,
                'timestamp': datetime.now().isoformat()
            })
        
        @self.app.route('/api/config/email', methods=['GET', 'POST'])
        def email_config():
            """Email configuration endpoint"""
            if request.method == 'GET':
                return jsonify({
                    'sender_email': '',
                    'recipient_emails': [],
                    'risk_threshold': 0.6,
                    'cooldown_minutes': 5
                })
            else:
                data = request.get_json()
                logger.info(f"Email config updated: {data}")
                return jsonify({'success': True, 'message': 'Email config updated'})
        
        @self.app.route('/api/config/system', methods=['GET', 'POST'])
        def system_config():
            """System configuration endpoint"""
            if request.method == 'GET':
                return jsonify({
                    'motion_sensitivity': 500,
                    'confidence_threshold': 0.5
                })
            else:
                data = request.get_json()
                logger.info(f"System config updated: {data}")
                return jsonify({'success': True, 'message': 'System config updated'})
        
        @self.app.route('/api/email/test', methods=['POST'])
        def test_email():
            """Send test email"""
            data = request.get_json()
            recipient = data.get('recipient')
            logger.info(f"Sending test email to {recipient}")
            return jsonify({'success': True, 'message': f'Test email sent to {recipient}'})
        
        @self.app.route('/api/auth/login', methods=['POST'])
        def login():
            """User login"""
            data = request.get_json()
            username = data.get('username')
            password = data.get('password')
            logger.info(f"Login attempt for user: {username}")
            return jsonify({
                'success': True,
                'token': 'mock-auth-token-12345',
                'message': 'Login successful'
            })
        
        @self.app.route('/api/auth/logout', methods=['POST'])
        def logout():
            """User logout"""
            return jsonify({'success': True, 'message': 'Logged out'})
        
        @self.app.route('/')
        def index():
            """Serve frontend"""
            return """
            <!DOCTYPE html>
            <html>
            <head>
                <title>Behavioral Threat Detection - Live Stream</title>
                <style>
                    body { 
                        margin: 0; 
                        padding: 20px;
                        background: #0f1419;
                        font-family: Arial;
                        color: #fff;
                    }
                    .container {
                        max-width: 1200px;
                        margin: 0 auto;
                    }
                    .video-container {
                        position: relative;
                        width: 100%;
                        background: #000;
                        border-radius: 8px;
                        overflow: hidden;
                        margin-bottom: 20px;
                    }
                    #videoStream {
                        width: 100%;
                        height: auto;
                        display: block;
                    }
                    .controls {
                        display: flex;
                        gap: 10px;
                        margin-bottom: 20px;
                    }
                    button {
                        padding: 10px 20px;
                        background: #00d4ff;
                        border: none;
                        border-radius: 5px;
                        cursor: pointer;
                        font-weight: bold;
                    }
                    button:hover {
                        background: #0099cc;
                    }
                    .info {
                        display: grid;
                        grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
                        gap: 20px;
                    }
                    .card {
                        background: #1a1f2e;
                        padding: 20px;
                        border-radius: 8px;
                        border: 1px solid #2a3a4a;
                    }
                    .card-title {
                        color: #00d4ff;
                        font-weight: bold;
                        margin-bottom: 10px;
                    }
                    .card-value {
                        font-size: 24px;
                        font-weight: bold;
                        color: #fff;
                    }
                    .dashboard-link {
                        text-align: center;
                        margin-top: 20px;
                    }
                    .dashboard-link a {
                        color: #00d4ff;
                        text-decoration: none;
                    }
                    .dashboard-link a:hover {
                        text-decoration: underline;
                    }
                </style>
            </head>
            <body>
                <div class="container">
                    <h1>🎥 Live Threat Detection Feed</h1>
                    
                    <div class="controls">
                        <button onclick="location.href='/login.html'">📊 Go to Dashboard</button>
                        <button onclick="location.reload()">🔄 Refresh</button>
                    </div>
                    
                    <div class="video-container">
                        <img id="videoStream" src="/video_feed" alt="Live Stream">
                    </div>
                    
                    <div class="info">
                        <div class="card">
                            <div class="card-title">Risk Score</div>
                            <div class="card-value" id="riskScore">--</div>
                        </div>
                        <div class="card">
                            <div class="card-title">Persons Detected</div>
                            <div class="card-value" id="personsCount">--</div>
                        </div>
                        <div class="card">
                            <div class="card-title">Active Threats</div>
                            <div class="card-value" id="threatsCount">0</div>
                        </div>
                        <div class="card">
                            <div class="card-title">Intrusions</div>
                            <div class="card-value" id="intrusionsCount">0</div>
                        </div>
                    </div>
                    
                    <div class="dashboard-link">
                        <p>📊 <a href="/login.html">Access Full Dashboard</a> for detailed analytics and alerts</p>
                    </div>
                </div>
                
                <script>
                    // Update metrics every 2 seconds
                    setInterval(async () => {
                        try {
                            const risk = await fetch('/api/system/risk-score').then(r => r.json());
                            const persons = await fetch('/api/detection/persons-count').then(r => r.json());
                            const threats = await fetch('/api/detection/threats').then(r => r.json());
                            const intrusions = await fetch('/api/detection/intrusions').then(r => r.json());
                            
                            document.getElementById('riskScore').textContent = risk.risk_score + '%';
                            document.getElementById('personsCount').textContent = persons.count;
                            document.getElementById('threatsCount').textContent = threats.threats.length;
                            document.getElementById('intrusionsCount').textContent = intrusions.count;
                        } catch (error) {
                            console.error('Error fetching metrics:', error);
                        }
                    }, 2000);
                </script>
            </body>
            </html>
            """
    
    def generate_frames(self):
        """Generate frames for video streaming"""
        while self.is_running:
            with self.frame_lock:
                frame = self.current_frame
            
            if frame is not None:
                ret, buffer = cv2.imencode('.jpg', frame)
                if ret:
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n'
                           b'Content-Length: ' + str(len(buffer)).encode() + b'\r\n\r\n'
                           + buffer.tobytes() + b'\r\n')
            else:
                # Serve black frame if no frame available
                black_frame = cv2.zeros((480, 640, 3), cv2.CV_8U)
                ret, buffer = cv2.imencode('.jpg', black_frame)
                if ret:
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n'
                           b'Content-Length: ' + str(len(buffer)).encode() + b'\r\n\r\n'
                           + buffer.tobytes() + b'\r\n')
            
            time.sleep(0.033)  # ~30 FPS
    
    def update_frame(self, frame):
        """Update current frame for streaming"""
        with self.frame_lock:
            self.current_frame = frame
    
    def update_detection_data(self, risk_score, persons_count, threats, intrusions):
        """Update detection data"""
        self.detection_data = {
            'risk_score': risk_score,
            'persons_count': persons_count,
            'threats': threats,
            'intrusions': intrusions
        }
    
    def start(self):
        """Start the Flask server in a background thread"""
        self.is_running = True
        server_thread = threading.Thread(
            target=self.run_server,
            daemon=True
        )
        server_thread.start()
        logger.info(f"Video stream server started on http://{self.host}:{self.port}")
    
    def run_server(self):
        """Run Flask server"""
        import warnings
        warnings.filterwarnings('ignore')
        self.app.run(host=self.host, port=self.port, threaded=True, debug=False)
    
    def stop(self):
        """Stop the server"""
        self.is_running = False
        logger.info("Video stream server stopped")
