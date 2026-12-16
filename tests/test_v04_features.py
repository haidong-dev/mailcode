"""Tests for MailCode v0.4.0 mobile inbox readability & client resilience upgrades."""

from __future__ import annotations

from email.message import EmailMessage
from typing import Any, Dict, List

import mailcode.mailer as mailer_mod
from mailcode.bridge import detect_control_command
from mailcode.config import DEFAULT_CONFIG
from mailcode.mailer import build_sender_display_name, send_email, strip_subject_prefixes
from mailcode.mime_utils import strip_mobile_signature, strip_quoted_reply
from mailcode.renderer import _extract_preheader, markdown_body_to_html, render_email_html


def test_strip_subject_prefixes_and_dynamic_sender_name():
    assert strip_subject_prefixes("回复：回复：Re: Fwd: Mailcode 优化") == "Mailcode 优化"
    assert strip_subject_prefixes("Re: Re: [claude] [repo:api] Fix auth") == "[claude] [repo:api] Fix auth"

    # Dynamic display name strips prefixes and routing tags
    assert (
        build_sender_display_name("Re: 回复：[codex] [repo:backend] [plan] Refactor billing")
        == "Refactor billing"
    )
    assert build_sender_display_name("回复：Mailcode 优化") == "Mailcode 优化"
    # Disabled returns static default_name
    assert (
        build_sender_display_name("Refactor billing", default_name="My Bot", enabled=False)
        == "My Bot"
    )
    # Long subject truncates cleanly with ellipsis
    long_name = build_sender_display_name("A" * 60, max_len=20)
    assert len(long_name) == 20
    assert long_name.endswith("…")
    # Tag-only subject falls back to default_name
    assert build_sender_display_name("[claude] [plan]", default_name="MailCode Agent") == "MailCode Agent"


def test_send_email_dynamic_from_and_deduped_reply_subject(monkeypatch):
    sent_messages: List[EmailMessage] = []

    class DummySMTP:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def send_message(self, msg: EmailMessage):
            sent_messages.append(msg)

    monkeypatch.setattr(mailer_mod, "open_smtp_connection", lambda _cfg, timeout=120: DummySMTP())

    cfg: Dict[str, Any] = dict(DEFAULT_CONFIG)
    cfg.update(
        {
            "email": "agent@example.com",
            "display_name": "MailCode Agent",
            "dynamic_sender_name": True,
            "smtp_host": "smtp.example.com",
            "_resolved_password": "secret",
            "locale": "zh",
        }
    )

    send_email(
        cfg,
        to_addr="user@example.com",
        subject="回复：回复：Re: [claude] 数据库迁移",
        body_md="迁移脚本已完成校验，无破坏性变更。",
        is_reply=True,
    )
    assert len(sent_messages) == 1
    msg = sent_messages[0]
    assert msg["Subject"] == "Re: [claude] 数据库迁移"
    assert "数据库迁移" in str(msg["From"])
    assert "agent@example.com" in str(msg["From"])

    # Disable dynamic_sender_name -> reverts to static display_name
    cfg["dynamic_sender_name"] = False
    send_email(
        cfg,
        to_addr="user@example.com",
        subject="回复：数据库迁移",
        body_md="OK",
        is_reply=True,
    )
    assert "MailCode Agent" in str(sent_messages[1]["From"])


def test_preheader_extraction_and_hidden_html_injection():
    md = """# Conclusion

**All 28 tests passed** and [bridge.py](file:///tmp/bridge.py) is ready.

```python
print("ignore code body")
```
"""
    snippet = _extract_preheader(md, locale="en")
    assert "Conclusion" in snippet
    assert "All 28 tests passed" in snippet
    assert "bridge.py" in snippet
    assert "file://" not in snippet
    assert "ignore code body" not in snippet

    html_out = render_email_html(md, subject="Re: Re: Ship v0.4.0", locale="en")
    assert "display:none;max-height:0;overflow:hidden" in html_out
    assert "&#847;&zwnj;&nbsp;" in html_out
    assert "All 28 tests passed" in html_out
    # Stacked Re: prefixes should be collapsed in card header too
    assert "Task: Ship v0.4.0" in html_out
    assert "Task: Re:" not in html_out


def test_quote_callout_rendering_bilingual():
    md = "> [!QUOTE]\n> Earlier decision: keep zero external dependencies.\n\nAgreed, let's stick to stdlib."
    html_en = markdown_body_to_html(md, locale="en")
    assert "Quoted Message" in html_en
    assert "#B45309" in html_en
    assert "keep zero external dependencies." in html_en

    html_zh = markdown_body_to_html(md, locale="zh")
    assert "引用历史消息" in html_zh


def test_mobile_quote_and_signature_stripping():
    # QQ Mail iPhone merges signature + separator on the same line
    qq_inline = (
        "改吧！ 发自我的iPhone ------------------ 原始邮件 ------------------ "
        "发件人: MailCode <agent@example.com> 发送时间: 2026年12月15日 22:30 之前内容"
    )
    assert strip_quoted_reply(qq_inline) == "改吧！"

    # NetEase Mail Master separator
    netease_reply = (
        "已经添加成功了。\n"
        "---- 回复的原邮件 ----\n"
        "发件人Mailcode 优化<agent@example.com>发送日期2026年12月15日 23:08\n"
        "历史内容"
    )
    assert strip_quoted_reply(netease_reply) == "已经添加成功了。"

    # English mobile signatures
    assert strip_mobile_signature("Looks good!\n\nSent from my iPhone") == "Looks good!"
    assert strip_mobile_signature("Ship it.\n\nSent from Outlook for iOS") == "Ship it."
    assert strip_mobile_signature("收到\n\n发自网易邮箱大师") == "收到"

    # Intentional targeted > [!QUOTE] callout must NOT be stripped
    targeted = "Please rewrite this paragraph:\n\n> [!QUOTE]\n> Original paragraph text"
    assert strip_quoted_reply(targeted) == targeted


def test_control_commands_with_mobile_signatures_and_default_ack_delay():
    assert detect_control_command("/status\n\nSent from my iPhone") == "status"
    assert detect_control_command("/stop 发自我的iPhone") == "stop"
    assert detect_control_command("/diff\n\nGet Outlook for iOS") == "diff"
    assert detect_control_command("状态\n发自QQ邮箱") == "status"
    assert detect_control_command("Please check status endpoint\n\nSent from my iPhone") is None
    assert DEFAULT_CONFIG["smart_ack_delay_seconds"] == 180
    assert DEFAULT_CONFIG["dynamic_sender_name"] is True
