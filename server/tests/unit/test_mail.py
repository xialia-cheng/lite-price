import json
import logging
import smtplib
from unittest.mock import ANY
from uuid import UUID

import httpx
import pytest
from pydantic import SecretStr

from app.notify import mail
from app.notify.mail import MailSender


def _mock_resend(monkeypatch):
    monkeypatch.setattr(mail.cfg, "mail_provider", "resend")
    monkeypatch.setattr(mail.cfg, "mail_api_key", SecretStr("test-resend-key"))
    monkeypatch.setattr(mail.cfg, "mail_from", "noreply@example.org")

    calls = []

    def fake_post(url, *, headers=None, json=None, timeout=None):
        calls.append(
            {
                "url": url,
                "headers": headers,
                "json": json,
                "timeout": timeout,
            }
        )
        return httpx.Response(200, request=httpx.Request("POST", url))

    monkeypatch.setattr(mail.httpx, "post", fake_post)
    return calls


def _mock_smtp(monkeypatch):
    monkeypatch.setattr(mail.cfg, "mail_provider", "smtp")
    monkeypatch.setattr(mail.cfg, "smtp_host", "smtp.example.org")
    monkeypatch.setattr(mail.cfg, "smtp_user", "bot@example.org")
    monkeypatch.setattr(mail.cfg, "smtp_password", SecretStr("smtp-secret"))
    monkeypatch.setattr(mail.cfg, "mail_from", "noreply@example.org")

    sent = []

    class FakeSMTPSSL:
        def __init__(self, host, port, *, context=None, timeout=None):
            self.host = host
            self.port = port
            self.context = context
            self.timeout = timeout
            self.logged_in = None

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def login(self, user, password):
            self.logged_in = (user, password)

        def send_message(self, msg):
            sent.append(
                {
                    "host": self.host,
                    "port": self.port,
                    "timeout": self.timeout,
                    "logged_in": self.logged_in,
                    "msg": msg,
                }
            )

    monkeypatch.setattr(mail.smtplib, "SMTP_SSL", FakeSMTPSSL)
    return sent


def test_resend_sends_custom_user_agent_and_authorization(monkeypatch):
    calls = _mock_resend(monkeypatch)

    MailSender().deliver("user@example.org", "简比价验证码", "测试正文")

    assert len(calls) == 1
    call = calls[0]
    assert call["url"] == "https://api.resend.com/emails"
    assert call["headers"]["Authorization"] == "Bearer test-resend-key"
    assert call["headers"]["User-Agent"] == "LitePrice/1.0"
    assert not call["headers"]["User-Agent"].lower().startswith("python-httpx")
    assert call["json"] == {
        "headers": {"X-Entity-Ref-ID": ANY},
        "from": "noreply@example.org",
        "to": ["user@example.org"],
        "subject": "简比价验证码",
        "text": "测试正文",
    }
    assert call["timeout"] == 10


@pytest.mark.parametrize(
    ("send_otp", "scene"),
    [(MailSender.send, "密码重置"), (MailSender.send_register_code, "注册")],
)
def test_resend_otp_text_and_html(monkeypatch, send_otp, scene):
    calls = _mock_resend(monkeypatch)
    code = "004829"
    send_otp(MailSender(), "user@example.org", code)

    assert len(calls) == 1
    call = calls[0]
    assert call["headers"]["Authorization"] == "Bearer test-resend-key"
    assert call["headers"]["User-Agent"] == "LitePrice/1.0"
    payload = call["json"]
    assert payload["subject"] == f"简比价 · {scene}验证码"
    assert code not in payload["subject"]
    assert payload["text"] == (
        f"您的简比价{scene}验证码：\n\n{code}\n\n"
        "该验证码 10 分钟内有效，请勿转发给他人。如非本人操作，请忽略此邮件。"
    )

    html_body = payload["html"]
    assert html_body.startswith("<!DOCTYPE html>")
    assert "<style" not in html_body.lower()
    assert "<img" not in html_body.lower()
    assert 'role="presentation"' in html_body
    assert 'bgcolor="#f5f7fa"' in html_body
    assert "简比价 · LitePrice" in html_body
    assert "安全验证" in html_body
    assert f"{scene}验证码" in html_body
    assert f"操作类型：{scene}" in html_body
    assert "一次性验证码" in html_body
    assert "10 分钟内有效 · 仅限本次操作使用" in html_body
    assert "请勿泄露或转发" in html_body
    assert "系统自动发送，请勿直接回复" in html_body
    assert "user-select: all" in html_body
    assert html_body.count(code) == 1
    assert f">{code}</div>" in html_body


