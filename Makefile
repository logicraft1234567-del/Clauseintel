# CLAUSEINTEL — one-command workflows.   make help
PY ?= python
.PHONY: help setup hydradb postgres migrate css run demo test test-pg eval eval-nli eval-full clean

help:
	@echo "make setup      install Python + Node deps, build CSS, migrate"
	@echo "make hydradb    start HydraDB (needs Docker) and wait for it"
	@echo "make postgres   start a local PostgreSQL 16 (needs Docker); then set DATABASE_URL in .env"
	@echo "make run        run the Django dev server on http://127.0.0.1:8000"
	@echo "make test       run the automated test-suite (SQLite)"
	@echo "make test-pg    run the same suite on PostgreSQL (needs TEST_DATABASE_URL)"
	@echo "make eval       re-run EVERY reported number (internal suites + ContractNLI sample)"
	@echo "make eval-nli   ContractNLI official test split only (sampled documents)"
	@echo "make eval-full  ContractNLI, all 123 test documents (slow, costs LLM tokens)"

setup:
	$(PY) -m pip install -r requirements.txt
	npm install --no-audit --no-fund
	npm run vendor && npm run build:css
	$(PY) manage.py migrate

hydradb:
	./scripts/start_hydradb.sh

postgres:
	./scripts/start_postgres.sh

migrate:
	$(PY) manage.py migrate

css:
	npm run build:css

run: migrate
	$(PY) manage.py runserver 127.0.0.1:8000

test:
	$(PY) -m pytest tests -q

# Same suite on PostgreSQL. Django creates/destroys its own test_<name> database. Example:
#   TEST_DATABASE_URL=postgresql://clauseintel:clauseintel@127.0.0.1:5432/clauseintel make test-pg
test-pg:
	@test -n "$$TEST_DATABASE_URL" || { echo "Set TEST_DATABASE_URL=postgresql://user:pass@host:5432/db"; exit 1; }
	$(PY) -m pytest tests -q

# `make eval` recomputes every number the site displays. It never reads old results.
eval:
	$(PY) -m evaluation.run --suite all

eval-nli:
	$(PY) -m evaluation.run --suite nli

eval-full:
	$(PY) -m evaluation.run --suite nli --limit 0

clean:
	rm -rf data/*.sqlite data/uploads staticfiles .pgdata
