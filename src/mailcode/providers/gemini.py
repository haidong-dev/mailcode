"""Gemini CLI provider adapter."""

from __future__ import annotations

from typing import List, Optional, Tuple

from mailcode.providers.base import BaseProvider, RunRequest, parse_json_object, resolve_binary


class GeminiProvider(BaseProvider):
    name = "gemini"
    display_name = "Gemini CLI"
    default_bin = "gemini"

    def build_command(self, req: RunRequest) -> List[str]:
        binary = resolve_binary(self.bin_name) or self.bin_name
        cmd = [binary, "-p", req.prompt, "-o", "json"]

        model = req.model or str(self.cfg.get("default_model") or "").strip()
        if model:
            cmd.extend(["-m", model])

        if req.session_id:
            cmd.extend(["-r", req.session_id])

        if req.mode == "plan":
            cmd.extend(["--approval-mode", "plan"])
        else:
            approval = str(self.cfg.get("approval_mode") or "auto_edit").strip()
            if approval:
                cmd.extend(["--approval-mode", approval])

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
            resp = str(parsed.get("response") or parsed.get("result") or "").strip()
            err = parsed.get("error")
            if err and not resp:
                resp = str(err)
            ok = (returncode == 0) and not bool(err)
            return (
                str(sess) if sess else None,
                resp or "(Completed with no text output)",
                ok,
            )

        detail = (stderr or stdout or f"exit code {returncode}").strip()
        return (
            req.session_id,
            f"Gemini CLI exited with code {returncode}:\n\n```\n{detail[:2000]}\n```",
            False,
        )
