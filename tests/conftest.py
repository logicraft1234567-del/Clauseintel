import os, tempfile
_tmp = tempfile.mkdtemp(prefix="ci_test_")
# Must run before Django settings import: isolated data dir, embedded graph store, no LLM.
os.environ.update(DATA_DIR=_tmp, SELFGRAPH_STORE="sqlite", LLM_API_KEY="", ALLOW_DEV_FALLBACK="true", GRAPH_TEXT_EXTRACTION="off")
