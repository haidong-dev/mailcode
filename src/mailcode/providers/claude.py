"""Claude Code CLI provider adapter."""

from __future__ import annotations

from typing import List, Optional, Tuple

from mailcode.providers.base import BaseProvider, RunRequest, parse_json_object, resolve_binary


class ClaudeProvider(BaseProvider):
    name = "claude"
    display_name = "Claude Code"
    default_bin = "claude"

    def build_command(self, req: RunRequest) -> List[str]:
        binary = resolve_binary(self.bin_name) or self.bin_name
        cmd = [binary, "-p", req.prompt, "--output-format", "json"]

        model = req.model or str(self.cfg.get("default_model") or "").strip()
        if model:
            cmd.extend(["--model", model])

        if req.session_id:
            cmd.extend(["--resume", req.session_id])

        if req.mode == "plan":
            cmd.extend(["--permission-mode", "plan"])
        else:
            perm = str(self.cfg.get("permission_mode") or "").strip()
            if perm:
                cmd.extend(["--permission-mode", perm])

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
            sess = parsed.get("session_id") or req.session_id
            is_error = bool(parsed.get("is_error", False))
            text = str(parsed.get("result") or parsed.get("response") or "").strip()
            if not text and is_error:
                text = str(parsed.get("error") or stderr or stdout).strip()
            ok = (returncode == 0) and not is_error
            return (
                str(sess) if sess else None,
                text or "(Completed with no text output)",
                ok,
            )

        detail = (stderr or stdout or f"exit code {returncode}").strip()
        return (
            req.session_id,
            f"Claude Code exited with code {returncode}:\n\n```\n{detail[:2000]}\n```",
            False,
        )
