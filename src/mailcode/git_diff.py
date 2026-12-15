"""Zero-dependency Git diff snapshot & collector for MailCode review cards."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class GitSnapshot:
    is_repo: bool
    head_sha: str = ""
    status_lines: Set[str] = field(default_factory=set)
    diff_hash: str = ""


def _run_git(workspace: str, args: List[str], timeout: int = 15) -> Tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout or ""
    except Exception:
        return -1, ""


def capture_git_snapshot(workspace: str) -> GitSnapshot:
    """Capture a lightweight Git state before an agent turn starts."""
    if not Path(workspace).is_dir():
        return GitSnapshot(is_repo=False)

    rc, out = _run_git(workspace, ["rev-parse", "--is-inside-work-tree"])
    if rc != 0 or out.strip().lower() != "true":
        return GitSnapshot(is_repo=False)

    rc_head, head_out = _run_git(workspace, ["rev-parse", "HEAD"])
    head_sha = head_out.strip() if rc_head == 0 else ""

    rc_st, st_out = _run_git(workspace, ["status", "--porcelain"])
    status_lines = {line for line in st_out.splitlines() if line.strip()} if rc_st == 0 else set()

    rc_df, df_out = _run_git(workspace, ["diff", "--stat"])
    diff_sig = df_out.strip() if rc_df == 0 else ""

    return GitSnapshot(
        is_repo=True,
        head_sha=head_sha,
        status_lines=status_lines,
        diff_hash=diff_sig,
    )


def _count_diff_stats(diff_text: str) -> Tuple[int, int, List[str]]:
    insertions = 0
    deletions = 0
    files: List[str] = []
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            parts = line.split()
            if len(parts) >= 4:
                fname = parts[3][2:] if parts[3].startswith("b/") else parts[3]
                if fname not in files:
                    files.append(fname)
        elif line.startswith("+") and not line.startswith("+++"):
            insertions += 1
        elif line.startswith("-") and not line.startswith("---"):
            deletions += 1
    return insertions, deletions, files


def collect_git_diff(
    workspace: str,
    before: GitSnapshot,
    *,
    max_lines: int = 120,
) -> Optional[Dict[str, Any]]:
    """
    Collect a clean, bounded diff summary if the agent changed the repository
    (either via new commits or working-tree edits / new untracked files).
    Returns None if nothing changed during this turn.
    """
    if not before.is_repo:
        return None

    rc_head, head_out = _run_git(workspace, ["rev-parse", "HEAD"])
    after_head = head_out.strip() if rc_head == 0 else ""

    rc_st, st_out = _run_git(workspace, ["status", "--porcelain"])
    after_status = {line for line in st_out.splitlines() if line.strip()} if rc_st == 0 else set()

    rc_df_sig, df_sig_out = _run_git(workspace, ["diff", "--stat"])
    after_diff_sig = df_sig_out.strip() if rc_df_sig == 0 else ""

    head_changed = bool(before.head_sha and after_head and before.head_sha != after_head)
    status_changed = after_status != before.status_lines
    diff_changed = after_diff_sig != before.diff_hash

    if not (head_changed or status_changed or diff_changed):
        return None

    # Prefer diff against the pre-turn HEAD when commits were created or staged/unstaged changes exist
    diff_chunks: List[str] = []
    if before.head_sha:
        rc_d, d_out = _run_git(workspace, ["diff", before.head_sha, "--no-color", "--unified=2"])
        if rc_d == 0 and d_out.strip():
            diff_chunks.append(d_out.strip())
    else:
        rc_d, d_out = _run_git(workspace, ["diff", "--no-color", "--unified=2"])
        if rc_d == 0 and d_out.strip():
            diff_chunks.append(d_out.strip())

    # Identify newly created untracked files during this turn
    new_untracked: List[str] = []
    for line in sorted(after_status - before.status_lines):
        if line.startswith("?? "):
            new_untracked.append(line[3:].strip())

    full_diff = "\n".join(diff_chunks).strip()
    insertions, deletions, files = _count_diff_stats(full_diff)

    for uf in new_untracked:
        if uf not in files:
            files.append(uf)

    if not full_diff and not new_untracked:
        return None

    all_lines = full_diff.splitlines() if full_diff else []
    truncated = len(all_lines) > max_lines
    preview_lines = all_lines[:max_lines]

    return {
        "files": files,
        "files_count": len(files),
        "insertions": insertions,
        "deletions": deletions,
        "new_files": new_untracked,
        "diff_lines": preview_lines,
        "truncated": truncated,
        "total_lines": len(all_lines),
        "committed": head_changed,
    }


def collect_working_tree_diff(
    workspace: str, *, max_lines: int = 120
) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """
    Inspect current uncommitted Git working tree changes (for zero-quota `/diff` command).
    Returns (is_git_repo, diff_data_or_none).
    """
    if not Path(workspace).is_dir():
        return False, None

    rc, out = _run_git(workspace, ["rev-parse", "--is-inside-work-tree"])
    if rc != 0 or out.strip().lower() != "true":
        return False, None

    rc_head, _ = _run_git(workspace, ["rev-parse", "HEAD"])
    if rc_head == 0:
        rc_d, d_out = _run_git(workspace, ["diff", "HEAD", "--no-color", "--unified=2"])
    else:
        rc_d, d_out = _run_git(workspace, ["diff", "--no-color", "--unified=2"])

    full_diff = d_out.strip() if rc_d == 0 else ""

    rc_st, st_out = _run_git(workspace, ["status", "--porcelain"])
    untracked: List[str] = []
    if rc_st == 0:
        for line in st_out.splitlines():
            if line.startswith("?? "):
                untracked.append(line[3:].strip())

    insertions, deletions, files = _count_diff_stats(full_diff)
    for uf in untracked:
        if uf not in files:
            files.append(uf)

    if not full_diff and not untracked:
        return True, None

    all_lines = full_diff.splitlines() if full_diff else []
    return True, {
        "files": files,
        "files_count": len(files),
        "insertions": insertions,
        "deletions": deletions,
        "new_files": untracked,
        "diff_lines": all_lines[:max_lines],
        "truncated": len(all_lines) > max_lines,
        "total_lines": len(all_lines),
        "committed": False,
    }
