"""SYSTEM A: vector-RAG baseline. Chunk -> TF-IDF vectors (sparse; pluggable for dense embeddings) -> cosine top-k -> same LLM prompt as System B."""
import math
import re
from collections import Counter

from . import db

TOK = re.compile(r"[a-z0-9]+")
STOPW = set("the a an of to and or in on for by with is are be shall will any all this that as at from it its their".split())


def tok(s: str) -> list[str]:
    return [t for t in TOK.findall(s.lower()) if t not in STOPW]


def chunk_pages(pages: list[dict], size: int = 90, overlap: int = 20) -> list[dict]:
    out = []
    for p in pages:
        words = p["text"].split()
        for i in range(0, max(len(words), 1), size - overlap):
            seg = " ".join(words[i:i + size])
            if seg:
                out.append({**{k: v for k, v in p.items() if k != "text"}, "text": seg})
    return out


class TfidfIndex:
    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.docs = [Counter(tok(c["text"])) for c in chunks]
        n = len(chunks) or 1
        df = Counter(t for d in self.docs for t in d)
        self.idf = {t: math.log((n + 1) / (c + 1)) + 1 for t, c in df.items()}
        self.vecs = [self._vec(d) for d in self.docs]

    def _vec(self, c: Counter) -> dict:
        v = {t: (1 + math.log(f)) * self.idf.get(t, 0) for t, f in c.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}

    def search(self, q: str, k: int = 6) -> list[dict]:
        qv = self._vec(Counter(tok(q)))
        scored = sorted(((sum(qv.get(t, 0) * w for t, w in v.items()), i) for i, v in enumerate(self.vecs)), reverse=True)[:k]
        return [{**self.chunks[i], "score": round(s, 4)} for s, i in scored if s > 0]


def workspace_chunks(ws: int) -> list[dict]:
    rows = db.q("SELECT p.document_id, p.page, p.text, d.name FROM pages p JOIN documents d ON d.id=p.document_id WHERE d.workspace_id=? AND d.status='completed'", (ws,))
    return chunk_pages([{"doc_id": r["document_id"], "doc_name": r["name"], "page": r["page"], "text": r["text"]} for r in rows])
