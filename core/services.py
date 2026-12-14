"""Shared read-side queries (raw SQL over the Django tables, same as the engine uses)."""
import json
from datetime import date, timedelta

from engine import db
from engine.graphsvc import gs


def doc_public(d: dict) -> dict:
    d = {k: v for k, v in d.items() if k not in ("path", "facts", "graph_ids")}
    d["parties"] = json.loads(d.get("parties") or "[]")
    return d


def dashboard(ws: int) -> dict:
    today = date.today()
    live = "d.superseded_by IS NULL"
    c = lambda sql, *a: db.one(sql, (ws, *a))["c"]
    sev = {r["severity"]: r["c"] for r in db.q(f"SELECT f.severity, COUNT(*) AS c FROM findings f JOIN documents d ON d.id=f.document_id WHERE f.workspace_id=? AND {live} AND f.origin='rule' GROUP BY f.severity", (ws,))}
    cat = db.q(f"SELECT f.category AS name, COUNT(*) AS value FROM findings f JOIN documents d ON d.id=f.document_id WHERE f.workspace_id=? AND {live} AND f.origin='rule' GROUP BY f.category ORDER BY value DESC", (ws,))
    ob = f"FROM obligations o JOIN documents d ON d.id=o.document_id WHERE o.workspace_id=? AND {live} AND o.status='open'"
    upcoming = db.q(f"SELECT o.*, COALESCE(d.title,d.name) AS doc {ob} AND o.due_date IS NOT NULL ORDER BY o.due_date LIMIT 8", (ws,))
    for u in upcoming:
        u["overdue"] = u["due_date"] < today.isoformat()
    act = db.q("SELECT substr(COALESCE(processed_at,CAST(created_at AS TEXT)),1,10) AS day, COUNT(*) AS n FROM documents WHERE workspace_id=? GROUP BY day ORDER BY day DESC LIMIT 14", (ws,))
    return {"total": c("SELECT COUNT(*) AS c FROM documents WHERE workspace_id=?"), "processed": c("SELECT COUNT(*) AS c FROM documents WHERE workspace_id=? AND status='completed'"),
            "failed": c("SELECT COUNT(*) AS c FROM documents WHERE workspace_id=? AND status='failed'"), "processing": c("SELECT COUNT(*) AS c FROM documents WHERE workspace_id=? AND status IN ('pending','processing')"),
            "risks": sum(sev.values()), "critical": sev.get("critical", 0), "severity": sev, "categories": cat, "open_obligations": c(f"SELECT COUNT(*) AS c {ob}"),
            "upcoming_deadlines": db.one(f"SELECT COUNT(*) AS c {ob} AND o.due_date BETWEEN ? AND ?", (ws, today.isoformat(), (today + timedelta(days=90)).isoformat()))["c"],
            "overdue": db.one(f"SELECT COUNT(*) AS c {ob} AND o.due_date < ?", (ws, today.isoformat()))["c"],
            "conflicts": c("SELECT COUNT(*) AS c FROM conflicts WHERE workspace_id=? AND status='open' AND kind='contradiction'"),
            "differences": c("SELECT COUNT(*) AS c FROM conflicts WHERE workspace_id=? AND status='open' AND kind='difference'"),
            "upcoming": upcoming, "activity": list(reversed(act)), "recent": [doc_public(r) for r in db.q("SELECT * FROM documents WHERE workspace_id=? ORDER BY id DESC LIMIT 5", (ws,))]}


def risks(ws: int, severity="", category="", document_id=None, include_superseded=False) -> list[dict]:
    sql = "SELECT f.*, COALESCE(d.title,d.name) AS doc_name FROM findings f JOIN documents d ON d.id=f.document_id WHERE f.workspace_id=?"
    a: list = [ws]
    if severity: sql += " AND f.severity=?"; a.append(severity)
    if category: sql += " AND f.category=?"; a.append(category)
    if document_id: sql += " AND f.document_id=?"; a.append(document_id)
    if not include_superseded: sql += " AND d.superseded_by IS NULL"
    return db.q(sql + " ORDER BY f.score DESC, f.id", a)


def obligations(ws: int, status="", kind="") -> list[dict]:
    sql = "SELECT o.*, COALESCE(d.title,d.name) AS doc_name FROM obligations o JOIN documents d ON d.id=o.document_id WHERE o.workspace_id=? AND d.superseded_by IS NULL"
    a: list = [ws]
    if status: sql += " AND o.status=?"; a.append(status)
    if kind: sql += " AND o.kind=?"; a.append(kind)
    rows = db.q(sql + " ORDER BY o.due_date IS NULL, o.due_date", a)
    today = date.today()
    for r in rows:
        r["overdue"] = bool(r["due_date"] and r["due_date"] < today.isoformat() and r["status"] == "open")
        r["days_left"] = (date.fromisoformat(r["due_date"]) - today).days if r["due_date"] else None
    return rows


def conflicts(ws: int) -> list[dict]:
    rows = db.q("SELECT c.*, COALESCE(a.title,a.name) AS name_a, COALESCE(b.title,b.name) AS name_b FROM conflicts c JOIN documents a ON a.id=c.doc_a JOIN documents b ON b.id=c.doc_b WHERE c.workspace_id=? ORDER BY c.kind, c.id", (ws,))
    for r in rows:
        r["entities"] = json.loads(r["entities"] or "[]")
    return rows


def report_rows(ws: int, kind: str):
    if kind == "risks":
        return "Contract risk report", db.q("SELECT COALESCE(d.title,d.name) AS document, f.severity, f.category, f.title, f.page, f.section, f.passage, f.confidence, f.origin FROM findings f JOIN documents d ON d.id=f.document_id WHERE f.workspace_id=? AND d.superseded_by IS NULL ORDER BY f.score DESC", (ws,))
    if kind in ("obligations", "deadlines"):
        extra = " AND o.due_date IS NOT NULL" if kind == "deadlines" else ""
        return ("Upcoming deadline report" if kind == "deadlines" else "Obligation report"), db.q(f"SELECT COALESCE(d.title,d.name) AS document, o.kind, o.party, o.due_date, o.due_basis, o.calc_note, o.page, o.status, o.passage FROM obligations o JOIN documents d ON d.id=o.document_id WHERE o.workspace_id=? AND d.superseded_by IS NULL{extra} ORDER BY o.due_date IS NULL, o.due_date", (ws,))
    if kind == "conflicts":
        return "Conflict report", db.q("SELECT c.kind, c.title, COALESCE(a.title,a.name) AS document_a, c.page_a, c.passage_a, COALESCE(b.title,b.name) AS document_b, c.page_b, c.passage_b, c.confidence, c.review, c.status FROM conflicts c JOIN documents a ON a.id=c.doc_a JOIN documents b ON b.id=c.doc_b WHERE c.workspace_id=?", (ws,))
    if kind == "workspace":
        return "Workspace intelligence report", db.q("SELECT COALESCE(d.title,d.name) AS document, d.status, d.version_no, d.effective_date, (SELECT COUNT(*) FROM findings f WHERE f.document_id=d.id AND f.origin='rule') AS findings, (SELECT COUNT(*) FROM obligations o WHERE o.document_id=d.id) AS obligations FROM documents d WHERE d.workspace_id=?", (ws,))
    return None, []


def graph_status() -> dict:
    return gs.status()
