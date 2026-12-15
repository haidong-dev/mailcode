"""Thread-safe SQLite WAL state store for deduplication, threading, and outbound context."""

from __future__ import annotations

import re
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple


@dataclass(frozen=True)
class ThreadRef:
    provider: str
    session_id: str
    workspace_key: Optional[str] = None


@dataclass(frozen=True)
class OutboundContext:
    subject: str
    body_excerpt: str


SESSION_MARKER_RE = re.compile(
    r"\[MailCode-Session:\s*(?:([a-zA-Z0-9_-]+):)?([^\s\]]+)\]"
)


class StateStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=15)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS processed_messages (
                    message_id TEXT PRIMARY KEY,
                    sender TEXT,
                    subject TEXT,
                    provider TEXT,
                    session_id TEXT,
                    status TEXT,
                    created_at TEXT
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS thread_map (
                    message_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    subject TEXT,
                    workspace_key TEXT,
                    created_at TEXT
                )
                """
            )
            # Smooth schema migration for v0.1.0 SQLite databases
            cols = {
                row[1]
                for row in self._conn.execute("PRAGMA table_info(thread_map)").fetchall()
            }
            if "workspace_key" not in cols:
                self._conn.execute("ALTER TABLE thread_map ADD COLUMN workspace_key TEXT")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS outbound_context (
                    message_id TEXT PRIMARY KEY,
                    subject TEXT,
                    body_excerpt TEXT,
                    created_at TEXT
                )
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def is_processed(self, message_id: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM processed_messages WHERE message_id = ?", (message_id,)
            ).fetchone()
            return row is not None

    def mark_message(
        self,
        message_id: str,
        sender: str,
        subject: str,
        provider: Optional[str],
        session_id: Optional[str],
        status: str,
    ) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO processed_messages
                (message_id, sender, subject, provider, session_id, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (message_id, sender, subject, provider, session_id, status, now),
            )
            self._conn.commit()

    def record_thread(
        self,
        message_id: str,
        provider: str,
        session_id: str,
        subject: str,
        workspace_key: Optional[str] = None,
    ) -> None:
        if not message_id or not session_id:
            return
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO thread_map
                (message_id, provider, session_id, subject, workspace_key, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id.strip(),
                    provider.strip(),
                    session_id.strip(),
                    subject,
                    workspace_key.strip() if workspace_key else None,
                    now,
                ),
            )
            self._conn.commit()

    def record_outbound_context(
        self, message_id: str, subject: str, body_excerpt: str
    ) -> None:
        if not message_id:
            return
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO outbound_context
                (message_id, subject, body_excerpt, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (message_id.strip(), subject, (body_excerpt or "")[:2000], now),
            )
            self._conn.commit()

    @staticmethod
    def _candidate_message_ids(in_reply_to: str, references: str) -> List[str]:
        candidates: List[str] = []
        if in_reply_to:
            candidates.extend(re.findall(r"<[^>]+>", in_reply_to) or [in_reply_to.strip()])
        if references:
            refs = re.findall(r"<[^>]+>", references)
            candidates.extend(reversed(refs))
        return candidates

    def lookup_thread(
        self,
        in_reply_to: str,
        references: str,
        body_text: str,
        default_provider: str = "claude",
    ) -> Optional[ThreadRef]:
        candidates = self._candidate_message_ids(in_reply_to, references)
        with self._lock:
            for mid in candidates:
                row = self._conn.execute(
                    "SELECT provider, session_id, workspace_key FROM thread_map WHERE message_id = ?",
                    (mid,),
                ).fetchone()
                if row and row[1]:
                    return ThreadRef(
                        provider=str(row[0] or default_provider),
                        session_id=str(row[1]),
                        workspace_key=str(row[2]) if row[2] else None,
                    )

        m = SESSION_MARKER_RE.search(body_text or "")
        if m:
            prov = (m.group(1) or default_provider).strip()
            sess = m.group(2).strip()
            if sess:
                return ThreadRef(provider=prov, session_id=sess)
        return None

    def lookup_outbound_context(
        self, in_reply_to: str, references: str
    ) -> Optional[OutboundContext]:
        candidates = self._candidate_message_ids(in_reply_to, references)
        with self._lock:
            for mid in candidates:
                row = self._conn.execute(
                    "SELECT subject, body_excerpt FROM outbound_context WHERE message_id = ?",
                    (mid,),
                ).fetchone()
                if row:
                    return OutboundContext(
                        subject=str(row[0] or ""),
                        body_excerpt=str(row[1] or ""),
                    )
        return None

    def list_interrupted(self) -> List[Tuple[str, str, str, Optional[str], Optional[str], str]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT message_id, sender, subject, provider, session_id, created_at
                FROM processed_messages
                WHERE status = 'PROCESSING'
                """
            ).fetchall()
            return [
                (
                    str(r[0]),
                    str(r[1] or ""),
                    str(r[2] or ""),
                    str(r[3]) if r[3] else None,
                    str(r[4]) if r[4] else None,
                    str(r[5] or ""),
                )
                for r in rows
            ]

    def list_recent(self, limit: int = 8) -> List[Tuple[str, str, str]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT subject, status, created_at
                FROM processed_messages
                WHERE status NOT IN ('IGNORED_UNAUTHORIZED')
                ORDER BY created_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [(str(r[0] or ""), str(r[1] or ""), str(r[2] or "")) for r in rows]

    def list_history(
        self, limit: int = 20
    ) -> List[Tuple[str, str, str, str, str, str]]:
        """Return detailed task history rows: (created_at, status, provider, session_id, sender, subject)."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT created_at, status, provider, session_id, sender, subject
                FROM processed_messages
                ORDER BY created_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [
                (
                    str(r[0] or ""),
                    str(r[1] or ""),
                    str(r[2] or "-"),
                    str(r[3] or "-"),
                    str(r[4] or ""),
                    str(r[5] or ""),
                )
                for r in rows
            ]
