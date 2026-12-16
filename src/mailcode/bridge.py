"""Core IMAP IDLE daemon, subject routing, concurrency locks, control commands, and crash recovery."""

from __future__ import annotations

import email
import email.policy
import email.utils
import hashlib
import imaplib
import logging
import re
import select
import signal
import subprocess
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from mailcode.git_diff import (
    capture_git_snapshot,
    collect_git_diff,
    collect_working_tree_diff,
)
from mailcode.i18n import t
from mailcode.mailer import send_email
from mailcode.mime_utils import (
    decode_mime_header,
    extract_body_and_attachments,
    extract_plus_tag,
    format_size,
    strip_mobile_signature,
    verify_email_auth,
)
from mailcode.providers import PROVIDER_ALIASES, RunRequest, create_provider, list_provider_names
from mailcode.providers.base import terminate_process_group
from mailcode.state import StateStore, ThreadRef
from mailcode.voice import transcribe_attachments

log = logging.getLogger("mailcode.bridge")

PLAN_MODE_TAGS: Tuple[str, ...] = ("[plan]", "[readonly]", "[read-only]", "[只读]", "[方案]")
BRACKET_TAG_RE = re.compile(r"\[([^\[\]\r\n]{1,40})\]")


@dataclass
class TaskDirectives:
    provider_name: str
    model_id: str
    mode: str  # "auto" | "plan"
    display_label: str
    workspace_key: Optional[str] = None
    workspace_path: str = ""
    readonly_enforced: bool = False


