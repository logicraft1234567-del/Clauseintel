"""The raw-SQL helper behaves the same on SQLite and PostgreSQL."""
import pytest
from engine import db

pytestmark = pytest.mark.django_db(transaction=True)


def _ws():
    return db.run("INSERT INTO workspaces(name) VALUES(?)", ("db-test",))


def test_insert_returns_id_and_db_defaults_apply():
    ws = _ws()
    assert isinstance(ws, int) and ws > 0
    row = db.one("SELECT * FROM workspaces WHERE id=?", (ws,))
    assert row["name"] == "db-test" and row["is_demo"] == 0
    assert isinstance(row["created_at"], str) and row["created_at"][4] == "-" and row["created_at"][10] == " "  # 'YYYY-MM-DD HH:MM:SS[.fff]' on both backends


def test_many_in_list_and_percent_literals():
    ws = _ws()
    db.many("INSERT INTO notifications(workspace_id,level,title,body) VALUES(?,?,?,?)", [(ws, "info", f"t{i} 100%", "b") for i in range(3)])
    assert db.many("INSERT INTO notifications(workspace_id,level,title,body) VALUES(?,?,?,?)", []) is None  # empty batch is a no-op
    ids = [r["id"] for r in db.q("SELECT id FROM notifications WHERE workspace_id=? ORDER BY id", (ws,))]
    rows = db.q(f"SELECT id,title FROM notifications WHERE workspace_id=? AND title {db.like()} ? AND id IN ({','.join('?' * len(ids))}) ORDER BY id", [ws, "T%", *ids])
    assert len(rows) == 3  # 'T%' matches 't0 100%': LIKE is case-insensitive on both backends, and IN (?,?,?) is translated
    assert len(db.q("SELECT id FROM notifications WHERE workspace_id=? AND title LIKE '%100%%'", (ws,))) == 3  # literal % in SQL text survives translation


def test_aggregates_are_plain_numbers():
    ws = _ws()
    db.many("INSERT INTO llm_usage(workspace_id,purpose,prompt_tokens,completion_tokens,latency_ms) VALUES(?,?,?,?,?)", [(ws, "t", 10, 5, 100), (ws, "t", 20, 5, 300)])
    u = db.one("SELECT COUNT(*) AS calls, COALESCE(SUM(prompt_tokens),0) AS p, COALESCE(AVG(latency_ms),0) AS ms FROM llm_usage WHERE workspace_id=?", (ws,))
    assert u["calls"] == 2 and u["p"] == 30 and u["ms"] == 200 and isinstance(u["ms"], (int, float))
