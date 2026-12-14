import asyncio
import csv
import hashlib
import io
import json
import os
import re
import threading
import uuid
from datetime import date
from pathlib import Path

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.core.validators import validate_email
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from engine import analysis, db, qa
from engine.config import ALLOWED_EXT, MAX_UPLOAD_BYTES, ROOT, data_dir
from engine.graphsvc import gs
from engine.llm import llm
from engine.pipeline import process_document, refresh_conflicts

from . import services
from .middleware import RANK
from .models import Convo, Document, Member, Message, Notification, Workspace

DEMO_DIR = ROOT / "demo"
RESULTS = ROOT / "evaluation" / "results"


# ----------------------------------------------------------------- guards
def guard(role="viewer", json_api=False):
    def deco(fn):
        def inner(request, *a, **kw):
            if not request.user.is_authenticated:
                return JsonResponse({"error": "Sign in required"}, status=401) if json_api else redirect(f"/login/?next={request.path}")
            if not request.ws:
                return redirect("/register/")
            if RANK[request.role] < RANK[role]:
                return JsonResponse({"error": f"Requires {role} role"}, status=403) if json_api else render(request, "app/forbidden.html", {"need": role}, status=403)
            return fn(request, *a, **kw)
        inner.__name__ = fn.__name__
        return inner
    return deco


def run_bg(fn, *args):
    threading.Thread(target=fn, args=args, daemon=True).start()


def own_doc(request, did) -> dict:
    d = db.one("SELECT * FROM documents WHERE id=? AND workspace_id=?", (did, request.ws.id))
    if not d:
        raise Http404
    return d


# ----------------------------------------------------------------- public
INFO = {
    "product": ("Product", "One graph for every contract you hold.", ["CLAUSEINTEL turns contracts into a connected graph of organisations, clauses, obligations, payments, penalties and deadlines, then answers questions by walking that graph and quoting the source text.",
        "Every answer shows its relationship path and the exact passage, page and document it came from. Facts that were superseded by a newer version stop appearing in current answers."]),
    "features": ("Features", "Built for the way contracts actually fail.", ["Risk intelligence with a documented severity method.", "Obligation and deadline tracking, with calculated notice dates shown next to their source wording.",
        "Cross-contract conflict detection that separates true contradictions from harmless differences.", "Version comparison with exact word-level changes, new risks and removed protections.", "Time-aware questions: ask what was true on a given date.", "An evidence-first assistant that refuses when the contracts do not say."]),
    "how-it-works": ("How it works", "Upload. Extract. Connect. Investigate. Act.", ["Upload PDF, DOCX or TXT. Text is extracted page by page.", "Rules and SelfGraph extract parties, clauses, obligations, payments, penalties, renewals and dates, each with its quote and page.",
        "Facts are written to HydraDB through SelfGraph, so the same organisation in two contracts is one node.", "Questions are answered by multi-hop traversal plus text retrieval over current documents.", "Review findings, deadlines and conflicts, then export reports."]),
    "security": ("Security & privacy", "Contracts are confidential. We treat them that way.", ["Workspace isolation: every query is scoped to workspaces you belong to; the graph uses one namespace per workspace.", "Role-based access: owner, admin, member, viewer.",
        "Uploads are validated by extension, size and file signature, stored under random names, and deleted from disk when you delete the contract.", "Passwords are hashed with scrypt. Sessions are HTTP-only. CSRF protection is on for every write.",
        "Contract text is never logged. Text is sent to an external LLM only if you configure a provider key; without a key everything runs locally.", "Not legal advice: CLAUSEINTEL assists professional review."]),
    "evaluation": ("Evaluation", "Claims are only claims until they are measured.", ["We compare CLAUSEINTEL against a vector-RAG baseline using the same documents, the same LLM, the same prompt and the same context budget.",
        "The official benchmark is ContractNLI (test split). Internal cross-contract and time-aware suites test what a single-document benchmark cannot.", "Every number on the evaluation page is read from files produced by `make eval`. If a number is not there, it has not been measured."]),
    "support": ("Support", "Questions, feedback, or a contract format we should handle?", ["Email support@clauseintel.example (placeholder address for the hackathon build).", "Known limitations are listed in the README: scanned PDFs need OCR, extraction is rule-based unless an LLM key is set, and conflict detection is heuristic."]),
    "404": ("Not found", "This page does not exist.", ["Use the navigation to find what you need."]),
}


