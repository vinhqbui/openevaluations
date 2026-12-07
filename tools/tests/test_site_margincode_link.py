from pathlib import Path

SITE = Path(__file__).resolve().parents[2] / "site"
LINK = '<a href="https://margincode.dev/">Margincode</a> evaluates coding agents'


def test_home_and_method_page_say_whose_evaluation_this_is():
    for page in ("index.html", "method/context/index.html"):
        html = (SITE / page).read_text(encoding="utf-8")
        assert LINK in html, page
        assert "run by Margincode's makers" in html, page


def test_llms_txt_says_it_too():
    text = (SITE / "llms.txt").read_text(encoding="utf-8")
    assert "how Margincode (https://margincode.dev/) evaluates coding agents" in text
