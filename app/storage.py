"""Kalıcı depolama (SQLite): oturumlar, mesajlar, kullanıcı hafızası, bilgi bankası.

Tek dosya, ek servis yok. FTS5 ile tam metin arama, embedding'ler BLOB olarak saklanır.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL, updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, updated_at);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, role TEXT NOT NULL,
    content TEXT NOT NULL, meta TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id);
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, text TEXT NOT NULL, created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memories_user ON memories(user_id);
CREATE TABLE IF NOT EXISTS kb_docs (
    id TEXT PRIMARY KEY, source TEXT NOT NULL, title TEXT NOT NULL, n_chunks INTEGER NOT NULL,
    created_at REAL NOT NULL, meta TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS kb_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id TEXT NOT NULL, chunk_index INTEGER NOT NULL,
    text TEXT NOT NULL, embedding BLOB
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON kb_chunks(doc_id);
CREATE VIRTUAL TABLE IF NOT EXISTS kb_fts USING fts5(text, content='kb_chunks', content_rowid='id', tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS kb_chunks_ai AFTER INSERT ON kb_chunks BEGIN
    INSERT INTO kb_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS kb_chunks_ad AFTER DELETE ON kb_chunks BEGIN
    INSERT INTO kb_fts(kb_fts, rowid, text) VALUES ('delete', old.id, old.text);
END;
"""


class Store:
    def __init__(self, path: Path | str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)
        self._db.commit()

    def _exec(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._db.execute(sql, params)
            self._db.commit()
            return cur

    def _all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, params).fetchall()]

    # ---------------- oturumlar ----------------
    def create_session(self, user_id: str, title: str = "") -> dict[str, Any]:
        sid = uuid.uuid4().hex[:16]
        now = time.time()
        self._exec("INSERT INTO sessions VALUES (?,?,?,?,?)", (sid, user_id, title, now, now))
        return {"id": sid, "user_id": user_id, "title": title, "created_at": now, "updated_at": now}

    def get_session(self, sid: str, user_id: str | None = None) -> dict[str, Any] | None:
        rows = self._all("SELECT * FROM sessions WHERE id=?", (sid,))
        if not rows or (user_id is not None and rows[0]["user_id"] != user_id):
            return None
        return rows[0]

    def list_sessions(self, user_id: str, limit: int = 100) -> list[dict[str, Any]]:
        return self._all("SELECT * FROM sessions WHERE user_id=? ORDER BY updated_at DESC LIMIT ?", (user_id, limit))

    def rename_session(self, sid: str, title: str) -> None:
        self._exec("UPDATE sessions SET title=?, updated_at=? WHERE id=?", (title[:120], time.time(), sid))

    def delete_session(self, sid: str) -> None:
        self._exec("DELETE FROM messages WHERE session_id=?", (sid,))
        self._exec("DELETE FROM sessions WHERE id=?", (sid,))

    # ---------------- mesajlar ----------------
    def add_message(self, sid: str, role: str, content: str, meta: dict | None = None) -> int:
        now = time.time()
        cur = self._exec("INSERT INTO messages (session_id, role, content, meta, created_at) VALUES (?,?,?,?,?)",
                         (sid, role, content, json.dumps(meta or {}, ensure_ascii=False), now))
        self._exec("UPDATE sessions SET updated_at=? WHERE id=?", (now, sid))
        return int(cur.lastrowid)

    def messages(self, sid: str) -> list[dict[str, Any]]:
        rows = self._all("SELECT * FROM messages WHERE session_id=? ORDER BY id", (sid,))
        for r in rows:
            r["meta"] = json.loads(r["meta"] or "{}")
        return rows

    # ---------------- hafıza ----------------
    def add_memory(self, user_id: str, text: str) -> int:
        cur = self._exec("INSERT INTO memories (user_id, text, created_at) VALUES (?,?,?)", (user_id, text, time.time()))
        return int(cur.lastrowid)

    def memories(self, user_id: str) -> list[dict[str, Any]]:
        return self._all("SELECT id, text, created_at FROM memories WHERE user_id=? ORDER BY id", (user_id,))

    def delete_memory(self, user_id: str, mem_id: int) -> bool:
        return self._exec("DELETE FROM memories WHERE user_id=? AND id=?", (user_id, mem_id)).rowcount > 0

    def clear_memories(self, user_id: str) -> int:
        return self._exec("DELETE FROM memories WHERE user_id=?", (user_id,)).rowcount

    # ---------------- bilgi bankası ----------------
    def add_kb_doc(self, source: str, title: str, chunks: list[str], embeddings: list[bytes | None],
                   meta: dict | None = None) -> str:
        doc_id = uuid.uuid4().hex[:12]
        with self._lock:
            self._db.execute("INSERT INTO kb_docs VALUES (?,?,?,?,?,?)",
                             (doc_id, source, title, len(chunks), time.time(), json.dumps(meta or {}, ensure_ascii=False)))
            self._db.executemany("INSERT INTO kb_chunks (doc_id, chunk_index, text, embedding) VALUES (?,?,?,?)",
                                 [(doc_id, i, c, e) for i, (c, e) in enumerate(zip(chunks, embeddings))])
            self._db.commit()
        return doc_id

    def kb_docs(self) -> list[dict[str, Any]]:
        return self._all("SELECT id, source, title, n_chunks, created_at FROM kb_docs ORDER BY created_at DESC")

    def delete_kb_doc(self, doc_id: str) -> bool:
        self._exec("DELETE FROM kb_chunks WHERE doc_id=?", (doc_id,))
        return self._exec("DELETE FROM kb_docs WHERE id=?", (doc_id,)).rowcount > 0

    def kb_all_embeddings(self) -> list[dict[str, Any]]:
        return self._all("SELECT c.id, c.doc_id, c.chunk_index, c.text, c.embedding, d.title, d.source "
                         "FROM kb_chunks c JOIN kb_docs d ON d.id=c.doc_id WHERE c.embedding IS NOT NULL")

    def kb_fts(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        terms = [t for t in "".join(ch if ch.isalnum() else " " for ch in query).split() if len(t) > 1]
        if not terms:
            return []
        fts_q = " OR ".join(f'"{t}"' for t in terms[:20])
        try:
            return self._all(
                "SELECT c.id, c.doc_id, c.chunk_index, c.text, d.title, d.source, bm25(kb_fts) AS score "
                "FROM kb_fts JOIN kb_chunks c ON c.id=kb_fts.rowid JOIN kb_docs d ON d.id=c.doc_id "
                "WHERE kb_fts MATCH ? ORDER BY score LIMIT ?", (fts_q, limit))
        except sqlite3.OperationalError:
            return []
