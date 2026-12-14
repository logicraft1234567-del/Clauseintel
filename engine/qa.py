"""SYSTEM B: graph-backed question answering. Seeds -> typed multi-hop traversal over HydraDB/SelfGraph records -> evidence -> (same LLM) answer.
Also hosts the shared answer prompt used by both systems so the evaluation is fair."""
import re
import time
from collections import defaultdict, deque
from datetime import date, timedelta

from . import db
from .config import env
from .graphsvc import gs
from .llm import LLMError, llm

INTENTS = [
    (r"renew|auto-?renew", {"Renewal", "Deadline"}), (r"penalt|liquidated|late fee", {"Penalty"}), (r"\bpay|payment|financial|owe|commit|cost|exposure", {"Payment", "Penalty"}),
    (r"deadline|notice|approach|upcoming|expir|window", {"Deadline", "Renewal"}), (r"terminat", {"Termination", "Deadline"}), (r"obligation|must|required|duties", {"Obligation"}),
    (r"law|jurisdiction|governing", {"Jurisdiction"}), (r"\\bservices?\\b|\\bgoods\\b", {"Service"}),
]
QWORDS = {"Which", "What", "Who", "Whom", "Show", "List", "Are", "Is", "Does", "Do", "How", "When", "Where", "Can", "Tell", "Find", "Give", "Compare", "Have", "Has"}
JARGON = set("agreement agreements contract contracts supplier supplies customer penalties penalty payment payments renewal renewals deadline deadlines obligation obligations termination liability services service clause clauses notice".split())
HUBS = {"Organisation", "Person", "Service", "Jurisdiction"}
SYSTEM = ("You are a contract-review research assistant. Answer ONLY from the numbered evidence. Cite evidence as [E1], [E2]. "
          "If the evidence does not contain the answer, say exactly what is missing. Never invent clauses, dates, parties or page numbers. "
          "You assist professional review and do not give legal advice. Be concise.")


def build_prompt(question: str, evidence: list[dict], paths: list[str] | None = None) -> list[dict]:
    ev = "\n".join(f"[E{i + 1}] ({e['doc_name']}, p.{e.get('page')}) {e['quote']}" for i, e in enumerate(evidence))
    pp = ("\nGraph paths:\n" + "\n".join(f"- {p}" for p in paths[:12])) if paths else ""
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": f"Evidence:\n{ev or '(none)'}{pp}\n\nQuestion: {question}"}]


def _live_doc_ids(ws: int, as_of: str | None) -> set[int]:
    out = set()
    for d in db.q("SELECT id,superseded_at,superseded_by,effective_date FROM documents WHERE workspace_id=? AND status='completed'", (ws,)):
        if as_of:
            ok = not (d["effective_date"] and d["effective_date"] > as_of) and not (d["superseded_at"] and d["superseded_at"] <= as_of)
        else:
            ok = not d["superseded_by"]
        if ok:
            out.add(d["id"])
    return out


def _live_filter(snap: dict, ws: int, as_of: str | None) -> dict:
    docs = {d["id"]: d for d in db.q("SELECT id,superseded_at,superseded_by,created_at,effective_date FROM documents WHERE workspace_id=?", (ws,))}
    def live(doc_id):
        d = docs.get(doc_id)
        if not d:
            return True
        if as_of:
            if d["effective_date"] and d["effective_date"] > as_of:
                return False
            return not (d["superseded_at"] and d["superseded_at"] <= as_of)
        return not d["superseded_by"]
    # Shared entities (organisations, services, jurisdictions) belong to many documents, so liveness comes from the document-specific nodes.
    nodes = [n for n in snap["nodes"] if n["type"] in HUBS or live(n["properties"].get("doc_id", None))]
    ids = {n["id"] for n in nodes}
    edges = [e for e in snap["edges"] if e["from"] in ids and e["to"] in ids]
    connected = {e["from"] for e in edges} | {e["to"] for e in edges}
    nodes = [n for n in nodes if n["type"] not in HUBS or n["id"] in connected]
    return {**snap, "nodes": nodes, "edges": edges}


CLAUSE_INTENTS = [(r"unilateral|price change|sole discretion|change.{0,20}price", "unilateral"), (r"indemn", "indemnity"), (r"exclusiv", "exclusivity"),
                  (r"unlimited|liabilit", "liability"), (r"price (adjust|increase|escalat)|automatic price", "price adjustment"), (r"one-sided|without cause|for convenience", "termination")]
SKIP_QUOTE_EDGES = {"PARTY_TO", "CONTAINS"}


