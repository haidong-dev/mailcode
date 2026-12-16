"""Minimal EN / ZH localization strings for MailCode emails and templates."""

from __future__ import annotations

from typing import Dict

STRINGS: Dict[str, Dict[str, str]] = {
    "en": {
        "lang_attr": "en",
        "no_subject": "(No Subject)",
        "default_reply_subject": "Task Reply",
        "footer_default": "Reply directly to this email to continue in the same agent session.",
        "footer_ack": "This is a progress notice for a long-running task. The final answer will arrive automatically.",
        "badge_processing": "Running",
        "badge_stopped": "Stopped",
        "badge_interrupted": "Interrupted",
        "badge_done": "Done",
        "badge_error": "Error",
        "task_prefix": "Task: ",
        "elapsed_prefix": "",
        "inline_images_title": "Image Previews (originals attached)",
        "attachments_title": "Attachments",
        "links_title": "Large File Links",
        "links_button": "Open / Download",
        "links_ttl": "Link valid for {ttl} hours",
        "skipped_large_title": "Large Artifacts Saved on Host",
        "skipped_large_note": "Exceeds email attachment limit ({limit} MB) and no large_file_hook is configured.",
        "plain_attachments": "Attachments",
        "plain_links": "Large File Links ({ttl}h TTL)",
        "plain_host_files": "Large Files Saved Locally on Host",
        "git_diff_title": "Git Changes",
        "git_diff_files": "{count} file(s) changed",
        "git_diff_truncated": "Showing first {shown} of {total} diff lines",
        "git_diff_new_files": "New untracked files",
        "plain_git_diff": "Git Changes",
        "alert_NOTE": "Note",
        "alert_TIP": "Tip",
        "alert_IMPORTANT": "Important",
        "alert_WARNING": "Warning",
        "alert_CAUTION": "Caution",
        "alert_QUOTE": "Quoted Message",
        "preheader_code": "[code]",
        "status_title": "# Active MailCode Tasks",
        "status_running_h2": "## Running Now",
        "status_running_cols": "| Subject | Provider / Model | Started | Elapsed |",
        "status_stop_tip": "> [!TIP]\n> Reply `/stop` inside any active email thread to terminate that task immediately.",
        "status_idle": "No tasks are currently running. Send any email to start a new session.",
        "status_recent_h2": "## Recent Tasks",
        "status_recent_cols": "| Time | Subject | Status |",
        "status_model_label": "System Status",
        "stop_not_found": "No matching running task was found (it may have already finished). Reply `/status` to inspect recent tasks.",
        "stop_sent": 'Termination signal sent to **"{subject}"**. Cleaning up the subprocess.',
        "stop_model_label": "Control",
        "interrupted_body": (
            'The previous run of **"{subject}"** (started at `{created_at}`) was interrupted when the host or MailCode daemon restarted.\n\n'
            "> [!NOTE]\n"
            "> To avoid duplicate side effects, MailCode did not auto-retry it. Reply to this email (e.g. `continue` or `retry`) to resume."
        ),
        "interrupted_model_label": "Restart Recovery",
        "ack_body": (
            'Task **"{subject}"** is running in the background (`{model_label}`). '
            "Results and any outbox artifacts will be emailed back to this thread automatically.\n\n"
            "> [!TIP]\n"
            "> Reply `/status` anytime to check active jobs, or `/stop` to cancel this run."
        ),
        "mode_readonly": "Read-Only",
        "cancelled_body": "Task cancelled as requested. Reply to this email whenever you want to run it again or adjust instructions.",
        "timeout_body": "Task timed out after {minutes} minutes and was terminated. Reply to this email to break it into smaller steps.",
        "diff_model_label": "Git Diff",
        "diff_not_git": "Workspace `{workspace}` is not a Git repository.",
        "diff_clean": "Working tree in `{workspace}` is clean — no uncommitted changes.",
        "diff_header": "Uncommitted working-tree changes in **`{workspace}`** (`{path}`).",
        "help_model_label": "Quick Reference",
        "help_title": "# MailCode Quick Reference",
        "voice_transcript_label": "Voice Note Transcript",
    },
    "zh": {
        "lang_attr": "zh-CN",
        "no_subject": "（无主题）",
        "default_reply_subject": "任务回复",
        "footer_default": "直接回复本邮件，即可在同一任务上下文中继续追问或修改。",
        "footer_ack": "这是一封长任务进度提醒，完成后会自动发出正式答复。",
        "badge_processing": "处理中",
        "badge_stopped": "已中止",
        "badge_interrupted": "上次中断",
        "badge_done": "已完成",
        "badge_error": "执行异常",
        "task_prefix": "任务：",
        "elapsed_prefix": "耗时 ",
        "inline_images_title": "图片预览（原图已附在邮件附件中）",
        "attachments_title": "本次产物附件",
        "links_title": "大文件下载直链",
        "links_button": "打开预览 / 下载",
        "links_ttl": "链接 {ttl} 小时内有效",
        "skipped_large_title": "已保存在本机的大文件产物",
        "skipped_large_note": "超过邮件附件上限（{limit} MB）且未配置大文件上传钩子（large_file_hook）。",
        "plain_attachments": "本次产物附件",
        "plain_links": "大文件直链（{ttl} 小时有效）",
        "plain_host_files": "已保存在本机的大文件",
        "git_diff_title": "代码变更（Git Diff）",
        "git_diff_files": "共变更 {count} 个文件",
        "git_diff_truncated": "已展示前 {shown} 行（共 {total} 行）",
        "git_diff_new_files": "新增未跟踪文件",
        "plain_git_diff": "代码变更（Git Diff）",
        "alert_NOTE": "说明",
        "alert_TIP": "建议",
        "alert_IMPORTANT": "重要",
        "alert_WARNING": "注意",
        "alert_CAUTION": "警示",
        "alert_QUOTE": "引用历史消息",
        "preheader_code": "[代码]",
        "status_title": "# 当前邮箱任务运行状态",
        "status_running_h2": "## 正在执行中",
        "status_running_cols": "| 主题 | 引擎 / 档位 | 开始时间 | 已耗时 |",
        "status_stop_tip": "> [!TIP]\n> 在任意运行中的邮件线程里回复 `/stop` 或 `取消`，即可立即中止该任务。",
        "status_idle": "当前没有正在执行中的后台任务，随时可以派新活。",
        "status_recent_h2": "## 最近处理记录",
        "status_recent_cols": "| 时间 | 主题 | 状态 |",
        "status_model_label": "系统查询",
        "stop_not_found": "当前没有找到可中止的运行中任务（可能已经执行完成）。你可以回复 `/status` 查看最近任务记录。",
        "stop_sent": "已向任务 **「{subject}」** 发送中止信号，正在清理进程。",
        "stop_model_label": "控制指令",
        "interrupted_body": (
            "上一轮处理任务 **「{subject}」**（开始于 `{created_at}`）因本机或后台服务重启而意外中断。\n\n"
            "> [!NOTE]\n"
            "> 为避免重复触发副作用，系统未自动重跑。请直接回复本邮件（例如回复「继续」或「重新执行」），我会立即接上处理。"
        ),
        "interrupted_model_label": "重启恢复",
        "ack_body": (
            "任务 **「{subject}」** 正在后台深度处理中（`{model_label}`），"
            "完成后会自动把结果与成品附件发回本线程。\n\n"
            "> [!TIP]\n"
            "> 如需随时查看进度可回复 `/status`，如需中断可回复 `/stop`。"
        ),
        "mode_readonly": "只读规划",
        "cancelled_body": "已按你的指令中止当前任务。需要重新执行或调整要求时，直接回复这封邮件即可。",
        "timeout_body": "任务执行超过 {minutes} 分钟超时上限，已自动中止。你可以直接回复这封邮件让我拆分步骤继续推进。",
        "diff_model_label": "代码变更",
        "diff_not_git": "工作目录 `{workspace}` 不是 Git 仓库。",
        "diff_clean": "工作目录 `{workspace}` 非常干净，当前没有未提交的代码变更。",
        "diff_header": "工作目录 **`{workspace}`**（`{path}`）当前未提交的代码变更：",
        "help_model_label": "指令速查",
        "help_title": "# MailCode 指令与路由速查",
        "voice_transcript_label": "语音转写内容",
    },
}


def t(locale: str, key: str, **kwargs: object) -> str:
    lang = "zh" if str(locale or "").lower().startswith("zh") else "en"
    template = STRINGS[lang].get(key) or STRINGS["en"].get(key, key)
    return template.format(**kwargs) if kwargs else template
