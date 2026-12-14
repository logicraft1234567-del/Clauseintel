"""Deterministic contract analysis: parties, risks, obligations, deadlines, conflicts, comparison.
Everything here is rule-based and auditable. Severity follows a documented additive scoring method (see METHODOLOGY in docs)."""
import difflib
import re
from datetime import date, timedelta

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}
_MN = "|".join(MONTHS)
DATE_RES = [
    (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MN})\.?,?\s+(\d{{4}})\b", re.I), lambda m: (int(m[3]), MONTHS[m[2].lower()], int(m[1]))),
    (re.compile(rf"\b({_MN})\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.I), lambda m: (int(m[3]), MONTHS[m[1].lower()], int(m[2]))),
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), lambda m: (int(m[1]), int(m[2]), int(m[3]))),
]
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10, "fourteen": 14, "fifteen": 15, "twenty": 20, "thirty": 30,
         "forty-five": 45, "forty five": 45, "sixty": 60, "ninety": 90, "one hundred and eighty": 180}
NOTICE_RE = re.compile(r"\b(\d+|one hundred and eighty|forty[- ]five|fourteen|fifteen|twenty|thirty|sixty|ninety|seven|three|four|five|six|two|one|ten)\s+(?:\(\d+\)\s+)?(day|week|month)s?['’]?\s+(?:(?:prior\s+)?(?:written\s+)?notice|(?:prior to|before))", re.I)
PAY_RE = re.compile(r"within\s+(\d+|[a-z]+)\s+(?:\(\d+\)\s+)?(?:calendar\s+|business\s+)?days?\s+(?:of|after|from|following)\s+(?:the\s+)?(?:receipt\s+of\s+(?:the\s+|an\s+)?)?(?:invoice|receipt|delivery|date)", re.I)
SENT_SPLIT = re.compile(r"(?<=[.;])\s+(?=[A-Z(\d])")


def n_of(s: str) -> int | None:
    s = s.lower().strip()
    if s.isdigit():
        return int(s)
    if s in WORDS:
        return WORDS[s]
    last = re.split(r"[\s]+", s)[-1]
    return int(last) if last.isdigit() else WORDS.get(last)


def find_dates(text: str) -> list[tuple[date, str]]:
    out = []
    for rx, conv in DATE_RES:
        for m in rx.finditer(text):
            try:
                out.append((date(*conv(m)), m.group(0)))
            except ValueError:
                pass
    return out


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENT_SPLIT.split(text) if s.strip()]


def notice_days(text: str) -> tuple[int, str] | None:
    m = NOTICE_RE.search(text)
    if not m:
        return None
    n = n_of(m.group(1))
    if not n:
        return None
    unit = {"day": 1, "week": 7, "month": 30}[m.group(2).lower()]
    return n * unit, m.group(0)


# ---------------------------------------------------------------- parties
DEFINED_RE = re.compile(r"([A-Z][A-Za-z0-9&.,' -]{2,60}?)\s*\(\s*(?:the\s+|hereinafter\s+(?:the\s+)?|“|\")*[“\"]?(?:the\s+)?([A-Z][A-Za-z ]{2,25})[”\"]?\s*\)")
BETWEEN_RE = re.compile(r"between\s+(.+?)\s+and\s+(.+?)(?:\.|,\s+effective|\s+effective|\s+dated|$)", re.I | re.S)


def parse_parties(pages: list[dict]) -> tuple[list[str], dict[str, str]]:
    head = " ".join(" ".join(p["text"] for p in pages[:1])[:1800].split())
    i = head.lower().find("between")
    if i >= 0:
        head = head[i:]
    terms: dict[str, str] = {}
    names: list[str] = []
    for m in DEFINED_RE.finditer(head):
        name = m.group(1).strip(" ,")
        name = re.sub(r"^.*?\bbetween\s+", "", name, flags=re.I)
        name = re.sub(r"^(and|by and)\s+", "", name, flags=re.I).strip(" ,")
        term = m.group(2).strip()
        if len(name) > 2 and term.lower() not in ("agreement", "effective date", "contract"):
            terms[term] = name
            if name not in names:
                names.append(name)
    if not names:
        m = BETWEEN_RE.search(head)
        if m:
            names = [re.sub(r"\s*\(.*?\)", "", x).strip(" ,.") for x in m.groups()][:2]
    return names[:4], terms


