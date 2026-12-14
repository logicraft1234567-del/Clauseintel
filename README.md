# CLAUSEINTEL — connected contract intelligence

**Python · Django · HTML · CSS · JavaScript · Tailwind CSS · PostgreSQL**, with **HydraDB** (graph database) and **SelfGraph** (text → graph).

Built for *Prove It: the HydraDB Hackathon* (legal track: contract review, clause conflicts). Contracts become a graph of organisations, clauses, obligations, payments, penalties, renewals and deadlines. Questions are answered by walking that graph and quoting the source text. Every answer shows its relationship path, document, page and verbatim passage, and facts from superseded contract versions stop appearing in current answers.

> Assists professional contract review. It does not provide legal advice.

## Quick start

```bash
# 1. Python deps (SelfGraph must come from the repo; the PyPI 0.3.0 release lacks the documented API)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Configure
cp .env.example .env            # then set LLM_API_KEY (optional but recommended)

# 3. HydraDB (needs Docker; official image, command taken from HydraDB's README)
make hydradb

# 4. Database: leave DATABASE_URL blank in .env for zero-setup SQLite, or run the same PostgreSQL as production:
make postgres                   # Docker, then put the printed DATABASE_URL line in .env

# 5. Run
python manage.py migrate
python manage.py runserver      # http://127.0.0.1:8000
```

The compiled CSS, GSAP, fonts and the globe data are committed under `core/static`, so **Node is only needed to rebuild CSS** (`npm install && npm run vendor && npm run build:css`).

Without Docker/HydraDB the app falls back to SelfGraph's embedded SQLite store **and says so** in the header and settings. That fallback is for development only.

## First five minutes
1. Register → you get a private workspace.
2. Dashboard → **Load demo contracts** (five *synthetic* contracts incl. an amended version).
3. Watch real processing stages, then open **Risk intelligence**, **Obligations**, **Conflicts**, **Intelligence graph**.
4. **Assistant**: *"Which agreements are connected to Bright Logistics GmbH and what penalties do they carry?"* then click evidence links and "Highlight in graph".
5. Ask *"What penalties does Northwind Supplies Ltd face?"* with an "as of" date before 1 Nov 2026 to see the pre-amendment answer.
6. **Version comparison**: v1 vs v2 of the Northwind–Acme agreement.

## Deploy (Render + PostgreSQL)
See `docs/DEPLOY.md`. In short: create a PostgreSQL database, set `DATABASE_URL`, build with `bash build.sh` (it runs `migrate`), start with `gunicorn config.wsgi:application`. A `render.yaml` blueprint is included.

## Reproduce every number

```bash
make test        # 19 automated tests on SQLite
make test-pg     # the same tests on PostgreSQL (TEST_DATABASE_URL=postgresql://... make test-pg)
make eval        # internal suites + ContractNLI sample (ContractNLI needs LLM key + dataset download)
make eval-nli    # official ContractNLI test split, sampled documents
make eval-full   # all 123 test documents
```
See `docs/EVALUATION.md` for exactly what is and is not claimed.

## Honest status
See "Known limitations" in `docs/ARCHITECTURE.md`. Short version: the Django app, rule-based analysis, graph build, traversal, temporal answers, comparison, reports and tests work and are tested on SelfGraph's SQLite store. **HydraDB itself, the Groq-backed LLM extraction/answers and the ContractNLI benchmark had not been run when this was packaged** (no Docker, no outbound access to those services in the build environment). Run `make hydradb` and `make eval-nli` on your machine to produce those results.
