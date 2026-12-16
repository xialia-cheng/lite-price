import httpx
from pydantic import SecretStr

from app.notify import mail
from app.notify.mail import MailSender


def test_resend_sends_custom_user_agent_and_authorization(monkeypatch):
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

    MailSender().deliver("user@example.org", "简比价验证码", "测试正文")

    assert len(calls) == 1
    call = calls[0]
    assert call["url"] == "https://api.resend.com/emails"
    assert call["headers"]["Authorization"] == "Bearer test-resend-key"
    assert call["headers"]["User-Agent"] == "LitePrice/1.0"
    assert not call["headers"]["User-Agent"].lower().startswith("python-httpx")
    assert call["json"] == {
        "from": "noreply@example.org",
        "to": ["user@example.org"],
        "subject": "简比价验证码",
        "text": "测试正文",
    }
    assert call["timeout"] == 10
