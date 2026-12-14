import re
import subprocess
from pathlib import Path

from django.contrib.staticfiles import finders

ROOT = Path(__file__).resolve().parents[1]
STATIC_REF = re.compile(r"""\{%\s*static\s+['"]([^'"]+)['"]\s*%\}""")


def _referenced_assets():
    refs = {}
    for tpl in (ROOT / "core" / "templates").rglob("*.html"):
        for m in STATIC_REF.finditer(tpl.read_text(encoding="utf-8")):
            refs.setdefault(m.group(1), []).append(tpl.name)
    return refs


def test_every_static_reference_exists():
    refs = _referenced_assets()
    assert refs, "no {% static %} references found - regex or template path is wrong"
    missing = {p: t for p, t in refs.items() if not finders.find(p)}
    assert not missing, f"templates reference static files that do not exist: {missing}"


def test_static_assets_are_not_git_ignored():
    """A file that exists locally but is git-ignored never reaches Render (this is how gsap/ScrollTrigger went missing)."""
    paths = [finders.find(p) for p in _referenced_assets()]
    if not (ROOT / ".git").exists():
        return
    ignored = subprocess.run(["git", "check-ignore", *paths], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert not ignored, f"git-ignored static assets (will be missing on deploy): {ignored}"
