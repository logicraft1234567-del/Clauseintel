"""Reproducible evaluation: System A (vector RAG baseline) vs System B (CLAUSEINTEL: SelfGraph -> HydraDB graph retrieval).

    python -m evaluation.run --suite cross        # internal cross-contract + temporal suite (no LLM needed for retrieval metrics)
    python -m evaluation.run --suite nli --limit 20   # official ContractNLI test split (needs dataset + LLM key + graph store)

Both systems share: documents, questions, LLM, prompt, generation settings and a fixed context character budget.
Results are written to evaluation/results/*.json together with the full configuration. Nothing is hardcoded."""
import argparse
import asyncio
import json
import os
import random
import re
import statistics
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
BUDGET_CHARS = int(os.environ.get("EVAL_CONTEXT_CHARS", "3000"))
TOP_K = int(os.environ.get("EVAL_TOP_K", "8"))


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().replace("’", "'")).strip()


def boot_ci(vals: list[float], n: int = 2000, seed: int = 7) -> tuple[float, float, float]:
    if not vals:
        return (float("nan"),) * 3
    rng = random.Random(seed)
    means = sorted(statistics.fmean(rng.choices(vals, k=len(vals))) for _ in range(n))
    return statistics.fmean(vals), means[int(0.025 * n)], means[int(0.975 * n)]


def summarise(rows: list[dict], key: str) -> dict:
    v = [r[key] for r in rows if r.get(key) is not None]
    m, lo, hi = boot_ci(v)
    return {"mean": round(m, 4), "ci95": [round(lo, 4), round(hi, 4)], "n": len(v)}


def pack(items: list[dict]) -> list[dict]:
    """Same context budget for both systems: keep ranked items until BUDGET_CHARS is reached."""
    out, used = [], 0
    for it in items[:TOP_K]:
        if used + len(it["text"]) > BUDGET_CHARS and out:
            break
        out.append(it); used += len(it["text"])
    return out


# ============================================================ cross-contract suite
def setup_workspace() -> int:
    """Fresh temporary Django database + graph store, then load the synthetic demo corpus through the real processing pipeline."""
    tmp = tempfile.mkdtemp(prefix="ci_eval_")
    os.environ["DATA_DIR"] = tmp
    os.environ["DATABASE_URL"] = ""  # always a throwaway SQLite file: an eval run must never write into the real (PostgreSQL) application database
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    sys.path.insert(0, str(HERE.parent))
    import django
    django.setup()
    from django.core.management import call_command
    call_command("migrate", verbosity=0)
    from django.contrib.auth.models import User
    from core.models import Member, Workspace
    from engine import db
    from engine.config import data_dir
    from engine.pipeline import process_document
    import hashlib, shutil
    u = User.objects.create_user("eval@local", password="x")
    w = Workspace.objects.create(name="eval", is_demo=1, created_by=u.id)
    Member.objects.create(workspace=w, user=u, role="owner")
    ws, uid, first = w.id, u.id, None
    for p in sorted((HERE.parent / "demo").glob("*.txt")):
        dest = data_dir() / "uploads" / f"ws{ws}"; dest.mkdir(parents=True, exist_ok=True)
        path = dest / p.name; shutil.copy(p, path)
        sup = first if "v2_Amended" in p.name else None
        vg = db.one("SELECT version_group FROM documents WHERE id=?", (first,))["version_group"] if sup else p.stem
        did = db.run("INSERT INTO documents(workspace_id,name,ext,path,sha256,size,uploaded_by,version_group,version_no,supersedes_id,is_demo) VALUES(?,?,?,?,?,?,?,?,?,?,1)",
                     (ws, p.name, ".txt", str(path), hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_size, uid, vg, 2 if sup else 1, sup))
        first = first or did
        process_document(did)
    bad = db.q("SELECT name,error FROM documents WHERE workspace_id=? AND status!='completed'", (ws,))
    if bad:
        raise SystemExit(f"Ingestion failed: {bad}")
    return ws


