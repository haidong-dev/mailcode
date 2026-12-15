"""Tests for SQLite state store, subject routing directives, and control commands."""

from pathlib import Path

from mailcode.bridge import detect_control_command, parse_directives
from mailcode.config import DEFAULT_CONFIG
from mailcode.state import StateStore


def test_thread_and_outbound_lookup(tmp_path: Path):
    store = StateStore(tmp_path / "state.db")
    try:
        store.record_thread("<m1@example.com>", "codex", "thr-123", "Refactor")
        ref = store.lookup_thread("<m1@example.com>", "", "")
        assert ref is not None
        assert ref.provider == "codex"
        assert ref.session_id == "thr-123"

        # Body marker fallback
        ref2 = store.lookup_thread("", "", "Footer [MailCode-Session: gemini:gem-99]")
        assert ref2 is not None
        assert ref2.provider == "gemini"
        assert ref2.session_id == "gem-99"

        # Outbound context lookup
        store.record_outbound_context("<out1@example.com>", "Nightly Build", "All green")
        ctx = store.lookup_outbound_context("<out1@example.com>", "")
        assert ctx is not None
        assert ctx.subject == "Nightly Build"
        assert "All green" in ctx.body_excerpt
    finally:
        store.close()


def test_subject_routing_directives():
    cfg = dict(DEFAULT_CONFIG)
    cfg["default_provider"] = "claude"
    cfg["model_aliases"] = {"fast": "haiku", "deep": "opus"}

    d1 = parse_directives("[codex] [plan] Review migrations", cfg)
    assert d1.provider_name == "codex"
    assert d1.mode == "plan"

    d2 = parse_directives("[model:o3] [codex] Solve hard bug", cfg)
    assert d2.provider_name == "codex"
    assert d2.model_id == "o3"

    d3 = parse_directives("Re: follow up", cfg, inherited_provider="opencode")
    assert d3.provider_name == "opencode"

    d4 = parse_directives("[fast] Quick check", cfg)
    assert d4.provider_name == "claude"
    assert d4.model_id == "haiku"


def test_control_commands():
    assert detect_control_command("/status") == "status"
    assert detect_control_command("\n  状态 \n") == "status"
    assert detect_control_command("/stop") == "stop"
    assert detect_control_command("取消") == "stop"
    assert detect_control_command("Please explain /status endpoint") is None