def doc_title(pages: list[dict], fallback: str) -> str:
    for line in (pages[0]["text"].splitlines() if pages else []):
        s = line.strip()
        if 6 < len(s) < 110 and not s.endswith("."):
            return s
    return fallback


# ---------------------------------------------------------------- risk rules
SEV = ["info", "low", "medium", "high", "critical"]
RULES = [
    dict(id="AUTO_RENEW", cat="Automatic renewal", base=2, rx=r"(automatically\s+(renew|extend)|auto-?renew|renews?\s+automatically|shall\s+renew\s+automatically)",
         title="Automatic renewal", why="The agreement continues without a fresh decision unless notice is given in time, creating commitments that are easy to miss.",
         action="Confirm the notice deadline, diarise it, and decide in advance whether to renew or renegotiate."),
    dict(id="PENALTY", cat="Penalty", base=2, rx=r"(penalt(y|ies)|liquidated\s+damages|late\s+(payment\s+)?(fee|charge)|service\s+credit)",
         title="Penalty or liquidated damages", why="A financial consequence is attached to non-performance, which creates direct exposure.",
         action="Have counsel check enforceability, the trigger, and whether the rate or cap is proportionate."),
    dict(id="UNLIMITED_LIABILITY", cat="Liability", base=3, rx=r"(unlimited\s+liability|liability\s+(?:\w+\s+){0,3}(?:not|never)\s+(?:be\s+)?(?:limited|capped)|without\s+limit(?:ation)?\s+(?:of|on)\s+(?:its\s+)?liability|no\s+cap\s+on\s+liability)",
         title="Unlimited liability", why="Exposure is not capped, so losses could exceed the contract value.", action="Seek a liability cap or insurance cover; escalate to legal review."),
    dict(id="INDEMNITY", cat="Liability", base=2, rx=r"(indemnif(y|ies|ication)|hold\s+harmless)",
         title="Indemnity obligation", why="One party takes on responsibility for the other's losses, which can be broad.", action="Check scope, carve-outs and whether the indemnity is mutual."),
    dict(id="UNILATERAL_CHANGE", cat="Unilateral change", base=3, rx=r"((?:may|reserves?\s+the\s+right\s+to)\s+(?:at\s+any\s+time\s+)?(?:unilaterally\s+)?(?:amend|modify|change|vary|adjust|increase|revise)\b[^.]{0,80}\b(?:price|prices|fee|fees|rate|rates|terms|charges)|sole\s+discretion)",
         title="Unilateral right to change terms", why="One party can alter price or terms without agreement.", action="Negotiate notice, caps on increases, and a right to terminate."),
    dict(id="TERMINATION_ONE_SIDED", cat="Termination", base=2, rx=r"(?:the\s+)?(?:supplier|customer|company|provider|client|vendor|licensor|buyer|seller)\s+may\s+terminate[^.]{0,80}(?:for\s+convenience|at\s+any\s+time|without\s+cause)",
         title="One-sided termination right", why="Only one party can walk away without cause.", action="Seek a mutual right or a longer notice period."),
    dict(id="EXCLUSIVITY", cat="Restriction", base=2, rx=r"(exclusive(?:ly)?\b|sole\s+supplier|shall\s+not\s+(?:purchase|procure|engage|appoint)[^.]{0,60}(?:any\s+other|third\s+part))",
         title="Exclusivity restriction", why="Limits who the party may buy from or work with, and can conflict with other agreements.", action="Cross-check against other contracts for the same goods or services."),
    dict(id="NON_COMPETE", cat="Restriction", base=2, rx=r"(non-?compet|shall\s+not\s+(?:solicit|compete))", title="Non-compete / non-solicit", why="Restricts future business activity.", action="Check duration, geography and scope."),
    dict(id="PRICE_ADJUST", cat="Payment commitment", base=2, rx=r"((?:price|prices|fees?|rates?)\b[^.]{0,60}\b(?:shall\s+be\s+)?(?:automatically\s+)?(?:adjusted|increase[sd]?|escalat\w+|indexed)\b[^.]{0,80}\b(?:annual|each\s+year|CPI|index|automatic|every)|automatic(?:ally)?\s+(?:price\s+)?(?:adjust|increase|escalat))",
         title="Automatic price adjustment", why="Costs can rise without a new negotiation.", action="Check the index, frequency and any cap on increases."),
    dict(id="PAYMENT_TERMS", cat="Payment commitment", base=0, rx=PAY_RE.pattern, title="Payment term", why="Defines when money is due; short windows tighten cash flow.", action="Confirm payment processes can meet this window."),
    dict(id="AMBIGUOUS", cat="Ambiguous obligation", base=1, rx=r"\bshall\b[^.]{0,120}\b(reasonable\s+efforts|best\s+efforts|as\s+soon\s+as\s+(?:practicable|possible)|from\s+time\s+to\s+time|where\s+appropriate|promptly)\b",
         title="Vague obligation wording", why="Undefined standards make performance hard to measure or enforce.", action="Replace with measurable standards or dates."),
]
PROTECTIONS = [
    dict(id="LIABILITY_CAP", title="Liability cap", rx=r"liability[^.]{0,120}(?:shall\s+not\s+exceed|limited\s+to|capped\s+at|in\s+aggregate\s+not)"),
    dict(id="MUTUAL_TERMINATION", title="Mutual termination right", rx=r"either\s+party\s+may\s+terminate"),
    dict(id="CURE_PERIOD", title="Cure period for breach", rx=r"(cure|remed(y|ied))[^.]{0,80}within\s+(\d+|[a-z]+)\s+(?:\(\d+\)\s+)?days"),
    dict(id="GOVERNING_LAW", title="Governing law", rx=r"governed\s+by[^.]{0,40}laws?\s+of"),
]
_C = {r["id"]: re.compile(r["rx"], re.I) for r in RULES}
_P = {r["id"]: re.compile(r["rx"], re.I) for r in PROTECTIONS}
LEVELS = {0: "info", 1: "low", 2: "medium", 3: "high"}