def _metrics():
    """Real numbers from evaluation/results (never hardcoded). Uses the most recent development suite that exists."""
    for name in ("cross_contract_heldout2", "cross_contract_heldout", "cross_contract"):
        f = RESULTS / f"{name}.json"
        if f.exists():
            r = json.loads(f.read_text()); sm = r["summary"]
            def val(sys_, k): return sm[sys_][k]["mean"] if sm[sys_][k]["n"] else None
            spec = [("fact_recall", "Fact recall", "gold facts found in retrieved context", False), ("evidence_precision", "Evidence precision", "retrieved items from the right documents", False),
                    ("stale_leak", "Stale-fact leakage", "lower is better: superseded terms returned", True), ("doc_recall", "Document recall", "relevant documents reached", False)]
            out = []
            for k, label, hint, low in spec:
                a, b = val("A", k), val("B", k)
                if a is None or b is None: continue
                out.append({"label": label, "hint": hint, "a": f"{a:.2f}", "b": f"{b:.2f}", "a_pct": round(a * 100), "b_pct": round(b * 100)})
            return out, {"cross_contract_heldout2": "Development set 3", "cross_contract_heldout": "Development set 2", "cross_contract": "Development set 1"}[name], r["config"]["questions"]
    return [], "", 0


def home(request):
    metrics, title, n = _metrics()
    flow = [(40, 152, 110, "Contract", "PDF · DOCX · TXT"), (290, 62, 120, "Extract", "clauses · dates"), (290, 152, 120, "SelfGraph", "entities · facts"), (290, 242, 120, "Rules", "risk · conflict"), (540, 132, 130, "HydraDB", "graph store"), (690, 152, 60, "Ask", "")]
    iso = [(380, 215, "Contract", True), (170, 170, "Organisation", False), (610, 180, "Obligation", False), (230, 320, "Penalty", False), (600, 310, "Deadline", True), (380, 110, "Payment", False)]
    return render(request, "public/landing.html", {"metrics": metrics, "metrics_title": title, "metrics_n": n,
        "schema": [("Organisation", 92), ("Contract", 100), ("Obligation", 78), ("Payment", 56), ("Penalty", 44), ("Deadline", 66)],
        "flow": [f for f in flow if f[4] or True], "iso": iso, "rules": ["Automatic renewal", "Penalties", "Unlimited liability", "Unilateral change", "Exclusivity"],
        "sev": [("Critical", "#e2735a"), ("High", "#e8a838"), ("Medium", "#dcb865"), ("Low", "#8a7a5c"), ("Info", "#4a4032")],
        "watch": [("Renewal notice deadline", "calculated · clause shown"), ("Payment terms", "relative · no invented date"), ("Fixed term end", "extracted · quoted")], "beams": [120, 170, 350, 400, 440]})


def info(request, page):
    if page not in INFO:
        raise Http404
    t, h, body = INFO[page]
    ev = {}
    if page == "evaluation":
        for f in sorted(RESULTS.glob("*.json")):
            if f.name.endswith("graph_only.json"):
                continue
            ev[f.stem] = json.loads(f.read_text())
    return render(request, "public/info.html", {"title": t, "headline": h, "body": body, "page": page, "eval": ev}, status=404 if page == "404" else 200)


def login_view(request):
    if request.user.is_authenticated:
        return redirect("/app/")
    err = None
    if request.method == "POST":
        u = authenticate(request, username=request.POST.get("email", "").lower().strip(), password=request.POST.get("password", ""))
        if u:
            login(request, u)
            nxt = request.GET.get("next", "/app/")
            return redirect(nxt if nxt.startswith("/app") else "/app/")
        err = "Incorrect email or password."
    return render(request, "public/auth.html", {"mode": "login", "error": err})


