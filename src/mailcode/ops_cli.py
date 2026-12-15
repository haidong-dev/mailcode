"""Local simulation (`mailcode simulate`), task ledger (`mailcode history`), and cleanup (`mailcode clean`)."""

from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import time
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from mailcode.bridge import build_agent_prompt, parse_directives
from mailcode.git_diff import capture_git_snapshot, collect_git_diff, collect_working_tree_diff
from mailcode.mime_utils import format_size
from mailcode.providers import RunRequest, create_provider
from mailcode.renderer import render_email_html
from mailcode.state import StateStore


def _parse_age_spec(spec: str) -> timedelta:
    """Parse durations like '30d', '12h', '7d', '45m'."""
    s = (spec or "").strip().lower()
    m = re.match(r"^(\d+)\s*([dhm]?)$", s)
    if not m:
        raise ValueError(f"Invalid duration '{spec}'. Use e.g. 30d, 12h, or 45m.")
    val = int(m.group(1))
    unit = m.group(2) or "d"
    if unit == "d":
        return timedelta(days=val)
    if unit == "h":
        return timedelta(hours=val)
    return timedelta(minutes=val)


def _dir_size(path: Path) -> int:
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


def run_simulate(
    cfg: Dict[str, Any],
    *,
    subject: str,
    body: str = "",
    to_addr: str = "",
    workspace_override: str = "",
    provider_override: str = "",
    dry_run: bool = False,
    out_html: str = "",
    open_browser: bool = False,
    attachments: Optional[List[str]] = None,
) -> int:
    """
    Simulate an inbound MailCode email locally without needing an IMAP/SMTP mailbox.
    Great for testing routing, workspace policies, Git Diff cards, and HTML rendering in 10 seconds.
    """
    sim_cfg = dict(cfg)
    if workspace_override:
        sim_cfg["workspace"] = str(Path(workspace_override).expanduser().resolve())
    if provider_override:
        sim_cfg["default_provider"] = provider_override

    plus_tag: Optional[str] = None
    if to_addr and "+" in to_addr and "@" in to_addr:
        local = to_addr.split("@", 1)[0]
        plus_tag = local.split("+", 1)[1].strip() or None

    directives = parse_directives(subject, sim_cfg, plus_tag=plus_tag)

    print("=== MailCode Local Simulation ===")
    print(f"  Subject:   {subject}")
    print(f"  Provider:  {directives.provider_name}")
    print(f"  Model:     {directives.model_id or '(default)'}")
    print(f"  Mode:      {directives.mode}" + (" (enforced by workspace policy)" if directives.readonly_enforced else ""))
    print(f"  Workspace: {directives.workspace_path}" + (f" [{directives.workspace_key}]" if directives.workspace_key else ""))

    resolved_att: List[Path] = []
    for raw in attachments or []:
        p = Path(raw).expanduser().resolve()
        if not p.is_file():
            print(f"Error: attachment not found: {raw}", file=sys.stderr)
            return 2
        resolved_att.append(p)

    with tempfile.TemporaryDirectory(prefix="mailcode-sim-") as tmp:
        task_dir = Path(tmp)
        outbox_dir = task_dir / "outbox"
        outbox_dir.mkdir(parents=True, exist_ok=True)

        prompt = build_agent_prompt(
            cfg=sim_cfg,
            sender_addr="local-sim@example.com",
            subject=subject,
            user_body=body,
            is_followup=False,
            attachments=resolved_att,
            outbox_dir=outbox_dir,
            task_dir=task_dir,
        )

        git_diff_data: Optional[Dict[str, Any]] = None
        duration = 0.0
        ok = True
        session_id: Optional[str] = "sim-session-preview"

        if dry_run:
            _, git_diff_data = collect_working_tree_diff(
                directives.workspace_path,
                max_lines=int(sim_cfg.get("git_diff_max_lines", 120)),
            )
            response_md = (
                "Dry-run simulation succeeded (no CLI agent was invoked).\n\n"
                "## Resolved Routing\n\n"
                "| Field | Value |\n"
                "| :--- | :--- |\n"
                f"| Provider | `{directives.provider_name}` |\n"
                f"| Mode | `{directives.mode}` |\n"
                f"| Workspace | `{directives.workspace_path}` |\n"
                f"| Prompt size | `{len(prompt):,} chars` |\n\n"
                "> [!TIP]\n"
                "> Omit `--dry-run` to invoke your real local CLI agent and inspect its live reply & Git Diff card."
            )
        else:
            git_before = capture_git_snapshot(directives.workspace_path)
            provider = create_provider(directives.provider_name, sim_cfg)
            avail, detail = provider.is_available()
            if not avail:
                print(f"Error: provider `{directives.provider_name}` is not available ({detail}).", file=sys.stderr)
                return 1
            print(f"\nInvoking `{directives.provider_name}` ({detail})...")
            result = provider.run(
                RunRequest(
                    prompt=prompt,
                    workspace=directives.workspace_path,
                    outbox_dir=outbox_dir,
                    model=directives.model_id,
                    mode=directives.mode,
                    timeout_seconds=int(sim_cfg.get("agent_timeout_seconds", 1800)),
                    attachments=resolved_att,
                    locale=str(sim_cfg.get("locale") or "en"),
                )
            )
            response_md = result.response_text
            ok = result.ok
            duration = result.duration_seconds
            session_id = result.session_id
            git_diff_data = collect_git_diff(
                directives.workspace_path,
                git_before,
                max_lines=int(sim_cfg.get("git_diff_max_lines", 120)),
            )
            print(f"\n--- Agent Response ({'OK' if ok else 'ERROR'}, {duration:.1f}s) ---")
            print(response_md)

        outbox_files = sorted(
            p for p in outbox_dir.rglob("*") if p.is_file() and not p.name.startswith(".")
        )
        attachments_meta = [
            {"name": p.name, "size": format_size(p.stat().st_size)} for p in outbox_files
        ]

        html_doc = render_email_html(
            response_md,
            subject=subject,
            session_marker=f"[MailCode-Session: {directives.provider_name}:{session_id}]" if session_id else None,
            ok=ok,
            model_label=directives.display_label,
            duration_seconds=duration if not dry_run else None,
            brand_name=str(sim_cfg.get("display_name") or "MailCode Agent"),
            git_diff=git_diff_data,
            attachments=attachments_meta,
            locale=str(sim_cfg.get("locale") or "en"),
        )

        if out_html:
            dest = Path(out_html).expanduser().resolve()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(html_doc, encoding="utf-8")
            print(f"\nSaved rendered HTML email preview to: {dest}")
            if open_browser:
                webbrowser.open(dest.as_uri())
        elif open_browser:
            dest = Path(tempfile.gettempdir()) / f"mailcode-preview-{int(time.time())}.html"
            dest.write_text(html_doc, encoding="utf-8")
            print(f"\nOpened HTML email preview in browser: {dest}")
            webbrowser.open(dest.as_uri())

    return 0 if ok else 1


