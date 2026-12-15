"""Tests for MailCode v0.3.0 features: readonly workspace lock, ARG_MAX guard, /diff, /help, voice hook, simulate/history/clean."""

import os
import subprocess
import time
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, List

import mailcode.bridge as bridge_mod
from mailcode.bridge import MailCodeBridge, build_agent_prompt, detect_control_command, parse_directives
from mailcode.config import DEFAULT_CONFIG
from mailcode.ops_cli import run_clean, run_history, run_simulate
from mailcode.providers.base import RunRequest, RunResult
from mailcode.state import StateStore
from mailcode.voice import transcribe_attachments


def test_workspace_policy_readonly_lock_and_default_provider(tmp_path: Path):
    cfg = dict(DEFAULT_CONFIG)
    cfg["workspace"] = str(tmp_path)
    cfg["default_provider"] = "claude"
    cfg["workspaces"] = {
        "prod": {
            "path": str(tmp_path / "prod"),
            "readonly": True,
            "provider": "codex",
            "model": "o3",
        }
    }

    # Even without [plan] in subject, prod workspace enforces read-only plan mode
    d = parse_directives("Check disk usage", cfg, plus_tag="prod")
    assert d.workspace_key == "prod"
    assert d.mode == "plan"
    assert d.readonly_enforced is True
    assert d.provider_name == "codex"
    assert d.model_id == "o3"


def test_arg_max_prompt_spill_to_file(tmp_path: Path):
    cfg = dict(DEFAULT_CONFIG)
    cfg["max_inline_prompt_chars"] = 2500
    huge_body = "ERROR LOG LINE\n" * 400  # ~6000 chars > 2500
    task_dir = tmp_path / "task1"

    prompt = build_agent_prompt(
        cfg=cfg,
        sender_addr="alice@example.com",
        subject="Huge log",
        user_body=huge_body,
        is_followup=False,
        attachments=[],
        outbox_dir=task_dir / "outbox",
        task_dir=task_dir,
    )
    spilled = task_dir / "email_body.txt"
    assert spilled.is_file()
    assert spilled.read_text(encoding="utf-8") == huge_body
    assert str(spilled) in prompt
    assert len(prompt) < len(huge_body)


def test_voice_transcription_custom_hook(tmp_path: Path):
    audio = tmp_path / "note.m4a"
    audio.write_bytes(b"fake-audio")

    # Custom hook prints transcript to stdout
    transcripts = transcribe_attachments(
        'python3 -c "import sys; print(\'Fix login button on iOS:\', sys.argv[1])"',
        [audio],
    )
    assert len(transcripts) == 1
    assert transcripts[0][0] == audio
    assert "Fix login button on iOS" in transcripts[0][1]


def test_diff_and_help_zero_quota_commands(tmp_path: Path, monkeypatch):
    assert detect_control_command("/diff") == "diff"
    assert detect_control_command("/help") == "help"
    assert detect_control_command("变更") == "diff"
    assert detect_control_command("帮助") == "help"

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=repo, check=True)
    (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "a.py"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
    (repo / "a.py").write_text("x = 2\n", encoding="utf-8")

    cfg = dict(DEFAULT_CONFIG)
    cfg.update(
        {
            "email": "agent@example.com",
            "password": "s",
            "_resolved_password": "s",
            "imap_host": "imap.example.com",
            "smtp_host": "smtp.example.com",
            "allowed_senders": ["alice@example.com"],
            "workspace": str(repo),
            "workspaces": {"prod": {"path": str(repo), "readonly": True}},
            "tasks_dir": str(tmp_path / "tasks"),
            "state_db": str(tmp_path / "state.db"),
        }
    )

    sent: List[Dict[str, Any]] = []
    monkeypatch.setattr(
        bridge_mod,
        "send_email",
        lambda _c, **kw: (sent.append(kw) or f"<r-{len(sent)}@example.com>", [], [], []),
    )

    bridge = MailCodeBridge(cfg)
    try:
        m_diff = EmailMessage()
        m_diff["From"] = "alice@example.com"
        m_diff["To"] = "agent@example.com"
        m_diff["Subject"] = "Check diff"
        m_diff["Message-ID"] = "<cmd-diff@example.com>"
        m_diff.set_content("/diff")
        bridge.handle_raw_email(m_diff.as_bytes(), "1")

        assert len(sent) == 1
        assert sent[0]["git_diff"] is not None
        assert sent[0]["git_diff"]["insertions"] == 1
        assert sent[0]["git_diff"]["deletions"] == 1

        m_help = EmailMessage()
        m_help["From"] = "alice@example.com"
        m_help["To"] = "agent@example.com"
        m_help["Subject"] = "Help"
        m_help["Message-ID"] = "<cmd-help@example.com>"
        m_help.set_content("/help")
        bridge.handle_raw_email(m_help.as_bytes(), "2")

        assert len(sent) == 2
        assert "MailCode Quick Reference" in sent[1]["body_md"]
        assert "agent+prod@example.com" in sent[1]["body_md"]
        assert "read-only" in sent[1]["body_md"]
    finally:
        bridge.store.close()


def test_ops_cli_simulate_history_and_clean(tmp_path: Path, capsys):
    cfg = dict(DEFAULT_CONFIG)
    cfg["workspace"] = str(tmp_path)
    cfg["tasks_dir"] = str(tmp_path / "tasks")
    cfg["state_db"] = str(tmp_path / "state.db")

    # 1. simulate --dry-run --out
    out_html = tmp_path / "preview.html"
    rc = run_simulate(
        cfg,
        subject="[claude] [plan] Inspect project",
        body="Tell me the structure.",
        dry_run=True,
        out_html=str(out_html),
    )
    assert rc == 0
    assert out_html.is_file()
    html_text = out_html.read_text(encoding="utf-8")
    assert "Dry-run simulation succeeded" in html_text
    assert "claude" in html_text

    # 2. history
    store = StateStore(Path(cfg["state_db"]))
    store.mark_message("<m1@e>", "alice@e", "Test Subject", "claude", "s1", "DONE")
    store.close()
    assert run_history(cfg, limit=5, as_json=True) == 0
    out_cap = capsys.readouterr().out
    assert "Test Subject" in out_cap

    # 3. clean
    old_task = Path(cfg["tasks_dir"]) / "20200101_old"
    old_task.mkdir(parents=True)
    (old_task / "a.bin").write_bytes(b"0" * 1024)
    old_ts = time.time() - 40 * 86400
    os.utime(old_task, (old_ts, old_ts))

    fresh_task = Path(cfg["tasks_dir"]) / "20261215_fresh"
    fresh_task.mkdir(parents=True)
    (fresh_task / "b.bin").write_bytes(b"1" * 1024)

    assert run_clean(cfg, older_than="30d", dry_run=True) == 0
    assert old_task.exists()

    assert run_clean(cfg, older_than="30d", dry_run=False) == 0
    assert not old_task.exists()
    assert fresh_task.exists()
