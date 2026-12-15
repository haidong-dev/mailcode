"""Antigravity (agy) CLI provider adapter."""

from __future__ import annotations

from typing import List, Optional, Tuple

from mailcode.providers.base import BaseProvider, RunRequest, parse_json_object, resolve_binary


class AgyProvider(BaseProvider):
    name = "agy"
    display_name = "Antigravity CLI"
    default_bin = "agy"

    def build_command(self, req: RunRequest) -> List[str]:
        binary = resolve_binary(self.bin_name) or self.bin_name
        mode = "plan" if req.mode == "plan" else str(self.cfg.get("mode") or "auto").strip()
        cmd = [
            binary,
            "-p",
            req.prompt,
            "--mode",
            mode,
            "--output-format",
            "json",
        ]

        model = req.model or str(self.cfg.get("default_model") or "").strip()
        if model:
            cmd.extend(["--model", model])

        if req.session_id:
            cmd.extend(["--resume", req.session_id])

        cmd.extend(self._extra_args())
        return cmd

    def parse_output(
        self,
        req: RunRequest,
        stdout: str,
        stderr: str,
        returncode: int,
    ) -> Tuple[Optional[str], str, bool]:
        parsed = parse_json_object(stdout)
        if parsed:
            conv_id = parsed.get("conversation_id") or req.session_id
            resp = str(parsed.get("response") or "").strip()
            status = str(parsed.get("status") or "").upper()
            if not resp and status and status != "SUCCESS":
                resp = f"Antigravity status: {status}\n{stderr or stdout}".strip()
            ok = (returncode == 0) and (not status or status == "SUCCESS")
            return (
                str(conv_id) if conv_id else None,
                resp or "(Completed with no text output)",
                ok,
            )

        detail = (stderr or stdout or f"exit code {returncode}").strip()
        return (
            req.session_id,
            f"Antigravity CLI exited with code {returncode}:\n\n```\n{detail[:2000]}\n```",
            False,
        )
