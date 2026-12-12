"""SQLite (/state/panel.db): the last scan, and what was read out of immutable or unchanged files
(manifests and image configs by digest, wheel metadata by path + size + mtime), so a rescan only
opens what is new. The caches themselves are the source of truth: losing the database only costs
one slower scan.
"""
import json
import sqlite3
import threading
from pathlib import Path


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock:
            self.db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS snapshot (id INTEGER PRIMARY KEY CHECK (id = 1), scanned INTEGER, tree TEXT);
                CREATE TABLE IF NOT EXISTS memo (key TEXT PRIMARY KEY, sig TEXT, value TEXT);
            """)

    def load_snapshot(self):
        with self.lock:
            row = self.db.execute("SELECT scanned, tree FROM snapshot WHERE id = 1").fetchone()
        return (row[0], json.loads(row[1])) if row else (None, None)

    def save_snapshot(self, scanned: int, tree: dict) -> None:
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO snapshot (id, scanned, tree) VALUES (1, ?, ?)", (scanned, json.dumps(tree)))
            self.db.commit()

    def memo(self, key: str, sig: str, make):
        """make() once per (key, sig); its JSON-able result is kept."""
        with self.lock:
            row = self.db.execute("SELECT sig, value FROM memo WHERE key = ?", (key,)).fetchone()
        if row and row[0] == sig:
            return json.loads(row[1])
        value = make()
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO memo (key, sig, value) VALUES (?, ?, ?)", (key, sig, json.dumps(value)))
        return value

    def commit(self) -> None:
        with self.lock:
            self.db.commit()


class NoStore:
    """For tests and one-off scans: nothing kept."""

    def memo(self, key, sig, make):
        return make()

    def commit(self):
        pass
