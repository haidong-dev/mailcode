"""OpenAI Codex CLI provider adapter."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

from mailcode.providers.base import (
    IMAGE_EXTS,
    BaseProvider,
    RunRequest,
    RunResult,
    parse_jsonl_events,
    resolve_binary,
)


class CodexProvider(BaseProvider):
    name = "codex"
    display_name = "Codex CLI"
    default_bin = "codex"

    def __init__(self, provider_cfg):
        super().__init__(provider_cfg)
        self._last_msg_path: Optional[Path] = None

    def run(self, req: RunRequest) -> RunResult:
        with tempfile.TemporaryDirectory(prefix="mailcode-codex-") as tmpdir:
            self._last_msg_path = Path(tmpdir) / "last_message.md"
            try:
                return super().run(req)
            finally:
                self._last_msg_path = None

    def build_command(self, req: RunRequest) -> List[str]:
        binary = resolve_binary(self.bin_name) or self.bin_name
        model = req.model or str(self.cfg.get("default_model") or "").strip()
        image_attachments = [
            p for p in req.attachments if p.suffix.lower() in IMAGE_EXTS and p.is_file()
        ]

        if req.session_id:
            cmd = [binary, "exec", "resume", "--json", "--skip-git-repo-check"]
            if self._last_msg_path is not None:
                cmd.extend(["-o", str(self._last_msg_path)])
            if req.mode == "plan":
                cmd.extend(["-c", 'sandbox_mode="read-only"'])
            if model:
                cmd.extend(["-m", model])
            for img in image_attachments:
                cmd.extend(["-i", str(img)])
            cmd.extend(self._extra_args())
            cmd.extend([req.session_id, req.prompt])
            return cmd

        cmd = [binary, "exec", "--json", "--skip-git-repo-check"]
        if self._last_msg_path is not None:
            cmd.extend(["-o", str(self._last_msg_path)])
        sandbox = "read-only" if req.mode == "plan" else str(
            self.cfg.get("sandbox") or "workspace-write"
        ).strip()
        if sandbox:
            cmd.extend(["-s", sandbox])
        if model:
            cmd.extend(["-m", model])
        for img in image_attachments:
            cmd.extend(["-i", str(img)])
        cmd.extend(self._extra_args())
        cmd.append(req.prompt)
        return cmd

    def parse_output(
        self,
        req: RunRequest,
        stdout: str,
        stderr: str,
        returncode: int,
    ) -> Tuple[Optional[str], str, bool]:
        events = parse_jsonl_events(stdout)
        thread_id: Optional[str] = req.session_id
        messages: List[str] = []
        errors: List[str] = []

        for ev in events:
            ev_type = str(ev.get("type") or "")
            if ev_type == "thread.started" and ev.get("thread_id"):
                thread_id = str(ev["thread_id"])
            elif ev_type == "item.completed":
                item = ev.get("item") or {}
                if isinstance(item, dict) and item.get("type") == "agent_message":
                    text = str(item.get("text") or "").strip()
                    if text:
                        messages.append(text)
            elif ev_type in ("error", "turn.failed"):
                msg = ev.get("message") or (ev.get("error") or {}).get("message")
                if msg:
                    errors.append(str(msg))

        final_text = ""
        if self._last_msg_path and self._last_msg_path.is_file():
            try:
                final_text = self._last_msg_path.read_text(encoding="utf-8").strip()
            except Exception:
                final_text = ""

        if not final_text and messages:
            final_text = messages[-1]

        if returncode == 0 and not errors:
            return thread_id, final_text or "(Completed with no text output)", True

        err_detail = "\n".join(errors) or final_text or stderr.strip() or stdout.strip()
        return (
            thread_id,
            f"Codex CLI exited with code {returncode}:\n\n```\n{err_detail[:2000]}\n```",
            False,
        )