def system_a(ws: int, q: str, index) -> tuple[list[dict], float]:
    t = time.time()
    hits = index.search(q, k=TOP_K)
    return pack([{"text": h["text"], "doc_name": h["doc_name"], "page": h["page"]} for h in hits]), time.time() - t


def system_b(ws: int, q: str, as_of: str | None) -> tuple[list[dict], float, dict]:
    from engine import qa
    t = time.time()
    ctx = asyncio.run(qa.graph_context(ws, q, as_of))
    items = [{"text": e["quote"], "doc_name": e["doc_name"], "page": e["page"]} for e in ctx["evidence"]]
    return pack(items), time.time() - t, ctx


def score(items: list[dict], gold: dict) -> dict:
    text = norm(" ".join(i["text"] for i in items))
    docs = {i["doc_name"] for i in items}
    gd = gold["gold_docs"]
    got_docs = {g for g in gd if any(g in (d or "") for d in docs)}
    rel = [i for i in items if any(g in (i["doc_name"] or "") for g in gd)]
    facts = gold["gold_facts"]
    fr = (sum(norm(f) in text for f in facts) / len(facts)) if facts else None
    return {"fact_recall": fr, "doc_recall": (len(got_docs) / len(gd)) if gd else None,
            "evidence_precision": (len(rel) / len(items)) if items and gd else (None if gd else float(not items)),
            "stale_leak": float(any(norm(f) in text for f in gold["forbidden"])) if gold["forbidden"] else None,
            "refused_correctly": float(not items) if gold.get("expect_refusal") else None, "context_chars": len(text)}


def run_cross(use_llm: bool, gold_file: str = "cross_contract_gold.json", name: str = "cross_contract_internal") -> dict:
    from engine import qa
    from engine.llm import llm
    from engine.rag import TfidfIndex, workspace_chunks
    gold = json.loads((HERE / gold_file).read_text())
    ws = setup_workspace()
    index = TfidfIndex(workspace_chunks(ws))
    rows = []
    for g in gold["questions"]:
        ia, la = system_a(ws, g["q"], index)
        ib, lb, ctx = system_b(ws, g["q"], g.get("as_of"))
        row = {"id": g["id"], "type": g["type"], "A": score(ia, g) | {"latency_s": la}, "B": score(ib, g) | {"latency_s": lb, "paths": len(ctx["paths"])}}
        if use_llm and llm.enabled and not g.get("expect_refusal"):
            for sysname, items in (("A", ia), ("B", ib)):
                t = time.time()
                out = llm.chat(qa.build_prompt(g["q"], [{"doc_name": i["doc_name"], "page": i["page"], "quote": i["text"]} for i in items]), purpose="eval")
                txt = norm(out["text"])
                row[sysname]["answer_correct"] = float(all(norm(f) in txt for f in g["gold_facts"]) and not any(norm(f) in txt for f in g["forbidden"])) if g["gold_facts"] else None
                row[sysname]["llm_latency_s"] = time.time() - t
                row[sysname]["tokens"] = out["usage"].get("total_tokens", 0)
        rows.append(row)
    metrics = ["fact_recall", "doc_recall", "evidence_precision", "stale_leak", "refused_correctly", "latency_s", "answer_correct", "tokens"]
    summary = {s: {m: summarise([r[s] for r in rows], m) for m in metrics} for s in ("A", "B")}
    return {"suite": name, "official_benchmark": False, "caveat": gold["_about"], "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "config": {"context_chars": BUDGET_CHARS, "top_k": TOP_K, "system_a": "TF-IDF sparse vectors over ~90-word chunks (no graph)", "system_b": "SelfGraph facts in the graph store + typed multi-hop traversal",
                       "graph_store": __import__("engine.graphsvc", fromlist=["gs"]).gs.status(), "llm": llm.info() if use_llm and llm.enabled else "none (retrieval-only evaluation)",
                       "questions": len(rows)}, "summary": summary, "per_question": rows}


# ============================================================ ContractNLI (official)
NLI_URL = "https://stanfordnlp.github.io/contract-nli/resources/contract-nli.zip"
PROMPT = ("You are classifying a contract against a hypothesis. Using ONLY the numbered excerpts, answer with JSON "
          '{"label": "Entailment" | "Contradiction" | "NotMentioned", "evidence": [excerpt numbers]}. '
          "Entailment = the contract states it; Contradiction = it states the opposite; NotMentioned = excerpts do not decide it.")


