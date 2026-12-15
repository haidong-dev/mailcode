# Changelog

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
