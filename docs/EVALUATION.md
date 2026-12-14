# Evaluation

System **A** = vector RAG baseline (chunk → TF-IDF vectors → top-k).
System **B** = CLAUSEINTEL (SelfGraph facts in the graph store → typed traversal + current-document text retrieval).
Both receive the same documents, questions, LLM, prompt, generation settings and the same context character budget (`EVAL_CONTEXT_CHARS`, default 3000, `EVAL_TOP_K` 8).

## 1. Official benchmark: ContractNLI (benchmark of record)
`evaluation/run.py --suite nli` downloads the official data (Koreeda & Manning 2021), uses the official **test** split with unmodified labels and spans, samples documents with a fixed seed, and reports 3-class accuracy, evidence precision/recall, latency and tokens with bootstrap 95% CIs. **Not run in the build environment** (no dataset access, no LLM access). The code was exercised only for syntax. Expect to debug the dataset loader on first run, and expect that a *single-document* benchmark may not favour a graph; whatever is measured is what gets reported.

## 2. Internal suites (development sets — NOT evidence of general performance)
Three small suites over five **synthetic** contracts (`demo/`), gold written by the developer:

| Suite | Questions | Status |
|---|---|---|
| `cross_contract_gold.json` | 12 | Retrieval logic was tuned on it. |
| `cross_contract_heldout.json` | 10 | Written after; used to diagnose recall failures, then the hybrid retrieval was added. |
| `cross_contract_heldout2.json` | 10 | Written before the hybrid change, but looked at afterwards while adjusting the "unanchored question" rule. |

Latest retrieval-only results (no LLM), reproducible with `make eval`:

| Set | System | fact recall | doc recall | evidence precision | stale-fact leakage ↓ |
|---|---|---|---|---|---|
| 1 | A vector | 0.88 | 0.97 | 0.59 | 1.00 |
| 1 | B CLAUSEINTEL | 1.00 | 1.00 | 0.81 | 0.00 |
| 2 | A vector | 0.89 | 1.00 | 0.42 | 0.67 |
| 2 | B CLAUSEINTEL | 0.78 | 0.78 | 0.65 | 0.00 |
| 3 | A vector | 1.00 | 1.00 | 0.31 | 1.00 |
| 3 | B CLAUSEINTEL | 0.69 | 0.81 | 0.42 | 0.00 |

**What this does and doesn't show.** The graph consistently returns more relevant evidence per item and never returns facts from superseded contract versions, while vector retrieval returns stale terms whenever an amendment exists. The vector baseline has **higher recall on paraphrased questions** (sets 2–3). Neither system refuses correctly on unanswerable questions about *known* entities without an LLM. Sets are tiny; sets 2–3 are no longer clean held-out sets. No claim of beating vector RAG is made beyond what the tables show.

## Metrics definitions
* fact recall: gold fact strings found in retrieved context. doc recall: gold documents reached.
* evidence precision: retrieved items that come from a gold document.
* stale leakage: fraction of questions whose context contains a superseded (forbidden) fact.
* answer accuracy: only when an LLM is configured (gold facts present and no forbidden facts in the answer).
* cost: LLM tokens per question (prices are not assumed); latency: retrieval seconds (+ LLM seconds when used).
