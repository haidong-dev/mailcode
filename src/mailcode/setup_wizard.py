"""Interactive `mailcode init` wizard, `mailcode doctor`, and service file generator."""

from __future__ import annotations

import getpass
import imaplib
import json
import os
import platform
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from mailcode.config import DEFAULT_CONFIG, MAIL_PRESETS, resolve_config_path
from mailcode.mailer import open_smtp_connection
from mailcode.providers import create_provider, list_provider_names


def _prompt(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    ans = input(f"{label}{suffix}: ").strip()
    return ans if ans else default


def run_init_wizard(config_path_arg: Optional[str] = None) -> int:
    print("=== MailCode Interactive Setup ===\n")

    preset_keys = list(MAIL_PRESETS.keys())
    print("Choose your email provider preset:")
    for idx, key in enumerate(preset_keys, start=1):
        print(f"  {idx}. {MAIL_PRESETS[key]['label']}")
    choice = _prompt("Select number", "1")
    try:
        preset_key = preset_keys[max(0, min(len(preset_keys) - 1, int(choice) - 1))]
    except ValueError:
        preset_key = "custom"
    preset = MAIL_PRESETS[preset_key]
    print(f"\n> {preset['label']}: {preset['note']}\n")

    email_addr = _prompt("Agent mailbox email address (dedicated inbox recommended)")
    if not email_addr:
        print("Email address is required.")
        return 1

    imap_host = _prompt("IMAP host", str(preset["imap_host"]))
    imap_port = int(_prompt("IMAP port", str(preset["imap_port"])))
    smtp_host = _prompt("SMTP host", str(preset["smtp_host"]))
    smtp_port = int(_prompt("SMTP port", str(preset["smtp_port"])))
    smtp_security = _prompt("SMTP security (ssl / starttls)", str(preset["smtp_security"])).lower()

    allowed_raw = _prompt("Allowed sender email(s), comma-separated (your personal email)")
    allowed_senders = [s.strip() for s in allowed_raw.split(",") if s.strip()]
    if not allowed_senders:
        print("At least one allowed sender email is required for security.")
        return 1

    # Detect installed agent CLIs
    detected: List[str] = []
    for name in list_provider_names():
        if name == "custom":
            continue
        ok, _ = create_provider(name, DEFAULT_CONFIG).is_available()
        if ok:
            detected.append(name)

    default_prov = detected[0] if detected else "claude"
    if detected:
        print(f"\nDetected local coding agent CLIs: {', '.join(detected)}")
    else:
        print("\nNo coding agent CLIs detected on PATH yet (you can install claude/codex/opencode/gemini/agy later).")
    provider_choice = _prompt(
        "Default agent provider (claude / codex / opencode / gemini / agy / custom)",
        default_prov,
    ).lower()

    workspace = _prompt("Default workspace directory", str(Path.cwd()))
    locale = _prompt("Email UI language (en / zh)", "en").lower()
    if locale not in ("en", "zh"):
        locale = "en"

    store_as_env = _prompt(
        "Store password in config.json (chmod 600) or reference env var MAILCODE_PASSWORD? (config / env)",
        "config",
    ).lower()

    password_for_test = ""
    password_stored = ""
    while True:
        password_for_test = getpass.getpass(f"Password / App Password for {email_addr} (hidden): ").strip()
        if not password_for_test:
            print("Password cannot be empty.")
            continue

        print(f"Testing IMAP login ({imap_host}:{imap_port})...")
        try:
            with imaplib.IMAP4_SSL(imap_host, imap_port, timeout=20) as imap:
                imap.login(email_addr, password_for_test)
                _, caps = imap.capability()
                has_idle = any(b"IDLE" in c.upper() for c in (caps or []))
                imap.select("INBOX")
            print(f"  OK: IMAP connected (IDLE={'supported' if has_idle else 'fallback to polling'})")
        except Exception as exc:
            print(f"  FAILED: IMAP login error: {exc}")
            retry = _prompt("Retry password? (y/n)", "y").lower()
            if retry != "y":
                return 1
            continue

        print(f"Testing SMTP login ({smtp_host}:{smtp_port}, {smtp_security})...")
        test_cfg = {
            "email": email_addr,
            "_resolved_password": password_for_test,
            "smtp_host": smtp_host,
            "smtp_port": smtp_port,
            "smtp_security": smtp_security,
        }
        try:
            with open_smtp_connection(test_cfg, timeout=20):
                pass
            print("  OK: SMTP connected")
            break
        except Exception as exc:
            print(f"  FAILED: SMTP login error: {exc}")
            retry = _prompt("Retry password? (y/n)", "y").lower()
            if retry != "y":
                return 1
            continue

    if store_as_env == "env":
        password_stored = "env:MAILCODE_PASSWORD"
    else:
        password_stored = password_for_test

    cfg_path = resolve_config_path(config_path_arg)
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(cfg_path.parent, 0o700)
    except OSError:
        pass

    user_cfg: Dict[str, Any] = {
        "email": email_addr,
        "display_name": "MailCode Agent",
        "password": password_stored,
        "imap_host": imap_host,
        "imap_port": imap_port,
        "smtp_host": smtp_host,
        "smtp_port": smtp_port,
        "smtp_security": smtp_security,
        "allowed_senders": allowed_senders,
        "workspace": str(Path(workspace).expanduser().resolve()),
        "locale": locale,
        "default_provider": provider_choice,
        "use_imap_idle": True,
    }
    cfg_path.write_text(json.dumps(user_cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(cfg_path, 0o600)
    except OSError:
        pass

    print(f"\nSaved config to {cfg_path} (permissions 600).")
    if store_as_env == "env":
        print("Remember to export MAILCODE_PASSWORD before running `mailcode run`.")
    print("\nNext steps:")
    print("  1. Run `mailcode doctor` to verify everything.")
    print("  2. Run `mailcode run` to start the daemon in the foreground.")
    print("  3. Run `mailcode install-service` to generate a macOS launchd / Linux systemd service.")
    return 0


def run_doctor(cfg: Dict[str, Any]) -> int:
    print("=== MailCode Doctor ===\n")
    ok_all = True

    cfg_path = Path(str(cfg.get("_config_path", "")))
    print(f"Config:    {cfg_path}")
    if cfg_path.exists():
        mode = cfg_path.stat().st_mode & 0o777
        if mode & 0o077:
            print(f"  [WARN] Config permissions are {oct(mode)}; recommend `chmod 600 {cfg_path}`")
        else:
            print(f"  [OK]   Config permissions {oct(mode)}")

    ws = Path(str(cfg.get("workspace") or ""))
    if ws.is_dir():
        print(f"Workspace: [OK] {ws}")
    else:
        print(f"Workspace: [FAIL] Directory does not exist: {ws}")
        ok_all = False

    named_ws = cfg.get("workspaces") or {}
    if named_ws:
        print("Named Workspaces (+repo / [repo:name]):")
        for key, raw_val in named_ws.items():
            if isinstance(raw_val, dict):
                raw_path = str(raw_val.get("path") or "")
                ro_flag = " [read-only]" if raw_val.get("readonly") else ""
            else:
                raw_path = str(raw_val)
                ro_flag = ""
            p = Path(raw_path)
            if p.is_dir():
                print(f"  - {key:12s} [OK]   {p}{ro_flag}")
            else:
                print(f"  - {key:12s} [FAIL] {p} (missing){ro_flag}")
                ok_all = False

    voice_hook = str(cfg.get("voice_transcribe_hook") or "").strip()
    if voice_hook:
        print(f"Voice Hook:[OK]   {voice_hook}")

    allowed = cfg.get("allowed_senders") or []
    if allowed:
        print(f"Whitelist: [OK] {', '.join(allowed)}")
    else:
        print("Whitelist: [WARN] allowed_senders is empty — all inbound emails will be ignored.")

    auth_req = str(cfg.get("require_auth_pass") or "none").lower()
    if auth_req == "none":
        print("Auth Check:[INFO] require_auth_pass=none (recommend 'dmarc' for internet-facing mailboxes)")
    else:
        print(f"Auth Check:[OK]   require_auth_pass={auth_req}")

    # Check providers
    print("\nDetected CLI Agents:")
    default_prov = str(cfg.get("default_provider") or "claude")
    for name in list_provider_names():
        prov = create_provider(name, cfg)
        avail, detail = prov.is_available()
        marker = " (default)" if name == default_prov else ""
        status = "OK" if avail else "missing"
        print(f"  - {name:10s} [{status:7s}] {detail}{marker}")
        if name == default_prov and not avail:
            ok_all = False

    # Check IMAP
    print("\nMail Transport:")
    try:
        with imaplib.IMAP4_SSL(
            str(cfg["imap_host"]), int(cfg.get("imap_port", 993)), timeout=20
        ) as imap:
            imap.login(str(cfg["email"]), str(cfg["_resolved_password"]))
            _, caps = imap.capability()
            has_idle = any(b"IDLE" in c.upper() for c in (caps or []))
            imap.select(str(cfg.get("imap_folder") or "INBOX"))
        print(f"  - IMAP: [OK] {cfg['imap_host']}:{cfg.get('imap_port', 993)} (IDLE={'yes' if has_idle else 'no'})")
    except Exception as exc:
        print(f"  - IMAP: [FAIL] {exc}")
        ok_all = False

    # Check SMTP
    try:
        with open_smtp_connection(cfg, timeout=20):
            pass
        print(
            f"  - SMTP: [OK] {cfg['smtp_host']}:{cfg.get('smtp_port', 465)} "
            f"({cfg.get('smtp_security', 'ssl')})"
        )
    except Exception as exc:
        print(f"  - SMTP: [FAIL] {exc}")
        ok_all = False

    print("\nSummary:", "All checks passed." if ok_all else "Some checks failed.")
    return 0 if ok_all else 1


def generate_service_file(
    *,
    config_path: Optional[str] = None,
    system_override: Optional[str] = None,
    write_file: bool = False,
) -> int:
    target_os = (system_override or platform.system()).lower()
    mailcode_bin = shutil.which("mailcode") or f"{sys.executable} -m mailcode"
    cfg_path = resolve_config_path(config_path)
    log_dir = Path.home() / ".local" / "share" / "mailcode" / "logs"

    if target_os in ("darwin", "macos", "mac"):
        if " " in mailcode_bin:
            prog_args = mailcode_bin.split() + ["run", "--config", str(cfg_path)]
        else:
            prog_args = [mailcode_bin, "run", "--config", str(cfg_path)]
        args_xml = "\n".join(f"    <string>{a}</string>" for a in prog_args)
        content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>dev.mailcode.bridge</string>
  <key>ProgramArguments</key>
  <array>
{args_xml}
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>{log_dir}/mailcode.log</string>
  <key>StandardErrorPath</key>
  <string>{log_dir}/mailcode.err.log</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>{Path.home()}/.local/bin:{Path.home()}/.opencode/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
  </dict>
</dict>
</plist>
"""
        dest = Path.home() / "Library" / "LaunchAgents" / "dev.mailcode.bridge.plist"
        if write_file:
            log_dir.mkdir(parents=True, exist_ok=True)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
            print(f"Wrote LaunchAgent to {dest}")
            print("Load it with:")
            print(f'  launchctl bootstrap "gui/$(id -u)" "{dest}"')
        else:
            print(content)
            print(f"# Tip: pass --write to save directly to {dest}")
        return 0

    # Linux systemd --user unit
    exec_cmd = f"{mailcode_bin} run --config {cfg_path}"
    content = f"""[Unit]
Description=MailCode Email <-> CLI Coding Agent Bridge
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart={exec_cmd}
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=default.target
"""
    dest = Path.home() / ".config" / "systemd" / "user" / "mailcode.service"
    if write_file:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        print(f"Wrote systemd user unit to {dest}")
        print("Enable and start it with:")
        print("  systemctl --user daemon-reload && systemctl --user enable --now mailcode.service")
    else:
        print(content)
        print(f"# Tip: pass --write to save directly to {dest}")
    return 0
