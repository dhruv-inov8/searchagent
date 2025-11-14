import sqlite3
from datetime import datetime
from typing import Optional


class Store:
    def __init__(self, db_path: str = "goodrich.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                started_at DATETIME,
                finished_at DATETIME,
                only_first INTEGER
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS subjects (
                slug TEXT PRIMARY KEY,
                name TEXT,
                url TEXT,
                created_at DATETIME,
                last_run_at DATETIME
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS fingerprints (
                slug TEXT,
                fingerprint TEXT,
                url TEXT,
                PRIMARY KEY (slug, fingerprint)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT,
                level TEXT,
                message TEXT,
                ts DATETIME
            )
        """)

        conn.commit()
        conn.close()

    def start_run(self, run_id: str, only_first: bool):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO runs (run_id, started_at, only_first) VALUES (?, ?, ?)",
            (run_id, datetime.utcnow(), 1 if only_first else 0)
        )
        conn.commit()
        conn.close()

    def finish_run(self, run_id: str):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE runs SET finished_at = ? WHERE run_id = ?",
            (datetime.utcnow(), run_id)
        )
        conn.commit()
        conn.close()

    def upsert_subject(self, slug: str, name: str, url: str):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT slug FROM subjects WHERE slug = ?", (slug,))
        exists = cursor.fetchone()

        if exists:
            cursor.execute(
                "UPDATE subjects SET last_run_at = ? WHERE slug = ?",
                (datetime.utcnow(), slug)
            )
        else:
            cursor.execute(
                "INSERT INTO subjects (slug, name, url, created_at, last_run_at) VALUES (?, ?, ?, ?, ?)",
                (slug, name, url, datetime.utcnow(), datetime.utcnow())
            )

        conn.commit()
        conn.close()

    def add_fingerprint(self, slug: str, fingerprint: str, url: str):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT OR IGNORE INTO fingerprints (slug, fingerprint, url) VALUES (?, ?, ?)",
            (slug, fingerprint, url)
        )
        conn.commit()
        conn.close()

    def has_fingerprint(self, slug: str, fingerprint: str) -> bool:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT 1 FROM fingerprints WHERE slug = ? AND fingerprint = ?",
            (slug, fingerprint)
        )
        result = cursor.fetchone()
        conn.close()
        return result is not None

    def get_subject_urls(self, slug: str) -> list[str]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT url FROM fingerprints WHERE slug = ?", (slug,))
        urls = [row[0] for row in cursor.fetchall()]
        conn.close()
        return urls

    def log(self, slug: str, level: str, message: str):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO logs (slug, level, message, ts) VALUES (?, ?, ?, ?)",
            (slug, level, message, datetime.utcnow())
        )
        conn.commit()
        conn.close()
