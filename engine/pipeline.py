"""Document processing pipeline (runs in a background thread). Real status transitions; failures stored (no contract text in errors)."""
import asyncio
import json
import re
import traceback
from datetime import date, datetime, timedelta

from . import db
from .analysis import (absence_findings, analyse_obligations, analyse_risks, detect_conflicts, doc_facts, doc_title, find_dates, parse_parties)
from .extract import extract_pages, split_clauses
from .graphsvc import build_graph_facts, gs


def _set(doc_id: int, **kw) -> None:
    cols = ", ".join(f"{k}=?" for k in kw)
    db.run(f"UPDATE documents SET {cols} WHERE id=?", [*kw.values(), doc_id])


def process_document(doc_id: int) -> None:
    doc = db.one("SELECT * FROM documents WHERE id=?", (doc_id,))
    if not doc:
        return
    ws = doc["workspace_id"]
    try:
        _set(doc_id, status="processing", stage="extracting text", error=None)
        pages = extract_pages(doc["path"], doc["ext"])
        if not any(len(p["text"].strip()) > 30 for p in pages):
            raise ValueError("No extractable text found. Scanned PDFs need OCR, which is not supported yet.")
        db.run("DELETE FROM pages WHERE document_id=?", (doc_id,))
        db.many("INSERT INTO pages(document_id,page,text) VALUES(?,?,?)", [(doc_id, p["page"], p["text"]) for p in pages])

        _set(doc_id, stage="analysing clauses", page_count=len(pages))
        parties, terms = parse_parties(pages)
        title = f"{doc_title(pages, doc['name']).title()} — {doc['name'].rsplit('.', 1)[0]}"
        clauses = split_clauses(pages)
        findings = analyse_risks(clauses) + absence_findings(clauses)
        obligations = analyse_obligations(clauses, parties, terms)
        facts = doc_facts(clauses, parties, terms)
        head = " ".join(pages[0]["text"].split())[:600]
        eff = None
        m = re.search(r"effective\s+(?:from\s+|as\s+of\s+)?(.{4,30}?\d{4})", head, re.I)
        if m:
            ds = find_dates(m.group(1))
            eff = ds[0][0].isoformat() if ds else None
        for t in ("findings", "obligations"):
            db.run(f"DELETE FROM {t} WHERE document_id=?", (doc_id,))
        db.many("INSERT INTO findings(workspace_id,document_id,rule_id,category,severity,score,title,explanation,passage,page,section,confidence,why,action,origin) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                [(ws, doc_id, f["rule_id"], f["category"], f["severity"], f["score"], f["title"], f["explanation"], f["passage"], f["page"], f["section"], f["confidence"], f["why"], f["action"], f["origin"]) for f in findings])
        db.many("INSERT INTO obligations(workspace_id,document_id,kind,title,party,due_date,due_basis,calc_note,passage,page,section) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                [(ws, doc_id, o["kind"], o["title"], o["party"], o["due_date"], o["due_basis"], o["calc_note"], o["passage"], o["page"], o["section"]) for o in obligations])
        _set(doc_id, parties=json.dumps(parties), defined_terms=json.dumps(terms), title=title, facts=json.dumps(facts, default=str), effective_date=eff)

        _set(doc_id, stage="building graph (SelfGraph → HydraDB)")
        doc = db.one("SELECT * FROM documents WHERE id=?", (doc_id,))
        ents, rels, own_ids = build_graph_facts(doc, title, parties, terms, clauses, findings, obligations, facts, doc.get("supersedes_id"))
        old_ids = json.loads(doc["graph_ids"] or "[]")
        if old_ids:
            asyncio.run(gs.delete_ids(ws, old_ids))
        res = asyncio.run(gs.ingest(ws, doc, pages, ents, rels))
        _set(doc_id, graph_ids=json.dumps(own_ids), extraction_mode=res["mode"])

        _set(doc_id, stage="cross-contract analysis")
        if doc.get("supersedes_id"):
            db.run("UPDATE documents SET superseded_by=?, superseded_at=? WHERE id=?", (doc_id, eff or date.today().isoformat(), doc["supersedes_id"]))
        refresh_conflicts(ws)
        _notify(ws, doc, findings, obligations)
        _set(doc_id, status="completed", stage="done", processed_at=datetime.utcnow().isoformat(timespec="seconds"),
             error=("; ".join(res["warnings"])[:400] if res["warnings"] else None))
    except Exception as e:
        traceback.print_exc()
        _set(doc_id, status="failed", stage="failed", error=f"{type(e).__name__}: {str(e)[:300]}")


def refresh_conflicts(ws: int) -> None:
    rows = db.q("SELECT * FROM documents WHERE workspace_id=? AND status IN ('completed','processing') AND facts != '{}'", (ws,))
    docs = [dict(id=r["id"], name=r["title"] or r["name"], parties=json.loads(r["parties"]), terms=json.loads(r["defined_terms"]), facts=json.loads(r["facts"]),
                 version_group=r["version_group"], version_no=r["version_no"], superseded=bool(r["superseded_by"])) for r in rows]
    found = detect_conflicts(docs)
    old = {(c["doc_a"], c["doc_b"], c["fact_key"], c["title"]): c["status"] for c in db.q("SELECT * FROM conflicts WHERE workspace_id=?", (ws,))}
    db.run("DELETE FROM conflicts WHERE workspace_id=?", (ws,))
    db.many("INSERT INTO conflicts(workspace_id,doc_a,doc_b,kind,fact_key,title,passage_a,page_a,passage_b,page_b,entities,explanation,confidence,review,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(ws, c["doc_a"], c["doc_b"], c["kind"], c["fact_key"], c["title"], c["passage_a"], c["page_a"], c["passage_b"], c["page_b"], json.dumps(c["entities"]), c["explanation"],
              c["confidence"], c["review"], old.get((c["doc_a"], c["doc_b"], c["fact_key"], c["title"]), "open")) for c in found])
    names = {r["id"]: r["name"] for r in rows}
    edges = [{"from_entity": f"contract:d{c['doc_a']}", "type": "POTENTIALLY_CONFLICTS_WITH", "to_entity": f"contract:d{c['doc_b']}",
              "properties": {"basis": "inferred", "status": "unverified", "kind": c["kind"], "quote": c["passage_a"][:300], "quote_b": c["passage_b"][:300], "page": c["page_a"],
                             "page_b": c["page_b"], "doc_id": c["doc_a"], "doc_id_b": c["doc_b"], "doc_name": names.get(c["doc_a"]), "doc_name_b": names.get(c["doc_b"]),
                             "extraction": "rule", "confidence": c["confidence"]}} for c in found if c["kind"] == "contradiction"]
    try:
        asyncio.run(gs.replace_conflict_edges(ws, edges))
    except Exception:
        traceback.print_exc()


def _notify(ws: int, doc: dict, findings: list[dict], obligations: list[dict]) -> None:
    name = doc["title"] or doc["name"]
    crit = [f for f in findings if f["severity"] in ("critical", "high")]
    if crit:
        db.run("INSERT INTO notifications(workspace_id,level,title,body) VALUES(?,?,?,?)", (ws, "danger", f"{len(crit)} high-severity finding(s) in {name}", ", ".join(sorted({f['title'] for f in crit}))[:200]))
    today = date.today()
    for o in obligations:
        if o["due_date"] and o["due_basis"] in ("calculated", "extracted"):
            d = date.fromisoformat(o["due_date"])
            if d < today:
                db.run("INSERT INTO notifications(workspace_id,level,title,body) VALUES(?,?,?,?)", (ws, "danger", f"Deadline passed: {o['kind']} ({o['due_date']})", f"{name}: {o['calc_note']}"[:250]))
            elif d <= today + timedelta(days=90):
                db.run("INSERT INTO notifications(workspace_id,level,title,body) VALUES(?,?,?,?)", (ws, "warning", f"Upcoming deadline {o['due_date']}: {o['kind']}", f"{name}: {o['calc_note']}"[:250]))
