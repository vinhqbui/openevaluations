"""The method page "Context between agents" (/method/context/): reachable, and every run it shows exists."""

import json
import re
import shutil
import subprocess

import pytest

from oe import REPO

SITE = REPO / "site"
PAGE = SITE / "method" / "context" / "index.html"
URL = "/method/context/"
NODE = shutil.which("node")


def _html():
    return PAGE.read_text(encoding="utf-8")


def _data(name):
    return json.loads((SITE / "data" / f"{name}.json").read_text(encoding="utf-8"))


def test_the_page_is_in_the_sitemap_and_llms_txt():
    assert f"<loc>https://openevaluations.si{URL}</loc>" in (SITE / "sitemap.xml").read_text(encoding="utf-8")
    assert f"https://openevaluations.si{URL}" in (SITE / "llms.txt").read_text(encoding="utf-8")


def test_every_page_with_a_nav_links_to_it_from_the_nav():
    missing = []
    for page in sorted(SITE.rglob("*.html")):
        if "data" in page.relative_to(SITE).parts:
            continue
        nav = re.search(r"<nav>(.*?)</nav>", page.read_text(encoding="utf-8"), re.S)
        if nav and f'href="{URL}"' not in nav.group(1):
            missing.append(page.relative_to(SITE).as_posix())
    assert PAGE.is_file()
    assert missing == []


def test_the_page_marks_itself_current_in_the_nav():
    assert f'OE.nav("{URL}")' in _html()


def test_every_run_id_on_the_page_exists_in_site_data():
    ids = set(re.findall(r"\bscholion-\d{4}-[\w-]*[0-9a-z]\b", _html()))  # not the runner, scholion-bench
    assert ids
    runs = {r["id"] for r in _data("runs")["runs"]}
    handoff = {r["run_id"] for r in _data("handoff")["runs"]}
    assert sorted(ids - runs) == []
    assert sorted(ids - handoff) == []


def test_no_result_figure_is_typed_into_the_page():
    text = _html()
    assert re.findall(r"\$\d", text) == []
    assert re.findall(r"\b\d+ of \d+\b", text) == []
    assert re.findall(r"\b\d+/\d+\b", text) == []
    assert re.findall(r"\b(?!95%)\d+(?:\.\d+)?%", text) == []


def test_the_unrun_questions_name_their_pre_registrations():
    text = _html()
    for prereg, date in (("PREREG-handoff-interrupt.md", "2026-11-02"), ("PREREG-handoff-xvendor.md", "2026-11-10")):
        assert (REPO / "docs" / prereg).is_file()
        assert f"blob/main/docs/{prereg}" in text
        assert f"pre-registered on {date}, not run yet" in text


def _config():
    """QUESTIONS from the page's script: {question: [{title, rows: [[label, run_id, arm], ...]}, ...]}."""
    m = re.search(r"^var QUESTIONS = (\{.*?^\});$", _html(), re.S | re.M)
    assert m, "var QUESTIONS = {...}; not found"
    out = subprocess.run([NODE, "-e", f"process.stdout.write(JSON.stringify({m.group(1)}))"],
                         capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(out.stdout)


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_every_row_names_an_arm_its_run_has_and_a_table_holds_one_model():
    by_id = {r["run_id"]: r for r in _data("handoff")["runs"]}
    q = _config()
    assert set(q) == {"arrival", "scale", "correction"}
    bad, mixed = [], []
    for tables in q.values():
        for t in tables:
            models = set()
            for _label, run_id, arm in t["rows"]:
                r = by_id.get(run_id)
                if r is None or arm not in {c["arm"] for c in r["cells"]}:
                    bad.append((run_id, arm))
                else:
                    models.add(r["model"]["name"])
            if len(models) > 1:
                mixed.append((t["title"], sorted(models)))
    assert bad == []
    assert mixed == []


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_the_wrong_note_that_cost_more_as_a_record_is_on_the_page():
    rows = {(run_id, arm) for t in _config()["correction"] for _l, run_id, arm in t["rows"]}
    assert ("scholion-2026-11-wrong-lesson-3-s2-wrong", "av") in rows
    assert ("scholion-2026-11-wrong-lesson-3-s2-wrong", "notes") in rows
