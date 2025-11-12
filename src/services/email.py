from datetime import datetime, timedelta
import os
from typing import List
import logging
from fastapi_mail import FastMail, MessageSchema, ConnectionConfig
from src.env import settings
from jinja2 import Template

logger = logging.getLogger("uvicorn.error")

conf = ConnectionConfig(
    MAIL_USERNAME=settings.MAIL_USERNAME,
    MAIL_PASSWORD=settings.MAIL_PASSWORD,
    MAIL_FROM=settings.MAIL_FROM,
    MAIL_FROM_NAME=settings.MAIL_FROM_NAME,
    MAIL_PORT=587,
    MAIL_SERVER="smtp.gmail.com",
    MAIL_STARTTLS=True,
    MAIL_SSL_TLS=False,
    USE_CREDENTIALS=True
)


LAB_INVITE_TEMPLATE = Template("""
<!DOCTYPE html>
<html>
<head>
    <style>
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; }
        .container { max-width: 600px; margin: 0 auto; padding: 20px; }
        .header { background-color: #4f46e5; padding: 20px; color: white; text-align: center; }
        .content { padding: 20px; background-color: #f9fafb; }
        .token-requirement { 
            background-color: #e5e7eb; 
            padding: 15px; 
            border-radius: 5px;
            margin: 15px 0;
        }
        .footer { margin-top: 20px; font-size: 12px; color: #6b7280; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Lab Invitation</h1>
        </div>
        <div class="content">
            <p>Hello,</p>
            <p>{{ inviter_name }} has invited you to join their lab <strong>{{ lab_name }}</strong> on ByteMasks Labs!</p>
            <p>As a Lab Scientist, you'll collaborate on projects with shared resources.</p>
            
            <div class="token-requirement">
                <h3>Token Requirement</h3>
                <p>To join this lab, you'll need to contribute at least <strong>{{ min_tokens }} tokens</strong> from your account.</p>
                <p>Your tokens will be pooled with other members to power collaborative experiments.</p>
            </div>
            
            <p>Please log in to your ByteMasks account to view and accept this invitation.</p>
        </div>
        <div class="footer">
            <p>ByteMasks Labs - Collaborative AI Platform</p>
        </div>
    </div>
</body>
</html>
""")

async def send_lab_invites(
    emails: List[str],
    lab_name: str,
    inviter_name: str,
    min_tokens: int
):
    """Send lab invitation notification emails (without acceptance link)"""
    if not emails:
        return

    message = MessageSchema(
        subject="You're invited to join a Lab on ByteMasks Safe!",
        recipients=[],
        bcc=emails,
        body=LAB_INVITE_TEMPLATE.render(
            lab_name=lab_name,
            inviter_name=inviter_name,
            min_tokens=min_tokens
        ),
        subtype="html"
    )

    try:
        fm = FastMail(conf)
        await fm.send_message(message)
        logger.info(f"Sent lab invitations to {len(emails)} recipients")
    except Exception as e:
        logger.error(f"Failed to send lab invites: {str(e)}")
        raise