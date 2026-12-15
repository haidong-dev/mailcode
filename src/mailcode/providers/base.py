"""Base abstractions and subprocess lifecycle management for CLI Agent providers."""

from __future__ import annotations

import json
import logging
import os
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from mailcode.i18n import t

log = logging.getLogger("mailcode.providers")

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


@dataclass
class RunRequest:
    prompt: str
    workspace: str
    outbox_dir: Path
    session_id: Optional[str] = None
    model: str = ""
    mode: str = "auto"  # "auto" | "plan"
    timeout_seconds: int = 1800
    attachments: List[Path] = field(default_factory=list)
    locale: str = "en"
    on_process_start: Optional[Callable[[subprocess.Popen[str]], None]] = None
    is_cancelled: Optional[Callable[[], bool]] = None


@dataclass
class RunResult:
    provider: str
    session_id: Optional[str]
    response_text: str
    ok: bool
    duration_seconds: float
    was_cancelled: bool = False
    exit_code: int = 0


def build_agent_env() -> Dict[str, str]:
    """Ensure common user/Homebrew CLI paths are present even under launchd/systemd."""
    env = os.environ.copy()
    extra_paths = [
        str(Path.home() / ".local" / "bin"),
        str(Path.home() / ".opencode" / "bin"),
        str(Path.home() / ".cargo" / "bin"),
        str(Path.home() / "bin"),
        "/opt/homebrew/bin",
        "/usr/local/bin",
    ]
    current = env.get("PATH", "/usr/bin:/bin")
    env["PATH"] = ":".join(extra_paths) + ":" + current
    return env


def resolve_binary(bin_name: str) -> Optional[str]:
    if not bin_name:
        return None
    expanded = str(Path(bin_name).expanduser())
    if os.path.sep in expanded:
        return expanded if Path(expanded).is_file() else None
    env = build_agent_env()
    return shutil.which(bin_name, path=env["PATH"])


def parse_json_object(stdout: str) -> Optional[Dict[str, Any]]:
    """Parse a JSON object from stdout, tolerating leading log lines."""
    text = (stdout or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Try last JSON object line
    for line in reversed(text.splitlines()):
        s = line.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                continue

    # Try locating an embedded JSON object block
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        try:
            parsed = json.loads(text[first_brace : last_brace + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return None


def parse_jsonl_events(stdout: str) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    for line in (stdout or "").splitlines():
        s = line.strip()
        if not s.startswith("{"):
            continue
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                events.append(obj)
        except json.JSONDecodeError:
            continue
    return events


def terminate_process_group(proc: subprocess.Popen[str]) -> None:
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        try:
            proc.terminate()
        except Exception:
            pass
    try:
        proc.wait(timeout=5)
    except Exception:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


class BaseProvider:
    name: str = "base"
    display_name: str = "Base Agent"
    default_bin: str = ""

    def __init__(self, provider_cfg: Dict[str, Any]) -> None:
        self.cfg = dict(provider_cfg or {})

    @property
    def bin_name(self) -> str:
        return str(self.cfg.get("bin") or self.default_bin).strip()

    def is_available(self) -> Tuple[bool, str]:
        resolved = resolve_binary(self.bin_name)
        if resolved:
            return True, resolved
        return False, f"Binary not found: {self.bin_name}"

    def build_command(self, req: RunRequest) -> List[str]:
        raise NotImplementedError

    def parse_output(
        self,
        req: RunRequest,
        stdout: str,
        stderr: str,
        returncode: int,
    ) -> Tuple[Optional[str], str, bool]:
        raise NotImplementedError

    def run(self, req: RunRequest) -> RunResult:
        cmd = self.build_command(req)
        env = build_agent_env()
        started = time.monotonic()

        log.info(
            "Running provider=%s | resume=%s | model=%s | mode=%s | timeout=%ss",
            self.name,
            req.session_id or "NEW",
            req.model or self.cfg.get("default_model") or "default",
            req.mode,
            req.timeout_seconds,
        )

        try:
            proc = subprocess.Popen(
                cmd,
                cwd=req.workspace,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
                start_new_session=True,
            )
        except Exception as exc:
            return RunResult(
                provider=self.name,
                session_id=req.session_id,
                response_text=f"Failed to launch `{self.name}` CLI ({cmd[0] if cmd else ''}): {exc}",
                ok=False,
                duration_seconds=round(time.monotonic() - started, 1),
                exit_code=-1,
            )

        if req.on_process_start:
            req.on_process_start(proc)

        try:
            stdout_raw, stderr_raw = proc.communicate(timeout=req.timeout_seconds)
        except subprocess.TimeoutExpired:
            terminate_process_group(proc)
            return RunResult(
                provider=self.name,
                session_id=req.session_id,
                response_text=t(
                    req.locale,
                    "timeout_body",
                    minutes=max(1, req.timeout_seconds // 60),
                ),
                ok=False,
                duration_seconds=round(time.monotonic() - started, 1),
                exit_code=-1,
            )
        except Exception as exc:
            terminate_process_group(proc)
            return RunResult(
                provider=self.name,
                session_id=req.session_id,
                response_text=f"Error waiting for `{self.name}` subprocess: {exc}",
                ok=False,
                duration_seconds=round(time.monotonic() - started, 1),
                exit_code=-1,
            )

        duration = round(time.monotonic() - started, 1)
        if req.is_cancelled and req.is_cancelled():
            return RunResult(
                provider=self.name,
                session_id=req.session_id,
                response_text=t(req.locale, "cancelled_body"),
                ok=False,
                duration_seconds=duration,
                was_cancelled=True,
                exit_code=proc.returncode or 0,
            )

        session_id, text, ok = self.parse_output(
            req, stdout_raw or "", stderr_raw or "", proc.returncode
        )
        return RunResult(
            provider=self.name,
            session_id=session_id or req.session_id,
            response_text=text,
            ok=ok,
            duration_seconds=duration,
            was_cancelled=False,
            exit_code=proc.returncode,
        )

    def _extra_args(self) -> List[str]:
        raw = self.cfg.get("extra_args")
        if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
            return [str(x) for x in raw]
        return []
