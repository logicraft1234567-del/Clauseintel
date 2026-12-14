import json, time
import pytest
from django.test import Client
from engine import analysis as an

pytestmark = pytest.mark.django_db(transaction=True)
PW = "correct-horse-9"


def make(email, name="Test User"):
    c = Client()
    r = c.post("/register/", {"name": name, "email": email, "password": PW})
    assert r.status_code == 302, r.content[:300]
    return c


def ws_id(c):
    return c.session["ws"]


def wait(c, n, timeout=90):
    for _ in range(timeout):
        ids = ",".join(str(i) for i in range(1, 999))
        items = c.get("/app/api/doc-status?ids=" + ids).json()["items"]
        if len(items) >= n and all(i["status"] in ("completed", "failed") for i in items):
            return items
        time.sleep(1)
    raise AssertionError("processing timed out")


@pytest.fixture
def demo():
    c = make("owner@example.com", "Owner One")
    r = c.post("/app/api/demo")
    assert r.status_code == 200
    return c, wait(c, 5)


def ask(c, q, **kw):
    return c.post("/app/api/ask", json.dumps({"question": q, **kw}), content_type="application/json").json()


def test_auth_flow():
    c = Client()
    assert c.post("/register/", {"name": "x", "email": "bad", "password": PW}).status_code == 200  # invalid email re-renders form
    assert c.post("/register/", {"name": "x", "email": "a@b.co", "password": "short"}).status_code == 200
    make("login@example.com")
    c2 = Client()
    assert c2.post("/login/", {"email": "login@example.com", "password": "wrong-password"}).status_code == 200
    assert c2.post("/login/", {"email": "login@example.com", "password": PW}).status_code == 302
    assert Client().get("/app/").status_code == 302  # protected
    assert Client().get("/app/api/graph").status_code == 401


def test_upload_validation_and_dedup():
    from django.core.files.uploadedfile import SimpleUploadedFile as F
    c = make("up@example.com")
    bad_ext = c.post("/app/api/upload", {"files": F("x.exe", b"MZ")}).json()
    assert not bad_ext["uploaded"] and "unsupported" in bad_ext["errors"][0]
    spoof = c.post("/app/api/upload", {"files": F("x.pdf", b"not a pdf")}).json()
    assert "does not match" in spoof["errors"][0]
    body = b"1. Payment\nThe Customer shall pay within 30 days of invoice."
    ok = c.post("/app/api/upload", {"files": F("../../evil name.txt", body)}).json()
    assert ok["uploaded"] and ".." not in ok["uploaded"][0]["name"] and "/" not in ok["uploaded"][0]["name"]
    wait(c, 1)
    dup = c.post("/app/api/upload", {"files": F("again.txt", body)}).json()
    assert "identical" in dup["errors"][0]


def test_workspace_isolation_and_roles(demo):
    owner, _ = demo
    eve = make("eve@example.com", "Eve")
    assert eve.get("/app/contracts/1/").status_code == 404  # other workspace's document
    g = eve.get("/app/api/graph").json()
    assert g["nodes"] == []  # her own empty namespace, not the owner's graph
    assert eve.post("/app/api/ask", json.dumps({"question": "What penalties are connected to Bright Logistics GmbH?"}), content_type="application/json").json()["support"] == "insufficient"
    from core.models import Member
    from django.contrib.auth.models import User
    Member.objects.create(workspace_id=ws_id(owner), user=User.objects.get(username="eve@example.com"), role="viewer")
    eve.post("/app/workspace/switch/", {"ws": ws_id(owner)})
    assert eve.get("/app/contracts/").status_code == 200
    from django.core.files.uploadedfile import SimpleUploadedFile as F
    assert eve.post("/app/api/upload", {"files": F("a.txt", b"hello contract text here")}).status_code == 403  # viewer cannot upload
    assert eve.post("/app/team/action/", {"action": "add", "email": "x@y.z"}).status_code == 403


def test_processing_extraction_and_versions(demo):
    c, items = demo
    assert all(i["status"] == "completed" for i in items), items
    page = c.get("/app/contracts/").content.decode()
    assert "Northwind Supplies Ltd, Bright Logistics GmbH" in page
    v1 = next(i for i in items if "v1" in i["name"])
    assert "superseded by a newer version" in c.get(f"/app/contracts/{v1['id']}/").content.decode()


def test_risks_and_severity_method(demo):
    c, _ = demo
    html = c.get("/app/risks/").content.decode()
    for t in ("Automatic renewal", "Penalty or liquidated damages", "Unilateral right to change terms", "Unlimited liability"):
        assert t in html
    assert "sev-high" in html and "How severity is scored" in html
    assert "sole discretion" in html.lower()


