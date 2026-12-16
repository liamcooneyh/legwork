"""The profile coach: gaps across good-fit jobs, coverage, and bullets with no result."""

import json

import pytest

from autoapply import coach, db, profile_store


def _job(i, score, status, reqs):
    db.insert_jobs([{"id": f"greenhouse:coachtest:{i}", "ats": "greenhouse", "board": "coachtest", "external_id": str(i),
                     "company": f"Co {i}", "title": "Coach Analyst", "apply_url": "x", "status": status}])
    db.set_score(f"greenhouse:coachtest:{i}", score, {"score": score, "requirements": reqs}, status)


def R(text, status, topic, kind="required"):
    return {"text": text, "kind": kind, "status": status, "evidence": "", "hard": False, "topic": topic}



@pytest.fixture(autouse=True)
def own_database(tmp_path, monkeypatch):
    """These tests change the profile, so they get a database of their own."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

def test_gaps_count_good_fit_jobs_and_hide_answered_ones():
    db.init()
    _job(1, 88, db.READY, [R("dbt in production", "not_met", "dbt"), R("SQL", "met", "sql")])
    _job(2, 80, db.MATCHED, [R("Experience with dbt", "partly", "DBT "), R("Looker", "not_met", "looker", "preferred")])
    _job(3, 40, db.REJECTED, [R("dbt", "not_met", "dbt")])            # not a good fit: doesn't count
    _job(4, 90, db.READY, [R("5+ years of data analytics", "not_met", "data analytics experience")])   # years: not a gap
    g = {x["topic"]: x for x in coach.gaps()}
    assert g["dbt"]["jobs"] == 2 and g["dbt"]["required"] == 2 and "looker" in g and "sql" not in g
    assert "data analytics experience" not in g
    assert coach.coverage()["coverage"] == (1 + 0.5) / 4              # required items: met, not met, partly, not met
    coach.set_gap("dbt", "not_me")
    assert "dbt" not in {x["topic"] for x in coach.gaps()}
    assert [f["topic"] for f in coach.filled()] == ["dbt"]
    coach.snapshot()
    assert coach.history()[-1]["open_gaps"] == 1


def test_bullets_without_a_result_are_suggested():
    db.init()
    p = profile_store.load()
    weak = {b["id"] for b in coach.weak_bullets(p)}
    for e in p.experience:
        for bid, text in e.bullet_ids():
            assert (bid in weak) == (not coach.RESULT.search(text) and e.on_resume
                                     and not text.lower().startswith(("helped", "built a working demo")))


def test_a_bullet_is_edited_in_place_by_its_id():
    db.init()
    p = profile_store.load()
    bid, _ = p.experience[0].bullet_ids()[-1]
    coach.set_bullet(bid, "Cut reporting time in half.", "test")
    assert profile_store.load().all_bullets()[bid] == "Cut reporting time in half."


def test_drafts_remember_which_items_they_used():
    db.init()
    db.insert_jobs([{"id": "greenhouse:coachtest:9", "ats": "greenhouse", "board": "coachtest", "external_id": "9", "company": "Coachtest Co",
                     "title": "Coach Analyst", "apply_url": "x"}])
    app = db.start_application("greenhouse:coachtest:9", True)
    db.record_draft(app, {"summary": "S.", "experience": [{"id": "acme", "bullets": [{"text": "T.", "source_ids": ["acme.3"]}]}]})
    with db.connect() as c:
        assert dict(c.execute("SELECT item_id, text FROM draft_items WHERE application_id=?", (app,)).fetchall()) == \
            {"summary": "S.", "acme.3": "T."}