def load_nli(split: str) -> dict:
    import urllib.request, zipfile
    d = Path(os.environ.get("CONTRACTNLI_DIR", Path(__file__).resolve().parents[1] / "data" / "contract-nli"))
    f = next(iter(d.rglob(f"{split}.json")), None)
    if not f:
        d.mkdir(parents=True, exist_ok=True)
        z = d / "contract-nli.zip"
        print(f"Downloading ContractNLI from {NLI_URL}", file=sys.stderr)
        urllib.request.urlretrieve(NLI_URL, z)
        zipfile.ZipFile(z).extractall(d)
        f = next(iter(d.rglob(f"{split}.json")))
    return json.loads(f.read_text())


def nli_items(data: dict, limit: int | None, seed: int = 13):
    docs = sorted(data["documents"], key=lambda x: x["id"])
    if limit:
        docs = random.Random(seed).sample(docs, min(limit, len(docs)))
    for doc in docs:
        spans = [doc["text"][s:e] for s, e in doc["spans"]]
        for lid, ann in doc["annotation_sets"][0]["annotations"].items():
            yield doc, spans, lid, data["labels"][lid]["hypothesis"], ann["choice"], set(ann.get("spans", []))


def nli_classify(llm, hypothesis: str, excerpts: list[tuple[int, str]]) -> tuple[str, list[int], dict]:
    body = "\n".join(f"[{n}] {t}" for n, t in excerpts)
    out = llm.chat([{"role": "system", "content": PROMPT}, {"role": "user", "content": f"Excerpts:\n{body}\n\nHypothesis: {hypothesis}"}], json_mode=True, purpose="contractnli", max_tokens=200)
    try:
        j = json.loads(out["text"]); label = j.get("label", "NotMentioned"); ev = [int(x) for x in j.get("evidence", []) if str(x).isdigit()]
    except Exception:
        label, ev = "NotMentioned", []
    return label if label in ("Entailment", "Contradiction", "NotMentioned") else "NotMentioned", ev, out