def test_deadlines_calculated_with_source_and_no_invented_dates(demo):
    c, _ = demo
    html = c.get("/app/obligations/").content.decode()
    assert "2 Nov 2026" in html and "31 January 2027" in html and "minus 90 days" in html and "calculated" in html
    assert "no date" in html  # relative payment terms keep no date
    assert "Due 30 days after" not in html  # superseded v1 terms are not shown as current


def test_conflicts_contradiction_vs_difference(demo):
    c, _ = demo
    html = c.get("/app/conflicts/").content.decode()
    assert "contradiction" in html and "Exclusivity vs. parallel supply" in html and "Orion" in html
    assert html.count("sev-critical") == 1


def test_graph_api_and_cross_contract_answer(demo):
    c, _ = demo
    g = c.get("/app/api/graph").json()
    assert {"Organisation", "Contract", "Obligation", "Penalty", "Renewal", "Deadline"} <= {n["type"] for n in g["nodes"]}
    assert any(e["type"] == "POTENTIALLY_CONFLICTS_WITH" and e["properties"]["basis"] == "inferred" for e in g["edges"])
    a = ask(c, "What penalties are connected to Bright Logistics GmbH?")
    assert a["support"] == "supported" and a["paths"] and all(e["doc_name"] and e["page"] for e in a["evidence"])
    assert any("Bright Logistics GmbH" in p["label"] for p in a["paths"])
    none = ask(c, "Who is the CEO of Contoso Holdings?")
    assert none["support"] == "insufficient" and none["missing"] and not none["evidence"]


def test_temporal_as_of(demo):
    c, _ = demo
    now = ask(c, "What penalties does Northwind Supplies Ltd face?")
    before = ask(c, "What penalties does Northwind Supplies Ltd face?", as_of="2026-06-01")
    qn = " ".join(e["quote"] for e in now["evidence"]); qb = " ".join(e["quote"] for e in before["evidence"])
    assert "5 percent of the order value" in qn and "5 percent of the order value" not in qb and "2 percent of the order value" in qb


def test_version_comparison(demo):
    c, items = demo
    v1 = next(i for i in items if "v1" in i["name"])["id"]; v2 = next(i for i in items if "v2" in i["name"])["id"]
    html = c.get(f"/app/compare/?a={v1}&b={v2}").content.decode()
    assert "Liability cap" in html and "Unilateral right to change terms" in html and "diff-ins" in html and "diff-del" in html


def test_reports_dashboard_and_sidebar(demo):
    c, _ = demo
    csv = c.get("/app/reports/risks.csv")
    assert csv.status_code == 200 and b"Generated" in csv.content
    assert c.get("/app/reports/conflicts.pdf").content.startswith(b"%PDF")
    dash = c.get("/app/").content.decode()
    assert 'id="sb"' in dash and 'id="sb-zone"' in dash and 'id="sb-open"' in dash  # hover rail, edge zone, mobile hamburger
    assert "Contracts" in dash


PAGES = ["/", "/product/", "/features/", "/how-it-works/", "/security/", "/evaluation/", "/support/", "/contact/", "/login/", "/register/",
         "/app/", "/app/contracts/", "/app/upload/", "/app/risks/", "/app/graph/", "/app/obligations/", "/app/obligations/?view=timeline", "/app/obligations/?view=calendar", "/app/conflicts/",
         "/app/compare/", "/app/assistant/", "/app/reports/", "/app/notifications/", "/app/team/", "/app/settings/", "/app/profile/", "/app/evaluation/"]


def test_every_page_renders(demo):
    c, _ = demo
    anon = Client()
    for p in PAGES:
        cl = c if p.startswith("/app") else anon
        r = cl.get(p)
        assert r.status_code == 200, (p, r.status_code)
    assert Client().get("/nope/").status_code == 404


def test_delete_removes_file_and_graph():
    from django.core.files.uploadedfile import SimpleUploadedFile as F
    import os
    from engine import db
    c = make("del@example.com")
    body = b'This Agreement is made between Foo Ltd ("Supplier") and Bar Ltd ("Customer").\n1. Payment\n1.1 The Customer shall pay within 10 days of invoice.'
    did = c.post("/app/api/upload", {"files": F("t.txt", body)}).json()["uploaded"][0]["id"]
    wait(c, 1)
    path = db.one("SELECT path FROM documents WHERE id=?", (did,))["path"]
    assert os.path.exists(path) and c.get("/app/api/graph").json()["nodes"]
    assert c.post(f"/app/contracts/{did}/delete/").status_code == 302
    time.sleep(1)
    assert not os.path.exists(path)
    assert not [n for n in c.get("/app/api/graph").json()["nodes"] if n["type"] in ("Contract", "Obligation")]


def test_unit_parsers():
    assert an.notice_days("not less than sixty (60) days' written notice")[0] == 60
    assert an.find_dates("on 1 March 2027")[0][0].isoformat() == "2027-03-01"
    assert an.level(4) == "critical" and an.level(0) == "info"