def level(score: int) -> str:
    return "critical" if score >= 4 else LEVELS.get(max(score, 0), "info")


def _passage(text: str, m: re.Match) -> str:
    for s in sentences(text):
        if m.group(0)[:25].lower() in s.lower():
            return s[:420]
    return text[max(0, m.start() - 80): m.end() + 200][:420]


def analyse_risks(clauses: list[dict]) -> list[dict]:
    """Severity = base score + modifiers. Modifiers: +1 notice period >=60 days (renewal), +1 percentage-based per-day/week penalty,
    +1 'any and all' indemnity, -1 payment >=30 days (floor 0), +1 payment <=15 days. Mapping: 0 info,1 low,2 medium,3 high,>=4 critical."""
    out = []
    for c in clauses:
        t = c["text"]
        for r in RULES:
            m = _C[r["id"]].search(t)
            if not m:
                continue
            score, mods = r["base"], []
            if r["id"] == "AUTO_RENEW":
                nd = notice_days(t)
                if nd and nd[0] >= 60:
                    score += 1; mods.append(f"+1 notice period of {nd[0]} days or more ({nd[1]})")
            if r["id"] == "PENALTY" and re.search(r"\d+(\.\d+)?\s*(%|percent|per\s*cent)[^.]{0,40}(per|each)\s+(day|week|month)", t, re.I):
                score += 1; mods.append("+1 percentage-based recurring penalty")
            if r["id"] == "INDEMNITY" and re.search(r"any\s+and\s+all", t, re.I):
                score += 1; mods.append("+1 'any and all' scope")
            if r["id"] == "PAYMENT_TERMS":
                pm = PAY_RE.search(t); d = n_of(pm.group(1)) if pm else None
                if d and d <= 15:
                    score += 1; mods.append("+1 payment window of 15 days or less")
            if r["id"] == "EXCLUSIVITY" and not re.search(r"(supply|purchase|procure|buy|source|engage)", t, re.I):
                continue
            out.append(dict(rule_id=r["id"], category=r["cat"], severity=level(score), score=score, title=r["title"],
                            explanation=f"Rule {r['id']} matched. " + ("; ".join(mods) if mods else "No severity modifiers applied.") + f" Base score {r['base']}.",
                            passage=_passage(t, m), page=c["page"], section=c["section"], confidence=0.9, why=r["why"], action=r["action"], origin="rule"))
    return out