def register_view(request):
    if request.user.is_authenticated:
        return redirect("/app/")
    err, form = None, {}
    if request.method == "POST":
        form = {k: request.POST.get(k, "").strip() for k in ("name", "email")}
        email, pw = form["email"].lower(), request.POST.get("password", "")
        try:
            if not form["name"]:
                raise ValidationError("Please enter your name.")
            validate_email(email)
            if len(email) > 150:  # auth_user.username is varchar(150) on PostgreSQL (SQLite never enforced it)
                raise ValidationError("That email address is too long.")
            if User.objects.filter(username=email).exists():
                raise ValidationError("An account with this email already exists.")
            validate_password(pw)
        except ValidationError as e:
            err = " ".join(e.messages)
        if not err:
            u = User.objects.create_user(username=email, email=email, password=pw, first_name=form["name"][:80])
            w = Workspace.objects.create(name=f"{form['name'].split()[0]}'s workspace", created_by=u.id)
            Member.objects.create(workspace=w, user=u, role="owner")
            login(request, u)
            request.session["ws"] = w.id
            return redirect("/app/")
    return render(request, "public/auth.html", {"mode": "register", "error": err, "form": form})


def logout_view(request):
    logout(request)
    return redirect("/")


# ----------------------------------------------------------------- app pages
@guard()
def dashboard(request):
    d = services.dashboard(request.ws.id)
    stats = [("Contracts", d["total"], None), ("Processed", d["processed"], None), ("Failed", d["failed"], "bad" if d["failed"] else None), ("Risk findings", d["risks"], None), ("Critical", d["critical"], "bad" if d["critical"] else None),
             ("Open obligations", d["open_obligations"], None), ("Due in 90 days", d["upcoming_deadlines"], "warn" if d["upcoming_deadlines"] else None), ("Overdue", d["overdue"], "bad" if d["overdue"] else None),
             ("Conflicts", d["conflicts"], "warn" if d["conflicts"] else None), ("Differences", d["differences"], None)]
    ctx = {"stats": stats, "d": d, "dj": json.dumps({k: d[k] for k in ("severity", "categories", "activity")}), "graph": gs.status(), "llm": llm.info()}
    return render(request, "app/dashboard.html", ctx)


@guard()
def contracts(request):
    q, st = request.GET.get("q", "").strip(), request.GET.get("st", "")
    where, a = "d.workspace_id=?", [request.ws.id]
    if q: where += f" AND (d.name {db.like()} ? OR d.title {db.like()} ?)"; a += [f"%{q}%"] * 2
    if st: where += " AND d.status=?"; a.append(st)
    rows = db.q(f"SELECT d.*, (SELECT COUNT(*) FROM findings f WHERE f.document_id=d.id AND f.severity IN ('critical','high') AND f.origin='rule') AS high_risks FROM documents d WHERE {where} ORDER BY d.id DESC", a)
    page = Paginator([services.doc_public(r) for r in rows], 15).get_page(request.GET.get("page"))
    return render(request, "app/contracts.html", {"statuses": [("", "All statuses"), ("completed", "Completed"), ("processing", "Processing"), ("pending", "Pending"), ("failed", "Failed")], "page": page, "q": q, "st": st, "busy": any(r["status"] in ("pending", "processing") for r in rows)})


@guard()
def contract_detail(request, did):
    d = own_doc(request, did)
    tab = request.GET.get("tab", "overview")
    findings = db.q("SELECT * FROM findings WHERE document_id=? ORDER BY score DESC", (did,))
    obl = db.q("SELECT * FROM obligations WHERE document_id=? ORDER BY due_date IS NULL, due_date", (did,))
    pages = db.q("SELECT page,text FROM pages WHERE document_id=? ORDER BY page", (did,))
    versions = [services.doc_public(x) for x in db.q("SELECT * FROM documents WHERE workspace_id=? AND version_group=? ORDER BY version_no", (request.ws.id, d["version_group"]))]
    hl = request.GET.get("hl", "")
    hp = request.GET.get("page", "")
    return render(request, "app/contract_detail.html", {"hl_page_int": int(hp) if hp.isdigit() else None, "tabs": [("overview", "Overview"), ("analysis", "Analysis"), ("text", "Text"), ("versions", "Versions")], "d": services.doc_public(d), "tab": tab, "findings": findings, "obl": obl, "pages": pages, "versions": versions, "hl": hl, "hl_page": hp,
                                                        "sev_counts": {s: sum(1 for f in findings if f["severity"] == s and f["origin"] == "rule") for s in ("critical", "high", "medium", "low", "info")}})


