"""Tests for all 6 CLI agent provider adapters (command construction & output parsing)."""

from pathlib import Path

from mailcode.config import DEFAULT_CONFIG
from mailcode.providers import RunRequest, create_provider


def _req(tmp_path: Path, **overrides) -> RunRequest:
    base = dict(
        prompt="Fix the bug",
        workspace=str(tmp_path),
        outbox_dir=tmp_path / "outbox",
        session_id=None,
        model="",
        mode="auto",
        timeout_seconds=60,
        attachments=[],
    )
    base.update(overrides)
    return RunRequest(**base)


def test_claude_provider(tmp_path: Path):
    prov = create_provider("claude", DEFAULT_CONFIG)
    cmd = prov.build_command(_req(tmp_path, session_id="sid-1", model="opus", mode="plan"))
    assert "-p" in cmd and "Fix the bug" in cmd
    assert "--output-format" in cmd and "json" in cmd
    assert "--resume" in cmd and "sid-1" in cmd
    assert "--model" in cmd and "opus" in cmd
    assert "--permission-mode" in cmd and "plan" in cmd

    sid, text, ok = prov.parse_output(
        _req(tmp_path),
        '{"type":"result","is_error":false,"result":"Fixed!","session_id":"sid-2"}',
        "",
        0,
    )
    assert ok is True
    assert sid == "sid-2"
    assert text == "Fixed!"


def test_codex_provider(tmp_path: Path):
    img = tmp_path / "shot.png"
    img.write_bytes(b"fake")
    prov = create_provider("codex", DEFAULT_CONFIG)

    cmd_new = prov.build_command(_req(tmp_path, mode="plan", model="o3", attachments=[img]))
    assert cmd_new[1:3] == ["exec", "--json"]
    assert "-s" in cmd_new and "read-only" in cmd_new
    assert "-m" in cmd_new and "o3" in cmd_new
    assert "-i" in cmd_new and str(img) in cmd_new

    cmd_resume = prov.build_command(_req(tmp_path, session_id="thr-9", mode="plan"))
    assert cmd_resume[1:3] == ["exec", "resume"]
    assert "thr-9" in cmd_resume
    assert 'sandbox_mode="read-only"' in cmd_resume

    jsonl = (
        '{"type":"thread.started","thread_id":"thr-42"}\n'
        '{"type":"item.completed","item":{"type":"agent_message","text":"Done via Codex"}}\n'
    )
    sid, text, ok = prov.parse_output(_req(tmp_path), jsonl, "", 0)
    assert ok is True
    assert sid == "thr-42"
    assert text == "Done via Codex"


def test_opencode_provider(tmp_path: Path):
    f = tmp_path / "notes.txt"
    f.write_text("hi", encoding="utf-8")
    prov = create_provider("opencode", DEFAULT_CONFIG)

    cmd = prov.build_command(_req(tmp_path, session_id="oc-1", model="openai/gpt-5", attachments=[f]))
    assert cmd[1:4] == ["run", "--format", "json"]
    assert "-s" in cmd and "oc-1" in cmd
    assert "-m" in cmd and "openai/gpt-5" in cmd
    assert "--auto" in cmd
    assert "-f" in cmd and str(f) in cmd

    jsonl = (
        '{"type":"text","sessionID":"oc-77","part":{"text":"Hello "}}\n'
        '{"type":"text","sessionID":"oc-77","part":{"text":"world"}}\n'
    )
    sid, text, ok = prov.parse_output(_req(tmp_path), jsonl, "", 0)
    assert ok is True
    assert sid == "oc-77"
    assert text == "Hello world"


def test_gemini_provider(tmp_path: Path):
    prov = create_provider("gemini", DEFAULT_CONFIG)
    cmd = prov.build_command(_req(tmp_path, session_id="gem-1", model="gemini-2.5-pro", mode="plan"))
    assert "-p" in cmd and "-o" in cmd and "json" in cmd
    assert "-r" in cmd and "gem-1" in cmd
    assert "--approval-mode" in cmd and "plan" in cmd

    sid, text, ok = prov.parse_output(
        _req(tmp_path),
        'Log line\n{"session_id":"gem-9","response":"Gemini answer"}',
        "",
        0,
    )
    assert ok is True
    assert sid == "gem-9"
    assert text == "Gemini answer"


def test_agy_provider(tmp_path: Path):
    prov = create_provider("agy", DEFAULT_CONFIG)
    cmd = prov.build_command(_req(tmp_path, session_id="agy-1", mode="plan"))
    assert "--mode" in cmd and "plan" in cmd
    assert "--resume" in cmd and "agy-1" in cmd

    sid, text, ok = prov.parse_output(
        _req(tmp_path),
        '{"conversation_id":"agy-8","response":"AGY ok","status":"SUCCESS"}',
        "",
        0,
    )
    assert ok is True
    assert sid == "agy-8"
    assert text == "AGY ok"


def test_custom_provider(tmp_path: Path):
    cfg = {
        "providers": {
            "custom": {
                "command": ["echo", "{mode}:{prompt}"],
                "resume_command": ["echo", "resume:{session_id}:{prompt}"],
                "output_format": "text",
            }
        }
    }
    prov = create_provider("custom", cfg)
    res = prov.run(_req(tmp_path, prompt="hello-custom", mode="plan"))
    assert res.ok is True
    assert res.response_text == "plan:hello-custom"

    res2 = prov.run(_req(tmp_path, prompt="next", session_id="s-1"))
    assert res2.ok is True
    assert res2.response_text == "resume:s-1:next"