def absence_findings(clauses: list[dict]) -> list[dict]:
    full = " ".join(c["text"] for c in clauses)
    out = []
    for p in PROTECTIONS[:3]:
        if not _P[p["id"]].search(full):
            out.append(dict(rule_id="MISSING_" + p["id"], category="Missing or unclear protection", severity="low", score=1, title=f"No {p['title'].lower()} found",
                            explanation=f"No text matching the {p['title'].lower()} pattern was found. This is an absence check on extracted text, not proof the protection is missing.",
                            passage="(No matching passage in the document.)", page=None, section="Whole document", confidence=0.5,
                            why="Protections that are not stated may leave a party exposed.", action="Ask counsel whether this protection is needed or provided elsewhere.", origin="absence-check"))
    return out


# ---------------------------------------------------------------- obligations & deadlines
OBL_RE = re.compile(r"\b(shall(?!\s+not)|must|agrees?\s+to|undertakes?\s+to|is\s+required\s+to|will\s+(?:pay|deliver|provide|supply))\b", re.I)
KINDS = [("payment", r"\bpay|invoice|remit"), ("delivery", r"\bdeliver|ship|supply|provide|perform"), ("reporting", r"\breport|submit|furnish|statement"),
         ("renewal", r"renew|extend"), ("termination", r"terminat"), ("notice", r"\bnotif|notice")]


def resolve_party(sentence: str, parties: list[str], terms: dict[str, str]) -> str | None:
    pre = sentence.split(" shall")[0].split(" must")[0].split(" agrees")[0][:140]
    for t, name in terms.items():
        if re.search(rf"\b{re.escape(t)}\b", pre):
            return name
    for p in parties:
        if p.lower() in pre.lower():
            return p
    return None


def analyse_obligations(clauses: list[dict], parties: list[str], terms: dict[str, str]) -> list[dict]:
    out = []
    for c in clauses:
        for s in sentences(c["text"]):
            dates = find_dates(s)
            nd = notice_days(s) or notice_days(c["text"])
            is_obl = bool(OBL_RE.search(s))
            renew = re.search(r"renew|extend|terminat", c["text"], re.I) and nd and find_dates(c["text"])
            if not (is_obl or dates):
                continue
            if not is_obl and not re.search(r"\bnotice\b|\bterminat|\bexpire|\brenew|\bending\b|\bdue\b|no later than|\bterm of\b|\bdeadline|\bby\s+\d", s, re.I):
                continue  # a bare date (e.g. an effective date) is not an obligation
            kind = next((k for k, rx in KINDS if re.search(rx, s, re.I)), "other")
            fixed_term = bool(re.search(r"does\s+not\s+renew|fixed\s+term|shall\s+expire|expires", s, re.I))
            if kind == "other" and not dates:
                continue
            row = dict(kind=kind, title=s[:140], party=resolve_party(s, parties, terms), due_date=None, due_basis=None, calc_note=None,
                       passage=s[:420], page=c["page"], section=c["section"])
            pm = PAY_RE.search(s)
            if pm and kind == "payment":
                row["due_basis"] = "relative"
                row["calc_note"] = f"Due {pm.group(1)} days after the triggering event (invoice/receipt); no calendar date is stated."
            elif dates and nd and re.search(r"notice|notif|terminat|renew", s + c["text"], re.I) and (re.search(r"renew|terminat|extend|expire", c["text"], re.I)):
                d0, raw = dates[0]
                due = d0 - timedelta(days=nd[0])
                row.update(kind="renewal" if re.search(r"renew|extend", c["text"], re.I) else "termination", due_date=due.isoformat(), due_basis="calculated",
                           calc_note=f"Notice deadline = {raw} (stated, p.{c['page']}) minus {nd[0]} days ('{nd[1]}') = {due.isoformat()}.")
            elif dates:
                if fixed_term:
                    row.update(kind="termination", title="Fixed term ends: " + s[:110])
                row.update(due_date=dates[0][0].isoformat(), due_basis="extracted", calc_note=f"Date stated in the text: '{dates[0][1]}'.")
            elif kind in ("delivery", "reporting", "notice") and is_obl:
                row["due_basis"] = "none"
            else:
                continue
            out.append(row)
    seen, uniq = set(), []
    for r in out:  # de-duplicate identical sentences
        k = (r["passage"], r["due_date"])
        if k not in seen:
            seen.add(k); uniq.append(r)
    return uniq[:60]


# ---------------------------------------------------------------- facts for conflicts
STOP = set("shall will which their there other these those under agreement party parties supplier customer provide services service goods items required".split())


