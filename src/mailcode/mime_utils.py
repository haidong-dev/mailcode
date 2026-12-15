"""MIME decoding, quoted-reply stripping, and attachment/inline-media extraction."""

from __future__ import annotations

import email.header
import email.message
import email.utils
import html
import mimetypes
import re
from pathlib import Path
from typing import List, Optional, Tuple


def extract_plus_tag(msg: email.message.Message, bot_email: str) -> Optional[str]:
    """
    Extract subaddressing `+tag` directed to the agent mailbox, e.g.
    `agent+backend@example.com` -> `"backend"`.
    Checks Delivered-To, X-Original-To, Envelope-To, To, and Cc headers.
    """
    bot_clean = (bot_email or "").strip().lower()
    if "@" not in bot_clean:
        return None
    bot_local, bot_domain = bot_clean.split("@", 1)
    bot_base = bot_local.split("+", 1)[0]

    header_values: List[str] = []
    for hdr in ("Delivered-To", "X-Original-To", "Envelope-To", "To", "Cc"):
        header_values.extend(msg.get_all(hdr) or [])

    for _, addr in email.utils.getaddresses(header_values):
        low = (addr or "").strip().lower()
        if "@" not in low:
            continue
        local, domain = low.split("@", 1)
        if domain != bot_domain or "+" not in local:
            continue
        base, tag = local.split("+", 1)
        if base == bot_base and tag.strip():
            return tag.strip()
    return None


def verify_email_auth(msg: email.message.Message, requirement: str) -> Tuple[bool, str]:
    """
    Verify RFC 8601 Authentication-Results / ARC-Authentication-Results headers.
    `requirement` can be "none", "dmarc", "dkim", "spf", or comma-separated (e.g. "dkim,dmarc").
    Returns (passed, detail_message).
    """
    req_raw = (requirement or "none").strip().lower()
    if not req_raw or req_raw == "none":
        return True, ""

    required_checks = [
        item.strip() for item in req_raw.split(",") if item.strip() in ("dmarc", "dkim", "spf")
    ]
    if not required_checks:
        return True, ""

    auth_headers = (msg.get_all("Authentication-Results") or []) + (
        msg.get_all("ARC-Authentication-Results") or []
    )
    if not auth_headers:
        return False, f"missing Authentication-Results header (required: {','.join(required_checks)})"

    combined = " ; ".join(re.sub(r"\s+", " ", str(h)) for h in auth_headers).lower()
    missing: List[str] = []
    for check in required_checks:
        if not re.search(rf"\b{check}\s*=\s*pass\b", combined):
            missing.append(check)

    if missing:
        return False, f"failed {', '.join(missing)}=pass in Authentication-Results"
    return True, "ok"


def format_size(num: int) -> str:
    if num >= 1024 * 1024 * 1024:
        return f"{num / (1024 * 1024 * 1024):.2f} GB"
    if num >= 1024 * 1024:
        return f"{num / (1024 * 1024):.1f} MB"
    if num >= 1024:
        return f"{num / 1024:.1f} KB"
    return f"{num} B"


def guess_mime(file_path: Path) -> Tuple[str, str]:
    ext = file_path.suffix.lower()
    overrides = {
        ".mp4": ("video", "mp4"),
        ".mov": ("video", "quicktime"),
        ".m4v": ("video", "x-m4v"),
        ".webm": ("video", "webm"),
        ".webp": ("image", "webp"),
        ".heic": ("image", "heic"),
        ".md": ("text", "markdown"),
        ".pdf": ("application", "pdf"),
    }
    if ext in overrides:
        return overrides[ext]
    ctype, _ = mimetypes.guess_type(str(file_path))
    if ctype and "/" in ctype:
        main, sub = ctype.split("/", 1)
        return main, sub
    return "application", "octet-stream"


def decode_mime_header(value: Optional[str]) -> str:
    if not value:
        return ""
    parts = email.header.decode_header(value)
    out: List[str] = []
    for chunk, charset in parts:
        if isinstance(chunk, bytes):
            enc = charset or "utf-8"
            try:
                out.append(chunk.decode(enc, errors="replace"))
            except LookupError:
                out.append(chunk.decode("utf-8", errors="replace"))
        else:
            out.append(str(chunk))
    return "".join(out).strip()


