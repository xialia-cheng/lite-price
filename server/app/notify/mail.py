import json
import logging
import smtplib
import ssl
from email.message import EmailMessage

import httpx

from app.core.config import settings as cfg

logger = logging.getLogger(__name__)


class MailSender:
    def send(self, email, code):
        body = f"简比价重置验证码 {code}，10 分钟内有效。请勿转发。"
        self.deliver(email, "简比价验证码", body)

    def alert(self, email, body):
        self.deliver(email, "简比价采集告警", body)

    def deliver(self, email, subject, body):
        try:
            if cfg.mail_provider == "console":
                logger.warning(
                    json.dumps({"development_mail": body}, ensure_ascii=False)
                )
            elif cfg.mail_provider == "resend":
                httpx.post(
                    "https://api.resend.com/emails",
                    headers={
                        "Authorization": "Bearer "
                        + cfg.mail_api_key.get_secret_value(),
                        "User-Agent": "LitePrice/1.0",
                    },
                    json={
                        "from": cfg.mail_from,
                        "to": [email],
                        "subject": subject,
                        "text": body,
                    },
                    timeout=10,
                ).raise_for_status()
            else:
                msg = EmailMessage()
                msg["From"] = cfg.mail_from
                msg["To"] = email
                msg["Subject"] = subject
                msg.set_content(body)
                with smtplib.SMTP_SSL(
                    cfg.smtp_host, 465, context=ssl.create_default_context(), timeout=10
                ) as smtp:
                    smtp.login(cfg.smtp_user, cfg.smtp_password.get_secret_value())
                    smtp.send_message(msg)
        except Exception as exc:  # noqa: BLE001 - boundary must not leak exception details
            logger.error(
                json.dumps(dict(event="mail_failed", error=type(exc).__name__))
            )
