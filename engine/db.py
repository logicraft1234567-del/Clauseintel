"""SQLite application metadata (users, workspaces, documents, findings...). Migration path: swap for PostgreSQL via the same helper API."""
import json
import sqlite3
from typing import Any



def _path() -> str:
    """The Django database file. Tables are created by Django migrations (core/models.py)."""
    from django.db import connection
    return str(connection.settings_dict["NAME"])


def conn() -> sqlite3.Connection:
    c = sqlite3.connect(_path(), check_same_thread=False, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON"); c.execute("PRAGMA busy_timeout=30000")
    return c


def q(sql: str, args: tuple | list = ()) -> list[dict[str, Any]]:
    c = conn()
    try:
        return [dict(r) for r in c.execute(sql, args).fetchall()]
    finally:
        c.close()


def one(sql: str, args: tuple | list = ()) -> dict[str, Any] | None:
    r = q(sql, args)
    return r[0] if r else None


def run(sql: str, args: tuple | list = ()) -> int:
    c = conn()
    try:
        cur = c.execute(sql, args)
        c.commit()
        return cur.lastrowid or 0
    finally:
        c.close()


def many(sql: str, rows: list[tuple]) -> None:
    c = conn()
    try:
        c.executemany(sql, rows)
        c.commit()
    finally:
        c.close()


def jl(v: Any) -> Any:
    return json.loads(v) if isinstance(v, str) and v else v
