"""Configuration loading, defaults, mail-server presets, and secret resolution."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

APP_NAME = "mailcode"
DEFAULT_CONFIG_DIR = Path.home() / ".config" / APP_NAME
DEFAULT_CONFIG_PATH = DEFAULT_CONFIG_DIR / "config.json"
DEFAULT_DB_PATH = DEFAULT_CONFIG_DIR / "state.db"
DEFAULT_DATA_DIR = Path.home() / ".local" / "share" / APP_NAME

MAIL_PRESETS: Dict[str, Dict[str, Any]] = {
    "gmail": {
        "label": "Gmail (App Password)",
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 465,
        "smtp_security": "ssl",
        "note": "Requires 2FA + Google App Password (myaccount.google.com/apppasswords).",
    },
    "fastmail": {
        "label": "Fastmail",
        "imap_host": "imap.fastmail.com",
        "imap_port": 993,
        "smtp_host": "smtp.fastmail.com",
        "smtp_port": 465,
        "smtp_security": "ssl",
        "note": "Create an App Password with IMAP + SMTP access in Fastmail Settings.",
    },
    "icloud": {
        "label": "iCloud Mail",
        "imap_host": "imap.mail.me.com",
        "imap_port": 993,
        "smtp_host": "smtp.mail.me.com",
        "smtp_port": 587,
        "smtp_security": "starttls",
        "note": "Use an Apple App-Specific Password from appleid.apple.com.",
    },
    "outlook": {
        "label": "Outlook / Office 365",
        "imap_host": "outlook.office365.com",
        "imap_port": 993,
        "smtp_host": "smtp.office365.com",
        "smtp_port": 587,
        "smtp_security": "starttls",
        "note": "Requires IMAP/SMTP AUTH enabled on the mailbox.",
    },
    "qq": {
        "label": "QQ Mail (授权码)",
        "imap_host": "imap.qq.com",
        "imap_port": 993,
        "smtp_host": "smtp.qq.com",
        "smtp_port": 465,
        "smtp_security": "ssl",
        "note": "Enable IMAP/SMTP in QQ Mail settings and use the authorization code.",
    },
    "aliyun": {
        "label": "Aliyun Enterprise Mail (阿里企业邮箱)",
        "imap_host": "imap.qiye.aliyun.com",
        "imap_port": 993,
        "smtp_host": "smtp.qiye.aliyun.com",
        "smtp_port": 465,
        "smtp_security": "ssl",
        "note": "Use the dedicated mailbox password or client auth password.",
    },
    "custom": {
        "label": "Custom IMAP/SMTP Server",
        "imap_host": "",
        "imap_port": 993,
        "smtp_host": "",
        "smtp_port": 465,
        "smtp_security": "ssl",
        "note": "Works with Proton Bridge, self-hosted Mailcow/Stalwart/Dovecot, etc.",
    },
}

DEFAULT_CONFIG: Dict[str, Any] = {
    "email": "",
    "display_name": "MailCode Agent",
    "dynamic_sender_name": True,
    "password": "",
    "imap_host": "",
    "imap_port": 993,
    "imap_folder": "INBOX",
    "smtp_host": "",
    "smtp_port": 465,
    "smtp_security": "ssl",  # "ssl" | "starttls" | "none"
    "allowed_senders": [],
    "require_auth_pass": "none",  # "none" | "dmarc" | "dkim" | "spf" | "dkim,dmarc"
    "workspace": str(Path.cwd()),
    "workspaces": {},  # Optional named repos: {"backend": "~/proj"} or {"prod": {"path": "~/prod", "readonly": true}}
    "tasks_dir": str(DEFAULT_DATA_DIR / "tasks"),
    "state_db": str(DEFAULT_DB_PATH),
    "locale": "en",  # "en" | "zh"
    "default_provider": "claude",
    "default_model": "",
    "default_mode": "auto",  # "auto" | "plan"
    "providers": {
        "claude": {
            "bin": "claude",
            "default_model": "",
            "permission_mode": "acceptEdits",
            "extra_args": [],
        },
        "codex": {
            "bin": "codex",
            "default_model": "",
            "sandbox": "workspace-write",
            "extra_args": [],
        },
        "opencode": {
            "bin": "opencode",
            "default_model": "",
            "auto_approve": True,
            "extra_args": [],
        },
        "gemini": {
            "bin": "gemini",
            "default_model": "",
            "approval_mode": "auto_edit",
            "extra_args": [],
        },
        "agy": {
            "bin": "agy",
            "default_model": "",
            "mode": "auto",
            "extra_args": [],
        },
        "custom": {
            "command": [],
            "resume_command": [],
            "output_format": "text",
            "json_response_key": "response",
            "json_session_key": "session_id",
        },
    },
    "model_aliases": {
        "fast": "",
        "balanced": "",
        "deep": "",
        "opus": "opus",
        "sonnet": "sonnet",
        "haiku": "haiku",
    },
    "agent_timeout_seconds": 1800,
    "poll_interval_seconds": 15,
    "use_imap_idle": True,
    "imap_idle_renew_seconds": 600,
    "max_workers": 3,
    "smart_ack_delay_seconds": 180,
    "max_attach_mb": 20,
    "max_inline_image_mb": 5,
    "max_inline_images": 4,
    "large_file_hook": "",  # Optional shell command receiving file path as $1, printing URL to stdout
    "large_file_ttl_hours": 72,
    "voice_transcribe_hook": "",  # "" (disabled) | "auto" (local whisper) | custom shell command
    "max_inline_prompt_chars": 16000,  # Spill longer email bodies to task_dir/email_body.txt to prevent ARG_MAX errors
    "include_git_diff": True,
    "git_diff_max_lines": 120,
    "extra_system_prompt": "",
    "safety_guardrails": True,
}


def resolve_secret(value: str) -> str:
    """Resolve plain values or `env:VAR_NAME` references."""
    if not value:
        return ""
    if value.startswith("env:"):
        env_key = value[4:].strip()
        return os.environ.get(env_key, "")
    return value


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    merged: Dict[str, Any] = dict(base)
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], val)
        else:
            merged[key] = val
    return merged


def resolve_config_path(explicit: Optional[str] = None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    env_path = os.environ.get("MAILCODE_CONFIG")
    if env_path:
        return Path(env_path).expanduser().resolve()
    return DEFAULT_CONFIG_PATH


def load_config(
    config_path: Optional[str] = None, *, require_auth: bool = True
) -> Dict[str, Any]:
    path = resolve_config_path(config_path)
    if not path.exists():
        raise FileNotFoundError(
            f"Config file not found: {path}. Run `mailcode init` first."
        )
    user_cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg = _deep_merge(DEFAULT_CONFIG, user_cfg)

    # Expand user home in path fields
    for pkey in ("workspace", "tasks_dir", "state_db"):
        if cfg.get(pkey):
            cfg[pkey] = str(Path(str(cfg[pkey])).expanduser())

    raw_workspaces = cfg.get("workspaces") or {}
    normalized_ws: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw_workspaces, dict):
        for raw_k, raw_v in raw_workspaces.items():
            key = str(raw_k).strip().lower()
            if not key:
                continue
            if isinstance(raw_v, str) and raw_v.strip():
                normalized_ws[key] = {
                    "path": str(Path(raw_v.strip()).expanduser()),
                    "readonly": False,
                    "provider": "",
                    "model": "",
                }
            elif isinstance(raw_v, dict) and str(raw_v.get("path") or "").strip():
                normalized_ws[key] = {
                    "path": str(Path(str(raw_v["path"]).strip()).expanduser()),
                    "readonly": bool(raw_v.get("readonly", False)),
                    "provider": str(raw_v.get("provider") or "").strip().lower(),
                    "model": str(raw_v.get("model") or "").strip(),
                }
    cfg["workspaces"] = normalized_ws

    cfg["_config_path"] = str(path)
    cfg["_resolved_password"] = resolve_secret(str(cfg.get("password") or ""))

    if require_auth:
        missing: List[str] = []
        for req in ("email", "imap_host", "smtp_host"):
            if not str(cfg.get(req) or "").strip():
                missing.append(req)
        if not cfg["_resolved_password"]:
            missing.append("password (or env var referenced by env:VAR)")
        if missing:
            raise ValueError(f"Incomplete config ({path}): missing {', '.join(missing)}")

    return cfg
