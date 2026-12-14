"""SelfGraph + HydraDB integration.

* One SelfGraph *namespace per workspace* (`ws<id>`) gives workspace isolation inside the graph store.
* Store: HydraDBStore (production). If HydraDB is unreachable and ALLOW_DEV_FALLBACK=true, SelfGraph's embedded SQLiteStore is used and
  the fallback is reported by /api/system/status and shown in the UI. It is never silently presented as HydraDB.
"""
import asyncio
import re
import time
from contextlib import asynccontextmanager

from selfgraph import HydraDBStore, LLMConfig, SelfGraph, SQLiteStore

from .config import ROOT, data_dir, env
from .llm import llm

SCHEMA = {
    "entities": [{"name": n} for n in ["Organisation", "Person", "Contract", "Clause", "Obligation", "Payment", "Penalty", "Deadline", "Renewal", "Termination", "Service", "Jurisdiction"]],
    "relations": [
        {"type": "PARTY_TO", "from": {"types": ["Organisation", "Person"]}, "to": {"types": ["Contract"]}},
        {"type": "CONTAINS", "from": {"types": ["Contract"]}, "to": {"types": ["Clause"]}},
        {"type": "CREATES", "from": {"types": ["Clause"]}, "to": {"types": ["Obligation"]}},
        {"type": "OWED_BY", "from": {"types": ["Obligation"]}, "to": {"types": ["Organisation", "Person"]}},
        {"type": "HAS_DEADLINE", "from": {"types": ["Obligation", "Renewal", "Termination"]}, "to": {"types": ["Deadline"]}},
        {"type": "HAS_PENALTY", "from": {"types": ["Contract"]}, "to": {"types": ["Penalty"]}},
        {"type": "HAS_RENEWAL", "from": {"types": ["Contract"]}, "to": {"types": ["Renewal"]}},
        {"type": "HAS_TERMINATION", "from": {"types": ["Contract"]}, "to": {"types": ["Termination"]}},
        {"type": "OWES", "from": {"types": ["Organisation"]}, "to": {"types": ["Payment"]}},
        {"type": "HAS_PAYMENT", "from": {"types": ["Contract"]}, "to": {"types": ["Payment"]}},
        {"type": "RELATES_TO", "from": {"types": ["Obligation"]}, "to": {"types": ["Payment"]}},
        {"type": "PROVIDES", "from": {"types": ["Organisation"]}, "to": {"types": ["Service"]}},
        {"type": "COVERS", "from": {"types": ["Contract"]}, "to": {"types": ["Service"]}},
        {"type": "GOVERNED_BY", "from": {"types": ["Contract"]}, "to": {"types": ["Jurisdiction"]}},
        {"type": "SUPERSEDES", "from": {"types": ["Contract"]}, "to": {"types": ["Contract"]}},
        {"type": "POTENTIALLY_CONFLICTS_WITH", "from": {"types": ["Contract"]}, "to": {"types": ["Contract"]}},
    ],
}
_LOCK = asyncio.Lock  # per-loop locks are created in threads; a process-wide threading lock guards writes
import threading
_WRITE = threading.Lock()


