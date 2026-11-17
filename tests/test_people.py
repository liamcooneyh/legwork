import html
import json
from types import SimpleNamespace

from autoapply import people


INDEX = [
    {"name": "Pebble", "slug": "pebble", "website": "https://www.usepebble.example/"},
    {"name": "Pebble", "slug": "pebble-2", "website": "https://pebbleglobal.example/"},
    {"name": "Lantern", "slug": "lantern", "website": "https://www.lanternlabs.example/"},
]


def test_yc_match_only_when_unambiguous():
    assert people.yc_match({"company": "Lantern", "board": "lantern"}, INDEX)["slug"] == "lantern"
    # Two YC companies named Pebble and nothing in the job to tell them apart: no match, so no wrong founders.
    assert people.yc_match({"company": "Pebble", "board": "pebble-ai", "description": "pebble.ai"}, INDEX) is None
    # The posting names one of the two websites: that one.
    assert people.yc_match({"company": "Pebble", "board": "x", "description": "see https://usepebble.example/careers"}, INDEX)["slug"] == "pebble"
    assert people.yc_match({"company": "Unknown Co"}, INDEX) is None


def test_yc_needs_confirmation():
    lantern = INDEX[2]
    page = {"job_titles": ["Forward Deployed Engineer"]}
    assert people.yc_confirmed({"title": "Forward Deployed Engineer", "description": ""}, lantern, page)
    assert people.yc_confirmed({"title": "Other", "description": "We're backed by Y Combinator"}, lantern, {})
    assert people.yc_confirmed({"title": "Other", "description": "https://www.lanternlabs.example/careers"}, lantern, {})
    # Same name, nothing tying the job to the YC company: not confirmed (a different "Lantern", say).
    assert not people.yc_confirmed({"title": "AI Operations Engineer", "description": "Sample text"}, lantern, page)


def test_yc_founders_parse_page(monkeypatch):
    data = {"props": {"company": {"founders": [
        {"full_name": "Jamie Fox", "title": "Founder", "linkedin_url": "https://linkedin.com/in/jamie-fox-1"},
        {"full_name": "No Link", "title": "", "linkedin_url": "https://example.com/not-a-profile"},
    ]}}}
    page = f'<div data-page="{html.escape(json.dumps(data))}"></div>'
    monkeypatch.setattr(people, "_get", lambda url, timeout=10.0: SimpleNamespace(text=page))
    out = people.yc_founders("lantern")
    assert [p["name"] for p in out] == ["Jamie Fox", "No Link"]
    assert out[0]["linkedin_url"] == "https://linkedin.com/in/jamie-fox-1"
    assert out[1]["linkedin_url"] == "" and out[1]["title"] == "Founder"


def test_company_site_skips_job_boards():
    job = {"description": "Apply at https://jobs.ashbyhq.com/acme or read https://www.acme.io/blog"}
    assert people.company_site(job, None) == "acme.io"
    assert people.company_site(job, {"website": "https://www.acme.com"}) == "acme.com"


def test_find_people_orders_and_dedupes(monkeypatch):
    monkeypatch.setattr(people, "yc_index", lambda: INDEX)
    monkeypatch.setattr(people, "yc_page", lambda slug: {"job_titles": ["Sample job"]})
    monkeypatch.setattr(people, "yc_founders", lambda slug, page=None: [
        {"name": "Jamie Fox", "title": "Founder", "where": "a founder, per YC", "source": "YC company page",
         "source_url": "u", "linkedin_url": "https://linkedin.com/in/jf"}])
    monkeypatch.setattr(people, "team_page", lambda d: ("", [], ""))
    llm = SimpleNamespace(people_from_text=lambda job, posting, text, links: [
        SimpleNamespace(name="Pat Lee", title="Head of Eng", where="role reports to them", source="posting", linkedin_url=""),
        SimpleNamespace(name="jamie fox", title="CEO", where="founder", source="posting", linkedin_url=""),
    ])
    out = people.find_people({"company": "Lantern", "board": "lantern", "title": "Sample job", "description": "text", "url": "p"}, llm)
    # Posting-named people first, then founders; the same person isn't listed twice, and keeps YC's profile link.
    assert [p["name"] for p in out] == ["Pat Lee", "jamie fox"]
    assert out[1]["linkedin_url"] == "https://linkedin.com/in/jf"
