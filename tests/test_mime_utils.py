"""Tests for MIME parsing, quoted-reply stripping, and inline media extraction."""

from email.message import EmailMessage
from pathlib import Path

from mailcode.mime_utils import extract_body_and_attachments, strip_quoted_reply


def test_strip_quoted_reply_english_and_chinese():
    en_reply = (
        "Please also add tests.\n\n"
        "On Tue, Dec 15, 2026 at 3:00 PM MailCode Agent wrote:\n"
        "> Previous response line 1\n"
        "> Previous response line 2"
    )
    assert strip_quoted_reply(en_reply) == "Please also add tests."

    zh_reply = (
        "顺便帮我改一下文档。\n\n"
        "------------------ 原始邮件 ------------------\n"
        "发件人: agent@example.com\n"
        "之前的内容"
    )
    assert strip_quoted_reply(zh_reply) == "顺便帮我改一下文档。"


def test_extract_body_and_inline_image(tmp_path: Path):
    msg = EmailMessage()
    msg["From"] = "you@example.com"
    msg["To"] = "agent@example.com"
    msg["Subject"] = "Check screenshot"
    msg.set_content("Look at this bug.")
    msg.add_alternative("<p>Look at this bug.</p>", subtype="html")
    html_part = msg.get_body(preferencelist=("html",))
    assert html_part is not None
    html_part.add_related(b"\x89PNG\r\n\x1a\nfake", maintype="image", subtype="png", cid="<img1@test>")
    msg.add_attachment(b"col1,col2\n1,2\n", maintype="text", subtype="csv", filename="data.csv")

    raw_text, stripped_text, saved = extract_body_and_attachments(msg, tmp_path / "att")
    assert "Look at this bug." in raw_text
    assert stripped_text == "Look at this bug."
    assert len(saved) == 2
    names = sorted(p.name for p in saved)
    assert "data.csv" in names
    assert any(n.endswith(".png") for n in names)
