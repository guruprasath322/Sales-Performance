import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path):
        self.connection = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.connection.executescript("""
            CREATE TABLE IF NOT EXISTS threads (
                id TEXT PRIMARY KEY,
                state TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY,
                thread_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS messages_by_thread ON messages(thread_id, id);
            CREATE TABLE IF NOT EXISTS plans (
                id TEXT PRIMARY KEY,
                fingerprint TEXT UNIQUE NOT NULL,
                thread_id TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)

    def close(self):
        self.connection.close()

    @contextmanager
    def transaction(self):
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.connection.execute("COMMIT")
        except BaseException:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def state(self, thread):
        row = self.connection.execute("SELECT state FROM threads WHERE id = ?", (thread,)).fetchone()
        return json.loads(row[0]) if row else {"scope": {}, "analysis": None, "draft": None}

    def revision(self, thread):
        return self.connection.execute(
            "SELECT COALESCE(MAX(id), 0) FROM messages WHERE thread_id = ?", (thread,)
        ).fetchone()[0]

    def recent_messages(self, thread, limit=40):
        rows = self.connection.execute(
            "SELECT role, content FROM messages WHERE thread_id = ? ORDER BY id DESC LIMIT ?", (thread, limit)
        ).fetchall()
        return [(role, json.loads(content) if role == "assistant" else content)
                for role, content in reversed(rows)]

    def record_turn(self, thread, state, message, response):
        self.connection.execute(
            "INSERT INTO threads VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET state = excluded.state",
            (thread, json.dumps(state)),
        )
        self.connection.executemany(
            "INSERT INTO messages (thread_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            [(thread, "user", message, timestamp()), (thread, "assistant", json.dumps(response), timestamp())],
        )

    def save_sales_action_plan(self, thread, proposal):
        identity = {
            field: proposal[field] for field in ("issue", "region", "product", "month", "comparison",
                                                   "action", "review_date", "channel", "metric", "value", "limit",
                                                   "supporting_values", "source")
        }
        identity["owner"] = proposal["owner"].casefold()
        # Older databases have unscoped hashes. Reuse those only in their original thread.
        previous = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        digest = hashlib.sha256(f"{thread}:{previous}".encode()).hexdigest()
        existing = self.connection.execute(
            "SELECT id, content, created_at FROM plans WHERE thread_id = ? AND fingerprint IN (?, ?)",
            (thread, digest, previous),
        ).fetchone()
        if existing:
            plan_id, content, created_at = existing
            return {"id": plan_id, "created_at": created_at, "created": False, **json.loads(content)}
        plan_id, created_at = str(uuid.uuid4()), timestamp()
        self.connection.execute(
            "INSERT INTO plans VALUES (?, ?, ?, ?, ?)",
            (plan_id, digest, thread, json.dumps(proposal), created_at),
        )
        return {"id": plan_id, "created_at": created_at, "created": True, **proposal}

    def plans_for(self, thread):
        rows = self.connection.execute(
            "SELECT id, content, created_at FROM plans WHERE thread_id = ? ORDER BY created_at, id", (thread,)
        )
        return [{"id": plan_id, "created_at": created_at, **json.loads(content)} for plan_id, content, created_at in rows]
