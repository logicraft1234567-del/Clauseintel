"""Settings for the automated test-suite.

pytest-django imports the settings module *before* any conftest.py runs, so the isolation has to be set up here, before `config.settings`
is imported: temp data dir, embedded SelfGraph store, no LLM, and SQLite unless TEST_DATABASE_URL points at a PostgreSQL database
(`make test-pg`). Django then creates and destroys its own `test_<name>` database, so the target database itself is never touched.
"""
import os
import tempfile

os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="ci_test_"), SELFGRAPH_STORE="sqlite", LLM_API_KEY="", ALLOW_DEV_FALLBACK="true",
                  GRAPH_TEXT_EXTRACTION="off", DATABASE_URL=os.environ.get("TEST_DATABASE_URL", ""), DJANGO_DEBUG="true")

from config.settings import *  # noqa: E402,F401,F403
