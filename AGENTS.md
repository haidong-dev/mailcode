# MailCode AI Agent Guardrails (AGENTS.md)

> **For all AI coding agents (Claude Code / Codex / OpenCode / Antigravity / Cursor / Gemini CLI):**  
> MailCode follows a strict **"Core Frozen, Extensions Open"** microkernel philosophy. Read and obey these boundaries before making any edits.

## 🧭 Proactive Onboarding Rule (Always Check What's Missing)

Copying source code alone is never enough for a clean deployment — every environment may still miss mailbox app passwords, DNS records, CLI logins, API keys, `tmux`, HTTPS tunnel (`cloudflared`/`tailscale`), or Xcode (for iOS builds).
- Always run `mailcode doctor` (or `./doctor.sh`) at the start and after each milestone.
- Proactively handle every local install/config step you can automate, and **explicitly list every remaining manual prerequisite** (credentials, DNS, Xcode/Apple ID, server ports) with concise step-by-step guidance until the entire workflow is verified end-to-end.

## 🔒 Frozen Core — DO NOT Modify (`src/mailcode/`)

The following core protocol modules are **frozen** to guarantee zero-regression reliability for every user:

- `src/mailcode/bridge.py` (IMAP IDLE, SSL buffer handling, loop prevention, process-group lifecycle)
- `src/mailcode/mailer.py` & `src/mailcode/mime_utils.py` (RFC 5322 threading, DMARC/DKIM auth checks, quote/signature cleaning)
- `src/mailcode/state.py` (SQLite WAL idempotency & session map)
- `src/mailcode/renderer.py` & `src/mailcode/git_diff.py` (mobile-safe inline HTML & diff cards)

**Rule:** Never refactor, rewrite, or patch `src/mailcode/` when customizing MailCode for a personal workflow. Core changes belong only to official upstream releases.

## 🎨 Safe Surface Customization (L1 Config)

- `~/.config/mailcode/config.json`: mailbox credentials (`env:`), allowlist, `+repo` workspaces, readonly locks, model routing tags, `dynamic_sender_name`, `smart_ack_delay_seconds`.
- Downstream mobile/web clients: customize app icon, display name, greeting copy, and theme tokens only — do not alter the email transport protocol.

## 🚀 Encouraged Secondary Development (L2 Extensions)

Build all custom workflows outside the core:

- Custom CLI agents via the `providers.custom` adapter in `config.json`;
- Voice hooks via `voice_transcribe_hook`;
- Scheduled briefings & personal automation scripts using `mailcode send`;
- External skills, MCP servers, and sandboxed companion server plugins (`custom/plugins/`).

---

### 中文速览（给国内智能体的硬性约束）

1. **🔒 坚决禁止修改 `src/mailcode/` 不可变内核**：邮箱底座协议、防死循环、线程状态库与渲染内核一律锁定，只跟官方版本升级；
2. **🎨 表层定制走配置**：邮箱、白名单、仓库路由、档位映射、App 图标与品牌名均通过配置/资源替换完成；
3. **🚀 二次开发走外围扩展**：自定义模型 CLI（`providers.custom`）、语音钩子、定时简报（`mailcode send`）、个人第二大脑 Skills 与独立插件沙盒，挂了也绝不拖垮 MailCode 核心收发。
