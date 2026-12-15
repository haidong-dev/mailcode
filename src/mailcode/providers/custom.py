"""Generic custom CLI provider adapter (supports any command template)."""

from __future__ import annotations

from typing import List, Optional, Tuple

from mailcode.providers.base import BaseProvider, RunRequest, parse_json_object, resolve_binary


class CustomProvider(BaseProvider):
    name = "custom"
    display_name = "Custom CLI"
    default_bin = ""

    def is_available(self) -> Tuple[bool, str]:
        template = self.cfg.get("command") or []
        if not template:
            return False, "No `providers.custom.command` configured"
        exe = str(template[0])
        resolved = resolve_binary(exe)
        if resolved:
            return True, resolved
        return False, f"Binary not found: {exe}"

    def build_command(self, req: RunRequest) -> List[str]:
        if req.session_id and self.cfg.get("resume_command"):
            raw_template = self.cfg["resume_command"]
        else:
            raw_template = self.cfg.get("command") or []

        if not raw_template:
            raise ValueError(
                "providers.custom.command is empty. Configure an argv list in config.json."
            )

        mapping = {
            "prompt": req.prompt,
            "session_id": req.session_id or "",
            "workspace": req.workspace,
            "model": req.model or str(self.cfg.get("default_model") or ""),
            "mode": req.mode,
            "outbox_dir": str(req.outbox_dir),
        }
        return [str(arg).format(**mapping) for arg in raw_template]

    def parse_output(
        self,
        req: RunRequest,
        stdout: str,
        stderr: str,
        returncode: int,
    ) -> Tuple[Optional[str], str, bool]:
        fmt = str(self.cfg.get("output_format") or "text").lower()
        if fmt == "json":
            parsed = parse_json_object(stdout)
            if parsed:
                resp_key = str(self.cfg.get("json_response_key") or "response")
                sess_key = str(self.cfg.get("json_session_key") or "session_id")
                resp = str(parsed.get(resp_key) or "").strip()
                sess = parsed.get(sess_key) or req.session_id
                return (
                    str(sess) if sess else None,
                    resp or "(Completed with no text output)",
                    returncode == 0,
                )

        if returncode == 0:
            return req.session_id, stdout.strip() or "(Completed with no text output)", True

        detail = (stderr or stdout or f"exit code {returncode}").strip()
        return (
            req.session_id,
            f"Custom command exited with code {returncode}:\n\n```\n{detail[:2000]}\n```",
            False,
        )
