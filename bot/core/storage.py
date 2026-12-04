"""Nucleo do bot - armazenamento SQLite com durabilidade."""

from __future__ import annotations

import sqlite3
import os
import threading
from pathlib import Path
from contextlib import contextmanager
from typing import Optional, Any, Dict, List

PRAGMAS = [
    "PRAGMA journal_mode = WAL;",
    "PRAGMA synchronous = FULL;",
    "PRAGMA foreign_keys = ON;",
    "PRAGMA busy_timeout = 5000;",
]


class Storage:
    """Camada de persistencia SQLite. Uma conexao por thread via thread-local."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()

    def _get_conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            conn.row_factory = sqlite3.Row
            for pragma in PRAGMAS:
                conn.execute(pragma)
            conn.commit()
            self._local.conn = conn
        return conn

    def connect(self) -> None:
        # garante que a thread principal tem conexao
        self._get_conn()
        self._ensure_core_tables()

    @contextmanager
    def transaction(self):
        """Transacao serializada. Commit automatico se sem excecao."""
        conn = self._get_conn()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        conn = self._get_conn()
        return conn.execute(sql, params)

    def executemany(self, sql: str, params: list[tuple]) -> sqlite3.Cursor:
        conn = self._get_conn()
        return conn.executemany(sql, params)

    def fetchone(self, sql: str, params: tuple = ()) -> Optional[sqlite3.Row]:
        conn = self._get_conn()
        return conn.execute(sql, params).fetchone()

    def fetchall(self, sql: str, params: tuple = ()) -> List[sqlite3.Row]:
        conn = self._get_conn()
        return conn.execute(sql, params).fetchall()

    def close(self) -> None:
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
            self._local.conn = None

    # ------------------------------------------------------------------ #
    # Tabelas centrais (compartilhadas por todos os modulos)
    # ------------------------------------------------------------------ #
    def _ensure_core_tables(self) -> None:
        with self.transaction() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS core_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at REAL NOT NULL
                );
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS updates_received (
                    update_id INTEGER PRIMARY KEY,
                    type TEXT NOT NULL,
                    received_at REAL NOT NULL,
                    processed INTEGER NOT NULL DEFAULT 0,
                    payload TEXT NOT NULL
                );
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS core_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS cooldowns (
                    scope TEXT NOT NULL,
                    command TEXT NOT NULL,
                    next_allowed REAL NOT NULL,
                    PRIMARY KEY (scope, command)
                );
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor_id INTEGER,
                    action TEXT NOT NULL,
                    params TEXT,
                    result TEXT,
                    created_at REAL NOT NULL
                );
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS heartbeat (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    note TEXT
                );
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS web_users (
                    username TEXT PRIMARY KEY,
                    password_hash TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS web_sessions (
                    token TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    csrf_token TEXT,
                    FOREIGN KEY (username) REFERENCES web_users(username)
                );
            """)
            # migracao para bancos existentes: adicionar csrf_token se nao existir
            try:
                c.execute("ALTER TABLE web_sessions ADD COLUMN csrf_token TEXT")
            except Exception:
                pass
            c.execute("""
                CREATE TABLE IF NOT EXISTS web_config (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    scope TEXT NOT NULL DEFAULT 'global',  -- global ou chat_id
                    updated_by INTEGER,
                    updated_at REAL NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1
                );
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS web_csrf_tokens (
                    token TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    used INTEGER NOT NULL DEFAULT 0
                );
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS snapshot_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    week_start TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    records INTEGER NOT NULL DEFAULT 0,
                    uploaded INTEGER NOT NULL DEFAULT 0,
                    uploaded_at REAL,
                    upload_error TEXT,
                    created_at REAL NOT NULL
                );
            """)
            # Migracao para bancos existentes: adicionar colunas se nao existirem
            try:
                c.execute("ALTER TABLE snapshot_log ADD COLUMN uploaded_at REAL")
            except Exception:
                pass
            try:
                c.execute("ALTER TABLE snapshot_log ADD COLUMN upload_error TEXT")
            except Exception:
                pass


def now_utc() -> float:
    import time
    return time.time()


def utc_timestamp(dt=None) -> float:
    import time, calendar
    if dt is None:
        dt = time.gmtime()
    return calendar.timegm(dt.timetuple())
