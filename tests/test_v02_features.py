"""Tests for MailCode v0.2.0 features: multi-workspace routing, auth verification, and git diff cards."""

import subprocess
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, List

import mailcode.bridge as bridge_mod
from mailcode.bridge import MailCodeBridge, parse_directives
from mailcode.config import DEFAULT_CONFIG
from mailcode.git_diff import capture_git_snapshot, collect_git_diff
from mailcode.mime_utils import extract_plus_tag, verify_email_auth
from mailcode.providers.base import RunRequest, RunResult
from mailcode.renderer import render_email_html


def test_plus_tag_and_multi_workspace_routing(tmp_path: Path):
    msg = EmailMessage()
    msg["From"] = "alice@example.com"
    msg["To"] = "agent+backend@example.com"
    msg["Subject"] = "Fix endpoint"
    assert extract_plus_tag(msg, "agent@example.com") == "backend"

    # Delivered-To takes precedence when To is generic
    msg2 = EmailMessage()
    msg2["Delivered-To"] = "agent+ios@example.com"
    msg2["To"] = "agent@example.com"
    assert extract_plus_tag(msg2, "agent@example.com") == "ios"

    cfg = dict(DEFAULT_CONFIG)
    cfg["workspace"] = str(tmp_path / "default")
    cfg["workspaces"] = {
        "backend": str(tmp_path / "backend"),
        "ios": str(tmp_path / "ios"),
    }

    d1 = parse_directives("Fix API", cfg, plus_tag="backend")
    assert d1.workspace_key == "backend"
    assert d1.workspace_path == str(tmp_path / "backend")
    assert "backend" in d1.display_label

    # Explicit [repo:ios] overrides plus_tag
    d2 = parse_directives("[repo:ios] Fix layout", cfg, plus_tag="backend")
    assert d2.workspace_key == "ios"
    assert d2.workspace_path == str(tmp_path / "ios")

    # Inherited workspace on follow-up
    d3 = parse_directives("Re: Fix API", cfg, inherited_workspace="backend")
    assert d3.workspace_key == "backend"
    assert d3.workspace_path == str(tmp_path / "backend")


def test_verify_email_auth_dmarc_and_dkim():
    msg_ok = EmailMessage()
    msg_ok["Authentication-Results"] = (
        "mx.example.com; dkim=pass header.d=example.com; spf=pass; dmarc=pass"
    )
    assert verify_email_auth(msg_ok, "none")[0] is True
    assert verify_email_auth(msg_ok, "dmarc")[0] is True
    assert verify_email_auth(msg_ok, "dkim,dmarc")[0] is True

    msg_fail = EmailMessage()
    msg_fail["Authentication-Results"] = "mx.example.com; spf=softfail; dmarc=fail"
    ok, reason = verify_email_auth(msg_fail, "dmarc")
    assert ok is False
    assert "dmarc" in reason

    msg_missing = EmailMessage()
    ok2, reason2 = verify_email_auth(msg_missing, "dkim")
    assert ok2 is False
    assert "missing" in reason2


def test_git_diff_collector_and_renderer(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)

    f = repo / "app.py"
    f.write_text("def greet():\n    return 'hi'\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.py"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

    snap = capture_git_snapshot(str(repo))
    assert snap.is_repo is True
    # No changes yet -> None
    assert collect_git_diff(str(repo), snap) is None

    # Agent edits tracked file & creates untracked file
    f.write_text("def greet(name='world'):\n    return f'hello {name}'\n", encoding="utf-8")
    (repo / "new_test.py").write_text("assert True\n", encoding="utf-8")

    diff = collect_git_diff(str(repo), snap)
    assert diff is not None
    assert diff["files_count"] == 2
    assert diff["insertions"] == 2
    assert diff["deletions"] == 2
    assert "new_test.py" in diff["new_files"]

    html_out = render_email_html("Updated greet().", git_diff=diff, locale="en")
    assert "Git Changes" in html_out
    assert "+2" in html_out
    assert "-2" in html_out
    assert "new_test.py" in html_out
    assert "#ECFDF5" in html_out  # green insertion line
    assert "#FEF2F2" in html_out  # red deletion line


def test_bridge_rejects_failed_auth_and_persists_workspace(tmp_path: Path, monkeypatch):
    ws_backend = tmp_path / "backend"
    ws_backend.mkdir()

    cfg = dict(DEFAULT_CONFIG)
    cfg.update(
        {
            "email": "agent@example.com",
            "password": "secret",
            "_resolved_password": "secret",
            "imap_host": "imap.example.com",
            "smtp_host": "smtp.example.com",
            "allowed_senders": ["alice@example.com"],
            "require_auth_pass": "dmarc",
            "workspace": str(tmp_path),
            "workspaces": {"backend": str(ws_backend)},
            "tasks_dir": str(tmp_path / "tasks"),
            "state_db": str(tmp_path / "state.db"),
            "smart_ack_delay_seconds": 0,
        }
    )

    calls: List[RunRequest] = []
    sent: List[Dict[str, Any]] = []

    class FakeProvider:
        def __init__(self, name: str):
            self.name = name

        def run(self, req: RunRequest) -> RunResult:
            calls.append(req)
            return RunResult(
                provider=self.name,
                session_id=req.session_id or "sess-ws-1",
                response_text="ok",
                ok=True,
                duration_seconds=0.5,
            )

    monkeypatch.setattr(bridge_mod, "create_provider", lambda name, _c: FakeProvider(name))
    monkeypatch.setattr(
        bridge_mod,
        "send_email",
        lambda _c, **kw: (sent.append(kw) or f"<r-{len(sent)}@example.com>", [], [], []),
    )

    bridge = MailCodeBridge(cfg)
    try:
        # 1. Spoofed email without DMARC pass must be rejected
        spoofed = EmailMessage()
        spoofed["From"] = "alice@example.com"
        spoofed["To"] = "agent+backend@example.com"
        spoofed["Subject"] = "Run something"
        spoofed["Message-ID"] = "<spoof-1@example.com>"
        spoofed["Authentication-Results"] = "mx.example.com; dmarc=fail"
        spoofed.set_content("do bad stuff")
        bridge.handle_raw_email(spoofed.as_bytes(), "1")
        assert len(calls) == 0

        # 2. Valid DMARC email to agent+backend routes to ws_backend
        valid = EmailMessage()
        valid["From"] = "alice@example.com"
        valid["To"] = "agent+backend@example.com"
        valid["Subject"] = "Check backend"
        valid["Message-ID"] = "<valid-1@example.com>"
        valid["Authentication-Results"] = "mx.example.com; dkim=pass; dmarc=pass"
        valid.set_content("check api")
        bridge.handle_raw_email(valid.as_bytes(), "2")
        assert len(calls) == 1
        assert calls[0].workspace == str(ws_backend)

        # 3. Follow-up reply sent to plain agent@example.com still inherits ws_backend!
        reply = EmailMessage()
        reply["From"] = "alice@example.com"
        reply["To"] = "agent@example.com"
        reply["Subject"] = "Re: Check backend"
        reply["Message-ID"] = "<valid-2@example.com>"
        reply["In-Reply-To"] = "<r-1@example.com>"
        reply["Authentication-Results"] = "mx.example.com; dmarc=pass"
        reply.set_content("also check logs")
        bridge.handle_raw_email(reply.as_bytes(), "3")
        assert len(calls) == 2
        assert calls[1].workspace == str(ws_backend)
        assert calls[1].session_id == "sess-ws-1"
    finally:
        bridge.store.close()
