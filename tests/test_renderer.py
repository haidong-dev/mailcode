"""Tests for zero-dependency Markdown -> HTML email renderer."""

from mailcode.renderer import markdown_body_to_html, render_email_html


def test_markdown_blocks_and_alerts():
    md = """# Summary

## Details

- [x] Done item
- [ ] Open item

> [!TIP]
> Reply `/stop` anytime.

| Metric | Value |
| :--- | ---: |
| Latency | `1.2s` |

```python
print("<safe>")
```
"""
    html_out = markdown_body_to_html(md, locale="en")
    assert "<h1 " in html_out
    assert "<h2 " in html_out
    assert "&#10003;" in html_out
    assert "Tip" in html_out
    assert "<table " in html_out
    assert "&lt;safe&gt;" in html_out
    assert "<code>1.2s</code>" in html_out or "1.2s</code>" in html_out


def test_render_email_html_bilingual_and_cards():
    html_en = render_email_html(
        "All tests passed.",
        subject="Re: [claude] Fix login",
        session_marker="[MailCode-Session: claude:sess-123]",
        ok=True,
        model_label="claude · opus",
        duration_seconds=12.4,
        attachments=[{"name": "report.pdf", "size": "1.2 MB"}],
        host_files=[{"name": "video.mp4", "size": "80.0 MB", "path": "/tmp/video.mp4"}],
        locale="en",
    )
    assert 'lang="en"' in html_en
    assert "Done" in html_en
    assert "[MailCode-Session: claude:sess-123]" in html_en
    assert "report.pdf" in html_en
    assert "/tmp/video.mp4" in html_en
    assert "Task: [claude] Fix login" in html_en

    html_zh = render_email_html(
        "全部测试通过。",
        subject="修复登录",
        ok=True,
        locale="zh",
    )
    assert 'lang="zh-CN"' in html_zh
    assert "已完成" in html_zh
    assert "任务：修复登录" in html_zh