def run_nli(limit: int | None, split: str = "test") -> dict:
    from engine.graphsvc import SCHEMA, gs
    from engine.llm import llm
    from engine.rag import TfidfIndex
    if not llm.enabled:
        raise SystemExit("ContractNLI evaluation needs an LLM: set LLM_API_KEY in .env")
    data = load_nli(split)
    rows, graph_cache = [], {}
    for doc, spans, lid, hyp, gold_label, gold_spans in nli_items(data, limit):
        did = doc["id"]
        index = graph_cache.setdefault(("idx", did), TfidfIndex([{"text": s, "span": i} for i, s in enumerate(spans)]))
        # ---- System A: vector retrieval over the dataset's official spans
        t = time.time()
        hits = pack([{"text": h["text"], "span": h["span"]} for h in index.search(hyp, k=TOP_K)])
        la, ea, outa = nli_classify(llm, hyp, [(h["span"], h["text"]) for h in hits])
        ta = time.time() - t
        # ---- System B: SelfGraph graph built from the same text; graph retrieval (seeds -> traversal) -> same prompt
        t = time.time()
        ws_ns = 10_000 + int(did) if str(did).isdigit() else abs(hash(did)) % 10_000_000
        if ("g", did) not in graph_cache:
            async def build():
                async with gs.open(ws_ns) as g:
                    for i in range(0, len(spans), 12):  # insert in span groups so evidence offsets stay traceable
                        await g.insert.text(" ".join(spans[i:i + 12]), source_id=f"nli{did}:s{i}", schema_mode="warn")
            asyncio.run(build()); graph_cache[("g", did)] = True
        async def retr():
            async with gs.open(ws_ns) as g:
                r = await g.retrieve(hyp, depth=2, k=TOP_K)
                return r.context
        ctx = asyncio.run(retr())
        # map graph context back to dataset spans by text overlap, so the same span-numbered prompt and evidence metrics apply to B
        bspans = [(i, s) for i, s in enumerate(spans) if len(s) > 20 and norm(s)[:60] in norm(ctx)][:TOP_K]
        lb, eb, outb = nli_classify(llm, hyp, bspans or [(-1, ctx[:BUDGET_CHARS])])
        tb = time.time() - t
        def prf(ev):
            ev = set(ev); tp = len(ev & gold_spans)
            return (tp / len(ev) if ev else 0.0), (tp / len(gold_spans) if gold_spans else None)
        pa, ra = prf(ea); pb, rb = prf(eb)
        rows.append({"doc": did, "label_id": lid, "gold": gold_label, "A": {"pred": la, "correct": float(la == gold_label), "ev_p": pa, "ev_r": ra, "latency_s": ta, "tokens": outa["usage"].get("total_tokens", 0)},
                     "B": {"pred": lb, "correct": float(lb == gold_label), "ev_p": pb, "ev_r": rb, "latency_s": tb, "tokens": outb["usage"].get("total_tokens", 0), "spans_matched": len(bspans)}})
    def side(s):
        m = {k: summarise([{"v": r[s][k]} for r in rows], "v") if False else summarise([r[s] for r in rows], k) for k in ("correct", "ev_p", "ev_r", "latency_s", "tokens")}
        return m
    return {"suite": f"contract_nli_{split}", "official_benchmark": True, "dataset": "ContractNLI (Koreeda & Manning 2021), official split '%s', unmodified labels and spans" % split,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "config": {"questions": len(rows), "documents_sampled": limit or "all", "seed": 13, "context_chars": BUDGET_CHARS, "top_k": TOP_K, "llm": llm.info(), "graph_store": gs.status(),
                       "note": "A and B use the same LLM, prompt, temperature=0 and the dataset's own span segmentation. Cost = total tokens (price not assumed)."},
            "summary": {"A": side("A"), "B": side("B")}, "per_question": rows}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", choices=["cross", "heldout", "heldout2", "nli", "all"], default="all")
    ap.add_argument("--limit", type=int, default=int(os.environ.get("NLI_DOCS", "20")), help="ContractNLI documents to sample (17 hypotheses each); 0 = all")
    ap.add_argument("--no-llm", action="store_true")
    a = ap.parse_args()
    RESULTS.mkdir(exist_ok=True)
    if a.suite in ("cross", "all"):
        r = run_cross(use_llm=not a.no_llm)
        (RESULTS / "cross_contract.json").write_text(json.dumps(r, indent=2))
        print(json.dumps({s: {k: v["mean"] for k, v in r["summary"][s].items() if v["n"]} for s in ("A", "B")}, indent=1))
    if a.suite in ("heldout", "all"):
        r = run_cross(use_llm=not a.no_llm, gold_file="cross_contract_heldout.json", name="cross_contract_heldout")
        (RESULTS / "cross_contract_heldout.json").write_text(json.dumps(r, indent=2))
        print("HELD-OUT", json.dumps({s: {k: v["mean"] for k, v in r["summary"][s].items() if v["n"]} for s in ("A", "B")}, indent=1))
    if a.suite in ("heldout2", "all"):
        r = run_cross(use_llm=not a.no_llm, gold_file="cross_contract_heldout2.json", name="cross_contract_heldout2")
        (RESULTS / "cross_contract_heldout2.json").write_text(json.dumps(r, indent=2))
        print("HELD-OUT-2", json.dumps({s: {k: v["mean"] for k, v in r["summary"][s].items() if v["n"]} for s in ("A", "B")}, indent=1))
    if a.suite in ("nli", "all"):
        try:
            r = run_nli(a.limit or None)
            (RESULTS / "contract_nli.json").write_text(json.dumps(r, indent=2))
            print(json.dumps({s: {k: v["mean"] for k, v in r["summary"][s].items()} for s in ("A", "B")}, indent=1))
        except SystemExit as e:
            print(f"[contract-nli] skipped: {e}", file=sys.stderr)
            if a.suite == "nli":
                raise


if __name__ == "__main__":
    main()
