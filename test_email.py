"""
test_email.py
Standalone email diagnostic tool.
Run: python test_email.py
"""

import os
import sys
import smtplib
import argparse
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from dotenv import load_dotenv

load_dotenv()

if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

CYAN  = "\033[0;36m"
GREEN = "\033[0;32m"
YELLOW= "\033[1;33m"
RED   = "\033[0;31m"
NC    = "\033[0m"

def main():
    parser = argparse.ArgumentParser(description="BTDS Email Test")
    parser.add_argument("--message", default="Test alert from BTDS verify_setup.", help="Custom message")
    args = parser.parse_args()

    print(f"\n{CYAN}  BTDS Email Diagnostic{NC}\n")

    sender   = os.getenv("SENDER_EMAIL", "").strip()
    password = os.getenv("SENDER_PASSWORD", "").strip().replace(" ", "")
    raw_rec  = os.getenv("RECIPIENT_EMAILS", "").strip()
    recipients = [r.strip() for r in raw_rec.split(",") if r.strip()]

    # ── Validate config ───────────────────────────────────────
    issues = []
    if not sender or "your-email" in sender:
        issues.append("SENDER_EMAIL not set in .env")
    if not password or "xxxx" in password:
        issues.append("SENDER_PASSWORD not set in .env")
    if not recipients:
        issues.append("RECIPIENT_EMAILS not set in .env")

    if issues:
        for i in issues:
            print(f"  {RED}[✗]{NC} {i}")
        print(f"\n  Edit your .env file and try again.\n")
        sys.exit(1)

    print(f"  From:  {sender}")
    print(f"  To:    {', '.join(recipients)}")
    print(f"  Msg:   {args.message}\n")
    print(f"  Connecting to smtp.gmail.com:587 …")

    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as server:
            server.ehlo()
            print(f"  {GREEN}[✓]{NC} Connected")
            server.starttls()
            print(f"  {GREEN}[✓]{NC} TLS established")
            server.login(sender, password)
            print(f"  {GREEN}[✓]{NC} Authenticated")

            msg = MIMEMultipart("alternative")
            msg["Subject"] = "[BTDS] Test Email"
            msg["From"]    = sender
            msg["To"]      = ", ".join(recipients)
            msg.attach(MIMEText(args.message, "plain"))
            msg.attach(MIMEText(
                f"<div style='font-family:Arial;padding:20px'>"
                f"<h2 style='color:#0097a7'>BTDS Test Email</h2>"
                f"<p>{args.message}</p>"
                f"<p style='color:#888;font-size:12px'>If you received this, email alerts are working correctly.</p>"
                f"</div>",
                "html"
            ))

            server.sendmail(sender, recipients, msg.as_string())
            print(f"  {GREEN}[✓]{NC} Email sent!\n")
            print(f"  {GREEN}Check your inbox — email alerts are working.{NC}\n")

    except smtplib.SMTPAuthenticationError:
        print(f"\n  {RED}[✗] Authentication failed{NC}")
        print("      → Check that 2-Factor Auth is enabled on your Google account")
        print("      → Use an App Password (not your real Gmail password)")
        print("      → Generate one at: https://myaccount.google.com/apppasswords\n")
        sys.exit(1)
    except smtplib.SMTPConnectError:
        print(f"\n  {RED}[✗] Cannot connect to Gmail SMTP{NC}")
        print("      → Check your internet connection")
        print("      → Ensure firewall allows outbound port 587\n")
        sys.exit(1)
    except Exception as exc:
        print(f"\n  {RED}[✗] Error: {exc}{NC}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
