# Changelog

## 0.1.0 (2026-12-15)

Initial open-source release of **MailCode**:

- Zero-dependency Python 3.10+ daemon using IMAP IDLE (1-2s real-time push) with automatic polling fallback.
- Built-in adapters for **Claude Code**, **OpenAI Codex CLI**, **OpenCode**, **Gemini CLI**, **Antigravity CLI (`agy`)**, and generic **Custom CLI** templates.
- RFC 5322 email threading (`In-Reply-To` / `References`) with per-thread provider & session persistence in SQLite WAL.
- Full-fidelity forwarded email preservation, automatic quoted-reply stripping on follow-ups, and bidirectional attachment / inline screenshot handling.
- Zero-dependency mobile-first Markdown-to-HTML email card renderer (tables, fenced code blocks, GitHub Alerts, checklists, CID inline image previews).
- Instant zero-quota control commands (`/status`, `/stop`), smart delayed acknowledgements, crash/restart recovery notices, and subject routing tags (`[claude]`, `[codex]`, `[plan]`, `[model:...]`).
- Unified CLI: `mailcode init`, `mailcode run`, `mailcode send`, `mailcode doctor`, `mailcode providers`, `mailcode install-service`.
