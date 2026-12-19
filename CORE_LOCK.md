# Core Frozen, Extensions Open (`CORE_LOCK.md`)

MailCode adopts the same microkernel discipline that makes tools like **OpenCode**, **VS Code**, and **Obsidian** both rock-solid and infinitely extensible:

| Layer | Scope | Modification Policy | Examples |
| :--- | :--- | :---: | :--- |
| **L0 Immutable Core** | `src/mailcode/*` (protocol, threading, loop guard, SQLite state, HTML renderer) | **🔒 Frozen** (upgrade via official releases only) | IMAP IDLE, RFC 5322 thread tracking, DMARC/DKIM verification, process-group cancellation |
| **L1 Declarative Surface** | `config.json`, branding assets | **🎨 Config-only** | Mailbox, allowlist, `+repo` workspaces, readonly locks, model tags, app icon & title |
| **L2 Open Extensions** | External adapters, hooks, skills, plugins | **🚀 Open for secondary dev** | `providers.custom`, `voice_transcribe_hook`, `mailcode send` automations, companion plugins |

## Why?

When users (or their AI agents) freely modify core email transport code, subtle regressions (dropped emails, IMAP hangs, infinite reply loops) quickly break trust in the entire system. Locking L0 while keeping L1/L2 open guarantees that **every user gets an unbreakable email backbone while still building their own personalized AI workspace on top**.
