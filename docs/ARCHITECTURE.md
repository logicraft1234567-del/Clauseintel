# Architecture

```
Browser (HTML + Tailwind + vanilla JS + GSAP)
   │  session auth, CSRF
Django (core/)  ── views, templates, JSON endpoints, roles, reports
   │
engine/ (framework-independent Python)
   extract.py   PDF (PyMuPDF) / DOCX / TXT → pages → clauses
   analysis.py  parties, risk rules, obligations, dates, conflicts, version diff
   pipeline.py  background thread: extract → analyse → graph → cross-contract → notify
   graphsvc.py  SelfGraph client; HydraDBStore (production) / SQLiteStore (labelled dev fallback)
   qa.py        graph traversal + hybrid text retrieval + answer assembly
   rag.py       System A baseline (TF-IDF vector retrieval)
   llm.py       provider-independent OpenAI-compatible adapter (Groq by default)
PostgreSQL in production / SQLite in dev+tests (Django ORM; engine/db.py runs the same SQL on both)   users, workspaces, members, documents, pages, findings, obligations, conflicts, chats, usage
HydraDB via SelfGraph one namespace per workspace → entities + relations with provenance
```

## Where each technology does real work
* **SelfGraph**: owns the graph client, schema (Organisation, Contract, Clause, Obligation, Payment, Penalty, Deadline, Renewal, Termination, Service, Jurisdiction + typed relations), entity resolution (the same organisation in five contracts is one node), per-workspace namespaces, and — when an LLM key is set — LLM extraction of each page (`insert.text`).
* **HydraDB**: the store behind SelfGraph (`SELFGRAPH_STORE=hydradb`).
* **Rules (engine/analysis.py)**: deterministic extraction of risks, obligations, dates and parties; written to the graph with `insert.facts`, each with `doc_id`, `doc_name`, `page`, `quote`, `extraction`, `kind`, `confidence`.
* Provenance labels: *extracted* (quoted from text), *derived* (e.g. calculated notice date), *inferred* (potential conflict edges, always marked unverified), *retrieved passage* (text retrieval), and LLM-written synthesis (only when an LLM answers).

## How a cross-contract question is answered
1. Seeds: entities named in the question (organisations, services, jurisdictions, contracts).
2. Intent: keywords map to target entity types (Penalty, Renewal, Deadline, Payment, Termination, risk-clause categories, conflicts).
3. Typed multi-hop BFS over the graph (max depth 3), never *through* shared hub entities such as other organisations.
4. Time: documents superseded as of the chosen date are filtered out (`as_of`).
5. Hybrid: if the graph under-determines the answer, add TF-IDF passages **from current documents only**.
6. Evidence → answer. With an LLM key the same prompt as System A is used; without one the answer is extractive.
7. Unknown entity or no relevant passage → refusal with the reason.

## Known limitations
* Extraction is rule-based unless an LLM key is set; unusual contract wording will be missed. LLM extraction through SelfGraph is wired but untested here.
* Conflict detection is heuristic (exclusivity vs parallel supply; differing payment terms/law for the same parties).
* Scanned PDFs need OCR (not implemented). DOCX/TXT have no true pages (≈45-line blocks).
* Processing uses a background thread, fine for one server process; use a task queue (Celery/RQ) for production.
* Email notifications are not implemented (in-app only). Billing is not implemented.
* Retrieval vectors are TF-IDF, not dense embeddings.
