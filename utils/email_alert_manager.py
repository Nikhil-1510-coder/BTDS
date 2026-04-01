"""
utils/email_alert_manager.py
Reliable email alert sender with cooldown, screenshot attachment,
and live credential reload from environment variables.
"""

import logging
import os
import smtplib
import threading
import time
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, Optional

import cv2
import numpy as np

logger = logging.getLogger("BTDS.email")


class EmailAlertManager:
    """Thread-safe email alert sender."""

    def __init__(
        self,
        risk_threshold: float = 0.6,
        cooldown_minutes: int = 5,
        high_risk_threshold: float = 0.8,
    ):
        self.risk_threshold = risk_threshold
        self.cooldown_minutes = cooldown_minutes
        self.high_risk_threshold = high_risk_threshold

        self._lock = threading.Lock()
        self._last_sent: Dict[str, float] = {}
        self._load_credentials()

    @property
    def enabled(self) -> bool:
        return bool(self._sender and self._password and self._recipients)

    def reload_from_env(self):
        """Re-read credentials from env vars."""
        self._load_credentials()
        logger.info("Email credentials reloaded from environment.")

    def send_alert_email(
        self,
        message: str,
        risk_score: float,
        threat_type: str,
        frame: Optional[np.ndarray] = None,
        details: Optional[Dict[str, Any]] = None,
        force_send: bool = False,
    ) -> bool:
        """Queue an alert email in the background."""
        if not self.enabled:
            logger.debug("Email not configured; skipping.")
            return False

        if risk_score < self.risk_threshold and not force_send:
            return False

        if not force_send and not self._cooldown_ok(threat_type):
            return False

        thread = threading.Thread(
            target=self._send,
            args=(message, risk_score, threat_type, frame, details or {}),
            daemon=True,
        )
        thread.start()
        return True

    def send_test_email(
        self,
        message: str,
        risk_score: float,
        threat_type: str,
        frame: Optional[np.ndarray] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Send a test email synchronously so callers receive an accurate result."""
        if not self.enabled:
            logger.debug("Email not configured; skipping test email.")
            return False

        return self._send(message, risk_score, threat_type, frame, details or {})

    def _load_credentials(self):
        self._sender = os.getenv("SENDER_EMAIL", "").strip()
        raw_password = os.getenv("SENDER_PASSWORD", "").strip()
        # Gmail app passwords are often shown in 4-character groups; normalize them.
        self._password = raw_password.replace(" ", "")
        raw_recipients = os.getenv("RECIPIENT_EMAILS", "").strip()
        self._recipients = [r.strip() for r in raw_recipients.split(",") if r.strip()]

    def _cooldown_ok(self, threat_type: str) -> bool:
        with self._lock:
            last = self._last_sent.get(threat_type, 0)
            if time.time() - last < self.cooldown_minutes * 60:
                logger.debug(f"Cooldown active for {threat_type}; skipping email.")
                return False
            self._last_sent[threat_type] = time.time()
            return True

    def _send(self, message, risk_score, threat_type, frame, details) -> bool:
        try:
            msg = MIMEMultipart("related")
            msg["Subject"] = f"[BTDS] {threat_type} - Risk {int(risk_score * 100)}%"
            msg["From"] = self._sender
            msg["To"] = ", ".join(self._recipients)

            severity_color = (
                "#f85149" if risk_score >= 0.85 else "#e3b341" if risk_score >= 0.65 else "#8b5cf6"
            )
            detail_rows = "".join(
                f"<tr><td style='padding:4px 8px;color:#8b949e'>{k}</td>"
                f"<td style='padding:4px 8px'>{v}</td></tr>"
                for k, v in details.items()
            )
            has_screenshot = frame is not None and risk_score >= self.high_risk_threshold
            screenshot_block = (
                "<p style='margin-top:16px'><strong>Screenshot:</strong></p>"
                "<img src='cid:screenshot' style='max-width:100%;border-radius:4px'>"
            ) if has_screenshot else ""

            html = f"""
            <div style="font-family:'Segoe UI',Arial,sans-serif;max-width:600px;
                        background:#0d1117;color:#c9d1d9;padding:24px;border-radius:8px">
              <div style="border-left:4px solid {severity_color};padding-left:16px;margin-bottom:20px">
                <h2 style="margin:0;color:{severity_color}">{threat_type}</h2>
                <p style="margin:4px 0 0;font-size:13px;color:#8b949e">
                  Risk score: <strong style="color:{severity_color}">{int(risk_score * 100)}%</strong>
                  &nbsp;|&nbsp; {time.strftime('%Y-%m-%d %H:%M:%S')}
                </p>
              </div>
              <p style="margin:0 0 16px">{message}</p>
              <table style="border-collapse:collapse;width:100%;background:#161b22;
                            border-radius:4px;font-size:13px">
                {detail_rows}
              </table>
              {screenshot_block}
              <hr style="border:none;border-top:1px solid #30363d;margin:20px 0">
              <p style="font-size:11px;color:#484f58;margin:0">
                Behavioral Threat Detection System | automated alert
              </p>
            </div>
            """

            alt = MIMEMultipart("alternative")
            alt.attach(MIMEText(f"[BTDS] {threat_type}: {message}", "plain"))
            alt.attach(MIMEText(html, "html"))
            msg.attach(alt)

            if has_screenshot:
                ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
                if ok:
                    img_part = MIMEImage(buf.tobytes(), _subtype="jpeg")
                    img_part.add_header("Content-ID", "<screenshot>")
                    img_part.add_header("Content-Disposition", "inline", filename="alert.jpg")
                    msg.attach(img_part)

            with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.login(self._sender, self._password)
                server.sendmail(self._sender, self._recipients, msg.as_string())

            logger.info(f"Alert email sent: {threat_type} (risk={risk_score:.0%})")
            return True

        except smtplib.SMTPAuthenticationError:
            logger.error("Email auth failed; check SENDER_EMAIL / SENDER_PASSWORD in .env")
        except smtplib.SMTPException as exc:
            logger.error(f"SMTP error: {exc}")
        except Exception as exc:
            logger.error(f"Unexpected email error: {exc}", exc_info=True)
        return False
