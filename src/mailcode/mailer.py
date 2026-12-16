"""SMTP transport (SSL & STARTTLS), inline CID previews, attachments, and pluggable large-file hook."""

from __future__ import annotations

import email.utils
import logging
import re
import shlex
import smtplib
import ssl
import subprocess
import uuid
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from mailcode.i18n import t
from mailcode.mime_utils import format_size, guess_mime
from mailcode.renderer import render_email_html

log = logging.getLogger("mailcode.mailer")

INLINE_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}

_SUBJECT_PREFIX_RE = re.compile(r"^(?:(?:re|fwd|fw|回复|转发|答复)\s*[:：]\s*)+", flags=re.I)
_ROUTING_TAG_RE = re.compile(
    r"\[(?:"
    r"claude|claude-code|codex|opencode|gemini|agy|antigravity|custom"
    r"|plan|readonly|read-only|只读|方案"
    r"|fast|balanced|deep|opus|sonnet|haiku|快|均衡|深|顶"
    r"|(?:model|repo|ws|workspace|provider)\s*:\s*[^\]\s]+"
    r")\]",
    flags=re.I,
)


def strip_subject_prefixes(subject: str) -> str:
    """Strip stacked reply/forward prefixes (Re:/Fwd:/回复：/转发：/答复：) to normalize subject threading."""
    if not subject:
        return ""
    return _SUBJECT_PREFIX_RE.sub("", subject.strip()).strip()


def build_sender_display_name(
    subject: str,
    default_name: str = "MailCode Agent",
    *,
    enabled: bool = True,
    max_len: int = 36,
) -> str:
    """
    Build a dynamic From display name from the task subject so mobile mail clients
    (which bold line 1 as the sender name) highlight the task title instead of repeating the bot name.
    """
    fallback = (default_name or "MailCode Agent").strip() or "MailCode Agent"
    if not enabled:
        return fallback
    clean = strip_subject_prefixes(subject)
    clean = _ROUTING_TAG_RE.sub("", clean)
    clean = re.sub(r"[\r\n\t<>\"']+", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    if not clean:
        return fallback
    if len(clean) > max_len:
        clean = clean[: max_len - 1].rstrip() + "…"
    return clean


def run_large_file_hook(hook_cmd: str, file_path: Path) -> Optional[str]:
    """
    Execute an optional user-configured shell hook to upload oversized files.
    The hook receives the file path as the first positional argument ($1) or via `{file}` placeholder,
    and prints an HTTP(S) URL to stdout.
    """
    cmd_str = (hook_cmd or "").strip()
    if not cmd_str:
        return None
    try:
        if "{file}" in cmd_str:
            rendered = cmd_str.replace("{file}", shlex.quote(str(file_path)))
            proc = subprocess.run(
                rendered, shell=True, capture_output=True, text=True, timeout=180
            )
        else:
            argv = shlex.split(cmd_str) + [str(file_path)]
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=180)
        if proc.returncode != 0:
            log.warning(
                "large_file_hook failed (exit %d) for %s: %s",
                proc.returncode,
                file_path.name,
                (proc.stderr or proc.stdout).strip()[:300],
            )
            return None
        for line in proc.stdout.splitlines():
            candidate = line.strip()
            if candidate.startswith(("http://", "https://")):
                return candidate
    except Exception as exc:
        log.warning("large_file_hook exception for %s: %s", file_path.name, exc)
    return None


def open_smtp_connection(cfg: Dict[str, Any], timeout: int = 120) -> smtplib.SMTP:
    host = str(cfg["smtp_host"])
    port = int(cfg.get("smtp_port", 465))
    security = str(cfg.get("smtp_security") or ("starttls" if port == 587 else "ssl")).lower()
    ctx = ssl.create_default_context()

    if security == "ssl":
        smtp: smtplib.SMTP = smtplib.SMTP_SSL(host, port, context=ctx, timeout=timeout)
    elif security == "starttls":
        smtp = smtplib.SMTP(host, port, timeout=timeout)
        smtp.ehlo()
        smtp.starttls(context=ctx)
        smtp.ehlo()
    else:
        smtp = smtplib.SMTP(host, port, timeout=timeout)
        smtp.ehlo()

    smtp.login(str(cfg["email"]), str(cfg["_resolved_password"]))
    return smtp


