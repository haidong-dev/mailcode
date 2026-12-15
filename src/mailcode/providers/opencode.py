"""OpenCode CLI provider adapter."""

from __future__ import annotations

from typing import List, Optional, Tuple

from mailcode.providers.base import BaseProvider, RunRequest, parse_jsonl_events, resolve_binary


class OpenCodeProvider(BaseProvider):
    name = "opencode"
    display_name = "OpenCode"
    default_bin = "opencode"

    def build_command(self, req: RunRequest) -> List[str]:
        binary = resolve_binary(self.bin_name) or self.bin_name
        cmd = [binary, "run", "--format", "json"]

        if req.session_id:
            cmd.extend(["-s", req.session_id])

        model = req.model or str(self.cfg.get("default_model") or "").strip()
        if model:
            cmd.extend(["-m", model])

        if req.mode == "plan":
            cmd.extend(["--agent", "plan"])
        elif self.cfg.get("auto_approve", True):
            cmd.append("--auto")

        for fpath in req.attachments:
            if fpath.is_file():
                cmd.extend(["-f", str(fpath)])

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
        session_id: Optional[str] = req.session_id
        chunks: List[str] = []
        errors: List[str] = []

        for ev in events:
            sid = ev.get("sessionID") or ev.get("session_id")
            if sid:
                session_id = str(sid)
            ev_type = str(ev.get("type") or "")
            if ev_type == "text":
                part = ev.get("part") or {}
                if isinstance(part, dict) and part.get("text"):
                    chunks.append(str(part["text"]))
            elif ev_type == "error":
                err = ev.get("error") or ev.get("message")
                if err:
                    errors.append(str(err))

        combined = "".join(chunks).strip()
        if returncode == 0 and not errors:
            return session_id, combined or stdout.strip() or "(Completed with no text output)", True

        detail = "\n".join(errors) or combined or stderr.strip() or stdout.strip()
        return (
            session_id,
            f"OpenCode exited with code {returncode}:\n\n```\n{detail[:2000]}\n```",
            False,
        )
