# Changelog

## 0.4.0 (2026-12-16)

- **Dynamic task-title `From:` display name (`dynamic_sender_name`, default `true`)**: Sets the outgoing sender display name to the cleaned task subject (stripping reply prefixes and routing tags like `[claude]` / `[repo:api]`), turning mobile email inboxes (Apple Mail, Gmail, QQ Mail, NetEase Mail Master) into scannable task boards where bold line 1 shows the task title instead of repeating the bot name.
- **Hidden HTML Preheader with zero-width padding**: Extracts the opening plain-text conclusion of each reply into an invisible preheader block so inbox list previews surface the real answer instead of status bar metadata.
- **Hardened mobile quoted-reply & signature stripping**: Handles same-line mobile separators (e.g. QQ Mail iPhone inline `---- 原始邮件 ----`, NetEase Mail Master `---- 回复的原邮件 ----`) and strips trailing mobile client signatures (`Sent from my iPhone`, `Get Outlook for iOS`, `发自我的iPhone`, `发自网易邮箱大师`, etc.) so follow-ups stay clean and `/status` / `/stop` / `/diff` commands work reliably from phones.
- **Subject prefix deduplication & `> [!QUOTE]` callout support**: Collapses stacked `Re: Re:` / `回复：回复：` prefixes into a clean single `Re: <subject>` for consistent cross-client threading, and renders targeted `> [!QUOTE]` quote-reply blocks cleanly without stripping them.
- **Calmer default delayed-ack threshold**: Raised default `smart_ack_delay_seconds` from `45s` to `180s` to avoid double-email inbox noise on routine ~1-minute tasks (still fully configurable).

## 0.3.0 (2026-12-15)

- **Zero-mailbox local test drive (`mailcode simulate`)**: Test routing, workspace policies, live agent runs (or `--dry-run`), Git Diff cards, and rendered HTML emails locally without configuring IMAP/SMTP first (`--out` / `--open`).
- **Workspace-level read-only locks & defaults**: `workspaces` now accepts either a path string or a policy object (`{"path": "...", "readonly": true, "provider": "claude", "model": "..."}`) to lock production repos permanently into read-only `[plan]` mode.
- **OS `ARG_MAX` safety guard (`max_inline_prompt_chars`)**: Huge forwarded email threads automatically spill to `task_dir/email_body.txt` instead of overflowing CLI argument limits (`Errno 7: Argument list too long`).
- **Zero-quota `/diff` & `/help` email commands**: Reply `/diff` for an instant colorized working-tree diff card, or `/help` for a quick reference listing all configured workspaces and local CLIs.
- **Voice-memo transcription hook (`voice_transcribe_hook`)**: Set to `"auto"` (auto-detects local `whisper-cli` / `mlx_whisper` / `whisper`) or any custom shell command to transcribe `.m4a` / `.ogg` / `.mp3` voice notes straight into agent tasks.
- **Operations CLI (`mailcode history` & `mailcode clean`)**: Inspect recent task history in a terminal table or JSON, and prune old task attachment directories (`--older-than 30d --dry-run`).

## 0.2.0 (2026-12-15)

- **Multi-workspace routing (`+repo` & `[repo:name]`)**: Map multiple repositories under `workspaces` in `config.json`. Route tasks automatically by emailing `agent+backend@yourdomain.com` (RFC 5233 subaddressing) or tagging `[repo:backend]` in the subject. Follow-up replies remember the bound workspace in SQLite (`thread_map` auto-migrates cleanly).
- **Inline syntax-colored `git diff` review cards**: Automatically snapshots Git state before each turn and embeds a GitHub-style red/green diff summary card (file count, `+insertions`/`-deletions`, unified diff hunks, and newly created files) inside the reply email whenever the agent modifies code.
- **RFC 8601 `Authentication-Results` verification (`require_auth_pass`)**: Optionally enforce `dmarc=pass`, `dkim=pass`, and/or `spf=pass` (or combined `dkim,dmarc`) to reject spoofed `From:` headers before any command executes.
- Enhanced `mailcode doctor` to validate named `workspaces` and report `require_auth_pass` posture.

## 0.1.0 (2026-12-15)

Initial open-source release of **MailCode**:

- Zero-dependency Python 3.10+ daemon using IMAP IDLE (1-2s real-time push) with automatic polling fallback.
- Built-in adapters for **Claude Code**, **OpenAI Codex CLI**, **OpenCode**, **Gemini CLI**, **Antigravity CLI (`agy`)**, and generic **Custom CLI** templates.
- RFC 5322 email threading (`In-Reply-To` / `References`) with per-thread provider & session persistence in SQLite WAL.
- Full-fidelity forwarded email preservation, automatic quoted-reply stripping on follow-ups, and bidirectional attachment / inline screenshot handling.
- Zero-dependency mobile-first Markdown-to-HTML email card renderer (tables, fenced code blocks, GitHub Alerts, checklists, CID inline image previews).
- Instant zero-quota control commands (`/status`, `/stop`), smart delayed acknowledgements, crash/restart recovery notices, and subject routing tags (`[claude]`, `[codex]`, `[plan]`, `[model:...]`).
- Unified CLI: `mailcode init`, `mailcode run`, `mailcode send`, `mailcode doctor`, `mailcode providers`, `mailcode install-service`.