def html_to_plain(raw_html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", "", raw_html)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|tr|h[1-6])>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def strip_quoted_reply(text: str) -> str:
    """
    Strip quoted reply history from Apple Mail, Gmail, Outlook, Thunderbird,
    Fastmail, and Foxmail (for follow-up replies only; never applied to forwarded new threads).
    """
    if not text:
        return ""
    markers = [
        r"(?m)^-{4,}\s*Original Message\s*-{4,}",
        r"(?m)^-{4,}\s*原始邮件\s*-{4,}",
        r"(?m)^From:\s*.*$",
        r"(?m)^发件人[:：]\s*.*$",
        r"(?m)^On .+ wrote:\s*$",
        r"(?m)^在\s*\d{4}.+写道[:：]\s*$",
        r"(?m)^_{10,}\s*$",
    ]
    cleaned = text.replace("\r\n", "\n")
    for pat in markers:
        m = re.search(pat, cleaned)
        if m:
            before = cleaned[: m.start()].strip()
            if before:
                cleaned = before
                break

    lines = cleaned.splitlines()
    while lines and (lines[-1].strip().startswith(">") or lines[-1].strip() == ""):
        lines.pop()
    result = "\n".join(lines).strip()
    return result if result else text.strip()


def _infer_inline_filename(ctype: str, index: int) -> str:
    ext = mimetypes.guess_extension(ctype) or ""
    if ext == ".jpe":
        ext = ".jpg"
    if not ext:
        sub = ctype.split("/")[-1] if "/" in ctype else "bin"
        sub = re.sub(r"[^a-z0-9]+", "", sub.lower()) or "bin"
        ext = f".{sub}"
    prefix = ctype.split("/")[0] if "/" in ctype else "inline"
    return f"inline_{prefix}_{index}{ext}"


def extract_body_and_attachments(
    msg: email.message.Message, attach_dir: Path
) -> Tuple[str, str, List[Path]]:
    """
    Extract plain text body, quote-stripped reply body, and saved attachments/inline media.
    Returns (raw_text, stripped_reply_text, saved_attachment_paths).
    """
    plain_parts: List[str] = []
    html_parts: List[str] = []
    saved_files: List[Path] = []
    inline_counter = 0

    if msg.is_multipart():
        for part in msg.walk():
            if part.is_multipart():
                continue
            ctype = (part.get_content_type() or "").lower()
            disp = (part.get_content_disposition() or "").lower()
            raw_filename = part.get_filename()
            filename = decode_mime_header(raw_filename) if raw_filename else ""

            is_media = ctype.startswith(("image/", "video/", "audio/"))
            is_attachment = (
                disp == "attachment"
                or (bool(filename) and ctype not in ("text/plain", "text/html"))
                or is_media
            )
            if is_attachment:
                payload = part.get_payload(decode=True)
                if payload is not None and len(payload) > 0:
                    attach_dir.mkdir(parents=True, exist_ok=True)
                    if not filename:
                        inline_counter += 1
                        filename = _infer_inline_filename(ctype, inline_counter)
                    safe_name = re.sub(r"[^\w.\-\u4e00-\u9fff]+", "_", filename).strip("._") or f"file_{inline_counter}"
                    dest = attach_dir / safe_name
                    counter = 1
                    while dest.exists():
                        dest = attach_dir / f"{dest.stem}_{counter}{dest.suffix}"
                        counter += 1
                    dest.write_bytes(payload)
                    saved_files.append(dest)
                continue

            if ctype == "text/plain":
                payload = part.get_payload(decode=True)
                if payload is not None:
                    cs = part.get_content_charset() or "utf-8"
                    try:
                        plain_parts.append(payload.decode(cs, errors="replace"))
                    except LookupError:
                        plain_parts.append(payload.decode("utf-8", errors="replace"))
            elif ctype == "text/html":
                payload = part.get_payload(decode=True)
                if payload is not None:
                    cs = part.get_content_charset() or "utf-8"
                    try:
                        html_parts.append(payload.decode(cs, errors="replace"))
                    except LookupError:
                        html_parts.append(payload.decode("utf-8", errors="replace"))
    else:
        ctype = (msg.get_content_type() or "text/plain").lower()
        payload = msg.get_payload(decode=True)
        if payload is not None:
            cs = msg.get_content_charset() or "utf-8"
            try:
                decoded = payload.decode(cs, errors="replace")
            except LookupError:
                decoded = payload.decode("utf-8", errors="replace")
            if ctype == "text/html":
                html_parts.append(decoded)
            else:
                plain_parts.append(decoded)

    if plain_parts:
        raw_text = "\n\n".join(p.strip() for p in plain_parts if p.strip())
    elif html_parts:
        raw_text = html_to_plain("\n\n".join(html_parts))
    else:
        raw_text = ""

    stripped = strip_quoted_reply(raw_text)
    return raw_text, stripped, saved_files
