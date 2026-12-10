"""
FIXFLOW AI — Dual Database Adapter (SQLite local/dev + PostgreSQL via DATABASE_URL)
Provides a consistent sqlite3-compatible Connection/Cursor interface so all existing
application modules work seamlessly against either local SQLite or managed PostgreSQL
(Neon, Supabase, Vercel Postgres, RDS) in serverless environments like Vercel.
"""

from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path
from typing import Any


def get_database_url() -> str:
    raw = (
        os.environ.get("DATABASE_URL")
        or os.environ.get("POSTGRES_URL")
        or os.environ.get("POSTGRES_PRISMA_URL")
        or ""
    ).strip()
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://") :]
    return raw


def is_postgres_enabled() -> bool:
    url = get_database_url().lower()
    return url.startswith("postgresql://")


def _replace_qmark_outside_quotes(sql: str) -> str:
    """Convert SQLite '?' placeholders to PostgreSQL '%s' outside string literals."""
    out: list[str] = []
    in_single = False
    in_double = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'" and not in_double:
            out.append(ch)
            if in_single and i + 1 < n and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
        elif ch == "?" and not in_single and not in_double:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def translate_sql_for_postgres(sql: str) -> tuple[str | None, bool]:
    """
    Translate sqlite3 SQL statements cleanly for PostgreSQL.
    Returns (translated_sql_or_None_if_noop, is_pragma_table_info).
    """
    stripped = sql.strip()
    if not stripped:
        return None, False

    pragma_match = re.match(r"^PRAGMA\s+table_info\(([^)]+)\)\s*;?$", stripped, re.IGNORECASE)
    if pragma_match:
        tbl = pragma_match.group(1).strip().strip("\"'")
        return (
            f"SELECT column_name AS name FROM information_schema.columns "
            f"WHERE table_schema = 'public' AND table_name = '{tbl}'",
            True,
        )

    if re.match(r"^PRAGMA\s+", stripped, re.IGNORECASE):
        return None, False

    if "sqlite_master" in stripped:
        return None, False

    pg = _replace_qmark_outside_quotes(sql)
    pg = re.sub(r"\bINTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT\b", "SERIAL PRIMARY KEY", pg, flags=re.IGNORECASE)
    pg = re.sub(r"\bCREATE\s+VIEW\s+IF\s+NOT\s+EXISTS\b", "CREATE OR REPLACE VIEW", pg, flags=re.IGNORECASE)
    pg = re.sub(r"\bdatetime\(([^)]+)\)", r"\1", pg, flags=re.IGNORECASE)

    # Translate INSERT OR IGNORE INTO departments (...) VALUES (...) -> ON CONFLICT DO NOTHING
    if re.search(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", pg, flags=re.IGNORECASE):
        pg = re.sub(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", "INSERT INTO", pg, flags=re.IGNORECASE)
        pg = pg.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"

    return pg, False


class CompatRow(dict):
    """Row wrapper supporting both row['column'] dict access and row[0] index access."""

    def __init__(self, columns: list[str], values: tuple[Any, ...] | list[Any]):
        super().__init__(zip(columns, values))
        self._values = tuple(values)

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class PostgresCompatCursor:
    """Wraps a psycopg cursor to mimic sqlite3.Cursor (.lastrowid, CompatRow)."""

    def __init__(self, raw_cursor, lastrowid: int | None = None):
        self._cur = raw_cursor
        self.lastrowid = lastrowid

    @property
    def rowcount(self) -> int:
        return getattr(self._cur, "rowcount", -1)

    def _wrap_row(self, row) -> CompatRow | None:
        if row is None:
            return None
        desc = self._cur.description or []
        cols = [d[0] for d in desc]
        return CompatRow(cols, row)

    def fetchone(self) -> CompatRow | None:
        return self._wrap_row(self._cur.fetchone())

    def fetchall(self) -> list[CompatRow]:
        desc = self._cur.description or []
        cols = [d[0] for d in desc]
        return [CompatRow(cols, r) for r in self._cur.fetchall()]


class _NoopCursor:
    lastrowid = None
    rowcount = 0

    def fetchone(self):
        return None

    def fetchall(self) -> list[Any]:
        return []


class PostgresCompatConnection:
    """Wraps a psycopg connection cleanly to emulate sqlite3.Connection."""

    def __init__(self, pg_conn):
        self._conn = pg_conn

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> Any:
        pg_sql, _is_table_info = translate_sql_for_postgres(sql)
        if pg_sql is None:
            return _NoopCursor()

        cur = self._conn.cursor()
        wants_lastrowid = False
        stripped_up = pg_sql.strip().upper()
        if stripped_up.startswith("INSERT INTO") and "ON CONFLICT" not in stripped_up and "RETURNING " not in stripped_up:
            # Uploaded media / tables without serial `id` don't return `id`
            if not stripped_up.startswith("INSERT INTO UPLOADED_MEDIA"):
                pg_sql = pg_sql.rstrip().rstrip(";") + " RETURNING id"
                wants_lastrowid = True

        cur.execute(pg_sql, tuple(params) if params else None)
        last_id = None
        if wants_lastrowid:
            row = cur.fetchone()
            if row:
                last_id = row[0]
        return PostgresCompatCursor(cur, lastrowid=last_id)

    def executescript(self, script: str) -> None:
        statements: list[str] = []
        buf: list[str] = []
        in_single = False
        for ch in script:
            if ch == "'":
                in_single = not in_single
                buf.append(ch)
            elif ch == ";" and not in_single:
                stmt = "".join(buf).strip()
                if stmt:
                    statements.append(stmt)
                buf = []
            else:
                buf.append(ch)
        tail = "".join(buf).strip()
        if tail:
            statements.append(tail)

        for stmt in statements:
            self.execute(stmt)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def open_db_connection(sqlite_path: Path) -> Any:
    """
    Open a Postgres connection if DATABASE_URL / POSTGRES_URL is configured;
    otherwise open the local SQLite database cleanly.
    """
    if is_postgres_enabled():
        db_url = get_database_url()
        try:
            import psycopg

            raw_conn = psycopg.connect(db_url)
            return PostgresCompatConnection(raw_conn)
        except ImportError:
            import psycopg2

            raw_conn = psycopg2.connect(db_url)
            return PostgresCompatConnection(raw_conn)

    conn = sqlite3.connect(sqlite_path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