def run_history(cfg: Dict[str, Any], *, limit: int = 20, as_json: bool = False) -> int:
    db_path = Path(cfg["state_db"])
    if not db_path.exists():
        print(f"No history yet (state database does not exist: {db_path}).")
        return 0

    store = StateStore(db_path)
    try:
        rows = store.list_history(limit=max(1, limit))
    finally:
        store.close()

    if as_json:
        payload = [
            {
                "created_at": ts,
                "status": st,
                "provider": prov,
                "session_id": sid,
                "sender": sender,
                "subject": subj,
            }
            for ts, st, prov, sid, sender, subj in rows
        ]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if not rows:
        print("No recorded MailCode tasks yet.")
        return 0

    print(f"{'Time':<17} {'Status':<18} {'Provider':<10} {'Subject'}")
    print("-" * 80)
    for ts, st, prov, _sid, _sender, subj in rows:
        short_ts = ts.replace("T", " ")[:16]
        short_subj = subj if len(subj) <= 44 else subj[:41] + "..."
        print(f"{short_ts:<17} {st:<18} {prov:<10} {short_subj}")
    return 0


def run_clean(cfg: Dict[str, Any], *, older_than: str = "30d", dry_run: bool = False) -> int:
    try:
        delta = _parse_age_spec(older_than)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    tasks_dir = Path(cfg["tasks_dir"])
    if not tasks_dir.is_dir():
        print(f"Nothing to clean (tasks directory does not exist: {tasks_dir}).")
        return 0

    cutoff_ts = (datetime.now() - delta).timestamp()
    removed_count = 0
    reclaimed_bytes = 0

    for entry in sorted(tasks_dir.iterdir()):
        try:
            mtime = entry.stat().st_mtime
        except OSError:
            continue
        if mtime >= cutoff_ts:
            continue

        size = _dir_size(entry) if entry.is_dir() else entry.stat().st_size
        action = "[dry-run] Would remove" if dry_run else "Removed"
        print(f"{action}: {entry.name} ({format_size(size)})")
        if not dry_run:
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)
        removed_count += 1
        reclaimed_bytes += size

    verb = "Would reclaim" if dry_run else "Reclaimed"
    print(f"\nDone: {removed_count} item(s), {verb} {format_size(reclaimed_bytes)} (older than {older_than}).")
    return 0
