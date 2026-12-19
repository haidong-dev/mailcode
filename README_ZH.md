<div align="center">

# MailCode

**用任意邮箱远程指挥 Claude Code、Codex、OpenCode、Gemini CLI 与任意本地 AI Coding Agent。**

零第三方依赖 · IMAP IDLE 1–2 秒实时响应 · RFC 5322 多轮线程续聊 · 双向附件/内联图 · 移动端优先 HTML 卡片

[English](README.md) · [简体中文](README_ZH.md)

<br>

<img src="docs/assets/preview.png" alt="MailCode 桌面端与手机端邮件卡片实景预览" width="100%" />

</div>

---

## 为什么选择 Email，而不是聊天机器人或盯终端？

很多开发者都在折腾 Telegram / Discord / Slack Bot 来远程操作本机的 Coding Agent，但**电子邮件不仅在技术上零成本，更在「工作节奏」和「成果协作」上天生碾压聊天工具**：

- **咨询与执行合二为一：先当顾问聊透，再当工程师直接干**：传统工作流里，我们在网页端找 AI 聊方案，再手动复制进终端让它写代码。而在 MailCode 里，排版清爽的邮件本身就是极佳的深度思考与咨询界面——你可以先像请教资深顾问一样反复追问、看对比表格、理清方向；一旦拍板，**不用换工具、不用复制上下文，在同一个线程里回一句「按方案执行」，它原地就动工改代码、跑测试并交付成品**。
- **一道隔绝焦躁感的「异步缓冲墙」**：直接守在终端或对话框里看 AI 一行行输出，容易让人莫名急躁、打断深度工作。用邮箱给 AI 派活，发完就继续忙自己的事，什么时候有空再打开收件箱看成品、从容回复——**按自己的节奏掌控 AI，而不是被 AI 牵着走**。
- **天然有「标题」，多任务条理分明**：对话框开多了极易混乱，几天后根本找不到历史任务；邮件天生带主题、时间线、搜索与归档，每项工作一目了然、便于记忆和管理。
- **阶段成果一键转发 / 抄送协作**：普通智能体做完一份报告、图表或 PDF 后，发给同事或客户还得反复下载、复制、重新排版。MailCode 交付回你邮箱的本身就是排版精美、附带附件的成品邮件——你先独自审阅把关，满意后直接点 **「转发」** 即可发给或抄送给相关人员，交付零摩擦。
- **零安装、全平台原生**：iPhone 邮件、Gmail、Foxmail、Outlook、Apple Mail 打开即用，无需额外 App 或公网中转服务器。
- **原生多线程 & 转发真实素材**：每封邮件线程通过标准 `In-Reply-To` / `References` 1:1 绑定 Agent 会话；转发客户邮件、报错截图或 PDF 时完整保留全文，跟进回复时自动剥离历史引用。
- **定时简报直接回复追问**：配合 `mailcode send`，任何定时脚本或监控发来的日报邮件，收到后直接点「回复」就能让本地 Agent 接着查日志、写修复方案。

---

## 支持的 Coding Agent

| 邮件标题标签 | CLI 工具 | 多轮会话恢复 | 只读 / 规划模式 | 附件处理 |
| :--- | :--- | :---: | :---: | :--- |
| `[claude]` | **Claude Code** (`claude`) | `--resume <id>` | `--permission-mode plan` | 自动落盘供读取 |
| `[codex]` | **OpenAI Codex CLI** (`codex`) | `exec resume <id>` | `-s read-only` | 图片透传 `-i` + 落盘 |
| `[opencode]` | **OpenCode** (`opencode`) | `-s <id>` | `--agent plan` | 文件透传 `-f` + 落盘 |
| `[gemini]` | **Gemini CLI** (`gemini`) | `-r <id>` | `--approval-mode plan` | 自动落盘供读取 |
| `[agy]` | **Antigravity CLI** (`agy`) | `--resume <id>` | `--mode plan` | 自动落盘供读取 |
| `[custom]` | **任意自定义 CLI** | 可配置 `resume_command` | 透传 `{mode}` | 自动落盘供读取 |

> 只要一个邮件线程指定过某个引擎（例如 `[codex]`），MailCode 会在 SQLite 中记住该线程绑定的引擎与会话 ID，后续直接回复即可，无需重复写标签。

---

## 3 分钟快速上手

### 1. 安装并 10 秒零邮箱抢先体验（零第三方依赖，仅需 Python 3.10+）

```bash
git clone https://github.com/haidong-dev/mailcode.git
cd mailcode
pip install -e .

# 无需配置邮箱，本地 10 秒体验路由、Git Diff 卡片与 HTML 邮件预览
mailcode simulate -s "[claude] [plan] 审查当前仓库" --dry-run --open
```

### 2. 运行交互式配置向导

```bash
mailcode init
```

内置 **Gmail、Fastmail、iCloud、Outlook、QQ 邮箱、阿里企业邮箱及自定义 IMAP/SMTP** 预设，自动检测本机已安装的 CLI Agent，实测 IMAP（含 IDLE 支持检查）与 SMTP 登录后写入权限 `600` 的 `~/.config/mailcode/config.json`（也支持用 `env:MAILCODE_PASSWORD` 环境变量读取密码）。

### 3. 自检与启动

```bash
mailcode doctor   # 检查配置权限、IMAP IDLE、SMTP、工作目录与本地 Agent
mailcode run      # 启动常驻守护进程
```

### 4. 配置开机自启（macOS LaunchAgent / Linux systemd）

```bash
mailcode install-service --write
```

---

