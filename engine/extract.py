"""Text extraction with page boundaries + clause segmentation."""
import re
from pathlib import Path

CLAUSE_RE = re.compile(r"^\s*(\d+(?:\.\d+)*)[.)]?\s+(\S.*)$")


def extract_pages(path: str, ext: str) -> list[dict]:
    ext = ext.lower()
    if ext == ".pdf":
        import fitz  # PyMuPDF
        pages = []
        with fitz.open(path) as pdf:
            for i, pg in enumerate(pdf, 1):
                pages.append({"page": i, "text": pg.get_text("text").strip()})
        return pages
    if ext == ".docx":
        import docx
        d = docx.Document(path)
        lines = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                lines.append(" | ".join(c.text.strip() for c in row.cells))
        # DOCX has no fixed pages: split into ~45-line pseudo-pages and say so in the UI (page = section block)
        text = "\n".join(lines)
        return _chunk_pages(text)
    if ext == ".txt":
        return _chunk_pages(Path(path).read_text(errors="replace"))
    raise ValueError(f"Unsupported file type {ext}")


def _chunk_pages(text: str, per_page: int = 45) -> list[dict]:
    # honour form-feed page breaks if present
    if "\f" in text:
        return [{"page": i + 1, "text": t.strip()} for i, t in enumerate(text.split("\f")) if t.strip()]
    lines = text.splitlines()
    return [{"page": i // per_page + 1, "text": "\n".join(lines[i:i + per_page]).strip()} for i in range(0, max(len(lines), 1), per_page)]


def split_clauses(pages: list[dict]) -> list[dict]:
    """Return clauses: {number, heading, text, page, section}. Falls back to paragraphs when there is no numbering."""
    clauses: list[dict] = []
    cur = None
    for pg in pages:
        for line in pg["text"].splitlines():
            if not line.strip():
                continue
            letters = [ch for ch in line if ch.isalpha()]
            if (cur is None or not cur["number"]) and letters and sum(ch.isupper() for ch in letters) / len(letters) > 0.8:
                continue  # all-caps title/banner line, not clause text
            m = CLAUSE_RE.match(line)
            if m and len(m.group(1)) < 9 and not re.match(r"^\d{4}\b", line.strip()):
                if cur:
                    clauses.append(cur)
                first = m.group(2).strip()
                heading = first if (len(first) < 60 and not first.endswith(".")) else ""
                cur = {"number": m.group(1), "heading": heading, "text": first, "page": pg["page"]}
            elif cur:
                cur["text"] += " " + line.strip()
            else:
                cur = {"number": "", "heading": "", "text": line.strip(), "page": pg["page"]}
    if cur:
        clauses.append(cur)
    if len([c for c in clauses if c["number"]]) < 2:  # unnumbered: paragraph fallback
        clauses = []
        n = 0
        for pg in pages:
            for para in re.split(r"\n\s*\n", pg["text"]):
                if para.strip():
                    n += 1
                    clauses.append({"number": f"¶{n}", "heading": "", "text": " ".join(para.split()), "page": pg["page"]})
    for c in clauses:
        c["section"] = (f"Clause {c['number']}" if c["number"] and not c["number"].startswith("¶") else f"Paragraph {c['number'][1:]}" if c["number"] else "Preamble") + (f" – {c['heading']}" if c["heading"] else "")
    return clauses