def doc_facts(clauses: list[dict], parties: list[str], terms: dict[str, str]) -> dict:
    f: dict = {"exclusive": [], "supplies": [], "payment_days": None, "law": None, "auto_renew": False, "liability": None}
    for c in clauses:
        t = c["text"]
        for s in sentences(t):
            if re.search(r"exclusive(ly)?\b", s, re.I) and re.search(r"(purchase|procure|source|buy|obtain)", s, re.I):
                who = resolve_party(s, parties, terms)
                to = None
                m = re.search(r"exclusively\s+from\s+(?:the\s+)?([A-Z][\w&.' -]*?)(?=[.,;]|\s+for\b|\s+and\b|$)", s)
                if m:
                    cand = m.group(1).strip()
                    to = terms.get(cand) or next((p for p in parties if p.lower() in cand.lower()), cand)
                words = {w for w in re.findall(r"[a-z]{5,}", s.lower()) if w not in STOP and w not in ("purchase", "procure", "source", "exclusively", "obtain", "order", "orders")}
                f["exclusive"].append(dict(buyer=who, supplier=to, words=sorted(words), passage=s[:420], page=c["page"]))
            m = re.search(r"([A-Z][^.]{0,80}?)\s+shall\s+(?:supply|deliver|provide|sell)\s+([^.]{3,120}?)\s+to\s+([^.]{2,80})", s)
            if m:
                words = {w for w in re.findall(r"[a-z]{5,}", m.group(2).lower()) if w not in STOP}
                phrase = re.sub(r"\b(the|its|all|any)\b\s*", "", m.group(2).strip(), flags=re.I)
                phrase = re.sub(r"\s+(services?|goods)$", "", re.split(r"\s+and\s+", phrase)[0].strip(), flags=re.I) or phrase
                f["supplies"].append(dict(supplier=resolve_party(s, parties, terms), phrase=phrase[:50], words=sorted(words), buyer_text=m.group(3)[:60], passage=s[:420], page=c["page"]))
        pm = PAY_RE.search(t)
        if pm and f["payment_days"] is None:
            f["payment_days"] = dict(days=n_of(pm.group(1)), passage=_passage(t, pm), page=c["page"])
        lm = re.search(r"governed\s+by[^.]{0,40}laws?\s+of\s+([A-Z][A-Za-z ,]{2,40}?)(?=[.,;]|\s+and\b)", t)
        if lm and not f["law"]:
            f["law"] = dict(value=lm.group(1).strip(), passage=_passage(t, lm), page=c["page"])
        if _C["AUTO_RENEW"].search(t):
            f["auto_renew"] = True
    return f


def detect_conflicts(docs: list[dict]) -> list[dict]:
    """docs: [{id,name,parties,terms,facts,version_group,version_no,superseded}]. Returns conflict dicts.
    'contradiction' = obligations that cannot both be satisfied as written (exclusivity vs. parallel supply).
    'difference' = same two parties, different terms in separate contracts (not necessarily a contradiction)."""
    out = []
    live = [d for d in docs if not d.get("superseded")]
    for a in live:
        for ex in a["facts"]["exclusive"]:
            if not ex["buyer"]:
                continue
            for b in live:
                if b["id"] == a["id"]:
                    continue
                for sp in b["facts"]["supplies"]:
                    buyer_in_b = any(p.lower() in (sp["buyer_text"] or "").lower() for p in [ex["buyer"]]) or any(
                        terms_name == ex["buyer"] and re.search(rf"\b{re.escape(t)}\b", sp["buyer_text"]) for t, terms_name in b["terms"].items())
                    if not buyer_in_b or not sp["supplier"] or sp["supplier"] == ex["supplier"]:
                        continue
                    overlap = set(ex["words"]) & set(sp["words"])
                    if not overlap:
                        continue
                    out.append(dict(doc_a=a["id"], doc_b=b["id"], kind="contradiction", fact_key="exclusivity", title=f"Exclusivity vs. parallel supply of {' '.join(sorted(overlap, reverse=True))}",
                                    passage_a=ex["passage"], page_a=ex["page"], passage_b=sp["passage"], page_b=sp["page"],
                                    entities=[ex["buyer"], ex["supplier"], sp["supplier"]],
                                    explanation=f"{a['name']} commits {ex['buyer']} to buy {', '.join(sorted(overlap))} exclusively from {ex['supplier']}, while {b['name']} has {sp['supplier']} supplying similar goods to {ex['buyer']}. Both may not be satisfiable as written.",
                                    confidence=0.6, review="Counsel should confirm whether the goods overlap and whether the exclusivity has carve-outs."))
    for i, a in enumerate(live):
        for b in live[i + 1:]:
            if a.get("version_group") and a.get("version_group") == b.get("version_group"):
                continue
            shared = set(a["parties"]) & set(b["parties"])
            if len(shared) < 2:
                continue
            for key, label in (("payment_days", "payment period"), ("law", "governing law")):
                fa, fb = a["facts"].get(key), b["facts"].get(key)
                va = fa and (fa.get("days") if key == "payment_days" else fa.get("value")); vb = fb and (fb.get("days") if key == "payment_days" else fb.get("value"))
                if fa and fb and va != vb:
                    out.append(dict(doc_a=a["id"], doc_b=b["id"], kind="difference", fact_key=key, title=f"Different {label}: {va} vs {vb}",
                                    passage_a=fa["passage"], page_a=fa["page"], passage_b=fb["passage"], page_b=fb["page"], entities=sorted(shared),
                                    explanation=f"The same parties use different {label}s in two contracts. This is a difference, not necessarily a conflict.", confidence=0.7,
                                    review="Confirm which contract governs the relationship."))
    return out


