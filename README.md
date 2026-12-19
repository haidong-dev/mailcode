<div align="center">

# MailCode

**Control Claude Code, Codex, OpenCode, Gemini CLI, and any local coding agent over Email.**

Zero third-party dependencies · IMAP IDLE real-time push (1–2s) · Threaded multi-turn sessions · Bidirectional attachments · Mobile-first HTML cards

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Dependencies: 0](https://img.shields.io/badge/dependencies-0-10B981)](#architecture)
[![License: MIT](https://img.shields.io/badge/license-MIT-2563EB)](LICENSE)
[![CI](https://github.com/haidong-dev/mailcode/actions/workflows/ci.yml/badge.svg)](https://github.com/haidong-dev/mailcode/actions)

[English](README.md) · [简体中文](README_ZH.md)

<br>

<img src="docs/assets/preview.png" alt="MailCode desktop and mobile email card preview" width="100%" />

</div>

---

## Why Email?

Everyone is building Telegram, Discord, and Slack bots to control local coding agents away from their desk. **Email already solves both the technical and human sides of async AI work:**

- **Consult like a strategist, ship like an engineer — in the same thread** — Most developers bounce between a web chat for clean reading/brainstorming and a cramped terminal to execute changes. MailCode merges both into one calm medium: ask open-ended architecture or product questions and enjoy clean, scannable HTML cards with tables and callouts; the moment you decide, just reply `"Ship it"` in the exact same thread — zero context switching, zero copy-pasting.
- **Calm, async pace — a buffer wall against AI urgency** — Staring at a streaming terminal or chat window subtly pulls you into the agent's tempo and breaks deep focus. Email puts a healthy async buffer between you and the agent: fire off a task, go back to your real work, and review the finished result whenever *you* have time.
- **Subject lines keep parallel tasks organized** — Chat threads blur together fast. Every email naturally carries a clear subject, timeline, searchability, and archive state — turning your inbox into a clean, structured task ledger.
- **One-click handoff to teammates and clients** — When an agent finishes a milestone (a report, audit, chart, or PDF), sharing it out of a terminal usually means downloading, reformatting, and copy-pasting. With MailCode, the agent delivers a polished HTML email with attachments straight to you first; once you approve it, just hit **Forward** to send or CC stakeholders with zero friction.
- **Zero extra apps & zero cloud relays** — works natively from Apple Mail, Gmail, Fastmail, Outlook, Thunderbird, or any phone out of the box.
- **Native multi-threading & real context** — RFC 5322 `In-Reply-To` / `References` headers map 1:1 to persistent CLI sessions. Forward a bug report, invoice, screenshot, or PDF straight to your agent mailbox (full forwarded content is preserved on new threads; quoted noise is stripped on follow-ups).
- **Reply to cron reports to investigate** — pair with `mailcode send` so any nightly build report or server alert can be replied to directly to kick off an AI investigation with full context.

---

## Architecture

```mermaid
flowchart LR
    U["Any Email Client\n(iOS Mail / Gmail / Outlook)"] -->|SMTP| M["Dedicated Mailbox\n(IMAP IDLE 1-2s)"]
    M -->|IMAP IDLE| B["MailCode Daemon\n(Pure Python stdlib)"]
    B -->|Route & Resume| P["CLI Coding Agent\nClaude / Codex / OpenCode / Gemini / agy / Custom"]
    P -->|Outbox Artifacts + Markdown| B
    B -->|HTML Card + Attachments\nRFC 5322 Threading| M
    M --> U
    S["Cron / Scripts\n(mailcode send)"] -->|Outbound + SQLite Context| M
```

**Zero external dependencies:** The entire daemon, IMAP IDLE client, SQLite WAL state engine, MIME parser, and Markdown-to-HTML card renderer are built strictly on the Python 3.10+ standard library.

---

## Supported Coding Agents

| Provider Tag | CLI Tool | Session Resume | Read-Only / Plan Mode | Attachments |
| :--- | :--- | :---: | :---: | :--- |
| `[claude]` | **Claude Code** (`claude`) | `--resume <id>` | `--permission-mode plan` | Saved to task dir |
| `[codex]` | **OpenAI Codex CLI** (`codex`) | `exec resume <id>` | `-s read-only` | Images via `-i` + task dir |
| `[opencode]` | **OpenCode** (`opencode`) | `-s <id>` | `--agent plan` | Files via `-f` + task dir |
| `[gemini]` | **Gemini CLI** (`gemini`) | `-r <id>` | `--approval-mode plan` | Saved to task dir |
| `[agy]` | **Antigravity CLI** (`agy`) | `--resume <id>` | `--mode plan` | Saved to task dir |
| `[custom]` | **Any CLI** (Aider, Goose, Ollama, scripts) | Configurable `resume_command` | Passed via `{mode}` | Saved to task dir |

> Once a thread starts with a provider (e.g., `[codex] Refactor parser`), MailCode remembers the provider in SQLite. Your follow-up replies do **not** need the tag again.

---

## Quick Start (3 Minutes)

### 1. Install & Try in 10 Seconds (No Email Required!)

```bash
git clone https://github.com/haidong-dev/mailcode.git
cd mailcode
pip install -e .

# Preview routing, Git Diff card & HTML email output locally — no mailbox needed
mailcode simulate -s "[claude] [plan] Review this repo" --dry-run --open
```

*(Or with `pipx install .` / `uv tool install .` — requires Python 3.10+, installs zero third-party packages.)*

### 2. Run the Interactive Setup Wizard

```bash
mailcode init
```

The wizard includes built-in presets for **Gmail (App Password)**, **Fastmail**, **iCloud Mail**, **Outlook/Office 365**, **QQ Mail**, **Aliyun Mail**, and **Custom IMAP/SMTP** (Proton Bridge, Mailcow, Stalwart, Dovecot). It automatically detects installed agent CLIs on your machine and tests both IMAP (including IDLE capability) and SMTP login before writing `~/.config/mailcode/config.json` with `chmod 600`.

### 3. Verify & Run

```bash
mailcode doctor   # Verify config, IMAP IDLE, SMTP, workspace & detected agents
mailcode run      # Start the real-time IMAP IDLE daemon
```

Now send an email from your whitelisted address to your agent mailbox!

### 4. Keep It Running in the Background

```bash
# macOS (LaunchAgent) or Linux (systemd --user)
mailcode install-service --write
```

---

## Power Features

### Multi-Workspace & Subject Tag Routing

Route across multiple local repositories, coding agents, models, or safety modes directly from the recipient address or subject line:

| Example Email | Effect |
| :--- | :--- |
| `To: agent+backend@domain.com` | Routes to `workspaces.backend` via standard email `+tag` subaddressing (and remembers it on follow-up replies) |
| `[repo:ios] [claude] Fix navigation bar` | Routes to `workspaces.ios` using Claude Code |
| `[codex] Add unit tests for auth.py` | Routes to OpenAI Codex CLI |
| `[claude] [plan] Audit database schema` | Uses Claude Code in **read-only plan mode** (no edits) |
| `[claude] [model:opus] Deep architecture review` | Passes `--model opus` explicitly |
| `[fast] Quick check on CI failure` | Resolves `fast` via `model_aliases` in `config.json` |

### Inline Git Diff Review Cards

When your workspace is a Git repository and the agent edits or commits files during a turn, MailCode automatically attaches a compact, GitHub-style **red/green `git diff` card** (changed file count, `+insertions`/`-deletions`, and colorized hunks) right inside the HTML reply email — so you can inspect code changes from your phone before replying `commit and push`. Controlled via `include_git_diff: true` (default) and `git_diff_max_lines`.

### Zero-Quota Control Commands

Reply with a single command (no AI tokens consumed, bypasses conversation locks):

- `/status` — Replies with a table of currently running tasks (elapsed time, provider/model) plus recent job history.
- `/stop` — Immediately sends `SIGTERM` (then `SIGKILL`) to the active agent process group for that thread.
- `/diff` — Returns an instant colorized working-tree `git diff` card for the target workspace.
- `/help` — Replies with a quick-reference card listing all configured `workspaces` subaddresses, policies, and available local CLIs.

### Voice-Memo Tasks (`voice_transcribe_hook`)

Send a voice note (`.m4a`, `.mp3`, `.wav`, `.ogg`, `.opus`) from your phone when you don't want to type. Set `"voice_transcribe_hook": "auto"` (auto-detects local `whisper-cli`, `mlx_whisper`, or `whisper`) or any custom transcription shell command — MailCode transcribes the audio, passes it to your agent, and quotes the transcript in the reply card.

### Local Ops & Maintenance CLI

```bash
mailcode simulate -s "[codex] Check tests" --open  # Local test drive + HTML preview
mailcode history -n 20                             # View recent email task ledger (--json supported)
mailcode clean --older-than 30d --dry-run          # Reclaim disk space from old attachments/outboxes
```

### Bidirectional Files & Outbox Delivery

- **Inbound:** Regular attachments and pasted inline screenshots/audio/video are automatically saved to a dedicated task folder and listed in the agent's prompt.
- **Outbound:** MailCode injects an `outbox_dir` path into the prompt. Any file the agent saves there is automatically attached to the reply email (with CID inline previews for images).
- **Oversized files (`> max_attach_mb`):** Optionally configure `large_file_hook` in `config.json` (any shell command that accepts the file path and prints a URL, e.g. uploading to S3/R2/Tailscale/transfer.sh). If unconfigured, MailCode cleanly lists the local host path instead of failing SMTP delivery.

### Mobile Inbox Readability & Client Resilience

- **Dynamic task-title sender name (`dynamic_sender_name: true`):** Most mobile mail apps bold the sender name on line 1. MailCode dynamically sets the `From:` display name to the cleaned task subject (stripping `[claude]` / `[repo:...]` tags and reply prefixes) so your inbox reads like a clean task board.
- **Hidden HTML Preheader:** Automatically pulls the opening conclusion into an invisible padded preheader so inbox previews show the real answer instead of header chrome.
- **Hardened mobile reply & signature cleaning:** Strips inline/same-line mobile quote dividers (Apple Mail, Gmail, Outlook, QQ Mail, NetEase Mail Master) and trailing mobile signatures (`Sent from my iPhone`, `Get Outlook for iOS`, `发自我的iPhone`, etc.) while preserving intentional `> [!QUOTE]` callouts and deduplicating stacked `Re:` prefixes.

### Smart Delayed Acknowledgements & Crash Recovery

- **No noisy "Got it!" spam:** Fast tasks finish with a single clean answer. Only tasks running longer than `smart_ack_delay_seconds` (default `180s`) send a progress notice.
- **Safe restart recovery:** If your laptop sleeps or the daemon restarts mid-task, MailCode marks the task `INTERRUPTED` and emails you a recovery notice rather than blindly re-running side-effectful commands.

### Outbound Push with Instant Q&A (`mailcode send`)

Use `mailcode send` in cron jobs, CI hooks, or scripts to email yourself reports or files:

```bash
# Send a Markdown digest from stdin
./generate_daily_report.sh | mailcode send -s "Daily Metrics Digest"

# Send build artifacts
mailcode send ./dist/report.pdf ./charts/latency.png -s "Benchmark Results"
```

MailCode stores the outbound `Message-ID` and excerpt in SQLite. **Just hit Reply on that email** to ask your local coding agent follow-up questions about the report.

---

## Configuration Reference

See [`config.example.json`](config.example.json) for a full template. Key options:

| Key | Description |
| :--- | :--- |
| `display_name` | Brand name shown inside email cards (and fallback `From:` name when `dynamic_sender_name` is `false`) |
| `dynamic_sender_name` | Uses the cleaned task subject as the `From:` display name so mobile inboxes bold the task title (`true` by default) |
| `password` | App password, or `"env:MAILCODE_PASSWORD"` to read from an environment variable |
| `smtp_security` | `"ssl"` (port 465), `"starttls"` (port 587), or `"none"` |
| `allowed_senders` | **Strict whitelist.** Emails from any other address are ignored and logged. |
| `require_auth_pass` | `"none"` (default), `"dmarc"`, `"dkim"`, `"spf"`, or `"dkim,dmarc"` — enforces RFC 8601 `Authentication-Results` checks to block spoofed `From:` headers |
| `workspace` | Default working directory passed to CLI coding agents |
| `workspaces` | Optional map of named repos — string path or policy object `{"path": "...", "readonly": true, "provider": "claude"}` (routed via `agent+name@domain.com` or `[repo:name]`) |
| `include_git_diff` | Embeds colorized `git diff` review cards when the agent modifies a Git workspace (`true` by default) |
| `max_inline_prompt_chars` | Spills oversized forwarded emails to `task_dir/email_body.txt` to prevent OS `ARG_MAX` errors (default `16000`) |
| `voice_transcribe_hook` | `""` (off), `"auto"` (local Whisper CLI), or custom command to transcribe audio attachments |
| `locale` | `"en"` (default) or `"zh"` for localized email cards & system notices |
| `default_provider` | `"claude"`, `"codex"`, `"opencode"`, `"gemini"`, `"agy"`, or `"custom"` |
| `large_file_hook` | Optional command to upload files exceeding `max_attach_mb` and return a URL |
| `safety_guardrails` | Injects confirmation-before-high-risk-action instructions into agent prompts (`true` by default) |

### Example: Using `custom` Provider (e.g. Aider or Local Script)

```json
"providers": {
  "custom": {
    "command": ["my-agent-cli", "--workspace", "{workspace}", "--prompt", "{prompt}"],
    "resume_command": ["my-agent-cli", "--resume", "{session_id}", "--prompt", "{prompt}"],
    "output_format": "text"
  }
}
```

---

## Architecture Principle: Core Frozen, Extensions Open

To keep MailCode rock-solid when shared or customized by AI agents, MailCode enforces a strict microkernel boundary (see [CORE_LOCK.md](CORE_LOCK.md) and [AGENTS.md](AGENTS.md)):

| Layer | Scope | Policy | Purpose |
| :--- | :--- | :---: | :--- |
| **L0 Immutable Core** | `src/mailcode/*` (IMAP IDLE, RFC 5322 threading, loop guard, SQLite state, renderer) | **🔒 Frozen** | Upgrade via official releases only; prevents accidental regressions in mail delivery |
| **L1 Declarative Surface** | `config.json` & branding assets | **🎨 Config-only** | Mailboxes, allowlists, `+repo` workspaces, model tags, client icon/name |
| **L2 Open Extensions** | `providers.custom`, hooks, `mailcode send`, skills & plugins | **🚀 Open for secondary dev** | Build personalized workflows and tools safely isolated from the core |

---

## Security Model

Because MailCode executes local CLI coding agents on your machine, treat security seriously:

1. **Dedicated mailbox recommended:** Create a separate inbox/alias for the agent (e.g. `agent@yourdomain.com`) rather than pointing MailCode at your primary personal inbox.
2. **Strict sender allowlist:** Only exact addresses in `allowed_senders` are processed. All other senders are dropped immediately.
3. **Anti-spoofing (`require_auth_pass`):** Standard `From:` headers can be spoofed unless authenticated. Set `"require_auth_pass": "dmarc"` (or `"dkim,dmarc"`) in `config.json` so MailCode verifies `Authentication-Results` / `ARC-Authentication-Results` headers written by your receiving mail server and rejects unauthenticated messages automatically.
4. **Loop protection:** Outbound emails carry `X-MailCode-Bridge: 1`; inbound `Auto-Submitted` vacation/bounce messages are ignored.
5. **Secret hygiene:** `mailcode init` writes `config.json` with `0600` permissions, and `"password": "env:MAILCODE_PASSWORD"` avoids storing credentials on disk altogether.
6. **Human-in-the-loop guardrails:** Enabled by default (`safety_guardrails: true`) so agents draft external communications or destructive operations and wait for your explicit email reply before acting.

---

## Development & Testing

```bash
pip install -e ".[dev]"
pytest -v
```

---

## License

[MIT](LICENSE)