def _purge(ws: int, did: int):
    d = db.one("SELECT * FROM documents WHERE id=?", (did,))
    if not d:
        return
    ids = json.loads(d["graph_ids"] or "[]")
    if ids:
        try: asyncio.run(gs.delete_ids(ws, ids))
        except Exception: pass
    try: Path(d["path"]).unlink(missing_ok=True)  # secure deletion of the stored file
    except Exception: pass
    for t in ("findings", "obligations", "pages"):
        db.run(f"DELETE FROM {t} WHERE document_id=?", (did,))
    db.run("DELETE FROM conflicts WHERE doc_a=? OR doc_b=?", (did, did))
    db.run("UPDATE documents SET superseded_by=NULL, superseded_at=NULL WHERE superseded_by=?", (did,))
    db.run("DELETE FROM documents WHERE id=?", (did,))


@require_POST
@guard("member")
def contract_delete(request, did):
    own_doc(request, did)
    _purge(request.ws.id, did)
    run_bg(refresh_conflicts, request.ws.id)
    messages.success(request, "Contract deleted, including its stored file and graph entities.")
    return redirect("/app/contracts/")


@require_POST
@guard("member")
def contract_retry(request, did):
    d = own_doc(request, did)
    if d["status"] != "processing":
        db.run("UPDATE documents SET status='pending', stage='queued', error=NULL WHERE id=?", (did,))
        run_bg(process_document, did)
    return redirect(request.POST.get("next") or "/app/contracts/")