# ---------------------------------------------------------------- comparison
NUM_RE = re.compile(r"\d+(?:[.,]\d+)?\s*(?:%|percent|days?|weeks?|months?|years?)|[$£€]\s?\d[\d,]*(?:\.\d+)?|\d{1,2}\s+(?:" + _MN + r")\s+\d{4}", re.I)


def _key(c: dict) -> str:
    return (c["heading"] or c["text"][:40]).lower().strip()


def compare(pa: list[dict], pb: list[dict]) -> dict:
    ca, cb = split_clauses_safe(pa), split_clauses_safe(pb)
    used_b, added, removed, modified = set(), [], [], []
    for a in ca:
        best, bi = 0.0, None
        for j, b in enumerate(cb):
            if j in used_b:
                continue
            score = (1.0 if a["number"] and a["number"] == b["number"] and _key(a) == _key(b) else 0) or difflib.SequenceMatcher(None, a["text"][:300], b["text"][:300]).ratio()
            if score > best:
                best, bi = score, j
        if bi is not None and best >= 0.5:
            used_b.add(bi)
            b = cb[bi]
            if a["text"] != b["text"]:
                modified.append(dict(section_a=a["section"], section_b=b["section"], page_a=a["page"], page_b=b["page"], diff=word_diff(a["text"], b["text"]),
                                     numbers_before=NUM_RE.findall(a["text"]), numbers_after=NUM_RE.findall(b["text"])))
        else:
            removed.append(dict(section=a["section"], page=a["page"], text=a["text"][:600]))
    for j, b in enumerate(cb):
        if j not in used_b:
            added.append(dict(section=b["section"], page=b["page"], text=b["text"][:600]))
    ra, rb = {f["rule_id"]: f for f in analyse_risks(ca)}, {f["rule_id"]: f for f in analyse_risks(cb)}
    fa, fb = " ".join(c["text"] for c in ca), " ".join(c["text"] for c in cb)
    return dict(added=added, removed=removed, modified=modified,
                new_risks=[dict(rule_id=k, title=v["title"], severity=v["severity"], passage=v["passage"], page=v["page"]) for k, v in rb.items() if k not in ra],
                resolved_risks=[dict(rule_id=k, title=v["title"], severity=v["severity"], passage=v["passage"], page=v["page"]) for k, v in ra.items() if k not in rb],
                removed_protections=[p["title"] for p in PROTECTIONS if _P[p["id"]].search(fa) and not _P[p["id"]].search(fb)],
                added_protections=[p["title"] for p in PROTECTIONS if _P[p["id"]].search(fb) and not _P[p["id"]].search(fa)])


def split_clauses_safe(pages):
    from .extract import split_clauses
    return split_clauses(pages)


def word_diff(a: str, b: str) -> list[dict]:
    ta, tb = a.split(), b.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        if op == "equal":
            out.append({"t": "eq", "text": " ".join(ta[i1:i2])})
        else:
            if i2 > i1:
                out.append({"t": "del", "text": " ".join(ta[i1:i2])})
            if j2 > j1:
                out.append({"t": "ins", "text": " ".join(tb[j1:j2])})
    return out