def slug(s: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", s.lower())).strip("-")[:60] or "x"


class GraphService:
    def __init__(self) -> None:
        self.state = {"requested": env("SELFGRAPH_STORE", "hydradb").lower(), "active": None, "fallback": False, "reason": "not probed yet", "checked": 0.0}

    # --- store selection -------------------------------------------------
    def _hydra(self):
        token = env("SELFGRAPH_AUTH", "")
        tf = ROOT / ".hydradb" / "auth-token"
        if not token and tf.exists():  # HydraDB's documented token location
            token = tf.read_text().strip()
        return HydraDBStore(env("SELFGRAPH_URI", "bolt://127.0.0.1:7687"), auth=("neo4j", token))

    def _sqlite(self):
        return SQLiteStore(str(data_dir() / "graph.sqlite"))

    def _llm_cfg(self):
        if not llm.enabled or env("GRAPH_TEXT_EXTRACTION", "auto").lower() == "off":
            return None
        return LLMConfig(provider=llm.provider, model=llm.model, api_key=env("LLM_API_KEY"), timeout=float(env("LLM_TIMEOUT_SECONDS", "60")))

    async def _build(self, ws: int, kind: str) -> SelfGraph:
        store = self._hydra() if kind == "hydradb" else self._sqlite()
        g = SelfGraph(store=store, namespace=f"ws{ws}", schema=SCHEMA, llm=self._llm_cfg())
        await g.initialize()
        return g

    @asynccontextmanager
    async def open(self, ws: int):
        g = None
        want = self.state["requested"]
        if want == "hydradb" and not (self.state["fallback"] and time.time() - self.state["checked"] < 60):
            try:
                g = await self._build(ws, "hydradb")
                self.state.update(active="hydradb", fallback=False, reason="connected", checked=time.time())
            except Exception as e:  # connection refused, auth failure, version mismatch...
                self.state.update(reason=f"HydraDB unavailable: {type(e).__name__}: {str(e)[:160]}", checked=time.time())
                if env("ALLOW_DEV_FALLBACK", "true").lower() != "true":
                    raise
        if g is None:
            g = await self._build(ws, "sqlite")
            self.state.update(active="sqlite", fallback=want == "hydradb")
            if want != "hydradb":
                self.state["reason"] = "SELFGRAPH_STORE=sqlite (development)"
        try:
            yield g
        finally:
            await g.close()

    def status(self) -> dict:
        s = dict(self.state)
        s["label"] = {"hydradb": "HydraDB", "sqlite": "SelfGraph embedded SQLite (DEV FALLBACK - not HydraDB)" if s["fallback"] else "SelfGraph embedded SQLite (development)"}.get(s["active"] or "", "not connected yet")
        return s

    # --- writes ----------------------------------------------------------
    async def ingest(self, ws: int, doc: dict, pages: list[dict], entities: list[dict], relations: list[dict]) -> dict:
        warnings: list[str] = []
        with _WRITE:
            async with self.open(ws) as g:
                mode = "rules"
                if g.tiers.get("extraction") == "llm" if hasattr(g, "tiers") else False:
                    for p in pages:
                        if len(p["text"]) < 40:
                            continue
                        try:
                            await g.insert.text(p["text"], source_id=f"doc{doc['id']}:p{p['page']}", schema_mode="warn")
                            mode = "selfgraph-llm+rules"
                        except Exception as e:
                            # Circuit breaker: if the LLM provider is unreachable or rate-limited, do not retry every remaining page.
                            warnings.append(f"SelfGraph LLM extraction failed on page {p['page']} ({type(e).__name__}); skipped LLM extraction for the rest of this document. Rule-based facts were still stored.")
                            break
                res = await g.insert.facts({"entities": entities, "relations": relations}, source_id=f"doc{doc['id']}:facts", redact=False)
                warnings += [w.message for w in (res.warnings or [])][:5]
        return {"mode": mode, "warnings": warnings, "entities": len(entities), "relations": len(relations)}

    async def delete_ids(self, ws: int, ids: list[str]) -> None:
        with _WRITE:
            async with self.open(ws) as g:
                for i in ids:
                    try:
                        await g.entities.delete(i)
                    except Exception:
                        pass

    async def replace_conflict_edges(self, ws: int, edges: list[dict]) -> None:
        with _WRITE:
            async with self.open(ws) as g:
                async for r in g.relations.iterate(type="POTENTIALLY_CONFLICTS_WITH"):
                    try:
                        await g.relations.delete(r.id)
                    except Exception:
                        pass
                if edges:
                    await g.insert.facts({"entities": [], "relations": edges}, source_id="conflict-inference", redact=False)

    # --- reads -----------------------------------------------------------
    async def snapshot(self, ws: int) -> dict:
        async with self.open(ws) as g:
            nodes, edges = [], []
            async for e in g.entities.iterate():
                nodes.append({"id": e.id, "type": e.type, "name": e.name, "aliases": e.aliases, "properties": e.properties or {}, "sources": e.source_count})
            async for r in g.relations.iterate():
                edges.append({"id": r.id, "from": r.from_entity, "to": r.to_entity, "type": r.type, "properties": r.properties or {}})
        ids = {n["id"] for n in nodes}
        edges = [e for e in edges if e["from"] in ids and e["to"] in ids]
        return {"nodes": nodes, "edges": edges, "store": self.status()}

    async def retrieve(self, ws: int, question: str) -> dict:
        async with self.open(ws) as g:
            r = await g.retrieve(question, depth=3, k=20)
            return {"context": r.context, "seeds": [getattr(s, "entity_id", None) or str(s) for s in r.seeds][:10], "tiers": r.tiers}


gs = GraphService()


# ---------------------------------------------------------------------- facts builder
def build_graph_facts(doc: dict, title: str, parties: list[str], terms: dict, clauses: list[dict], findings: list[dict], obligations: list[dict], facts: dict,
                      supersedes_doc_id: int | None = None) -> tuple[list[dict], list[dict], list[str]]:
    d = doc["id"]
    ents: dict[str, dict] = {}
    rels: list[dict] = []

    def prov(page=None, quote=None, kind="extracted", conf=0.9, **kw):
        return {"doc_id": d, "doc_name": doc["name"], "page": page, "quote": (quote or "")[:420], "extraction": "rule", "kind": kind, "confidence": conf, **kw}

    def ent(type_: str, id_: str, name: str, **props):
        ents.setdefault(id_, {"type": type_, "id": id_, "name": name[:110], "properties": props})
        return id_

    def rel(a: str, t: str, b: str, **props):
        rels.append({"from_entity": a, "type": t, "to_entity": b, "properties": props})

    cid = ent("Contract", f"contract:d{d}", title or doc["name"], **prov(1, title, version=doc.get("version_no", 1)))
    org_ids = {}
    for p in parties:
        org_ids[p] = ent("Organisation", f"organisation:{slug(p)}", p, doc_id=d, doc_name=doc["name"], extraction="rule", kind="extracted")
        rel(org_ids[p], "PARTY_TO", cid, **prov(1, (clauses[0]["text"] if clauses else p)[:300]))
    sec_clause: dict[str, str] = {}

    def clause_for(section: str, page: int, quote: str, **extra) -> str:
        if section not in sec_clause:
            i = f"clause:d{d}-{len(sec_clause) + 1}"
            ent("Clause", i, f"{doc['name'][:30]} · {section}", **prov(page, quote, **extra))
            sec_clause[section] = i
            rel(cid, "CONTAINS", i, **prov(page, quote))
        return sec_clause[section]

    for k, f in enumerate(findings):
        if f["origin"] != "rule":
            continue
        c = clause_for(f["section"], f["page"], f["passage"])
        ents[c]["properties"].setdefault("risks", []).append(f"{f['title']} ({f['severity']})")
        ents[c]["properties"].setdefault("risk_quotes", []).append({"title": f["title"], "severity": f["severity"], "quote": f["passage"], "page": f["page"]})
        base = f"d{d}-{k}"
        if f["rule_id"] == "PENALTY":
            p = ent("Penalty", f"penalty:{base}", f["passage"][:90], **prov(f["page"], f["passage"], severity=f["severity"]))
            rel(cid, "HAS_PENALTY", p, **prov(f["page"], f["passage"]))
        elif f["rule_id"] == "AUTO_RENEW":
            r = ent("Renewal", f"renewal:{base}", f"Automatic renewal – {doc['name'][:40]}", **prov(f["page"], f["passage"], severity=f["severity"]))
            rel(cid, "HAS_RENEWAL", r, **prov(f["page"], f["passage"]))
        elif f["rule_id"] == "TERMINATION_ONE_SIDED":
            t = ent("Termination", f"termination:{base}", "One-sided termination right", **prov(f["page"], f["passage"], severity=f["severity"]))
            rel(cid, "HAS_TERMINATION", t, **prov(f["page"], f["passage"]))
        elif f["rule_id"] == "GOVERNING_LAW":
            pass
    ren_ids = [i for i in ents if i.startswith("renewal:")]
    for i, o in enumerate(obligations):
        c = clause_for(o["section"], o["page"], o["passage"])
        oid = ent("Obligation", f"obligation:d{d}-{i}", o["title"][:100], **prov(o["page"], o["passage"], obligation_kind=o["kind"], party=o.get("party")))
        rel(c, "CREATES", oid, **prov(o["page"], o["passage"]))
        if o.get("party") and o["party"] in org_ids:
            rel(oid, "OWED_BY", org_ids[o["party"]], **prov(o["page"], o["passage"]))
        pm = re.search(r"Due (\w+) days", o.get("calc_note") or "")
        if o["kind"] == "payment" and pm:
            pid = ent("Payment", f"payment:d{d}-{i}", f"Payment due {pm.group(1)} days after invoice", **prov(o["page"], o["passage"], days=pm.group(1)))
            rel(oid, "RELATES_TO", pid, **prov(o["page"], o["passage"]))
            rel(cid, "HAS_PAYMENT", pid, **prov(o["page"], o["passage"]))
            if o.get("party") in org_ids:
                rel(org_ids[o["party"]], "OWES", pid, **prov(o["page"], o["passage"]))
        if o.get("due_date"):
            did = ent("Deadline", f"deadline:d{d}-{i}", f"{o['kind'].title()} deadline {o['due_date']}", **prov(o["page"], o["passage"], date=o["due_date"], basis=o["due_basis"],
                      calc_note=o.get("calc_note"), kind="derived" if o["due_basis"] == "calculated" else "extracted"))
            rel(oid, "HAS_DEADLINE", did, **prov(o["page"], o["passage"], kind="derived" if o["due_basis"] == "calculated" else "extracted"))
            if o["kind"] == "renewal":
                for r in ren_ids:
                    rel(r, "HAS_DEADLINE", did, **prov(o["page"], o["passage"], kind="derived"))
    for sp in facts.get("supplies", []):
        words = sp.get("phrase") or " ".join(sp["words"][:3]) or "goods/services"
        sid = ent("Service", f"service:{slug(words)}", words.capitalize(), doc_id=d, doc_name=doc["name"], extraction="rule", kind="extracted")
        rel(cid, "COVERS", sid, **prov(sp["page"], sp["passage"]))
        if sp.get("supplier") in org_ids:
            rel(org_ids[sp["supplier"]], "PROVIDES", sid, **prov(sp["page"], sp["passage"]))
    if facts.get("law"):
        j = ent("Jurisdiction", f"jurisdiction:{slug(facts['law']['value'])}", facts["law"]["value"], extraction="rule", kind="extracted")
        rel(cid, "GOVERNED_BY", j, **prov(facts["law"]["page"], facts["law"]["passage"]))
    if supersedes_doc_id:
        rel(cid, "SUPERSEDES", f"contract:d{supersedes_doc_id}", **prov(1, "Declared as a new version of an earlier document by the uploader", kind="declared"))
    # de-duplicate relations
    seen, uniq = set(), []
    for r in rels:
        k = (r["from_entity"], r["type"], r["to_entity"])
        if k not in seen:
            seen.add(k); uniq.append(r)
    own_ids = [i for i in ents if not i.startswith(("organisation:", "service:", "jurisdiction:"))]
    return list(ents.values()), uniq, own_ids
