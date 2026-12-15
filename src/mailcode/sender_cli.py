"""Outbound CLI (`mailcode send`) that binds outbound messages into MailCode's reply context."""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from mailcode.mailer import send_email
from mailcode.mime_utils import format_size
from mailcode.state import StateStore


def run_send(
    cfg: Dict[str, Any],
    *,
    files: List[str],
    subject: str = "",
    body: str = "",
    body_file: str = "",
    to_addr: str = "",
    provider: str = "",
    session_id: str = "",
    model_label: str = "",
) -> int:
    allowed = [str(s).strip() for s in (cfg.get("allowed_senders") or []) if str(s).strip()]
    recipient = to_addr.strip() or (allowed[0] if allowed else str(cfg["email"]))

    resolved_files: List[Path] = []
    for raw in files:
        p = Path(raw).expanduser().resolve()
        if not p.is_file():
            print(f"Error: file not found: {raw}", file=sys.stderr)
            return 2
        resolved_files.append(p)

    body_md = ""
    if body_file:
        bf = Path(body_file).expanduser().resolve()
        if not bf.is_file():
            print(f"Error: body file not found: {body_file}", file=sys.stderr)
            return 2
        body_md = bf.read_text(encoding="utf-8").strip()
    elif body:
        body_md = body.strip()
    elif not sys.stdin.isatty() and not resolved_files:
        body_md = sys.stdin.read().strip()

    if not body_md and not resolved_files:
        print("Error: provide at least one file, --body, --body-file, or stdin.", file=sys.stderr)
        return 2

    if not subject:
        if len(resolved_files) == 1:
            subject = f"File: {resolved_files[0].name}"
        elif len(resolved_files) > 1:
            subject = f"{len(resolved_files)} files: {resolved_files[0].name} ..."
        else:
            subject = f"Brief ({dt.datetime.now().strftime('%Y-%m-%d %H:%M')})"

    if not body_md and resolved_files:
        lines = [f"- `{p.name}` ({format_size(p.stat().st_size)})" for p in resolved_files]
        body_md = "Delivered files:\n\n" + "\n".join(lines)

    msg_id, attached, linked, host_only = send_email(
        cfg,
        to_addr=recipient,
        subject=subject,
        body_md=body_md,
        is_reply=False,
        provider=provider or None,
        session_id=session_id or None,
        ok=True,
        model_label=model_label or "Outbound",
        outbox_files=resolved_files,
        custom_headers={"Reply-To": str(cfg["email"])},
    )

    # Register outbound context so replying to this email seamlessly starts a Q&A or resumes session
    store = StateStore(Path(cfg["state_db"]))
    try:
        if session_id:
            prov = provider or str(cfg.get("default_provider") or "claude")
            store.record_thread(msg_id, prov, session_id, subject)
        store.record_outbound_context(msg_id, subject, body_md)
    finally:
        store.close()

    print(f"Sent to {recipient}")
    print(f"  Subject: {subject}")
    print(f"  Message-ID: {msg_id}")
    for p, sz in attached:
        print(f"  [attached] {p.name} ({format_size(sz)})")
    for item in linked:
        print(f"  [link]     {item['name']} ({item['size']}) -> {item['url']}")
    for item in host_only:
        print(f"  [host]     {item['name']} ({item['size']}) -> {item['path']}")
    return 0
