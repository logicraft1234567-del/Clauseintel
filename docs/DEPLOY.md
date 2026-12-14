# Deploying to Render with PostgreSQL

## Why the first deploy failed with `no such table: auth_user`
The app used a SQLite file inside `data/`, which is git-ignored (so it was never deployed) and Render's disk is wiped on every deploy anyway.
The server therefore started with an empty database and `migrate` had never run. Two fixes are now in place:

1. **PostgreSQL**: all users, workspaces, documents, findings, obligations, conflicts and chats live in a managed database that survives deploys.
2. **`build.sh` runs `python manage.py migrate`**, so tables exist before the first request.

## Steps
1. Render dashboard -> **New -> PostgreSQL**. Copy the **Internal Database URL** (same region as the web service).
2. Web service environment variables:

| Variable | Value |
|---|---|
| `DATABASE_URL` | the Internal Database URL (use the External one only from your laptop, and append `?sslmode=require`) |
| `DJANGO_DEBUG` | `false` (this is also the default when running on Render) |
| `APP_SECRET` | a long random string (Render can generate one) |
| `LLM_API_KEY` (+ `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL`) | your provider key |
| `SELFGRAPH_STORE`, `SELFGRAPH_URI`, `SELFGRAPH_AUTH` | your HydraDB, see below |

3. Build command `bash build.sh`; start command `gunicorn config.wsgi:application --workers 1 --threads 4 --timeout 120`.
   (Or use the included `render.yaml` Blueprint, which wires all of this including the database.)
4. `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` are filled in automatically from Render's `RENDER_EXTERNAL_HOSTNAME`. Add your custom domain to both if you use one.

Keep `--workers 1`: background document processing runs in threads inside the web process, and the graph write lock is per process.

## What lives where
| Data | Store | Survives redeploy? |
|---|---|---|
| Users, workspaces, documents, pages, findings, obligations, conflicts, chats | **PostgreSQL** (`DATABASE_URL`) | yes |
| The knowledge graph (entities, relations, provenance) | **HydraDB** via SelfGraph (`SELFGRAPH_*`) | yes, if your HydraDB has a persistent volume |
| Original uploaded files (`data/uploads`) | local disk | **no** on Render's free/ephemeral disk. Attach a Render Disk and set `DATA_DIR=/var/data`, or re-upload after a redeploy |

## HydraDB and the hackathon rule
Moving application metadata to PostgreSQL does **not** change the "build on HydraDB" requirement: PostgreSQL only stores accounts and bookkeeping rows. The graph, graph traversal, SelfGraph ingestion, the evaluation (`make eval`) and the Intelligence graph page are unchanged and still go through `HydraDBStore`.

Render cannot run the HydraDB Docker image on its free plan. For a hosted demo, run HydraDB on any Docker host (a small VM, Fly.io, a Render private service with a disk) and point `SELFGRAPH_URI` at it. If it is unreachable and `ALLOW_DEV_FALLBACK=true`, the app silently keeps working on SelfGraph's embedded SQLite graph **and labels it "DEV FALLBACK - not HydraDB"** in the header and settings. For judging, set `ALLOW_DEV_FALLBACK=false` on the deployed service so it can never pretend, and run `make hydradb && make eval` locally to produce the benchmark numbers.

## Local PostgreSQL
`make postgres` starts PostgreSQL 16 in Docker. Put the printed `DATABASE_URL=...` in `.env`, then `python manage.py migrate`.
`TEST_DATABASE_URL=postgresql://clauseintel:clauseintel@127.0.0.1:5432/clauseintel make test-pg` runs the full suite on it.