async def graph_context(ws: int, question: str, as_of: str | None = None, max_depth: int = 3) -> dict:
    snap = _live_filter(await gs.snapshot(ws), ws, as_of)
    nodes = {n["id"]: n for n in snap["nodes"]}
    adj = defaultdict(list)
    for e in snap["edges"]:
        adj[e["from"]].append((e["to"], e))
        adj[e["to"]].append((e["from"], e))
    ql = question.lower()
    seeds = [n["id"] for n in nodes.values() if n["type"] in ("Organisation", "Person", "Service", "Jurisdiction", "Contract") and len(n["name"]) > 3
             and (n["name"].lower() in ql or any(a.lower() in ql for a in n["aliases"] if len(a) > 3))]
    known = " ".join(n["name"].lower() + " " + " ".join(a.lower() for a in n["aliases"]) for n in nodes.values())
    unknown = [w for w in re.findall(r"\b[A-Z][A-Za-z&]{2,}\b", question[1:]) if w.lower() not in known and w not in QWORDS and w.lower() not in JARGON]
    missing = None
    if not seeds and unknown:
        missing = f"Nothing in this workspace's graph matches '{' '.join(dict.fromkeys(unknown))}'. Upload the relevant contract or check the spelling."
    targets = set().union(*[t for rx, t in INTENTS if re.search(rx, ql)]) if any(re.search(rx, ql) for rx, _ in INTENTS) else set()
    clause_kw = [kw for rx, kw in CLAUSE_INTENTS if re.search(rx, ql)]
    if clause_kw:
        targets = (targets - {"Service"}) | {"Clause"}
    if len(targets) > 1 and "Obligation" in targets and not re.search(r"obligations?\s+(towards?|to)\b|all obligations|list.*obligations", ql):
        targets.discard("Obligation")  # a specific ask (penalty, payment, renewal...) outranks the generic word 'obligation'
    conflict_q = bool(re.search(r"conflict|contradict|incompatib|inconsisten|opposite|pull .{0,20}apart", ql))
    unanchored = False
    if not seeds and not missing:
        if targets or conflict_q:  # portfolio-wide question: start from every contract
            seeds = [n["id"] for n in nodes.values() if n["type"] == "Contract"]
        else:
            unanchored = True  # no graph anchor: fall back to text retrieval over live documents (below)
    if missing:
        seeds = []

    def clause_ok(n) -> bool:
        return n["type"] != "Clause" or any(k in " ".join(n["properties"].get("risks", [])).lower() for k in clause_kw)

    paths, seen_ends = [], set()
    for s in seeds:
        eff = targets | ({"Contract"} if nodes[s]["type"] in ("Service", "Jurisdiction") else set())
        q = deque([(s, [s], [])])
        visited = {s}
        while q:
            cur, pn, pe = q.popleft()
            if len(pn) > 1 and (not eff or (nodes[cur]["type"] in eff and clause_ok(nodes[cur]))) and (cur, s) not in seen_ends:
                seen_ends.add((cur, s))
                paths.append((pn, pe))
            if len(pn) - 1 >= max_depth or (not eff and len(pn) > 2):
                continue
            if nodes[cur]["type"] in HUBS and cur not in seeds:
                continue  # never traverse *through* shared hub entities (other organisations, services, jurisdictions)
            for nxt, e in adj[cur]:
                if nxt not in visited:
                    visited.add(nxt)
                    q.append((nxt, pn + [nxt], pe + [e]))
    if conflict_q:  # follow inferred conflict edges between the contracts reachable from the seeds
        reach = {x for pn, _ in paths for x in pn} | set(seeds)
        paths = [([e["from"], e["to"]], [e]) for e in snap["edges"] if e["type"] == "POTENTIALLY_CONFLICTS_WITH" and (e["from"] in reach or e["to"] in reach)]
    today = date.today()
    if re.search(r"approach|upcoming|soon|window", ql):  # keep only deadlines in the next 120 days (or already passed)
        def ok(p):
            end = nodes[p[0][-1]]
            d = end["properties"].get("date")
            return end["type"] != "Deadline" or (d and date.fromisoformat(d) <= today + timedelta(days=120))
        paths = [p for p in paths if ok(p)]
    paths = paths[:40]
    labelled, evidence, seen_q = [], [], {}

    def add_ev(pr: dict, quote: str, doc_name=None, page=None, doc_id=None):
        key = (doc_id or pr.get("doc_id"), page or pr.get("page"), quote[:80])
        if quote and key not in seen_q:
            seen_q[key] = 1
            evidence.append({"id": f"E{len(evidence) + 1}", "doc_id": doc_id or pr.get("doc_id"), "doc_name": doc_name or pr.get("doc_name"), "page": page or pr.get("page"), "quote": quote,
                             "kind": pr.get("kind", "extracted"), "extraction": pr.get("extraction", "rule")})

    for pn, pe in paths:
        label = nodes[pn[0]]["name"]
        for i, (e, nid) in enumerate(zip(pe, pn[1:])):
            label += f" —{e['type']}→ {nodes[nid]['name']}" if e["from"] == pn[i] else f" ←{e['type']}— {nodes[nid]['name']}"
        labelled.append({"label": label, "nodes": pn, "edges": [e["id"] for e in pe]})
        for e in pe:
            pr = e["properties"]
            if e["type"] == "POTENTIALLY_CONFLICTS_WITH":
                add_ev(pr, pr.get("quote", ""))
                add_ev({**pr, "kind": "inferred"}, pr.get("quote_b", ""), pr.get("doc_name_b"), pr.get("page_b"), pr.get("doc_id_b"))
            elif not (targets and e["type"] in SKIP_QUOTE_EDGES) and pr.get("quote"):
                add_ev(pr, pr["quote"])
        end = nodes[pn[-1]]
        if end["type"] == "Clause" and clause_kw:
            for rq in end["properties"].get("risk_quotes", []):
                if any(k in rq["title"].lower() for k in clause_kw):
                    add_ev(end["properties"], rq["quote"], page=rq["page"])
        elif end["properties"].get("quote"):
            add_ev(end["properties"], end["properties"]["quote"])
    # HYBRID: when the graph alone under-determines the answer, add text passages from *live* documents (lexical vectors). Relationship paths and
    # time-awareness still come from the graph; the vector index is only used for recall and is filtered by the graph's notion of which documents are current.
    if not missing and (len(evidence) < 3 or not targets):
        from .rag import TfidfIndex, workspace_chunks
        live = _live_doc_ids(ws, as_of)
        chunks = [c for c in workspace_chunks(ws) if c["doc_id"] in live]
        for h in (TfidfIndex(chunks).search(question, k=4) if chunks else []):
            add_ev({"kind": "text-retrieval", "extraction": "tfidf"}, h["text"], h["doc_name"], h["page"], h["doc_id"])
        if unanchored and not evidence:
            missing = "No passage in the uploaded contracts is relevant to this question."
    sg = {}
    if env("SELFGRAPH_RETRIEVE", "off").lower() == "on":  # optional extra signal from SelfGraph's own retriever; not required for the answer
        try:
            sg = await gs.retrieve(ws, question)
        except Exception as e:
            sg = {"error": type(e).__name__}
    return {"missing": missing, "seeds": seeds, "targets": sorted(targets), "paths": labelled, "evidence": evidence[:30], "nodes": snap["nodes"], "selfgraph": sg, "store": snap["store"]}