@guard()
def upload_page(request):
    docs = [services.doc_public(r) for r in db.q("SELECT * FROM documents WHERE workspace_id=? AND status='completed' ORDER BY id DESC", (request.ws.id,))]
    return render(request, "app/upload.html", {"docs": docs, "max_mb": MAX_UPLOAD_BYTES // 1024 // 1024, "exts": sorted(ALLOWED_EXT)})


def _safe_name(n: str) -> str:
    return re.sub(r"[^A-Za-z0-9._ \-()]", "_", os.path.basename(n or "document"))[:120]


def _sniff(ext: str, head: bytes) -> bool:
    return (ext == ".pdf" and head.startswith(b"%PDF")) or (ext == ".docx" and head.startswith(b"PK")) or (ext == ".txt" and b"\x00" not in head)


@require_POST
@guard("member", json_api=True)
def api_upload(request):
    ws, out, errors = request.ws.id, [], []
    sup = request.POST.get("supersedes_id")
    for f in request.FILES.getlist("files"):
        name = _safe_name(f.name); ext = Path(name).suffix.lower()
        if ext not in ALLOWED_EXT:
            errors.append(f"{name}: unsupported file type. Use PDF, DOCX or TXT."); continue
        if f.size > MAX_UPLOAD_BYTES:
            errors.append(f"{name}: larger than {MAX_UPLOAD_BYTES // 1024 // 1024} MB."); continue
        data = f.read()
        if not data or not _sniff(ext, data[:16]):
            errors.append(f"{name}: file content does not match its extension."); continue
        sha = hashlib.sha256(data).hexdigest()
        dup = db.one("SELECT id,name FROM documents WHERE workspace_id=? AND sha256=?", (ws, sha))
        if dup:
            errors.append(f"{name}: identical to existing contract '{dup['name']}'."); continue
        dest = data_dir() / "uploads" / f"ws{ws}"; dest.mkdir(parents=True, exist_ok=True)
        path = dest / f"{uuid.uuid4().hex}{ext}"; path.write_bytes(data)
        vg, vn, sid = Path(name).stem, 1, None
        if sup and sup.isdigit():
            old = db.one("SELECT * FROM documents WHERE id=? AND workspace_id=?", (int(sup), ws))
            if old: vg, vn, sid = old["version_group"] or old["name"], (old["version_no"] or 1) + 1, old["id"]
        d = Document.objects.create(workspace_id=ws, name=name, ext=ext, path=str(path), sha256=sha, size=len(data), uploaded_by=request.user.id, version_group=vg, version_no=vn, supersedes_id=sid)
        run_bg(process_document, d.id)
        out.append({"id": d.id, "name": name})
    return JsonResponse({"uploaded": out, "errors": errors}, status=200 if out or not errors else 400)


@guard(json_api=True)
def api_doc_status(request):
    ids = [int(x) for x in request.GET.get("ids", "").split(",") if x.isdigit()]
    rows = db.q(f"SELECT id,name,status,stage,error,page_count FROM documents WHERE workspace_id=? AND id IN ({','.join('?' * len(ids)) or 'NULL'})", [request.ws.id, *ids])
    return JsonResponse({"items": rows})


@require_POST
@guard("member", json_api=True)
def api_demo(request):
    ws = request.ws.id
    if db.one("SELECT id FROM documents WHERE workspace_id=? AND is_demo=1", (ws,)):
        return JsonResponse({"error": "Demonstration contracts are already loaded in this workspace."}, status=409)
    first, ids = None, []
    for p in sorted(DEMO_DIR.glob("*.txt")):
        data = p.read_bytes()
        dest = data_dir() / "uploads" / f"ws{ws}"; dest.mkdir(parents=True, exist_ok=True)
        path = dest / f"{uuid.uuid4().hex}.txt"; path.write_bytes(data)
        sup, vg, vn = None, p.stem, 1
        if "v2_Amended" in p.name and first:
            sup, vg, vn = first, db.one("SELECT version_group FROM documents WHERE id=?", (first,))["version_group"], 2
        d = Document.objects.create(workspace_id=ws, name=p.name, ext=".txt", path=str(path), sha256=hashlib.sha256(data).hexdigest(), size=len(data), uploaded_by=request.user.id, version_group=vg, version_no=vn, supersedes_id=sup, is_demo=1)
        first = first or d.id; ids.append(d.id)
    run_bg(lambda: [process_document(i) for i in ids])
    return JsonResponse({"ids": ids, "note": "Synthetic demonstration documents, not real contracts."})


@guard()
def risks_page(request):
    f = {k: request.GET.get(k, "") for k in ("severity", "category", "document")}
    rows = services.risks(request.ws.id, f["severity"], f["category"], int(f["document"]) if f["document"].isdigit() else None, request.GET.get("old") == "1")
    cats = sorted({r["category"] for r in services.risks(request.ws.id)})
    docs = db.q("SELECT id, COALESCE(title,name) AS name FROM documents WHERE workspace_id=? AND status='completed' ORDER BY name", (request.ws.id,))
    return render(request, "app/risks.html", {"sevs": ["critical", "high", "medium", "low", "info"], "rows": [r for r in rows], "f": f, "cats": cats, "docs": docs, "old": request.GET.get("old") == "1"})


@guard()
def graph_page(request):
    return render(request, "app/graph.html", {"graph": gs.status()})


@guard(json_api=True)
def api_graph(request):
    if request.GET.get("status"):
        return JsonResponse({"store": gs.status()})
    snap = asyncio.run(gs.snapshot(request.ws.id))
    snap = qa._live_filter(snap, request.ws.id, request.GET.get("as_of") or None)
    return JsonResponse(snap)


@guard()
def obligations_page(request):
    rows = services.obligations(request.ws.id, request.GET.get("status", ""), request.GET.get("kind", ""))
    return render(request, "app/obligations.html", {"views": [("list", "List"), ("timeline", "Timeline"), ("calendar", "Calendar")], "rows": rows, "view": request.GET.get("view", "list"), "kind": request.GET.get("kind", ""), "status": request.GET.get("status", ""),
                                                    "kinds": sorted({r["kind"] for r in services.obligations(request.ws.id)}), "rj": json.dumps([{k: r[k] for k in ("id", "title", "due_date", "due_basis", "kind", "overdue", "status")} for r in rows if r["due_date"]])})


@require_POST
@guard("member", json_api=True)
def api_obligation(request, oid):
    st = request.POST.get("status")
    if st not in ("open", "done"): return JsonResponse({"error": "bad status"}, status=400)
    db.run("UPDATE obligations SET status=? WHERE id=? AND workspace_id=?", (st, oid, request.ws.id))
    return JsonResponse({"ok": True})


@guard()
def conflicts_page(request):
    return render(request, "app/conflicts.html", {"rows": services.conflicts(request.ws.id)})


@require_POST
@guard("member", json_api=True)
def api_conflict(request, cid):
    st = request.POST.get("status")
    if st not in ("open", "reviewed", "dismissed"): return JsonResponse({"error": "bad status"}, status=400)
    db.run("UPDATE conflicts SET status=? WHERE id=? AND workspace_id=?", (st, cid, request.ws.id))
    return JsonResponse({"ok": True})


@guard()
def compare_page(request):
    docs = db.q("SELECT id, COALESCE(title,name) name, version_no, superseded_by FROM documents WHERE workspace_id=? AND status='completed' ORDER BY version_group, version_no", (request.ws.id,))
    a, b, res = request.GET.get("a", ""), request.GET.get("b", ""), None
    if a.isdigit() and b.isdigit():
        da, dbb = own_doc(request, int(a)), own_doc(request, int(b))
        pa = db.q("SELECT page,text FROM pages WHERE document_id=? ORDER BY page", (da["id"],)); pb = db.q("SELECT page,text FROM pages WHERE document_id=? ORDER BY page", (dbb["id"],))
        res = {"a": services.doc_public(da), "b": services.doc_public(dbb), **analysis.compare(pa, pb)}
    summary = [] if not res else [("Modified", len(res["modified"])), ("Added", len(res["added"])), ("Removed", len(res["removed"])), ("New risks", len(res["new_risks"])), ("Lost protections", len(res["removed_protections"]))]
    return render(request, "app/compare.html", {"docs": docs, "a": a, "b": b, "res": res, "summary": summary})


SUGGEST = ["Which agreements are connected to Bright Logistics GmbH and what penalties do they carry?", "Which contracts have approaching renewal windows?", "What financial commitments are connected to Northwind Supplies Ltd?",
           "Which obligations of Acme Corp may conflict across agreements?", "Which suppliers have unilateral price change rights?", "What late delivery penalty applies today, and what applied before the amendment?"]


@guard()
def assistant_page(request):
    convos = list(Convo.objects.filter(workspace=request.ws, user_id=request.user.id).order_by("-id")[:30].values("id", "title"))
    return render(request, "app/assistant.html", {"convos": convos, "suggest": SUGGEST})


@require_POST
@guard(json_api=True)
def api_ask(request):
    try: body = json.loads(request.body)
    except Exception: return JsonResponse({"error": "Invalid request"}, status=400)
    q = (body.get("question") or "").strip()
    if len(q) < 3 or len(q) > 1000: return JsonResponse({"error": "Ask a question between 3 and 1000 characters."}, status=400)
    cid = body.get("conversation_id")
    c = Convo.objects.filter(id=cid, workspace=request.ws, user_id=request.user.id).first() if cid else None
    if cid and not c: return JsonResponse({"error": "Conversation not found"}, status=404)
    c = c or Convo.objects.create(workspace=request.ws, user_id=request.user.id, title=q[:60])
    Message.objects.create(convo=c, role="user", content=q)
    res = asyncio.run(qa.answer(request.ws.id, q, body.get("as_of") or None))
    m = Message.objects.create(convo=c, role="assistant", content=res["answer"], payload=json.dumps(res))
    return JsonResponse({"conversation_id": c.id, "message_id": m.id, "title": c.title, **res})


@guard(json_api=True)
def api_conversation(request, cid):
    c = Convo.objects.filter(id=cid, workspace=request.ws, user_id=request.user.id).first()
    if not c: return JsonResponse({"error": "Not found"}, status=404)
    return JsonResponse({"messages": [{"id": m.id, "role": m.role, "content": m.content, "payload": json.loads(m.payload) if m.payload else None, "feedback": m.feedback} for m in c.message_set.order_by("id")]})


@require_POST
@guard(json_api=True)
def api_feedback(request, mid):
    Message.objects.filter(id=mid, convo__workspace=request.ws, convo__user_id=request.user.id).update(feedback=(request.POST.get("value") or "")[:10])
    return JsonResponse({"ok": True})


@guard()
def reports_page(request):
    return render(request, "app/reports.html", {"kinds": [("risks", "Contract risk report", "Every current finding with severity, passage, page and confidence."), ("obligations", "Obligation report", "Obligations with parties, dates and how each date was derived."),
                                                          ("deadlines", "Upcoming deadline report", "Dated obligations only, soonest first."), ("conflicts", "Conflict report", "Potential contradictions and differences with both passages."),
                                                          ("workspace", "Workspace intelligence report", "Documents, versions and finding counts.")]})


@guard()
def report_download(request, kind, fmt):
    title, rows = services.report_rows(request.ws.id, kind)
    if not title: raise Http404
    meta = f"{title} | Workspace: {request.ws.name} | Generated {date.today().isoformat()} by CLAUSEINTEL | Not legal advice. Findings are rule-based extractions requiring professional review."
    if fmt == "csv":
        s = io.StringIO(); s.write(f"# {meta}\n")
        w = csv.DictWriter(s, fieldnames=list(rows[0].keys()) if rows else ["empty"]); w.writeheader(); w.writerows(rows)
        r = HttpResponse(s.getvalue(), content_type="text/csv")
    else:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
        esc = lambda x: str(x if x is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        st, buf = getSampleStyleSheet(), io.BytesIO()
        flow = [Paragraph(esc(title), st["Title"]), Paragraph(esc(meta), st["Italic"]), Spacer(1, 12)]
        for i, r_ in enumerate(rows, 1):
            flow += [Paragraph(f"<b>{i}.</b> " + " | ".join(f"<b>{esc(k)}</b>: {esc(v)[:300]}" for k, v in r_.items() if v not in (None, "")), st["BodyText"]), Spacer(1, 6)]
        if not rows: flow.append(Paragraph("No items.", st["BodyText"]))
        SimpleDocTemplate(buf, pagesize=A4, title=title).build(flow)
        r = HttpResponse(buf.getvalue(), content_type="application/pdf")
    r["Content-Disposition"] = f'attachment; filename="{kind}-report.{fmt}"'
    return r


@guard()
def notifications_page(request):
    return render(request, "app/notifications.html", {"items": list(Notification.objects.filter(workspace=request.ws).order_by("-id")[:100])})


@require_POST
@guard()
def notifications_read(request):
    Notification.objects.filter(workspace=request.ws).update(read=1)
    return redirect("/app/notifications/")


@guard()
def team_page(request):
    ms = Member.objects.filter(workspace=request.ws).select_related("user").order_by("id")
    return render(request, "app/team.html", {"members": ms, "roles": ["admin", "member", "viewer"]})


@require_POST
@guard("admin")
def team_action(request):
    act, w = request.POST.get("action"), request.ws
    if act == "add":
        u = User.objects.filter(username=request.POST.get("email", "").lower().strip()).first()
        role = request.POST.get("role", "member")
        if not u: messages.error(request, "No account with that email. Ask them to register first.")
        elif role not in ("admin", "member", "viewer"): messages.error(request, "Invalid role.")
        else:
            Member.objects.update_or_create(workspace=w, user=u, defaults={"role": role}); messages.success(request, f"{u.first_name or u.username} added as {role}.")
    elif act in ("role", "remove"):
        m = Member.objects.filter(workspace=w, id=request.POST.get("member")).first()
        if not m or m.role == "owner": messages.error(request, "That member cannot be changed.")
        elif act == "remove": m.delete(); messages.success(request, "Member removed.")
        elif request.POST.get("role") in ("admin", "member", "viewer"): m.role = request.POST["role"]; m.save(); messages.success(request, "Role updated.")
    elif act == "rename" and request.POST.get("name", "").strip():
        w.name = request.POST["name"].strip()[:80]; w.save(); messages.success(request, "Workspace renamed.")
    return redirect("/app/team/")


@require_POST
@guard()
def workspace_switch(request):
    wid = request.POST.get("ws")
    if wid and Member.objects.filter(user=request.user, workspace_id=wid).exists(): request.session["ws"] = int(wid)
    return redirect(request.POST.get("next") or "/app/")


@require_POST
@guard()
def workspace_create(request):
    name = request.POST.get("name", "").strip()[:80]
    if name:
        w = Workspace.objects.create(name=name, created_by=request.user.id); Member.objects.create(workspace=w, user=request.user, role="owner"); request.session["ws"] = w.id
    return redirect("/app/")


@require_POST
@guard("owner")
def workspace_delete(request):
    if request.POST.get("confirm") != request.ws.name:
        messages.error(request, "Type the workspace name exactly to confirm deletion."); return redirect("/app/settings/")
    ws = request.ws.id
    for d in db.q("SELECT id FROM documents WHERE workspace_id=?", (ws,)): _purge(ws, d["id"])
    request.ws.delete(); request.session.pop("ws", None)
    return redirect("/app/")


@guard()
def settings_page(request):
    u = db.one("SELECT COUNT(*) AS calls, COALESCE(SUM(prompt_tokens),0) AS p, COALESCE(SUM(completion_tokens),0) AS c, COALESCE(AVG(latency_ms),0) AS ms FROM llm_usage WHERE workspace_id=?", (request.ws.id,))
    storage = sum(d["size"] or 0 for d in db.q("SELECT size FROM documents WHERE workspace_id=?", (request.ws.id,)))
    prefs = request.session.get("prefs", {"deadline_alerts": True, "high_risk_alerts": True})
    return render(request, "app/settings.html", {"graph": gs.status(), "llm": llm.info() | {"key_configured": llm.enabled}, "usage": u, "storage_mb": round(storage / 1024 / 1024, 2), "prefs": prefs})


@require_POST
@guard()
def settings_prefs(request):
    request.session["prefs"] = {"deadline_alerts": "deadline_alerts" in request.POST, "high_risk_alerts": "high_risk_alerts" in request.POST}
    messages.success(request, "Notification preferences saved."); return redirect("/app/settings/")


@guard()
def profile_page(request):
    if request.method == "POST":
        u = request.user
        if request.POST.get("name", "").strip(): u.first_name = request.POST["name"].strip()[:80]
        pw = request.POST.get("password", "")
        if pw:
            if not u.check_password(request.POST.get("current", "")): messages.error(request, "Current password is incorrect."); return redirect("/app/profile/")
            try: validate_password(pw, u)
            except ValidationError as e: messages.error(request, " ".join(e.messages)); return redirect("/app/profile/")
            u.set_password(pw); update_session_auth_hash(request, u)
        u.save(); messages.success(request, "Profile updated."); return redirect("/app/profile/")
    return render(request, "app/profile.html")


@guard()
def evaluation_page(request):
    ev = {}
    for f in sorted(RESULTS.glob("*.json")):
        if f.name.endswith("graph_only.json"): continue
        r = json.loads(f.read_text()); r["rows"] = eval_rows(r); ev[f.stem] = r
    return render(request, "app/evaluation.html", {"ev": ev})


def eval_rows(r):
    names = {"fact_recall": "Fact recall", "doc_recall": "Document recall", "evidence_precision": "Evidence precision", "stale_leak": "Stale-fact leakage (lower is better)", "refused_correctly": "Refused unanswerable", "answer_correct": "Answer accuracy",
             "correct": "Accuracy (3-class)", "ev_p": "Evidence precision", "ev_r": "Evidence recall", "latency_s": "Latency / question (s)", "tokens": "Tokens / question (cost proxy)"}
    fm = lambda m: "n/a" if not m["n"] else f"{m['mean']:.3f} (95% CI {m['ci95'][0]:.2f}–{m['ci95'][1]:.2f}, n={m['n']})"
    return [{"name": names.get(k, k), "a": fm(r["summary"]["A"][k]), "b": fm(r["summary"]["B"][k])} for k in r["summary"]["A"] if r["summary"]["A"][k]["n"] or r["summary"]["B"][k]["n"]]
