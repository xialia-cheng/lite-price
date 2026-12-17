import json
import logging
import smtplib
import ssl
from email.message import EmailMessage
from html import escape
from uuid import uuid4

import httpx

from app.core.config import settings as cfg

logger = logging.getLogger(__name__)


def _otp_html(title, badge_text, intro, code, scene_label):
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin: 0; background-color: #f5f7fa; color: #111827;
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'PingFang SC', 'Microsoft YaHei', sans-serif;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#f5f7fa">
<tr><td align="center" style="padding: 24px 8px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#ffffff"
      style="max-width: 480px; border: 1px solid #E5E7EB; border-top: 4px solid #2563EB; border-radius: 14px;">
    <tr><td align="left" style="padding: 22px 18px;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
        <tr>
          <td width="28" height="28" align="center" bgcolor="#2563EB"
              style="border-radius: 8px; color: #ffffff; font-size: 16px; font-weight: 700; line-height: 28px;">简</td>
          <td style="padding-left: 8px; font-size: 14px; font-weight: 700;">简比价 · LitePrice</td>
          <td align="right">
            <span style="display: inline-block; background-color: #EFF6FF; color: #1D4ED8; border-radius: 20px;
                padding: 4px 10px; font-size: 12px; font-weight: 600; white-space: nowrap;">{escape(badge_text)}</span>
          </td>
        </tr>
      </table>
      <h1 style="margin: 24px 0 8px; font-size: 20px; font-weight: 700; line-height: 1.4;">{escape(title)}</h1>
      <p style="margin: 0 0 18px; color: #374151; font-size: 14px; line-height: 1.6;">{escape(intro)}</p>
      <div style="background-color: #EFF6FF; border: 1px solid #BFDBFE; border-radius: 12px;
          padding: 18px 16px; text-align: center;">
        <div style="font-size: 12px; color: #3B82F6; font-weight: 600;">一次性验证码</div>
        <div style="margin: 8px 0; font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
            font-size: 32px; letter-spacing: 6px; font-weight: 700; line-height: 1.3; color: #1E3A8A;
            white-space: nowrap; user-select: all; -webkit-user-select: all;">{escape(str(code))}</div>
        <div style="font-size: 12px; color: #475569; line-height: 1.6;">10 分钟内有效 · 仅限本次操作使用</div>
      </div>
      <div style="margin: 18px 0; padding: 10px 12px; background-color: #F8FAFC; border-left: 3px solid #2563EB;
          font-size: 13px; color: #475569; line-height: 1.7;">
        请勿泄露或转发验证码。<span style="display: inline-block;">如非本人操作，请忽略此邮件。</span>
      </div>
      <div style="border-top: 1px solid #E5E7EB; padding-top: 14px; color: #6B7280; font-size: 12px; line-height: 1.8;">
        操作类型：{escape(scene_label)}<br>
        简比价安全中心 · <span style="display: inline-block;">系统自动发送，请勿直接回复</span>
      </div>
    </td></tr>
  </table>
</td></tr>
</table>
</body></html>"""


class MailSender:
    def send(self, email, code):
        self._send_otp(email, code, "密码重置", "请输入验证码，重置账号密码。")

    def send_register_code(self, email, code):
        self._send_otp(email, code, "注册", "请输入验证码，完成账号注册。")

    def _send_otp(self, email, code, scene, intro):
        title = f"{scene}验证码"
        body = (
            f"您的简比价{title}：\n\n{code}\n\n"
            "该验证码 10 分钟内有效，请勿转发给他人。如非本人操作，请忽略此邮件。"
        )
        self.deliver(
            email,
            f"简比价 · {title}",
            body,
            html_body=_otp_html(title, "安全验证", intro, code, scene),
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
                # Resend forwards custom email headers from the JSON body, not
                # the HTTP transport. Each message needs its own thread ID.
                payload = {
                    "headers": {"X-Entity-Ref-ID": str(uuid4())},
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
            failure = {
                "event": "mail_failed",
                "error": type(exc).__name__,
                "provider": cfg.mail_provider,
            }
            if isinstance(exc, httpx.HTTPStatusError):
                failure["status"] = exc.response.status_code
            elif isinstance(exc, smtplib.SMTPResponseException):
                if type(exc.smtp_code) is int:
                    failure["smtp_code"] = exc.smtp_code
            elif isinstance(exc, smtplib.SMTPRecipientsRefused):
                # One recipient per message. Never serialize addresses or replies.
                reply = exc.recipients.get(email)
                if isinstance(reply, tuple) and reply and type(reply[0]) is int:
                    failure["smtp_code"] = reply[0]
            logger.error(json.dumps(failure))
