"""End-to-end bridge flow tests (mocked SMTP + custom echo provider, no network required)."""

from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, List

import mailcode.bridge as bridge_mod
from mailcode.bridge import MailCodeBridge
from mailcode.config import DEFAULT_CONFIG
from mailcode.providers.base import RunRequest, RunResult


def _make_email(
    sender: str,
    subject: str,
    body: str,
    message_id: str,
    *,
    in_reply_to: str = "",
    extra_headers: Dict[str, str] | None = None,
) -> bytes:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = "agent@example.com"
    msg["Subject"] = subject
    msg["Message-ID"] = message_id
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    if extra_headers:
        for k, v in extra_headers.items():
            msg[k] = v
    msg.set_content(body)
    return msg.as_bytes()


def test_bridge_end_to_end_allowlist_threading_and_outbox(tmp_path: Path, monkeypatch):
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(
        {
            "email": "agent@example.com",
            "password": "secret",
            "_resolved_password": "secret",
            "imap_host": "imap.example.com",
            "smtp_host": "smtp.example.com",
            "allowed_senders": ["alice@example.com"],
            "workspace": str(tmp_path),
            "tasks_dir": str(tmp_path / "tasks"),
            "state_db": str(tmp_path / "state.db"),
            "default_provider": "claude",
            "smart_ack_delay_seconds": 0,
        }
    )

    sent_emails: List[Dict[str, Any]] = []
    provider_calls: List[RunRequest] = []

    class FakeProvider:
        def __init__(self, name: str):
            self.name = name

        def run(self, req: RunRequest) -> RunResult:
            provider_calls.append(req)
            # Simulate agent dropping an artifact into outbox_dir on first turn
            if req.session_id is None:
                (req.outbox_dir / "summary.txt").write_text("artifact-ok", encoding="utf-8")
                return RunResult(
                    provider=self.name,
                    session_id="sess-abc",
                    response_text="Turn 1 done.",
                    ok=True,
                    duration_seconds=1.1,
                )
            return RunResult(
                provider=self.name,
                session_id=req.session_id,
                response_text="Turn 2 resumed.",
                ok=True,
                duration_seconds=0.8,
            )

    def fake_create_provider(name: str, _cfg: Dict[str, Any]):
        return FakeProvider(name)

    def fake_send_email(_cfg, **kwargs):
        mid = f"<reply-{len(sent_emails) + 1}@example.com>"
        sent_emails.append({"message_id": mid, **kwargs})
        return mid, [], [], []

    monkeypatch.setattr(bridge_mod, "create_provider", fake_create_provider)
    monkeypatch.setattr(bridge_mod, "send_email", fake_send_email)

    bridge = MailCodeBridge(cfg)
    try:
        # 1. Unauthorized sender must be ignored
        raw_unauth = _make_email("mallory@evil.com", "Hack", "rm -rf /", "<m-evil@evil.com>")
        bridge.handle_raw_email(raw_unauth, "1")
        assert len(provider_calls) == 0
        assert len(sent_emails) == 0

        # 2. Loop-protected self message must be ignored
        raw_loop = _make_email(
            "alice@example.com",
            "Loop",
            "hi",
            "<m-loop@example.com>",
            extra_headers={"X-MailCode-Bridge": "1"},
        )
        bridge.handle_raw_email(raw_loop, "2")
        assert len(provider_calls) == 0

        # 3. Authorized new thread routed to [codex]
        raw_1 = _make_email(
            "alice@example.com",
            "[codex] Build report",
            "Forwarded details:\nFrom: boss@corp.com\nImportant context",
            "<m-1@example.com>",
        )
        bridge.handle_raw_email(raw_1, "3")
        assert len(provider_calls) == 1
        assert provider_calls[0].session_id is None
        # Forwarded text must be preserved on new thread
        assert "boss@corp.com" in provider_calls[0].prompt
        assert len(sent_emails) == 1
        assert sent_emails[0]["provider"] == "codex"
        assert sent_emails[0]["session_id"] == "sess-abc"
        assert len(sent_emails[0]["outbox_files"]) == 1
        assert sent_emails[0]["outbox_files"][0].name == "summary.txt"

        # 4. Follow-up reply WITHOUT [codex] tag inherits provider & resumes sess-abc, stripping quoted history
        reply_mid = sent_emails[0]["message_id"]
        raw_2 = _make_email(
            "alice@example.com",
            "Re: Build report",
            "Now add charts.\n\nOn Tue, Dec 15 wrote:\n> Turn 1 done.",
            "<m-2@example.com>",
            in_reply_to=reply_mid,
        )
        bridge.handle_raw_email(raw_2, "4")
        assert len(provider_calls) == 2
        assert provider_calls[1].session_id == "sess-abc"
        assert "Now add charts." in provider_calls[1].prompt
        assert "Turn 1 done." not in provider_calls[1].prompt
        assert sent_emails[1]["provider"] == "codex"

        # 5. Zero-quota /status control command does not invoke provider
        raw_status = _make_email(
            "alice@example.com",
            "Re: Build report",
            "/status",
            "<m-3@example.com>",
            in_reply_to=sent_emails[1]["message_id"],
        )
        bridge.handle_raw_email(raw_status, "5")
        assert len(provider_calls) == 2  # unchanged!
        assert len(sent_emails) == 3
        assert "Active MailCode Tasks" in sent_emails[2]["body_md"]
    finally:
        bridge.store.close()
