"""SQLite-backed memory store for thread-mesh with FTS5 + LIKE fallback."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path.home() / ".mamacita" / "memory.db"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MemoryStore:
    """Local SQLite store for topics and memories."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._fts5 = False
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS topics (
                name TEXT PRIMARY KEY,
                description TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                tags TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                FOREIGN KEY(topic) REFERENCES topics(name) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_memories_topic_created
                ON memories(topic, created_at DESC);
            """
        )
        try:
            self._conn.executescript(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                    title,
                    content,
                    tags,
                    content='memories',
                    content_rowid='id'
                );

                CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
                    INSERT INTO memories_fts(rowid, title, content, tags)
                    VALUES (new.id, new.title, new.content, new.tags);
                END;

                CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
                    INSERT INTO memories_fts(memories_fts, rowid, title, content, tags)
                    VALUES ('delete', old.id, old.title, old.content, old.tags);
                END;

                CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
                    INSERT INTO memories_fts(memories_fts, rowid, title, content, tags)
                    VALUES ('delete', old.id, old.title, old.content, old.tags);
                    INSERT INTO memories_fts(rowid, title, content, tags)
                    VALUES (new.id, new.title, new.content, new.tags);
                END;
                """
            )
            self._fts5 = True
        except sqlite3.OperationalError:
            self._fts5 = False
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> MemoryStore:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @staticmethod
    def _decode_row(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "topic": row["topic"],
            "title": row["title"],
            "content": row["content"],
            "tags": json.loads(row["tags"]),
            "created_at": row["created_at"],
        }

    def save_memory(
        self,
        topic: str,
        title: str,
        content: str,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        tags_list = list(tags) if tags else []
        tags_json = json.dumps(tags_list)
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO topics(name, description, updated_at)
                VALUES (?, '', ?)
                ON CONFLICT(name) DO UPDATE SET updated_at = excluded.updated_at
                """,
                (topic, now),
            )
            cur = self._conn.execute(
                """
                INSERT INTO memories(topic, title, content, tags, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (topic, title, content, tags_json, now),
            )
        return {
            "id": cur.lastrowid,
            "topic": topic,
            "title": title,
            "tags": tags_list,
            "created_at": now,
        }

    def get_topic_context(self, topic: str, limit: int = 5) -> dict[str, Any]:
        topic_row = self._conn.execute(
            "SELECT name, description, updated_at FROM topics WHERE name = ?",
            (topic,),
        ).fetchone()
        if topic_row is None:
            return {"topic": topic, "description": "", "updated_at": None, "memories": []}

        rows = self._conn.execute(
            """
            SELECT id, topic, title, content, tags, created_at
            FROM memories
            WHERE topic = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (topic, limit),
        ).fetchall()
        return {
            "topic": topic_row["name"],
            "description": topic_row["description"],
            "updated_at": topic_row["updated_at"],
            "memories": [self._decode_row(r) for r in rows],
        }

    def list_topics(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT t.name, t.description, t.updated_at, COUNT(m.id) AS memory_count
            FROM topics t
            LEFT JOIN memories m ON m.topic = t.name
            GROUP BY t.name
            ORDER BY t.updated_at DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def search_memory(
        self,
        query: str,
        topic: str | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        if self._fts5:
            try:
                return self._search_fts5(query, topic, limit)
            except sqlite3.OperationalError:
                pass
        return self._search_like(query, topic, limit)

    def _search_fts5(
        self, query: str, topic: str | None, limit: int
    ) -> list[dict[str, Any]]:
        sql = """
            SELECT m.id, m.topic, m.title, m.content, m.tags, m.created_at
            FROM memories_fts f
            JOIN memories m ON m.id = f.rowid
            WHERE memories_fts MATCH ?
        """
        params: list[Any] = [query]
        if topic is not None:
            sql += " AND m.topic = ?"
            params.append(topic)
        sql += " ORDER BY bm25(memories_fts) LIMIT ?"
        params.append(limit)
        rows = self._conn.execute(sql, params).fetchall()
        return [self._decode_row(r) for r in rows]

    def _search_like(
        self, query: str, topic: str | None, limit: int
    ) -> list[dict[str, Any]]:
        pattern = f"%{query}%"
        sql = """
            SELECT id, topic, title, content, tags, created_at
            FROM memories
            WHERE (title LIKE ? OR content LIKE ? OR tags LIKE ?)
        """
        params: list[Any] = [pattern, pattern, pattern]
        if topic is not None:
            sql += " AND topic = ?"
            params.append(topic)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        rows = self._conn.execute(sql, params).fetchall()
        return [self._decode_row(r) for r in rows]
