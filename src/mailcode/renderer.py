"""
Zero-dependency Markdown-to-Email-HTML renderer for MailCode.
Produces inline-styled, mobile-first HTML cards compatible with
Apple Mail, iOS Mail, Gmail, Outlook, Thunderbird, Fastmail, and Foxmail.
"""

from __future__ import annotations

import html
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from mailcode.i18n import t

FONT_SANS = (
    "-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Hiragino Sans GB',"
    "'Microsoft YaHei','Helvetica Neue',Arial,sans-serif"
)
FONT_MONO = (
    "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Monaco,Consolas,"
    "'Liberation Mono',monospace"
)

ALERT_COLORS: Dict[str, Tuple[str, str, str]] = {
    # type: (accent_color, bg_color, title_color)
    "NOTE": ("#2563EB", "#EFF6FF", "#1D4ED8"),
    "TIP": ("#059669", "#ECFDF5", "#047857"),
    "IMPORTANT": ("#7C3AED", "#F5F3FF", "#6D28D9"),
    "WARNING": ("#D97706", "#FFFBEB", "#B45309"),
    "CAUTION": ("#DC2626", "#FEF2F2", "#B91C1C"),
    "QUOTE": ("#B45309", "#FEFCE8", "#92400E"),
}


def _format_duration(seconds: Optional[float]) -> str:
    if seconds is None:
        return ""
    if seconds < 60:
        return f"{seconds:.1f}s"
    mins, secs = divmod(int(round(seconds)), 60)
    if mins < 60:
        return f"{mins}m {secs:02d}s"
    hours, mins = divmod(mins, 60)
    return f"{hours}h {mins:02d}m"


def _render_inline(raw_text: str) -> str:
    """Render inline Markdown (code, links, bold, italic, strike, bare URLs) safely."""
    if not raw_text:
        return ""

    code_tokens: List[str] = []

    def _stash_code(m: re.Match[str]) -> str:
        code_html = (
            f'<code style="background:#F1F5F9;color:#0F172A;border:1px solid #E2E8F0;'
            f'padding:1px 6px;border-radius:5px;font-family:{FONT_MONO};'
            f'font-size:13px;word-break:break-word;">{html.escape(m.group(1))}</code>'
        )
        idx = len(code_tokens)
        code_tokens.append(code_html)
        return f"\x00CODE{idx}\x00"

    text = re.sub(r"`([^`\n]+)`", _stash_code, raw_text)

    link_tokens: List[str] = []

    def _stash_link(m: re.Match[str]) -> str:
        label = m.group(1).strip()
        url = m.group(2).strip()
        idx = len(link_tokens)

        if url.lower().startswith("file://"):
            display = html.escape(label or url.split("/")[-1])
            badge = (
                f'<span style="display:inline-block;background:#F1F5F9;color:#334155;'
                f'border:1px solid #E2E8F0;border-radius:5px;padding:0 6px;'
                f'font-family:{FONT_MONO};font-size:12.5px;line-height:1.5;">'
                f"{display}</span>"
            )
            link_tokens.append(badge)
            return f"\x00LINK{idx}\x00"

        safe_url = html.escape(url, quote=True)
        safe_label = html.escape(label or url)
        if re.match(r"^(https?://|mailto:)", url, flags=re.I):
            anchor = (
                f'<a href="{safe_url}" target="_blank" '
                f'style="color:#2563EB;text-decoration:none;'
                f'border-bottom:1px solid #BFDBFE;font-weight:500;">{safe_label}</a>'
            )
        else:
            anchor = f"<span>{safe_label}</span>"
        link_tokens.append(anchor)
        return f"\x00LINK{idx}\x00"

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", _stash_link, text)

    escaped = html.escape(text)

    def _autolink(m: re.Match[str]) -> str:
        raw_url = m.group(0)
        trailing = ""
        while raw_url and raw_url[-1] in ".,;:!?)】）。，；：":
            trailing = raw_url[-1] + trailing
            raw_url = raw_url[:-1]
        if not raw_url:
            return m.group(0)
        return (
            f'<a href="{raw_url}" target="_blank" '
            f'style="color:#2563EB;text-decoration:none;'
            f'border-bottom:1px solid #BFDBFE;word-break:break-all;">{raw_url}</a>{trailing}'
        )

    escaped = re.sub(r"https?://[^\s<>\"'\x00]+", _autolink, escaped)

    escaped = re.sub(
        r"\*\*\*([^\*\n]+)\*\*\*",
        r'<strong style="color:#0F172A;font-weight:700;"><em>\1</em></strong>',
        escaped,
    )
    escaped = re.sub(
        r"\*\*([^\*\n]+)\*\*",
        r'<strong style="color:#0F172A;font-weight:650;">\1</strong>',
        escaped,
    )
    escaped = re.sub(
        r"~~([^~\n]+)~~",
        r'<del style="color:#94A3B8;">\1</del>',
        escaped,
    )
    escaped = re.sub(
        r"(?<!\*)\*([^\*\n]+)\*(?!\*)",
        r'<em style="color:#334155;">\1</em>',
        escaped,
    )

    for idx, token_html in enumerate(link_tokens):
        escaped = escaped.replace(f"\x00LINK{idx}\x00", token_html)
    for idx, token_html in enumerate(code_tokens):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", token_html)

    return escaped