def send_email(
    cfg: Dict[str, Any],
    *,
    to_addr: str,
    subject: str,
    body_md: str,
    orig_message_id: str = "",
    orig_references: str = "",
    is_reply: bool = True,
    provider: Optional[str] = None,
    session_id: Optional[str] = None,
    ok: bool = True,
    status_badge: Optional[str] = None,
    model_label: str = "",
    duration_seconds: Optional[float] = None,
    git_diff: Optional[Dict[str, Any]] = None,
    outbox_files: Optional[Sequence[Path]] = None,
    footer_note: Optional[str] = None,
    custom_headers: Optional[Dict[str, str]] = None,
) -> Tuple[str, List[Tuple[Path, int]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Send an HTML + plain-text email with attachments, inline image previews, and optional large-file hook.
    Returns (message_id, attached_files, linked_meta, host_only_meta).
    """
    locale = str(cfg.get("locale") or "en")
    raw_subject = (subject or "").strip()
    clean_base = strip_subject_prefixes(raw_subject) or t(locale, "default_reply_subject")
    if is_reply:
        final_subject = f"Re: {clean_base}"
    else:
        final_subject = raw_subject or t(locale, "default_reply_subject")
    clean_subject = clean_base

    domain = str(cfg["email"]).split("@")[-1] or "localhost"
    new_msg_id = f"<mailcode-{uuid.uuid4().hex}@{domain}>"

    max_attach_mb = float(cfg.get("max_attach_mb", 20))
    max_attach_bytes = int(max_attach_mb * 1024 * 1024)
    max_inline_img_bytes = int(float(cfg.get("max_inline_image_mb", 5)) * 1024 * 1024)
    max_inline_images = int(cfg.get("max_inline_images", 4))
    hook_cmd = str(cfg.get("large_file_hook") or "").strip()
    ttl_hours = int(cfg.get("large_file_ttl_hours", 72))

    attached_files: List[Tuple[Path, int]] = []
    inline_images_meta: List[Dict[str, Any]] = []
    inline_image_payloads: List[Tuple[Path, str, str, str]] = []
    linked_meta: List[Dict[str, Any]] = []
    host_only_meta: List[Dict[str, Any]] = []
    used_bytes = 0

    for fpath in outbox_files or []:
        if not fpath.is_file():
            continue
        size = fpath.stat().st_size
        if size <= 0:
            continue
        if used_bytes + size <= max_attach_bytes:
            attached_files.append((fpath, size))
            used_bytes += size
            if (
                fpath.suffix.lower() in INLINE_IMAGE_EXTS
                and size <= max_inline_img_bytes
                and len(inline_image_payloads) < max_inline_images
                and used_bytes + size <= max_attach_bytes
            ):
                cid = f"img-{uuid.uuid4().hex[:12]}@{domain}"
                main, sub = guess_mime(fpath)
                inline_image_payloads.append((fpath, cid, main, sub))
                inline_images_meta.append(
                    {"name": fpath.name, "size": format_size(size), "cid": cid}
                )
                used_bytes += size
        else:
            url = run_large_file_hook(hook_cmd, fpath) if hook_cmd else None
            if url:
                linked_meta.append(
                    {
                        "name": fpath.name,
                        "size": format_size(size),
                        "url": url,
                        "ttl_hours": ttl_hours,
                    }
                )
            else:
                host_only_meta.append(
                    {
                        "name": fpath.name,
                        "size": format_size(size),
                        "path": str(fpath.resolve()),
                    }
                )

    attachments_meta = [{"name": p.name, "size": format_size(sz)} for p, sz in attached_files]

    session_marker: Optional[str] = None
    if session_id:
        prov_part = f"{provider}:" if provider else ""
        session_marker = f"[MailCode-Session: {prov_part}{session_id}]"

    effective_footer = footer_note or t(locale, "footer_default")

    default_display_name = str(cfg.get("display_name") or "MailCode Agent")
    sender_display_name = build_sender_display_name(
        clean_subject,
        default_name=default_display_name,
        enabled=bool(cfg.get("dynamic_sender_name", True)),
    )

    msg = EmailMessage()
    msg["From"] = email.utils.formataddr((sender_display_name, str(cfg["email"])))
    msg["To"] = to_addr
    msg["Subject"] = final_subject
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = new_msg_id
    msg["X-MailCode-Bridge"] = "1"
    if custom_headers:
        for hk, hv in custom_headers.items():
            msg[hk] = hv

    if orig_message_id:
        msg["In-Reply-To"] = orig_message_id
        refs = [r for r in (orig_references or "").split() if r]
        if orig_message_id not in refs:
            refs.append(orig_message_id)
        msg["References"] = " ".join(refs)

    plain_parts = [(body_md or "").strip()]
    if git_diff:
        fc = git_diff.get("files_count", 0)
        ins = git_diff.get("insertions", 0)
        dels = git_diff.get("deletions", 0)
        files_list = ", ".join(str(x) for x in (git_diff.get("files") or [])[:10])
        plain_parts.append(
            f"\n[{t(locale, 'plain_git_diff')}] {fc} file(s) (+{ins} / -{dels}): {files_list}"
        )
    if attachments_meta:
        plain_parts.append(
            f"\n[{t(locale, 'plain_attachments')}]\n"
            + "\n".join(f"- {a['name']} ({a['size']})" for a in attachments_meta)
        )
    if linked_meta:
        plain_parts.append(
            f"\n[{t(locale, 'plain_links', ttl=ttl_hours)}]\n"
            + "\n".join(f"- {item['name']} ({item['size']}): {item['url']}" for item in linked_meta)
        )
    if host_only_meta:
        plain_parts.append(
            f"\n[{t(locale, 'plain_host_files')}]\n"
            + "\n".join(f"- {item['name']} ({item['size']}): {item['path']}" for item in host_only_meta)
        )
    if session_marker:
        plain_parts.append(f"\n---\n{effective_footer} · {session_marker}")
    else:
        plain_parts.append(f"\n---\n{effective_footer}")

    msg.set_content("\n".join(plain_parts), subtype="plain", charset="utf-8")

    html_content = render_email_html(
        body_md,
        subject=clean_subject,
        session_marker=session_marker,
        ok=ok,
        status_badge=status_badge,
        model_label=model_label,
        duration_seconds=duration_seconds,
        brand_name=str(cfg.get("display_name") or "MailCode Agent"),
        git_diff=git_diff,
        attachments=attachments_meta,
        inline_images=inline_images_meta,
        links=linked_meta,
        host_files=host_only_meta,
        max_attach_mb=max_attach_mb,
        footer_note=effective_footer,
        locale=locale,
    )
    msg.add_alternative(html_content, subtype="html", charset="utf-8")

    if inline_image_payloads:
        html_part = msg.get_body(preferencelist=("html",))
        if html_part is not None:
            for fpath, cid, main, sub in inline_image_payloads:
                html_part.add_related(
                    fpath.read_bytes(),
                    maintype=main,
                    subtype=sub,
                    cid=f"<{cid}>",
                    filename=fpath.name,
                )

    for fpath, _ in attached_files:
        main, sub = guess_mime(fpath)
        msg.add_attachment(
            fpath.read_bytes(),
            maintype=main,
            subtype=sub,
            filename=fpath.name,
        )

    with open_smtp_connection(cfg, timeout=120) as smtp:
        smtp.send_message(msg)

    log.info(
        "Sent email to %s | Subject: %s | Attachments: %d | Links: %d | MsgID: %s",
        to_addr,
        final_subject,
        len(attached_files),
        len(linked_meta),
        new_msg_id,
    )
    return new_msg_id, attached_files, linked_meta, host_only_meta
