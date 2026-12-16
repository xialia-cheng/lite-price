import json
import logging
import smtplib
import ssl
from email.message import EmailMessage
from html import escape

import httpx

from app.core.config import settings as cfg

logger = logging.getLogger(__name__)


def _reset_html(code):
    safe_code = escape(str(code))
    return (
        '<!DOCTYPE html><html lang="zh-CN"><head>'
        '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">'
        "</head>"
        '<body style="margin: 0; padding: 0; background-color: #f5f7fa; '
        "color: #111827; font-family: -apple-system, BlinkMacSystemFont, "
        "'Segoe UI', Roboto, 'PingFang SC', 'Microsoft YaHei', sans-serif;\">"
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'bgcolor="#f5f7fa" style="background-color: #f5f7fa; padding: 24px 12px;">'
        '<tr><td align="center">'
        '<div style="max-width: 480px; margin: 0 auto; background: #ffffff; '
        "border: 1px solid #e5e7eb; border-radius: 14px; padding: 28px; "
        'color: #111827; text-align: left; box-sizing: border-box;">'
        '<div style="font-size: 13px; font-weight: 600; color: #6b7280; '
        'margin-bottom: 6px;">简比价 · LitePrice</div>'
        '<div style="font-size: 20px; font-weight: 700; color: #111827; '
        'margin-bottom: 16px;">密码重置验证码</div>'
        '<p style="margin: 0 0 18px; font-size: 14px; line-height: 1.6; '
        'color: #374151;">您正在重置简比价账号密码，请输入以下验证码完成验证：</p>'
        '<div style="font-size: 28px; font-weight: 700; letter-spacing: 6px; '
        "font-family: ui-monospace, SFMono-Regular, Menlo, monospace; "
        "color: #111827; background: #f3f4f6; border: 1px solid #d1d5db; "
        "border-radius: 10px; padding: 14px 20px; text-align: center; "
        f'user-select: all; -webkit-user-select: all;">{safe_code}</div>'
        '<p style="margin: 18px 0 0; color: #6b7280; font-size: 13px; '
        'line-height: 1.6;">该验证码 10 分钟内有效，请勿转发给他人。如非本人操作，请忽略此邮件。</p>'
        "</div></td></tr></table></body></html>"
    )


class MailSender:
    def send(self, email, code):
        body = (
            f"您的简比价密码重置验证码：\n\n{code}\n\n"
            "该验证码 10 分钟内有效，请勿转发给他人。如非本人操作，请忽略此邮件。"
        )
        self.deliver(
            email,
            "简比价 · 密码重置验证码",
            body,
            html_body=_reset_html(code),
        )

    def alert(self, email, body):
        self.deliver(email, "简比价采集告警", body)

    def deliver(self, email, subject, body, html_body=None):
        try:
            if cfg.mail_provider == "console":
                logger.warning(
                    json.dumps({"development_mail": body}, ensure_ascii=False)
                )
            elif cfg.mail_provider == "resend":
                payload = {
                    "from": cfg.mail_from,
                    "to": [email],
                    "subject": subject,
                    "text": body,
                }
                if html_body:
                    payload["html"] = html_body
                httpx.post(
                    "https://api.resend.com/emails",
                    headers={
                        "Authorization": "Bearer "
                        + cfg.mail_api_key.get_secret_value(),
                        "User-Agent": "LitePrice/1.0",
                    },
                    json=payload,
                    timeout=10,
                ).raise_for_status()
            else:
                msg = EmailMessage()
                msg["From"] = cfg.mail_from
                msg["To"] = email
                msg["Subject"] = subject
                msg.set_content(body)
                if html_body:
                    msg.add_alternative(html_body, subtype="html")
                with smtplib.SMTP_SSL(
                    cfg.smtp_host, 465, context=ssl.create_default_context(), timeout=10
                ) as smtp:
                    smtp.login(cfg.smtp_user, cfg.smtp_password.get_secret_value())
                    smtp.send_message(msg)
        except Exception as exc:  # noqa: BLE001 - boundary must not leak exception details
            logger.error(
                json.dumps({"event": "mail_failed", "error": type(exc).__name__})
            )