def extractive_answer(question: str, ctx: dict) -> str:
    if ctx.get("missing"):
        return "I cannot answer this from the uploaded contracts. " + ctx["missing"]
    if not ctx["evidence"]:
        return "I could not find supporting evidence in the graph for this question. Upload the relevant contracts or rephrase with an organisation, contract or term name."
    by_doc: dict[str, list[dict]] = defaultdict(list)
    for e in ctx["evidence"]:
        by_doc[e["doc_name"] or "?"].append(e)
    lines = [f"The graph links this question to {len(by_doc)} document(s) through {len(ctx['paths'])} relationship path(s):"]
    for d, evs in by_doc.items():
        lines.append(f"\n**{d}**")
        for e in evs[:4]:
            lines.append(f"- [{e['id']}] p.{e['page']}: {e['quote'][:220]}")
    lines.append("\n_Extractive answer assembled from graph evidence. Configure an LLM for a written synthesis._")
    return "\n".join(lines)


async def answer(ws: int, question: str, as_of: str | None = None) -> dict:
    t0 = time.time()
    ctx = await graph_context(ws, question, as_of)
    mode, usage, err = "extractive", {}, None
    text = extractive_answer(question, ctx)
    if llm.enabled and ctx["evidence"]:
        try:
            out = llm.chat(build_prompt(question, ctx["evidence"], [p["label"] for p in ctx["paths"]]), purpose="graph-answer", workspace_id=ws)
            text, mode, usage = out["text"], "llm", out["usage"]
        except LLMError as e:
            err = str(e)
    n = len(ctx["evidence"])
    docs = sorted({e["doc_name"] for e in ctx["evidence"] if e["doc_name"]})
    return {"answer": text, "mode": mode, "llm_error": err, "evidence": ctx["evidence"], "paths": ctx["paths"], "documents": docs, "seeds": ctx["seeds"],
            "targets": ctx["targets"], "missing": ctx.get("missing"), "support": "supported" if n >= 2 else "partial" if n == 1 else "insufficient", "usage": usage, "latency_ms": int((time.time() - t0) * 1000),
            "store": ctx["store"]["label"],
            "notes": "Direct extractions are quoted verbatim; relationship paths are graph-derived; written synthesis (if any) is LLM-generated and must be checked against the quotes."}