def test_otp_html_escapes_all_fields():
    html_body = mail._otp_html(
        "<title>", "<badge>", "<intro>", '<123&"456">', "<scene>"
    )
    for field in ("title", "badge", "intro", "scene"):
        assert f"&lt;{field}&gt;" in html_body
    assert "&lt;123&amp;&quot;456&quot;&gt;" in html_body
    assert '<123&"456">' not in html_body


@pytest.mark.parametrize(
    ("send_otp", "scene"),
    [(MailSender.send, "密码重置"), (MailSender.send_register_code, "注册")],
)
def test_send_via_smtp_builds_multipart_alternative(monkeypatch, send_otp, scene):
    sent = _mock_smtp(monkeypatch)

    send_otp(MailSender(), "user@example.org", "905124")

    assert len(sent) == 1
    record = sent[0]
    assert record["host"] == "smtp.example.org"
    assert record["port"] == 465
    assert record["timeout"] == 10
    assert record["logged_in"] == ("bot@example.org", "smtp-secret")
    msg = record["msg"]
    assert msg["From"] == "noreply@example.org"
    assert msg["To"] == "user@example.org"
    assert msg["Subject"] == f"简比价 · {scene}验证码"
    assert msg.is_multipart()
    assert msg.get_content_type() == "multipart/alternative"
    parts = msg.get_payload()
    assert len(parts) == 2
    assert parts[0].get_content_type() == "text/plain"
    assert "\n\n905124\n\n" in parts[0].get_content()
    assert parts[1].get_content_type() == "text/html"
    assert "905124" in parts[1].get_content()


def test_alert_and_console_keep_plain_text_default(monkeypatch, caplog):
    calls = _mock_resend(monkeypatch)
    MailSender().alert("ops@example.org", "source_down · timeout")
    assert calls[0]["json"] == {
        "headers": {"X-Entity-Ref-ID": ANY},
        "from": "noreply@example.org",
        "to": ["ops@example.org"],
        "subject": "简比价采集告警",
        "text": "source_down · timeout",
    }

    sent = _mock_smtp(monkeypatch)
    MailSender().alert("ops@example.org", "smtp alert body")
    msg = sent[0]["msg"]
    assert not msg.is_multipart()
    assert msg.get_content_type() == "text/plain"
    assert "smtp alert body" in msg.get_content()

    monkeypatch.setattr(mail.cfg, "mail_provider", "console")
    with caplog.at_level(logging.WARNING, logger="app.notify.mail"):
        MailSender().deliver(
            "user@example.org",
            "简比价 · 密码重置验证码",
            "console-body",
            html_body="<p>ignored</p>",
        )
    assert any(
        json.loads(r.getMessage()) == {"development_mail": "console-body"}
        for r in caplog.records
    )


def test_each_resend_message_has_its_own_email_header(monkeypatch):
    calls = _mock_resend(monkeypatch)
    sender = MailSender()
    for _ in range(2):
        sender.send_register_code("user@example.org", "123456")
    refs = [UUID(call["json"]["headers"]["X-Entity-Ref-ID"]) for call in calls]
    assert all(ref.version == 4 for ref in refs)
    assert len(set(refs)) == 2


def test_resend_failure_logs_status_not_response(monkeypatch, caplog):
    _mock_resend(monkeypatch)

    def reject(url, **kwargs):
        return httpx.Response(
            422,
            request=httpx.Request("POST", url),
            text="private response user@example.org 123456",
        )

    monkeypatch.setattr(mail.httpx, "post", reject)
    MailSender().send("user@example.org", "123456")
    assert json.loads(caplog.records[-1].getMessage()) == {
        "event": "mail_failed",
        "provider": "resend",
        "error": "HTTPStatusError",
        "status": 422,
    }
    assert not any(
        token in caplog.text
        for token in (
            "private response",
            "user@example.org",
            "123456",
            "test-resend-key",
        )
    )


@pytest.mark.parametrize(
    "failure",
    [
        smtplib.SMTPAuthenticationError(535, b"private response"),
        smtplib.SMTPRecipientsRefused({"user@example.org": (550, b"private response")}),
        TimeoutError("private response user@example.org 123456"),
    ],
)
def test_smtp_failure_only_logs_numeric_code(monkeypatch, caplog, failure):
    _mock_smtp(monkeypatch)

    def reject(*args, **kwargs):
        raise failure

    monkeypatch.setattr(mail.smtplib, "SMTP_SSL", reject)
    MailSender().send_register_code("user@example.org", "123456")
    expected = {
        "event": "mail_failed",
        "provider": "smtp",
        "error": type(failure).__name__,
    }
    if not isinstance(failure, TimeoutError):
        expected["smtp_code"] = (
            535 if isinstance(failure, smtplib.SMTPAuthenticationError) else 550
        )
    assert json.loads(caplog.records[-1].getMessage()) == expected
    assert not any(
        token in caplog.text
        for token in ("private response", "user@example.org", "123456", "smtp-secret")
    )
