#!/usr/bin/env python3
import smtplib
from email.mime.text import MIMEText
from datetime import datetime
import sys
import os
from dotenv import load_dotenv

def send_email_alert(failed_scripts):
    load_dotenv("/home/ec2-user/Monday_data/.env")

    SMTP_SERVER = "smtp.gmail.com"
    SMTP_PORT   = 587
    USERNAME    = os.getenv("EMAIL_USER")
    PASSWORD    = os.getenv("EMAIL_PASS")
    TO_EMAIL    = os.getenv("EMAIL_TO")

    SUBJECT = f"🚨 Cron Job Failure Alert"

    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    body = (
        f"Your cron job failed.\n\n"
        f"❌ Failed Scripts: {failed_scripts}\n"
        f"🕒 Time (UTC): {now}\n"
    )

    msg = MIMEText(body)
    msg["Subject"] = SUBJECT
    msg["From"] = USERNAME
    msg["To"] = TO_EMAIL

    try:
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        server.login(USERNAME, PASSWORD)
        server.send_message(msg)
        server.quit()
        print("Alert email sent.")
    except Exception as e:
        print("Failed to send email:", str(e))


if __name__ == "__main__":
    failed = sys.argv[1] if len(sys.argv) > 1 else "Unknown Script"
    send_email_alert(failed)