def _is_table_separator(line: str) -> bool:
    s = line.strip()
    if "|" not in s:
        return False
    cells = [c.strip() for c in s.strip("|").split("|")]
    if not cells:
        return False
    return all(bool(re.match(r"^:?-{2,}:?$", c)) for c in cells)


def _split_table_row(line: str) -> List[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith(r"\|"):
        s = s[:-1]
    placeholder = "\x00PIPE\x00"
    s = s.replace(r"\|", placeholder)
    return [c.strip().replace(placeholder, "|") for c in s.split("|")]


def _parse_table_alignments(sep_line: str) -> List[str]:
    aligns: List[str] = []
    for cell in _split_table_row(sep_line):
        left = cell.startswith(":")
        right = cell.endswith(":")
        if left and right:
            aligns.append("center")
        elif right:
            aligns.append("right")
        else:
            aligns.append("left")
    return aligns


def _render_table(header_line: str, sep_line: str, body_lines: List[str]) -> str:
    headers = _split_table_row(header_line)
    aligns = _parse_table_alignments(sep_line)
    col_count = max(len(headers), len(aligns))

    def _align(i: int) -> str:
        return aligns[i] if i < len(aligns) else "left"

    th_cells: List[str] = []
    for i in range(col_count):
        cell_text = headers[i] if i < len(headers) else ""
        th_cells.append(
            f'<th align="{_align(i)}" style="padding:10px 12px;text-align:{_align(i)};'
            f'font-size:13px;font-weight:700;color:#0F172A;background:#F8FAFC;'
            f'border-bottom:1.5px solid #E2E8F0;white-space:nowrap;">'
            f"{_render_inline(cell_text)}</th>"
        )

    tr_rows: List[str] = []
    for row_idx, raw_row in enumerate(body_lines):
        cols = _split_table_row(raw_row)
        bg = "#FFFFFF" if row_idx % 2 == 0 else "#FAFBFC"
        border_bottom = "none" if row_idx == len(body_lines) - 1 else "1px solid #F1F5F9"
        td_cells: List[str] = []
        for i in range(col_count):
            val = cols[i] if i < len(cols) else ""
            td_cells.append(
                f'<td align="{_align(i)}" style="padding:9px 12px;text-align:{_align(i)};'
                f'font-size:13.5px;line-height:1.6;color:#334155;background:{bg};'
                f'border-bottom:{border_bottom};vertical-align:top;">'
                f"{_render_inline(val)}</td>"
            )
        tr_rows.append(f"<tr>{''.join(td_cells)}</tr>")

    return (
        '<div style="margin:16px 0;overflow-x:auto;-webkit-overflow-scrolling:touch;'
        'border:1px solid #E2E8F0;border-radius:10px;">'
        '<table role="presentation" cellspacing="0" cellpadding="0" width="100%" '
        'style="border-collapse:collapse;width:100%;background:#FFFFFF;">'
        f"<thead><tr>{''.join(th_cells)}</tr></thead>"
        f"<tbody>{''.join(tr_rows)}</tbody>"
        "</table></div>"
    )


def _render_code_block(lang: str, code_lines: List[str]) -> str:
    code_text = html.escape("\n".join(code_lines))
    lang_label = html.escape(lang.strip()) if lang.strip() else ""
    header_html = ""
    if lang_label:
        header_html = (
            f'<div style="background:#F1F5F9;border-bottom:1px solid #E2E8F0;'
            f'padding:5px 12px;font-family:{FONT_MONO};font-size:11.5px;'
            f'font-weight:600;color:#64748B;letter-spacing:0.03em;text-transform:uppercase;">'
            f"{lang_label}</div>"
        )
    return (
        '<div style="margin:14px 0;border:1px solid #E2E8F0;border-radius:10px;'
        'overflow:hidden;background:#F8FAFC;">'
        f"{header_html}"
        f'<pre style="margin:0;padding:12px 14px;overflow-x:auto;'
        f'-webkit-overflow-scrolling:touch;font-family:{FONT_MONO};'
        f'font-size:13px;line-height:1.6;color:#1E293B;white-space:pre;">'
        f"<code>{code_text}</code></pre></div>"
    )


def _tighten_nested_paragraphs(inner_html: str) -> str:
    tight = inner_html.replace("margin:0 0 13px;", "margin:0 0 6px;")
    idx = tight.rfind("margin:0 0 6px;")
    if idx != -1:
        tight = tight[:idx] + "margin:0;" + tight[idx + len("margin:0 0 6px;") :]
    return tight


def _render_blockquote(quote_lines: List[str], locale: str = "en") -> str:
    if not quote_lines:
        return ""

    first = quote_lines[0].strip()
    m = re.match(r"^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION|QUOTE)\]\s*(.*)$", first, flags=re.I)
    if m:
        kind = m.group(1).upper()
        rest_first = m.group(2).strip()
        accent, bg, title_color = ALERT_COLORS[kind]
        label = t(locale, f"alert_{kind}")
        inner_lines = ([rest_first] if rest_first else []) + quote_lines[1:]
        body_html = (
            _tighten_nested_paragraphs(markdown_body_to_html("\n".join(inner_lines), locale=locale))
            if inner_lines
            else ""
        )
        return (
            f'<div style="margin:14px 0;padding:12px 14px;background:{bg};'
            f'border-left:3.5px solid {accent};border-radius:0 10px 10px 0;">'
            f'<div style="font-size:13px;font-weight:700;color:{title_color};'
            f'margin-bottom:4px;letter-spacing:0.02em;">{html.escape(label)}</div>'
            f'<div style="font-size:14px;line-height:1.7;color:#334155;">{body_html}</div>'
            "</div>"
        )

    inner_html = _tighten_nested_paragraphs(
        markdown_body_to_html("\n".join(quote_lines), locale=locale)
    )
    return (
        '<blockquote style="margin:14px 0;padding:10px 14px;background:#F8FAFC;'
        'border-left:3.5px solid #CBD5E1;border-radius:0 8px 8px 0;color:#475569;'
        'font-size:14px;line-height:1.7;">'
        f"{inner_html}</blockquote>"
    )


def _render_list_block(items: List[Tuple[int, str, str]]) -> str:
    if not items:
        return ""

    out: List[str] = []
    stack: List[Tuple[int, str]] = []

    def _open_list(ltype: str, nested: bool) -> str:
        margin = "4px 0 4px 0" if nested else "10px 0 14px 0"
        pad = "20px" if nested else "22px"
        style = f"margin:{margin};padding-left:{pad};color:#1F2937;"
        return f'<{ltype} style="{style}">'

    for indent, ltype, raw_item in items:
        level = min(indent // 2, 2)
        while stack and stack[-1][0] > level:
            _, prev_type = stack.pop()
            out.append(f"</{prev_type}>")
        if stack and stack[-1][0] == level and stack[-1][1] != ltype:
            _, prev_type = stack.pop()
            out.append(f"</{prev_type}>")
        if not stack or stack[-1][0] < level:
            out.append(_open_list(ltype, nested=bool(stack)))
            stack.append((level, ltype))

        cb_match = re.match(r"^\[(x|X| )\]\s+(.+)$", raw_item)
        if cb_match:
            checked = cb_match.group(1).lower() == "x"
            content = _render_inline(cb_match.group(2))
            if checked:
                box = (
                    '<span style="display:inline-block;width:15px;height:15px;line-height:15px;'
                    'text-align:center;background:#10B981;color:#FFFFFF;border-radius:4px;'
                    'font-size:11px;font-weight:700;margin-right:6px;vertical-align:middle;">&#10003;</span>'
                )
                out.append(
                    f'<li style="list-style:none;margin:6px 0 6px -18px;line-height:1.72;'
                    f'color:#64748B;">{box}<span style="text-decoration:line-through;">{content}</span></li>'
                )
            else:
                box = (
                    '<span style="display:inline-block;width:13px;height:13px;line-height:13px;'
                    'border:1.5px solid #CBD5E1;border-radius:4px;margin-right:6px;'
                    'vertical-align:middle;background:#FFFFFF;">&nbsp;</span>'
                )
                out.append(
                    f'<li style="list-style:none;margin:6px 0 6px -18px;line-height:1.72;">'
                    f"{box}{content}</li>"
                )
        else:
            out.append(f'<li style="margin:5px 0;line-height:1.74;">{_render_inline(raw_item)}</li>')

    while stack:
        _, prev_type = stack.pop()
        out.append(f"</{prev_type}>")

    return "".join(out)


def markdown_body_to_html(md_text: str, *, locale: str = "en") -> str:
    """Convert Markdown text into rich, inline-styled email body HTML."""
    text = (md_text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    n = len(lines)
    i = 0
    blocks: List[str] = []

    def _is_block_starter(idx: int) -> bool:
        if idx >= n:
            return True
        s = lines[idx]
        st = s.strip()
        if not st:
            return True
        if st.startswith("```"):
            return True
        if re.match(r"^#{1,6}\s+", st):
            return True
        if re.match(r"^([-*_])\1{2,}\s*$", st):
            return True
        if st.startswith(">"):
            return True
        if re.match(r"^\s*([-*+]|\d+[.)])\s+", s):
            return True
        if "|" in st and idx + 1 < n and _is_table_separator(lines[idx + 1]):
            return True
        return False

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        fence_match = re.match(r"^```([a-zA-Z0-9_+#.-]*)\s*$", stripped)
        if fence_match:
            lang = fence_match.group(1)
            i += 1
            code_lines: List[str] = []
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            blocks.append(_render_code_block(lang, code_lines))
            continue

        if re.match(r"^([-*_])\1{2,}\s*$", stripped):
            blocks.append('<hr style="border:none;border-top:1px solid #E5E7EB;margin:22px 0;">')
            i += 1
            continue

        h_match = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", stripped)
        if h_match:
            level = len(h_match.group(1))
            content = _render_inline(h_match.group(2))
            if level == 1:
                blocks.append(
                    f'<h1 style="margin:24px 0 12px;padding-bottom:8px;'
                    f'border-bottom:1px solid #E2E8F0;font-size:19px;font-weight:700;'
                    f'line-height:1.38;color:#0F172A;letter-spacing:-0.01em;">{content}</h1>'
                )
            elif level == 2:
                blocks.append(
                    f'<h2 style="margin:22px 0 10px;padding-left:10px;'
                    f'border-left:3.5px solid #2563EB;font-size:16.5px;font-weight:700;'
                    f'line-height:1.4;color:#0F172A;">{content}</h2>'
                )
            elif level == 3:
                blocks.append(
                    f'<h3 style="margin:18px 0 8px;font-size:15px;font-weight:700;'
                    f'line-height:1.45;color:#1E293B;">{content}</h3>'
                )
            else:
                blocks.append(
                    f'<h4 style="margin:14px 0 6px;font-size:14px;font-weight:700;'
                    f'line-height:1.45;color:#334155;">{content}</h4>'
                )
            i += 1
            continue

        if "|" in stripped and i + 1 < n and _is_table_separator(lines[i + 1]):
            header_line = lines[i]
            sep_line = lines[i + 1]
            i += 2
            body_lines: List[str] = []
            while i < n and lines[i].strip() and "|" in lines[i]:
                body_lines.append(lines[i])
                i += 1
            blocks.append(_render_table(header_line, sep_line, body_lines))
            continue

        if stripped.startswith(">"):
            q_lines: List[str] = []
            while i < n and lines[i].strip().startswith(">"):
                q_line = re.sub(r"^\s*>\s?", "", lines[i])
                q_lines.append(q_line)
                i += 1
            blocks.append(_render_blockquote(q_lines, locale=locale))
            continue

        if re.match(r"^\s*([-*+]|\d+[.)])\s+", line):
            list_items: List[Tuple[int, str, str]] = []
            while i < n:
                cur = lines[i]
                ul_m = re.match(r"^(\s*)[-*+]\s+(.+)$", cur)
                ol_m = re.match(r"^(\s*)\d+[.)]\s+(.+)$", cur)
                if ul_m:
                    list_items.append((len(ul_m.group(1)), "ul", ul_m.group(2).strip()))
                    i += 1
                elif ol_m:
                    list_items.append((len(ol_m.group(1)), "ol", ol_m.group(2).strip()))
                    i += 1
                elif not cur.strip():
                    if i + 1 < n and re.match(r"^\s*([-*+]|\d+[.)])\s+", lines[i + 1]):
                        i += 1
                        continue
                    break
                elif list_items and re.match(r"^\s{2,}\S", cur):
                    prev_indent, prev_type, prev_text = list_items[-1]
                    list_items[-1] = (prev_indent, prev_type, prev_text + " " + cur.strip())
                    i += 1
                else:
                    break
            blocks.append(_render_list_block(list_items))
            continue

        para_lines: List[str] = []
        while i < n and not _is_block_starter(i):
            para_lines.append(lines[i].strip())
            i += 1
        if para_lines:
            joined = "<br>\n".join(_render_inline(pl) for pl in para_lines)
            blocks.append(
                f'<p style="margin:0 0 13px;font-size:15px;line-height:1.78;'
                f'color:#1F2937;word-break:break-word;">{joined}</p>'
            )
        else:
            blocks.append(
                f'<p style="margin:0 0 13px;font-size:15px;line-height:1.78;'
                f'color:#1F2937;">{_render_inline(stripped)}</p>'
            )
            i += 1

    return "\n".join(blocks)


def _render_git_diff_card(git_diff: Dict[str, Any], locale: str = "en") -> str:
    """Render a GitHub-style red/green inline-styled Git Diff review card."""
    files_count = int(git_diff.get("files_count", 0))
    insertions = int(git_diff.get("insertions", 0))
    deletions = int(git_diff.get("deletions", 0))
    diff_lines = git_diff.get("diff_lines") or []
    new_files = git_diff.get("new_files") or []
    truncated = bool(git_diff.get("truncated", False))
    total_lines = int(git_diff.get("total_lines", len(diff_lines)))

    rendered_rows: List[str] = []
    for raw_line in diff_lines:
        escaped = html.escape(raw_line) if raw_line else "&nbsp;"
        if raw_line.startswith("diff --git "):
            rendered_rows.append(
                f'<div style="background:#F1F5F9;color:#0F172A;font-weight:700;'
                f'padding:4px 10px;border-top:1px solid #E2E8F0;border-bottom:1px solid #E2E8F0;">'
                f"{escaped}</div>"
            )
        elif raw_line.startswith(("+++", "---", "index ", "new file", "deleted file")):
            rendered_rows.append(
                f'<div style="color:#64748B;padding:1px 10px;">{escaped}</div>'
            )
        elif raw_line.startswith("@@"):
            rendered_rows.append(
                f'<div style="background:#EFF6FF;color:#1D4ED8;padding:2px 10px;">{escaped}</div>'
            )
        elif raw_line.startswith("+"):
            rendered_rows.append(
                f'<div style="background:#ECFDF5;color:#166534;padding:1px 10px;">{escaped}</div>'
            )
        elif raw_line.startswith("-"):
            rendered_rows.append(
                f'<div style="background:#FEF2F2;color:#991B1B;padding:1px 10px;">{escaped}</div>'
            )
        else:
            rendered_rows.append(
                f'<div style="color:#334155;padding:1px 10px;">{escaped}</div>'
            )

    diff_box = ""
    if rendered_rows:
        diff_box = (
            f'<div style="margin-top:10px;border:1px solid #E2E8F0;border-radius:8px;'
            f'overflow-x:auto;-webkit-overflow-scrolling:touch;background:#FFFFFF;'
            f'font-family:{FONT_MONO};font-size:12px;line-height:1.55;white-space:pre;">'
            f"{''.join(rendered_rows)}</div>"
        )

    new_files_html = ""
    if new_files:
        pills = " ".join(
            f'<span style="display:inline-block;margin:3px 4px 0 0;padding:2px 7px;'
            f'background:#ECFDF5;color:#047857;border:1px solid #A7F3D0;border-radius:5px;'
            f'font-family:{FONT_MONO};font-size:11.5px;">+ {html.escape(str(nf))}</span>'
            for nf in new_files[:12]
        )
        new_files_html = (
            f'<div style="margin-top:10px;font-size:12px;color:#475569;">'
            f'<strong>{html.escape(t(locale, "git_diff_new_files"))}:</strong><br>{pills}</div>'
        )

    trunc_html = ""
    if truncated:
        trunc_html = (
            f'<div style="margin-top:8px;font-size:11.5px;color:#64748B;">'
            f'{html.escape(t(locale, "git_diff_truncated", shown=len(diff_lines), total=total_lines))}'
            "</div>"
        )

    return (
        '<div style="margin-top:20px;padding:14px 16px;background:#F8FAFC;'
        'border:1px solid #E2E8F0;border-radius:12px;">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">'
        "<tr>"
        f'<td align="left" style="font-size:12.5px;font-weight:700;color:#0F172A;">'
        f'{html.escape(t(locale, "git_diff_title"))} '
        f'<span style="font-weight:500;color:#64748B;">· {html.escape(t(locale, "git_diff_files", count=files_count))}</span></td>'
        '<td align="right" style="white-space:nowrap;">'
        f'<span style="display:inline-block;padding:1px 7px;border-radius:999px;background:#ECFDF5;'
        f'color:#047857;border:1px solid #A7F3D0;font-family:{FONT_MONO};font-size:11.5px;font-weight:700;">+{insertions}</span>'
        f' <span style="display:inline-block;padding:1px 7px;border-radius:999px;background:#FEF2F2;'
        f'color:#B91C1C;border:1px solid #FECACA;font-family:{FONT_MONO};font-size:11.5px;font-weight:700;">-{deletions}</span>'
        "</td></tr></table>"
        f"{diff_box}{new_files_html}{trunc_html}</div>"
    )


def _extract_preheader(body_md: str, *, max_len: int = 110, locale: str = "en") -> str:
    """Build a clean, plain-text inbox preview snippet from the opening conclusion of body_md."""
    if not body_md:
        return ""
    code_placeholder = f" {t(locale, 'preheader_code')} "
    text = body_md.replace("\r\n", "\n").strip()
    text = re.sub(r"```[\s\S]*?```", code_placeholder, text)
    lines: List[str] = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            continue
        if re.match(r"^[-*_]{3,}$", s):
            continue
        if re.match(r"^>\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION|QUOTE)\]\s*$", s, flags=re.I):
            continue
        if re.match(r"^\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?$", s):
            continue
        s = re.sub(r"^>+\s*", "", s)
        s = re.sub(r"^#{1,6}\s+", "", s)
        s = re.sub(r"^(?:[-*+•]|\d+[.)])\s+", "", s)
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|") if c.strip()]
            s = " · ".join(cells)
        s = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", s)
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
        s = re.sub(r"`([^`]+)`", r"\1", s)
        s = re.sub(r"(\*\*|__|~~|\*|_)", "", s)
        s = re.sub(r"\s+", " ", s).strip()
        if s:
            lines.append(s)
        if sum(len(x) for x in lines) >= max_len + 20:
            break

    snippet = re.sub(r"\s+", " ", " ".join(lines)).strip()
    if len(snippet) > max_len:
        snippet = snippet[: max_len - 1].rstrip() + "…"
    return snippet


def render_email_html(
    body_md: str,
    *,
    subject: str = "",
    session_marker: Optional[str] = None,
    ok: bool = True,
    status_badge: Optional[str] = None,
    model_label: str = "",
    duration_seconds: Optional[float] = None,
    brand_name: str = "MailCode Agent",
    git_diff: Optional[Dict[str, Any]] = None,
    attachments: Optional[Sequence[Dict[str, Any]]] = None,
    inline_images: Optional[Sequence[Dict[str, Any]]] = None,
    links: Optional[Sequence[Dict[str, Any]]] = None,
    host_files: Optional[Sequence[Dict[str, Any]]] = None,
    max_attach_mb: float = 20,
    footer_note: Optional[str] = None,
    locale: str = "en",
    sent_at: Optional[str] = None,
    preheader: Optional[str] = None,
) -> str:
    """Wrap rendered Markdown body into a responsive, inline-styled email card."""
    body_html = markdown_body_to_html(body_md, locale=locale)
    timestamp = sent_at or datetime.now().strftime("%m-%d %H:%M")
    effective_footer = footer_note or t(locale, "footer_default")

    if status_badge == "processing":
        accent_bar, pill_bg, pill_color, pill_border = "#0EA5E9", "#F0F9FF", "#0369A1", "#BAE6FD"
        pill_text = t(locale, "badge_processing")
    elif status_badge == "stopped":
        accent_bar, pill_bg, pill_color, pill_border = "#64748B", "#F1F5F9", "#475569", "#CBD5E1"
        pill_text = t(locale, "badge_stopped")
    elif status_badge == "interrupted":
        accent_bar, pill_bg, pill_color, pill_border = "#D97706", "#FFFBEB", "#B45309", "#FDE68A"
        pill_text = t(locale, "badge_interrupted")
    elif ok:
        accent_bar, pill_bg, pill_color, pill_border = "#2563EB", "#ECFDF5", "#047857", "#A7F3D0"
        pill_text = t(locale, "badge_done")
    else:
        accent_bar, pill_bg, pill_color, pill_border = "#EF4444", "#FEF2F2", "#B91C1C", "#FECACA"
        pill_text = t(locale, "badge_error")

    meta_bits: List[str] = []
    if model_label:
        meta_bits.append(model_label)
    dur_str = _format_duration(duration_seconds)
    if dur_str:
        meta_bits.append(f"{t(locale, 'elapsed_prefix')}{dur_str}")
    meta_bits.append(timestamp)
    meta_right = " · ".join(meta_bits)

    clean_subj = re.sub(r"^(?:(?:re|回复|答复)\s*[:：]\s*)+", "", (subject or "").strip(), flags=re.I)
    subj_bar_html = ""
    if clean_subj:
        subj_bar_html = (
            f'<div style="margin-top:6px;font-size:12.5px;color:#64748B;'
            f'line-height:1.5;word-break:break-word;">'
            f"{html.escape(t(locale, 'task_prefix'))}{html.escape(clean_subj)}</div>"
        )

    extras_parts: List[str] = []
    if git_diff:
        extras_parts.append(_render_git_diff_card(git_diff, locale=locale))
    if inline_images:
        img_cards: List[str] = []
        for img in inline_images:
            cid = html.escape(str(img.get("cid", "")), quote=True)
            name = html.escape(str(img.get("name", "")))
            size = html.escape(str(img.get("size", "")))
            img_cards.append(
                '<div style="margin-top:10px;background:#FFFFFF;border:1px solid #E2E8F0;'
                'border-radius:10px;overflow:hidden;">'
                f'<img src="cid:{cid}" alt="{name}" style="display:block;width:100%;max-width:620px;height:auto;border:0;">'
                f'<div style="padding:7px 12px;font-size:12px;color:#64748B;border-top:1px solid #F1F5F9;">'
                f"{name} ({size})</div></div>"
            )
        extras_parts.append(
            '<div style="margin-top:20px;padding:14px 16px;background:#F8FAFC;'
            'border:1px solid #E2E8F0;border-radius:12px;">'
            '<div style="font-size:12.5px;font-weight:700;color:#475569;'
            f'letter-spacing:0.02em;margin-bottom:4px;">{html.escape(t(locale, "inline_images_title"))}</div>'
            f"{''.join(img_cards)}</div>"
        )

    if attachments:
        items_html = "".join(
            f'<div style="padding:8px 10px;background:#FFFFFF;border:1px solid #E2E8F0;'
            f'border-radius:8px;margin-top:6px;font-size:13.5px;color:#0F172A;">'
            f'<strong>{html.escape(str(a.get("name", "")))}</strong>'
            f' <span style="color:#64748B;font-size:12.5px;">({html.escape(str(a.get("size", "")))})</span>'
            "</div>"
            for a in attachments
        )
        extras_parts.append(
            '<div style="margin-top:20px;padding:14px 16px;background:#F8FAFC;'
            'border:1px solid #E2E8F0;border-radius:12px;">'
            '<div style="font-size:12.5px;font-weight:700;color:#475569;'
            f'letter-spacing:0.02em;margin-bottom:4px;">{html.escape(t(locale, "attachments_title"))}</div>'
            f"{items_html}</div>"
        )

    if links:
        link_cards: List[str] = []
        for item in links:
            name = html.escape(str(item.get("name", "")))
            size = html.escape(str(item.get("size", "")))
            url = html.escape(str(item.get("url", "")), quote=True)
            ttl = item.get("ttl_hours", 72)
            link_cards.append(
                '<div style="padding:12px 14px;background:#FFFFFF;border:1px solid #BFDBFE;'
                'border-radius:10px;margin-top:8px;">'
                f'<div style="font-size:14px;font-weight:700;color:#0F172A;">'
                f'{name} <span style="font-weight:500;color:#64748B;font-size:12.5px;">({size})</span></div>'
                f'<div style="margin:10px 0 6px;">'
                f'<a href="{url}" target="_blank" style="display:inline-block;background:#0F172A;'
                f'color:#FFFFFF;text-decoration:none;font-size:13px;font-weight:600;'
                f'padding:8px 16px;border-radius:8px;">{html.escape(t(locale, "links_button"))}</a></div>'
                f'<div style="font-size:11.5px;color:#64748B;">{html.escape(t(locale, "links_ttl", ttl=ttl))}</div>'
                "</div>"
            )
        extras_parts.append(
            '<div style="margin-top:16px;padding:14px 16px;background:#EFF6FF;'
            'border:1px solid #BFDBFE;border-radius:12px;">'
            '<div style="font-size:12.5px;font-weight:700;color:#1D4ED8;'
            f'letter-spacing:0.02em;">{html.escape(t(locale, "links_title"))}</div>'
            f"{''.join(link_cards)}</div>"
        )

    if host_files:
        hf_items = "".join(
            f'<div style="padding:8px 10px;background:#FFFFFF;border:1px solid #E2E8F0;'
            f'border-radius:8px;margin-top:6px;font-size:13px;color:#0F172A;">'
            f'<strong>{html.escape(str(f.get("name", "")))}</strong>'
            f' <span style="color:#64748B;font-size:12px;">({html.escape(str(f.get("size", "")))})</span>'
            f'<div style="margin-top:3px;font-family:{FONT_MONO};font-size:11.5px;color:#475569;word-break:break-all;">'
            f'{html.escape(str(f.get("path", "")))}</div></div>'
            for f in host_files
        )
        extras_parts.append(
            '<div style="margin-top:16px;padding:14px 16px;background:#FFFBEB;'
            'border:1px solid #FDE68A;border-radius:12px;">'
            '<div style="font-size:12.5px;font-weight:700;color:#92400E;'
            f'letter-spacing:0.02em;">{html.escape(t(locale, "skipped_large_title"))}</div>'
            f'<div style="font-size:12px;color:#92400E;margin-top:3px;">'
            f'{html.escape(t(locale, "skipped_large_note", limit=max_attach_mb))}</div>'
            f"{hf_items}</div>"
        )

    extras_html = "".join(extras_parts)

    session_line = ""
    if session_marker:
        session_line = (
            f'<div style="margin-top:4px;font-family:{FONT_MONO};font-size:11px;'
            f'color:#94A3B8;word-break:break-all;">{html.escape(session_marker)}</div>'
        )

    footer_html = (
        '<tr><td style="padding:16px 24px;background:#F8FAFC;'
        'border-top:1px solid #F1F5F9;border-radius:0 0 14px 14px;">'
        '<div style="font-size:12.5px;color:#64748B;line-height:1.6;">'
        f"{html.escape(effective_footer)}"
        "</div>"
        f"{session_line}"
        "</td></tr>"
    )

    effective_preheader = (
        preheader.strip()
        if preheader is not None
        else _extract_preheader(body_md, locale=locale)
    )
    preheader_html = ""
    if effective_preheader:
        spacer = "&#847;&zwnj;&nbsp;" * 36
        preheader_html = (
            '<div style="display:none;max-height:0;overflow:hidden;mso-hide:all;'
            'font-size:1px;line-height:1px;color:#F4F5F7;opacity:0;">'
            f"{html.escape(effective_preheader)}{spacer}</div>\n"
        )

    return f"""<!DOCTYPE html>
<html lang="{t(locale, 'lang_attr')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin:0;padding:0;background-color:#F4F5F7;font-family:{FONT_SANS};color:#1F2937;-webkit-font-smoothing:antialiased;">
  {preheader_html}<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#F4F5F7;padding:20px 10px 28px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="max-width:680px;background-color:#FFFFFF;border:1px solid #E5E7EB;border-radius:14px;overflow:hidden;">
          <tr>
            <td style="height:4px;background-color:{accent_bar};font-size:0;line-height:0;">&nbsp;</td>
          </tr>
          <tr>
            <td style="padding:18px 24px 14px;border-bottom:1px solid #F1F5F9;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                <tr>
                  <td align="left" valign="middle">
                    <span style="display:inline-block;width:8px;height:8px;border-radius:50%;background-color:{accent_bar};margin-right:8px;vertical-align:middle;"></span>
                    <span style="font-size:14.5px;font-weight:700;color:#0F172A;vertical-align:middle;letter-spacing:-0.01em;">{html.escape(brand_name)}</span>
                    <span style="display:inline-block;margin-left:8px;padding:2px 8px;border-radius:999px;background-color:{pill_bg};color:{pill_color};border:1px solid {pill_border};font-size:11.5px;font-weight:600;vertical-align:middle;">{html.escape(pill_text)}</span>
                  </td>
                  <td align="right" valign="middle" style="font-size:12px;color:#94A3B8;white-space:nowrap;">
                    {html.escape(meta_right)}
                  </td>
                </tr>
              </table>
              {subj_bar_html}
            </td>
          </tr>
          <tr>
            <td style="padding:22px 24px 20px;font-family:{FONT_SANS};font-size:15px;line-height:1.78;color:#1F2937;">
              {body_html}
              {extras_html}
            </td>
          </tr>
          {footer_html}
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""