## 实用玩法

- **多项目子地址 & 标题标签路由**：
  - 在 `config.json` 配置 `workspaces`（如 `{"backend": "~/projects/backend", "ios": "~/projects/ios"}`）后，直接发邮件到 **`agent+backend@yourdomain.com`** 或标题写 **`[repo:backend]`**，自动切到对应代码库执行，后续回复自动记住该仓库；
  - `[codex] 给 auth.py 补单元测试`
  - `[claude] [plan] 帮我审计数据库迁移风险`（只读规划，不改代码）
  - `[claude] [model:opus] 深度重构方案`
- **邮件内嵌红绿着色 `git diff` 审阅卡片**：Agent 修改或提交代码后，回信自动附带 GitHub 风格的红绿高亮 Diff 摘要（增删行数与核心变更），在手机邮箱里看完直接回复「确认提交并推送」。
- **零额度控制指令**（不消耗 AI 配额、不阻塞任务锁）：
  - 回复 `/status`（或 `状态`）：查看当前运行中的任务表和最近处理记录。
  - 回复 `/stop`（或 `取消`）：立即向当前线程的 Agent 进程组发送中止信号。
  - 回复 `/diff`（或 `变更`）：1 秒返回当前仓库未提交的红绿 `git diff` 审阅卡片。
  - 回复 `/help`（或 `帮助`）：返回所有已配置的 `workspaces` 子地址、只读锁和可用引擎速查卡。
- **仓库级强制只读锁 & 超长邮件防爆护栏**：`workspaces` 支持对象策略 `{"prod": {"path": "~/prod", "readonly": true}}` 强制锁死生产库只读；超长转发邮件自动落盘 `email_body.txt`，根治命令行 `ARG_MAX` 崩溃。
- **语音邮件派活（`voice_transcribe_hook`）**：设为 `"auto"`（自动探测本机 Whisper）或自定义转写命令，手机发 `.m4a` 语音附件即可直接派活。
- **本地台账与磁盘清理**：`mailcode history` 查看任务记录，`mailcode clean --older-than 30d` 清理历史附件。
- **移动端收件箱可读性增强（v0.4.0）**：
  - **动态任务名发件人昵称（`dynamic_sender_name: true`）**：回信时自动把清理后的任务主题作为发件人昵称，让手机收件箱第一行粗体直出任务名而不是清一色机器人名；
  - **隐形摘要 Preheader**：自动提取答复首句核心结论写入隐藏 Preheader，列表预览一眼见答案；
  - **移动端引用与签名清洗加固**：兼容 QQ 邮箱同行拼接、网易邮箱大师与中英文手机签名（`发自我的iPhone` / `Sent from my iPhone` 等），自动去重 `回复：回复：Re:` 叠前缀，并保留/渲染 `> [!QUOTE]` 定向引用块。
- **智能延迟回执**：3 分钟内（默认 `smart_ack_delay_seconds: 180`）完成的任务直接回正式答复不打扰；超过阈值才自动发一封“后台深度处理中”进度提醒。
- **重启防重复副作用**：电脑重启或服务中断时，MailCode 不会擅自重跑上次中断的任务，而是发恢复提醒等你回复确认。
- **命令行推送并绑定上下文**：
  ```bash
  mailcode send ./report.pdf -s "本周数据复盘" -b "重点关注第三页转化率变化"
  ```
  手机收到后直接回复这封邮件，即可让本地 Agent 基于这份简报继续分析。

---

## 架构原则：微内核锁定 · 外围自由扩展（Core Frozen, Extensions Open）

为了让 MailCode 在分享和二次开发中始终保持可靠、不因随意改动底层协议而出现漏信或死循环，本项目明确划分三层边界（详见 [CORE_LOCK.md](CORE_LOCK.md) 与给 AI 智能体的硬性护栏 [AGENTS.md](AGENTS.md)）：

| 层级 | 范围 | 修改策略 | 说明 |
| :--- | :--- | :---: | :--- |
| **L0 不可变内核** | `src/mailcode/` 邮箱协议底座、线程状态库、防循环与安全校验 | **🔒 坚决锁定** | 只跟官方版本升级，禁止人工或 AI 随意魔改核心协议，确保基础收发长期稳定 |
| **L1 声明式表层** | `config.json` 与前端品牌资源 | **🎨 配置定制** | 邮箱、白名单、`+repo` 路由、模型档位、App 图标与显示名，改错随时还原 |
| **L2 自由扩展区** | `providers.custom`、钩子脚本、`mailcode send` 与外围插件/Skills | **🚀 鼓励二开** | 接入自定义 Agent、行业工作流、个人第二大脑与独立工具插件，隔离运行不拖垮主体 |

> 个人域名邮箱从零开通与 DNS 配置方法见：[docs/DOMAIN_MAIL_SETUP.md](docs/DOMAIN_MAIL_SETUP.md)。

---

## 安全建议

1. 建议为 Agent 分配独立专用邮箱或子别名，不要直接接管个人主收件箱。
2. 严格配置 `allowed_senders` 白名单，并建议在生产环境开启 **`"require_auth_pass": "dmarc"`**（或 `"dkim,dmarc"`），自动校验收信服务器写入的 `Authentication-Results` 头部，直接拦截伪造发件人邮件。
3. 生产环境推荐配置 `"password": "env:MAILCODE_PASSWORD"`，避免密码落盘。
4. 默认开启 `safety_guardrails: true`，涉及对外发信、公开发布或高危删除时先出草稿等你回复确认。

---

## 开源协议

[MIT](LICENSE)