def normalize_workspaces(cfg: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Normalize both string and object workspace definitions into a uniform dict."""
    raw = cfg.get("workspaces") or {}
    out: Dict[str, Dict[str, Any]] = {}
    if not isinstance(raw, dict):
        return out
    for raw_k, raw_v in raw.items():
        key = str(raw_k).strip().lower()
        if not key:
            continue
        if isinstance(raw_v, str) and raw_v.strip():
            out[key] = {
                "path": str(Path(raw_v.strip()).expanduser()),
                "readonly": False,
                "provider": "",
                "model": "",
            }
        elif isinstance(raw_v, dict) and str(raw_v.get("path") or "").strip():
            out[key] = {
                "path": str(Path(str(raw_v["path"]).strip()).expanduser()),
                "readonly": bool(raw_v.get("readonly", False)),
                "provider": str(raw_v.get("provider") or "").strip().lower(),
                "model": str(raw_v.get("model") or "").strip(),
            }
    return out


@dataclass
class RunningTask:
    task_id: str
    lock_key: str
    sender: str
    subject: str
    message_id: str
    provider: str
    session_id: Optional[str]
    model_label: str
    started_at: float = field(default_factory=time.monotonic)
    started_wall: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))
    proc: Optional[subprocess.Popen[str]] = None
    cancel_requested: bool = False


def parse_directives(
    subject: str,
    cfg: Dict[str, Any],
    *,
    inherited_provider: Optional[str] = None,
    inherited_workspace: Optional[str] = None,
    plus_tag: Optional[str] = None,
) -> TaskDirectives:
    """
    Parse optional routing directives from plus-addressing & email subject bracket tags:
      - Workspace switch: `agent+backend@domain.com` or `[repo:backend]` / `[ws:backend]`
      - Provider switch:  `[claude]`, `[codex]`, `[opencode]`, `[gemini]`, `[agy]`, `[custom]`
      - Execution mode:   `[plan]`, `[readonly]`, `[只读]`
      - Model override:   `[model:opus]` or configured alias like `[fast]`, `[sonnet]`, `[opus]`
    """
    locale = str(cfg.get("locale") or "en")
    provider_name = inherited_provider or str(cfg.get("default_provider") or "claude").strip().lower()
    provider_name = PROVIDER_ALIASES.get(provider_name, provider_name)
    model_id = str(cfg.get("default_model") or "").strip()
    mode = str(cfg.get("default_mode") or "auto").strip().lower()
    if mode not in ("auto", "plan"):
        mode = "auto"

    workspaces_map = normalize_workspaces(cfg)
    workspace_key: Optional[str] = inherited_workspace if (inherited_workspace in workspaces_map) else None
    explicit_provider = False
    explicit_model_set = False

    if plus_tag:
        pt = plus_tag.strip().lower()
        if pt in workspaces_map:
            workspace_key = pt
        elif pt in PROVIDER_ALIASES:
            provider_name = PROVIDER_ALIASES[pt]
            explicit_provider = True

    aliases_raw = cfg.get("model_aliases") or {}
    model_aliases = {str(k).strip().lower(): str(v).strip() for k, v in aliases_raw.items() if str(v).strip()}
    model_tag_display = ""

    tags = [m.group(1).strip() for m in BRACKET_TAG_RE.finditer(subject or "")]
    for raw_tag in tags:
        low = raw_tag.lower()
        bracketed = f"[{low}]"

        if bracketed in PLAN_MODE_TAGS:
            mode = "plan"
            continue

        if low.startswith(("repo:", "ws:")):
            ws_candidate = low.split(":", 1)[1].strip()
            if ws_candidate in workspaces_map:
                workspace_key = ws_candidate
            continue

        if low.startswith("model:"):
            explicit_model = raw_tag[6:].strip()
            if explicit_model:
                model_id = explicit_model
                model_tag_display = explicit_model
                explicit_model_set = True
            continue

        if low in PROVIDER_ALIASES:
            provider_name = PROVIDER_ALIASES[low]
            explicit_provider = True
            continue

        if low in model_aliases:
            model_id = model_aliases[low]
            model_tag_display = raw_tag
            explicit_model_set = True
            continue

    readonly_enforced = False
    if workspace_key:
        ws_policy = workspaces_map[workspace_key]
        workspace_path = ws_policy["path"]
        if ws_policy.get("readonly"):
            mode = "plan"
            readonly_enforced = True
        if not explicit_provider and not inherited_provider and ws_policy.get("provider"):
            ws_prov = ws_policy["provider"]
            provider_name = PROVIDER_ALIASES.get(ws_prov, ws_prov)
        if not explicit_model_set and ws_policy.get("model"):
            model_id = ws_policy["model"]
    else:
        workspace_path = str(cfg["workspace"])

    label_parts = [provider_name]
    if workspace_key:
        label_parts.append(workspace_key)
    if model_tag_display or model_id:
        label_parts.append(model_tag_display or model_id)
    if mode == "plan":
        label_parts.append(t(locale, "mode_readonly"))

    return TaskDirectives(
        provider_name=provider_name,
        model_id=model_id,
        mode=mode,
        display_label=" · ".join(label_parts),
        workspace_key=workspace_key,
        workspace_path=workspace_path,
        readonly_enforced=readonly_enforced,
    )


def detect_control_command(text: str) -> Optional[str]:
    """Recognize lightweight instant commands (/status, /stop, /diff, /help) that consume zero AI quota."""
    cleaned = strip_mobile_signature(text or "")
    first_line = ""
    for line in cleaned.splitlines():
        s = strip_mobile_signature(line.strip())
        if s:
            first_line = s
            break
    low = first_line.lower()
    if low in ("/status", "status", "状态", "任务状态", "查询状态"):
        return "status"
    if low in ("/stop", "/cancel", "stop", "cancel", "取消", "停止", "中止"):
        return "stop"
    if low in ("/diff", "diff", "变更", "代码变更"):
        return "diff"
    if low in ("/help", "help", "帮助", "指令", "命令"):
        return "help"
    return None


def build_agent_prompt(
    *,
    cfg: Dict[str, Any],
    sender_addr: str,
    subject: str,
    user_body: str,
    is_followup: bool,
    attachments: List[Path],
    outbox_dir: Path,
    task_dir: Optional[Path] = None,
    outbound_ctx: Optional[Tuple[str, str]] = None,
    voice_transcripts: Optional[List[Tuple[Path, str]]] = None,
) -> str:
    # Prevent OS ARG_MAX (`Errno 7: Argument list too long`) on huge forwarded emails
    max_inline = max(2000, int(cfg.get("max_inline_prompt_chars", 16000)))
    effective_body = user_body or ""
    if len(effective_body) > max_inline and task_dir is not None:
        task_dir.mkdir(parents=True, exist_ok=True)
        body_file = task_dir / "email_body.txt"
        body_file.write_text(effective_body, encoding="utf-8")
        head_excerpt = effective_body[:3000].rstrip()
        effective_body = (
            f"{head_excerpt}\n\n"
            f"[... Email body truncated for CLI argument safety ({len(effective_body):,} chars). "
            f"Full unabridged email text saved to: {body_file} — read that file if you need the rest. ...]"
        )

    voice_note = ""
    if voice_transcripts:
        v_blocks = [
            f"- **{p.name}**:\n  {txt}" for p, txt in voice_transcripts
        ]
        voice_note = (
            "\n\n[Transcribed voice-note attachment(s)]\n"
            + "\n".join(v_blocks)
        )

    attach_note = ""
    if attachments:
        lines = "\n".join(f"- {p} ({format_size(p.stat().st_size)})" for p in attachments)
        attach_note = (
            "\n\n[Email attachments / pasted inline media saved locally for inspection]\n"
            f"{lines}"
        )

    outbound_note = ""
    if outbound_ctx:
        orig_subj, orig_excerpt = outbound_ctx
        outbound_note = (
            f"\n\n[User is replying to a previous outbound notification: {orig_subj}]\n"
            f"Original email excerpt:\n{orig_excerpt}\n"
        )

    max_mb = cfg.get("max_attach_mb", 20)
    guardrail_lines: List[str] = [
        "[MailCode Delivery Conventions]",
        f"- Outbox directory for deliverable artifacts: `{outbox_dir}`. Save or copy any generated files (images, PDFs, reports, archives) there to have them emailed back automatically (files <= {max_mb} MB are attached directly with inline image previews).",
        "- Formatting: Your response will be rendered into a clean mobile-first HTML email. Put the conclusion first and use concise headings, bullet points, tables, or `> [!TIP]` callouts when helpful.",
    ]
    if cfg.get("safety_guardrails", True):
        guardrail_lines.append(
            "- Safety brake: Before sending external messages/emails, publishing publicly, deleting important data, or making high-risk production changes, draft the action and impact summary first and ask the user to reply to confirm."
        )
    extra_sys = str(cfg.get("extra_system_prompt") or "").strip()
    if extra_sys:
        guardrail_lines.append(f"- User instructions: {extra_sys}")

    guardrail = "\n".join(guardrail_lines)

    if is_followup:
        return (
            f"[Email follow-up from {sender_addr}]\n\n"
            f"{effective_body or subject}{voice_note}{attach_note}\n\n"
            f"{guardrail}"
        )

    return (
        f"[New email task from {sender_addr}]\n"
        f"Subject: {subject}{outbound_note}\n\n"
        f"{effective_body or '(Empty body — infer intent from subject, voice transcript, or attachments.)'}{voice_note}{attach_note}\n\n"
        f"{guardrail}"
    )


class MailCodeBridge:
    def __init__(self, cfg: Dict[str, Any], store: Optional[StateStore] = None) -> None:
        self.cfg = cfg
        self.store = store or StateStore(Path(cfg["state_db"]))
        self.locale = str(cfg.get("locale") or "en")
        self.stop_event = threading.Event()
        self._conv_locks_guard = threading.Lock()
        self._conv_locks: Dict[str, threading.Lock] = {}
        self._running_guard = threading.Lock()
        self._running_tasks: Dict[str, RunningTask] = {}

    def _get_conv_lock(self, key: str) -> threading.Lock:
        with self._conv_locks_guard:
            if key not in self._conv_locks:
                self._conv_locks[key] = threading.Lock()
            return self._conv_locks[key]

    def recover_interrupted_tasks(self) -> None:
        rows = self.store.list_interrupted()
        for mid, sender, subj, provider, session_id, created_at in rows:
            log.warning("Found interrupted task from previous run: %s (%s)", subj, mid)
            self.store.mark_message(mid, sender, subj, provider, session_id, "INTERRUPTED")
            if not sender:
                continue
            try:
                body = t(self.locale, "interrupted_body", subject=subj, created_at=created_at)
                reply_id, _, _, _ = send_email(
                    self.cfg,
                    to_addr=sender,
                    subject=subj,
                    body_md=body,
                    orig_message_id=mid,
                    provider=provider,
                    session_id=session_id,
                    ok=False,
                    status_badge="interrupted",
                    model_label=t(self.locale, "interrupted_model_label"),
                )
                if session_id and provider:
                    self.store.record_thread(reply_id, provider, session_id, subj)
            except Exception as exc:
                log.error("Failed to send interrupted recovery notice for %s: %s", mid, exc)

    def _handle_status_command(
        self,
        sender_addr: str,
        subject: str,
        message_id: str,
        references: str,
        thread_ref: Optional[ThreadRef],
    ) -> None:
        with self._running_guard:
            running = list(self._running_tasks.values())

        lines: List[str] = [t(self.locale, "status_title"), ""]
        if running:
            lines.append(t(self.locale, "status_running_h2"))
            lines.append("")
            lines.append(t(self.locale, "status_running_cols"))
            lines.append("| :--- | :--- | :---: | :---: |")
            now = time.monotonic()
            for task in running:
                elapsed = f"{int(now - task.started_at)}s"
                clean_s = task.subject.replace("|", r"\|")
                lines.append(f"| {clean_s} | {task.model_label} | {task.started_wall} | {elapsed} |")
            lines.append("")
            lines.append(t(self.locale, "status_stop_tip"))
        else:
            lines.append(t(self.locale, "status_idle"))

        recent = self.store.list_recent(limit=6)
        if recent:
            lines.extend(
                [
                    "",
                    t(self.locale, "status_recent_h2"),
                    "",
                    t(self.locale, "status_recent_cols"),
                    "| :--- | :--- | :---: |",
                ]
            )
            for subj, st, ts in recent:
                clean_s = subj.replace("|", r"\|")
                short_ts = ts.replace("T", " ")[5:16]
                lines.append(f"| {short_ts} | {clean_s} | `{st}` |")

        reply_id, _, _, _ = send_email(
            self.cfg,
            to_addr=sender_addr,
            subject=subject,
            body_md="\n".join(lines),
            orig_message_id=message_id,
            orig_references=references,
            provider=thread_ref.provider if thread_ref else None,
            session_id=thread_ref.session_id if thread_ref else None,
            ok=True,
            model_label=t(self.locale, "status_model_label"),
        )
        if thread_ref:
            self.store.record_thread(message_id, thread_ref.provider, thread_ref.session_id, subject)
            self.store.record_thread(reply_id, thread_ref.provider, thread_ref.session_id, subject)
        self.store.mark_message(
            message_id,
            sender_addr,
            subject,
            thread_ref.provider if thread_ref else None,
            thread_ref.session_id if thread_ref else None,
            "CONTROL_STATUS",
        )

    def _handle_stop_command(
        self,
        sender_addr: str,
        subject: str,
        message_id: str,
        references: str,
        thread_ref: Optional[ThreadRef],
    ) -> None:
        target: Optional[RunningTask] = None
        proc: Optional[subprocess.Popen[str]] = None
        with self._running_guard:
            running = list(self._running_tasks.values())
            if thread_ref:
                for task in running:
                    if task.session_id == thread_ref.session_id or task.lock_key == thread_ref.session_id:
                        target = task
                        break
            if target is None and len(running) == 1:
                target = running[0]
            if target is not None:
                target.cancel_requested = True
                proc = target.proc

        if target is None:
            body = t(self.locale, "stop_not_found")
            badge = None
        else:
            if proc is not None and proc.poll() is None:
                terminate_process_group(proc)
            body = t(self.locale, "stop_sent", subject=target.subject)
            badge = "stopped"

        reply_id, _, _, _ = send_email(
            self.cfg,
            to_addr=sender_addr,
            subject=subject,
            body_md=body,
            orig_message_id=message_id,
            orig_references=references,
            provider=thread_ref.provider if thread_ref else None,
            session_id=thread_ref.session_id if thread_ref else None,
            ok=True,
            status_badge=badge,
            model_label=t(self.locale, "stop_model_label"),
        )
        if thread_ref:
            self.store.record_thread(
                message_id,
                thread_ref.provider,
                thread_ref.session_id,
                subject,
                workspace_key=thread_ref.workspace_key,
            )
            self.store.record_thread(
                reply_id,
                thread_ref.provider,
                thread_ref.session_id,
                subject,
                workspace_key=thread_ref.workspace_key,
            )
        self.store.mark_message(
            message_id,
            sender_addr,
            subject,
            thread_ref.provider if thread_ref else None,
            thread_ref.session_id if thread_ref else None,
            "CONTROL_STOP",
        )

    def _handle_diff_command(
        self,
        sender_addr: str,
        subject: str,
        message_id: str,
        references: str,
        thread_ref: Optional[ThreadRef],
        directives: TaskDirectives,
    ) -> None:
        ws_label = directives.workspace_key or "default"
        is_repo, diff_data = collect_working_tree_diff(
            directives.workspace_path,
            max_lines=int(self.cfg.get("git_diff_max_lines", 120)),
        )
        if not is_repo:
            body = t(self.locale, "diff_not_git", workspace=ws_label)
        elif diff_data is None:
            body = t(self.locale, "diff_clean", workspace=ws_label)
        else:
            body = t(
                self.locale,
                "diff_header",
                workspace=ws_label,
                path=directives.workspace_path,
            )

        reply_id, _, _, _ = send_email(
            self.cfg,
            to_addr=sender_addr,
            subject=subject,
            body_md=body,
            orig_message_id=message_id,
            orig_references=references,
            provider=thread_ref.provider if thread_ref else None,
            session_id=thread_ref.session_id if thread_ref else None,
            ok=True,
            model_label=f"{t(self.locale, 'diff_model_label')} · {ws_label}",
            git_diff=diff_data,
        )
        if thread_ref:
            self.store.record_thread(
                message_id,
                thread_ref.provider,
                thread_ref.session_id,
                subject,
                workspace_key=thread_ref.workspace_key,
            )
            self.store.record_thread(
                reply_id,
                thread_ref.provider,
                thread_ref.session_id,
                subject,
                workspace_key=thread_ref.workspace_key,
            )
        self.store.mark_message(
            message_id,
            sender_addr,
            subject,
            thread_ref.provider if thread_ref else None,
            thread_ref.session_id if thread_ref else None,
            "CONTROL_DIFF",
        )

    def _handle_help_command(
        self,
        sender_addr: str,
        subject: str,
        message_id: str,
        references: str,
        thread_ref: Optional[ThreadRef],
    ) -> None:
        bot_email = str(self.cfg["email"])
        local_part, _, domain = bot_email.partition("@")
        ws_map = normalize_workspaces(self.cfg)

        lines: List[str] = [
            t(self.locale, "help_title"),
            "",
            "## Zero-Quota Commands",
            "",
            "| Command | Action |",
            "| :--- | :--- |",
            "| `/status` | Show running tasks & recent history |",
            "| `/stop` | Terminate the active task in this thread |",
            "| `/diff` | Inspect uncommitted Git diff in the target workspace |",
            "| `/help` | Show this quick reference card |",
            "",
            "## Subject Routing Tags",
            "",
            "- Providers: `[claude]` `[codex]` `[opencode]` `[gemini]` `[agy]` `[custom]`",
            "- Read-only mode: `[plan]` / `[readonly]`",
            "- Explicit model: `[model:opus]` or configured aliases",
        ]

        if ws_map:
            lines.extend(["", "## Configured Workspaces", "", "| Key | Email Subaddress / Tag | Policy |", "| :--- | :--- | :---: |"])
            for k, info in ws_map.items():
                addr = f"`{local_part}+{k}@{domain}`" if domain else f"`[repo:{k}]`"
                pol = "read-only" if info.get("readonly") else "read-write"
                lines.append(f"| `{k}` | {addr} / `[repo:{k}]` | `{pol}` |")

        avail_provs: List[str] = []
        for pname in list_provider_names():
            ok, _ = create_provider(pname, self.cfg).is_available()
            if ok:
                avail_provs.append(f"`{pname}`")
        if avail_provs:
            lines.extend(["", f"Detected local CLIs: {', '.join(avail_provs)}"])

        reply_id, _, _, _ = send_email(
            self.cfg,
            to_addr=sender_addr,
            subject=subject,
            body_md="\n".join(lines),
            orig_message_id=message_id,
            orig_references=references,
            provider=thread_ref.provider if thread_ref else None,
            session_id=thread_ref.session_id if thread_ref else None,
            ok=True,
            model_label=t(self.locale, "help_model_label"),
        )
        if thread_ref:
            self.store.record_thread(
                message_id,
                thread_ref.provider,
                thread_ref.session_id,
                subject,
                workspace_key=thread_ref.workspace_key,
            )
            self.store.record_thread(
                reply_id,
                thread_ref.provider,
                thread_ref.session_id,
                subject,
                workspace_key=thread_ref.workspace_key,
            )
        self.store.mark_message(
            message_id,
            sender_addr,
            subject,
            thread_ref.provider if thread_ref else None,
            thread_ref.session_id if thread_ref else None,
            "CONTROL_HELP",
        )

    def handle_raw_email(self, raw_bytes: bytes, uid_str: str) -> None:
        msg = email.message_from_bytes(raw_bytes, policy=email.policy.default)

        # Loop prevention
        if msg.get("X-MailCode-Bridge") == "1":
            return
        auto_sub = (msg.get("Auto-Submitted") or "").lower()
        if auto_sub and auto_sub != "no":
            return

        _, sender_addr = email.utils.parseaddr(msg.get("From", ""))
        sender_addr = sender_addr.strip().lower()
        bot_addr = str(self.cfg["email"]).strip().lower()
        allowed = {
            str(s).strip().lower()
            for s in (self.cfg.get("allowed_senders") or [])
            if str(s).strip()
        }

        message_id = (msg.get("Message-ID") or "").strip()
        if not message_id:
            digest = hashlib.sha256(raw_bytes[:4096]).hexdigest()[:16]
            message_id = f"<uid-{uid_str}-{digest}@local>"

        subject = decode_mime_header(msg.get("Subject", "")) or t(self.locale, "no_subject")

        if self.store.is_processed(message_id):
            return

        if not sender_addr or sender_addr == bot_addr or sender_addr not in allowed:
            log.warning(
                "Ignored unauthorized sender: %s | Subject: %s | MsgID: %s",
                sender_addr or "(empty)",
                subject,
                message_id,
            )
            self.store.mark_message(message_id, sender_addr, subject, None, None, "IGNORED_UNAUTHORIZED")
            return

        auth_req = str(self.cfg.get("require_auth_pass") or "none")
        auth_ok, auth_detail = verify_email_auth(msg, auth_req)
        if not auth_ok:
            log.warning(
                "Rejected email failing auth check (%s) from %s | Subject: %s | MsgID: %s",
                auth_detail,
                sender_addr,
                subject,
                message_id,
            )
            self.store.mark_message(message_id, sender_addr, subject, None, None, "IGNORED_FAILED_AUTH")
            return

        in_reply_to = (msg.get("In-Reply-To") or "").strip()
        references = (msg.get("References") or "").strip()

        short_hash = hashlib.sha256(message_id.encode("utf-8")).hexdigest()[:10]
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        task_dir = Path(self.cfg["tasks_dir"]) / f"{stamp}_{short_hash}"
        attach_dir = task_dir / "attachments"
        outbox_dir = task_dir / "outbox"

        raw_text, stripped_text, attachments = extract_body_and_attachments(msg, attach_dir)
        thread_ref = self.store.lookup_thread(
            in_reply_to,
            references,
            raw_text,
            default_provider=str(self.cfg.get("default_provider") or "claude"),
        )

        plus_tag = extract_plus_tag(msg, str(self.cfg["email"]))
        directives = parse_directives(
            subject,
            self.cfg,
            inherited_provider=thread_ref.provider if thread_ref else None,
            inherited_workspace=thread_ref.workspace_key if thread_ref else None,
            plus_tag=plus_tag,
        )

        # Control commands bypass conversation locks
        ctrl_cmd = detect_control_command(stripped_text if thread_ref else raw_text)
        if ctrl_cmd == "status":
            self._handle_status_command(sender_addr, subject, message_id, references, thread_ref)
            return
        if ctrl_cmd == "stop":
            self._handle_stop_command(sender_addr, subject, message_id, references, thread_ref)
            return
        if ctrl_cmd == "diff":
            self._handle_diff_command(
                sender_addr, subject, message_id, references, thread_ref, directives
            )
            return
        if ctrl_cmd == "help":
            self._handle_help_command(sender_addr, subject, message_id, references, thread_ref)
            return

        # Only strip quoted history on follow-up replies; preserve full forwarded emails on new threads!
        user_body = stripped_text if thread_ref else raw_text
        outbound_ctx_obj = None if thread_ref else self.store.lookup_outbound_context(in_reply_to, references)
        outbound_ctx = (
            (outbound_ctx_obj.subject, outbound_ctx_obj.body_excerpt) if outbound_ctx_obj else None
        )

        # Start a fresh session if user switched provider or workspace mid-thread
        same_provider = bool(thread_ref and thread_ref.provider == directives.provider_name)
        same_workspace = bool(thread_ref and thread_ref.workspace_key == directives.workspace_key)
        resume_session_id = (
            thread_ref.session_id if (same_provider and same_workspace) else None
        )

        lock_key = resume_session_id or message_id
        self.store.mark_message(
            message_id, sender_addr, subject, directives.provider_name, resume_session_id, "PROCESSING"
        )

        with self._get_conv_lock(lock_key):
            outbox_dir.mkdir(parents=True, exist_ok=True)
            task_id = uuid.uuid4().hex[:12]
            task_handle = RunningTask(
                task_id=task_id,
                lock_key=lock_key,
                sender=sender_addr,
                subject=subject,
                message_id=message_id,
                provider=directives.provider_name,
                session_id=resume_session_id,
                model_label=directives.display_label,
            )
            with self._running_guard:
                self._running_tasks[task_id] = task_handle

            log.info(
                "Processing email from %s | Subject: %s | Provider: %s | Workspace: %s | Session: %s | Mode: %s | Attachments: %d",
                sender_addr,
                subject,
                directives.provider_name,
                directives.workspace_key or "default",
                resume_session_id or "NEW",
                directives.mode,
                len(attachments),
            )

            ack_delay = int(self.cfg.get("smart_ack_delay_seconds", 180))
            ack_timer: Optional[threading.Timer] = None
            if ack_delay > 0:
                def _send_delayed_ack() -> None:
                    if task_handle.cancel_requested:
                        return
                    try:
                        ack_body = t(
                            self.locale,
                            "ack_body",
                            subject=subject,
                            model_label=directives.display_label,
                        )
                        ack_id, _, _, _ = send_email(
                            self.cfg,
                            to_addr=sender_addr,
                            subject=subject,
                            body_md=ack_body,
                            orig_message_id=message_id,
                            orig_references=references,
                            provider=directives.provider_name,
                            session_id=resume_session_id,
                            ok=True,
                            status_badge="processing",
                            model_label=directives.display_label,
                            footer_note=t(self.locale, "footer_ack"),
                        )
                        if resume_session_id:
                            self.store.record_thread(
                                ack_id, directives.provider_name, resume_session_id, subject
                            )
                    except Exception as exc:
                        log.warning("Delayed ack failed (non-fatal): %s", exc)

                ack_timer = threading.Timer(ack_delay, _send_delayed_ack)
                ack_timer.daemon = True
                ack_timer.start()

            voice_transcripts = transcribe_attachments(
                str(self.cfg.get("voice_transcribe_hook") or ""), attachments
            )

            prompt = build_agent_prompt(
                cfg=self.cfg,
                sender_addr=sender_addr,
                subject=subject,
                user_body=user_body,
                is_followup=bool(resume_session_id),
                attachments=attachments,
                outbox_dir=outbox_dir,
                task_dir=task_dir,
                outbound_ctx=outbound_ctx,
                voice_transcripts=voice_transcripts,
            )

            def _bind_proc(p: subprocess.Popen[str]) -> None:
                with self._running_guard:
                    task_handle.proc = p

            def _is_cancelled() -> bool:
                return task_handle.cancel_requested

            include_diff = bool(self.cfg.get("include_git_diff", True))
            git_before = capture_git_snapshot(directives.workspace_path) if include_diff else None

            try:
                provider = create_provider(directives.provider_name, self.cfg)
                result = provider.run(
                    RunRequest(
                        prompt=prompt,
                        workspace=directives.workspace_path,
                        outbox_dir=outbox_dir,
                        session_id=resume_session_id,
                        model=directives.model_id,
                        mode=directives.mode,
                        timeout_seconds=int(self.cfg.get("agent_timeout_seconds", 1800)),
                        attachments=attachments,
                        locale=self.locale,
                        on_process_start=_bind_proc,
                        is_cancelled=_is_cancelled,
                    )
                )
            except Exception as exc:
                log.exception("Provider execution error for %s: %s", message_id, exc)
                from mailcode.providers.base import RunResult

                result = RunResult(
                    provider=directives.provider_name,
                    session_id=resume_session_id,
                    response_text=f"Provider `{directives.provider_name}` failed: {exc}",
                    ok=False,
                    duration_seconds=0.0,
                )
            finally:
                if ack_timer is not None:
                    ack_timer.cancel()
                with self._running_guard:
                    self._running_tasks.pop(task_id, None)

            if result.was_cancelled:
                self.store.mark_message(
                    message_id,
                    sender_addr,
                    subject,
                    directives.provider_name,
                    result.session_id,
                    "CANCELLED",
                )
                return

            outbox_files = sorted(
                p for p in outbox_dir.rglob("*") if p.is_file() and not p.name.startswith(".")
            )

            git_diff_data = None
            if include_diff and git_before is not None:
                git_diff_data = collect_git_diff(
                    directives.workspace_path,
                    git_before,
                    max_lines=int(self.cfg.get("git_diff_max_lines", 120)),
                )

            reply_body = result.response_text
            if voice_transcripts:
                vt_label = t(self.locale, "voice_transcript_label")
                vt_preview = "\n".join(f"> - **{p.name}**: {txt}" for p, txt in voice_transcripts)
                reply_body = f"> [!NOTE] {vt_label}\n{vt_preview}\n\n{reply_body}"

            try:
                reply_msg_id, _, _, _ = send_email(
                    self.cfg,
                    to_addr=sender_addr,
                    subject=subject,
                    body_md=reply_body,
                    orig_message_id=message_id,
                    orig_references=references,
                    provider=directives.provider_name,
                    session_id=result.session_id,
                    ok=result.ok,
                    model_label=directives.display_label,
                    duration_seconds=result.duration_seconds,
                    git_diff=git_diff_data,
                    outbox_files=outbox_files,
                )
                if result.session_id:
                    self.store.record_thread(
                        message_id,
                        directives.provider_name,
                        result.session_id,
                        subject,
                        workspace_key=directives.workspace_key,
                    )
                    self.store.record_thread(
                        reply_msg_id,
                        directives.provider_name,
                        result.session_id,
                        subject,
                        workspace_key=directives.workspace_key,
                    )
                self.store.mark_message(
                    message_id,
                    sender_addr,
                    subject,
                    directives.provider_name,
                    result.session_id,
                    "DONE" if result.ok else "DONE_WITH_ERROR",
                )
            except Exception as exc:
                log.exception("Failed to send reply email for %s: %s", message_id, exc)
                self.store.mark_message(
                    message_id,
                    sender_addr,
                    subject,
                    directives.provider_name,
                    result.session_id,
                    f"SEND_FAILED:{exc}",
                )

    def _fetch_unseen(self, imap: imaplib.IMAP4_SSL, executor: ThreadPoolExecutor) -> int:
        fetched = 0
        status, data = imap.uid("search", None, "UNSEEN")
        if status != "OK" or not data or not data[0]:
            return 0

        for uid_bytes in data[0].split():
            uid_str = uid_bytes.decode("ascii", errors="ignore")
            st, msg_data = imap.uid("fetch", uid_bytes, "(RFC822)")
            if st != "OK" or not msg_data:
                continue
            raw_bytes: Optional[bytes] = None
            for item in msg_data:
                if (
                    isinstance(item, tuple)
                    and len(item) >= 2
                    and isinstance(item[1], (bytes, bytearray))
                ):
                    raw_bytes = bytes(item[1])
                    break
            if not raw_bytes:
                continue
            imap.uid("store", uid_bytes, "+FLAGS", "(\\Seen)")
            fetched += 1
            executor.submit(self.handle_raw_email, raw_bytes, uid_str)
        return fetched

    def poll_once(self, executor: ThreadPoolExecutor) -> int:
        folder = str(self.cfg.get("imap_folder") or "INBOX")
        imap: Optional[imaplib.IMAP4_SSL] = None
        try:
            imap = imaplib.IMAP4_SSL(
                str(self.cfg["imap_host"]), int(self.cfg.get("imap_port", 993)), timeout=30
            )
            imap.login(str(self.cfg["email"]), str(self.cfg["_resolved_password"]))
            status, _ = imap.select(folder)
            if status != "OK":
                log.warning("IMAP select %s failed: %s", folder, status)
                return 0
            return self._fetch_unseen(imap, executor)
        finally:
            if imap is not None:
                try:
                    imap.logout()
                except Exception:
                    pass

    def _run_idle_session(self, executor: ThreadPoolExecutor) -> None:
        folder = str(self.cfg.get("imap_folder") or "INBOX")
        renew_secs = max(60, int(self.cfg.get("imap_idle_renew_seconds", 600)))
        imap = imaplib.IMAP4_SSL(
            str(self.cfg["imap_host"]), int(self.cfg.get("imap_port", 993)), timeout=30
        )
        try:
            imap.login(str(self.cfg["email"]), str(self.cfg["_resolved_password"]))
            _, caps = imap.capability()
            has_idle = any(b"IDLE" in c.upper() for c in (caps or []))
            status, _ = imap.select(folder)
            if status != "OK":
                raise RuntimeError(f"IMAP select {folder} failed: {status}")
            if not has_idle:
                raise RuntimeError("IMAP server does not advertise IDLE capability")

            log.info("IMAP IDLE connected (real-time push active, renew=%ss)", renew_secs)

            while not self.stop_event.is_set():
                self._fetch_unseen(imap, executor)
                if self.stop_event.is_set():
                    break

                tag = imap._new_tag()  # type: ignore[attr-defined]
                imap.send(tag + b" IDLE\r\n")
                resp = imap.readline()
                if not resp.startswith(b"+"):
                    raise RuntimeError(f"IMAP IDLE rejected: {resp!r}")

                sock = imap.socket()
                deadline = time.monotonic() + renew_secs
                need_fetch = False

                while not self.stop_event.is_set() and time.monotonic() < deadline:
                    wait_s = min(5.0, max(0.2, deadline - time.monotonic()))
                    has_buffered = getattr(sock, "pending", lambda: 0)() > 0
                    if not has_buffered:
                        readable, _, _ = select.select([sock], [], [], wait_s)
                        if not readable:
                            continue
                    line = imap.readline()
                    if not line:
                        raise ConnectionError("IMAP IDLE EOF from server")
                    upper = line.upper()
                    if b"EXISTS" in upper or b"RECENT" in upper:
                        need_fetch = True
                        break
                    if b"BYE" in upper:
                        raise ConnectionError(f"IMAP server sent BYE: {line!r}")

                imap.send(b"DONE\r\n")
                end_deadline = time.monotonic() + 15
                while time.monotonic() < end_deadline:
                    line = imap.readline()
                    if not line:
                        raise ConnectionError("IMAP EOF while closing IDLE")
                    if line.startswith(tag):
                        break

                if need_fetch and not self.stop_event.is_set():
                    self._fetch_unseen(imap, executor)
        finally:
            try:
                imap.logout()
            except Exception:
                try:
                    imap.shutdown()
                except Exception:
                    pass

    def serve(self, *, once: bool = False) -> int:
        def _on_signal(signum: int, _frame: Any) -> None:
            log.info("Received signal %s, shutting down gracefully...", signum)
            self.stop_event.set()

        signal.signal(signal.SIGTERM, _on_signal)
        signal.signal(signal.SIGINT, _on_signal)

        poll_interval = max(5, int(self.cfg.get("poll_interval_seconds", 15)))
        max_workers = max(1, int(self.cfg.get("max_workers", 3)))
        use_idle = bool(self.cfg.get("use_imap_idle", True))

        log.info(
            "MailCode started | Mailbox: %s | Default provider: %s | Allowed: %s | Transport: %s",
            self.cfg["email"],
            self.cfg.get("default_provider", "claude"),
            ",".join(self.cfg.get("allowed_senders") or []),
            "IMAP-IDLE" if use_idle else f"POLL({poll_interval}s)",
        )

        self.recover_interrupted_tasks()

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            if once:
                count = self.poll_once(executor)
                log.info("One-shot poll finished (fetched=%d), waiting for workers...", count)
                return 0

            backoff = 5
            while not self.stop_event.is_set():
                if use_idle:
                    try:
                        self._run_idle_session(executor)
                        backoff = 5
                    except Exception as exc:
                        if self.stop_event.is_set():
                            break
                        log.warning(
                            "IMAP IDLE interrupted (%s); running fallback poll and reconnecting in %ss",
                            exc,
                            backoff,
                        )
                        try:
                            self.poll_once(executor)
                        except Exception as pexc:
                            log.error("Fallback poll error: %s", pexc)
                        self.stop_event.wait(backoff)
                        backoff = min(backoff * 2, 120)
                else:
                    try:
                        self.poll_once(executor)
                        backoff = poll_interval
                    except Exception as exc:
                        log.error("IMAP poll error: %s (retrying in %ss)", exc, backoff)
                        backoff = min(backoff * 2, 120)
                    self.stop_event.wait(backoff)

        log.info("MailCode stopped.")
        return 0
