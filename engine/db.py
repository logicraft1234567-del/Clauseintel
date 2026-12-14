"""Application metadata access (users, workspaces, documents, findings...).

Two backends behind one tiny helper API (q / one / run / many):

* PostgreSQL  - production. Selected when DATABASE_URL is set (see config/settings.py).
* SQLite      - local development and the test-suite, when DATABASE_URL is empty.

Tables are created by Django migrations (core/models.py). The analysis engine runs in background threads, so every call
opens its own short-lived connection instead of sharing Django's thread-local one (nothing to leak or to close).
SQL is written once with `?` placeholders and translated for PostgreSQL here.
"""
import json
import re
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

_INSERT = re.compile(r"^\s*insert\b", re.I)


def _cfg() -> dict:
    from django.db import connection
    return connection.settings_dict


def is_pg() -> bool:
    return "postgresql" in _cfg()["ENGINE"]


def like() -> str:
    """Case-insensitive LIKE on both backends (SQLite LIKE is already case-insensitive for ASCII)."""
    return "ILIKE" if is_pg() else "LIKE"


def _pg_conninfo() -> str:
    from psycopg.conninfo import make_conninfo
    c = _cfg()
    kw = {"dbname": c["NAME"], "user": c.get("USER") or None, "password": c.get("PASSWORD") or None, "host": c.get("HOST") or None,
          "port": c.get("PORT") or None, "connect_timeout": 15}
    kw.update(c.get("OPTIONS") or {})
    return make_conninfo(**{k: v for k, v in kw.items() if v not in (None, "")})


def conn():
    if is_pg():
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(_pg_conninfo(), row_factory=dict_row)
    c = sqlite3.connect(str(_cfg()["NAME"]), check_same_thread=False, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON"); c.execute("PRAGMA busy_timeout=30000")
    return c


def _sql(sql: str, args) -> str:
    """`?` placeholders -> psycopg's `%s` (literal % doubled). SQLite keeps `?`."""
    if not is_pg() or not args:
        return sql
    return sql.replace("%", "%%").replace("?", "%s")


def _val(v: Any) -> Any:
    """Make PostgreSQL values look like the SQLite ones the rest of the code was written for."""
    if isinstance(v, datetime):  # timestamptz -> 'YYYY-MM-DD HH:MM:SS' (UTC), like SQLite CURRENT_TIMESTAMP
        return (v.astimezone(timezone.utc) if v.tzinfo else v).strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, Decimal):  # AVG()/SUM() come back as Decimal on PostgreSQL
        return float(v)
    return v


def _row(r: Any) -> dict[str, Any]:
    return {k: _val(v) for k, v in dict(r).items()}


def q(sql: str, args: tuple | list = ()) -> list[dict[str, Any]]:
    c = conn()
    try:
        if is_pg():
            cur = c.cursor()
            cur.execute(_sql(sql, args), list(args) if args else None)
        else:
            cur = c.execute(sql, args)
        return [_row(r) for r in cur.fetchall()]
    finally:
        c.close()


def one(sql: str, args: tuple | list = ()) -> dict[str, Any] | None:
    r = q(sql, args)
    return r[0] if r else None


def run(sql: str, args: tuple | list = ()) -> int:
    """Execute one statement. Returns the new row id for INSERTs (0 otherwise)."""
    c = conn()
    try:
        if is_pg():
            ins = bool(_INSERT.match(sql)) and "returning" not in sql.lower()
            cur = c.cursor()
            cur.execute(_sql(sql, args) + (" RETURNING id" if ins else ""), list(args) if args else None)
            new_id = cur.fetchone()["id"] if ins else 0
            c.commit()
            return new_id
        cur = c.execute(sql, args)
        c.commit()
        return cur.lastrowid or 0
    finally:
        c.close()


def many(sql: str, rows: list[tuple]) -> None:
    if not rows:
        return
    c = conn()
    try:
        if is_pg():
            cur = c.cursor()
            cur.executemany(_sql(sql, rows[0]), [list(r) for r in rows])
        else:
            c.executemany(sql, rows)
        c.commit()
    finally:
        c.close()


def jl(v: Any) -> Any:
    return json.loads(v) if isinstance(v, str) and v else v
