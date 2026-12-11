"""Run the dashboard on made-up jobs, to look around or retake the README screenshots.

    python docs/demo.py            # then open http://localhost:8821

No API key, accounts, or network needed. Every company and person here is invented, and nothing
touches your real data: it all lives in a temporary folder that's rebuilt on each start.
"""

import json
import os
import random
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(tempfile.gettempdir()) / "legwork-demo"
shutil.rmtree(DATA, ignore_errors=True)
DATA.mkdir(parents=True)
os.environ.update(DATA_DIR=str(DATA), CONFIG_PATH=str(ROOT / "config.example.yaml"),
                  PROFILE_PATH=str(ROOT / "profile" / "profile.example.yaml"))
for key in ("DASHBOARD_PASSWORD", "ANTHROPIC_API_KEY", "NOTIFY_URL", "IMAP_USER", "IMAP_PASSWORD"):
    os.environ.pop(key, None)
sys.path.insert(0, str(ROOT))

from autoapply import db, llm  # noqa: E402

NOW = datetime.now(timezone.utc)
rng = random.Random(7)


def ago(days: float) -> str:
    return (NOW - timedelta(days=days)).isoformat(timespec="seconds")


# (company, title, place, pay, score, status, days since posted, company-stage points)
JOBS = [
    ("Lantern Labs", "Analytics Engineer", "Chicago, IL", "$125K – $150K", 94, "ready", 1, 5),
    ("Bluebird Freight", "Operations Analyst", "Remote (US)", "$105K – $130K", 91, "ready", 2, 5),
    ("Tidepool Energy", "Data Engineer", "Chicago, IL", "$130K – $160K", 89, "ready", 2, 5),
    ("Paper Kite", "Reporting Analyst", "Remote (US)", "$120K – $145K", 88, "ready", 3, 5),
    ("Oakline Health", "Business Intelligence Developer", "Chicago, IL", "$110K – $135K", 86, "ready", 4, 3),
    ("Marble & Moss", "Operations Analyst", "Chicago, IL", "$95K – $115K", 82, "ready", 6, 1),
    ("Fernway", "Systems Analyst", "Remote (US)", "$110K – $125K", 87, "needs_manual", 3, 5),
    ("Copper Canyon Bank", "Reporting Analyst", "Chicago, IL", "$100K – $120K", 79, "needs_manual", 5, 0),
    ("Juniper Street", "Data Analyst", "Chicago, IL", "$98K – $118K", 84, "matched", 1, 5),
    ("Halfmoon Robotics", "Product Operations Analyst", "Remote (US)", "$108K – $128K", 81, "matched", 2, 5),
    ("Lantern Labs", "Senior Data Analyst", "Chicago, IL", "$120K – $140K", 80, "held", 1, 5),
    ("Saltbox", "Marketing Operations Manager", "Chicago, IL", "$115K – $130K", 83, "manual_linkedin", 2, 3),
    ("Kettle & Co.", "Business Systems Analyst", "Chicago, IL", "$105K – $125K", 78, "manual_linkedin", 4, 3),
]
for n in range(16):
    JOBS.append((f"Sample Company {n + 1}", rng.choice(["Data Analyst", "Analytics Engineer", "Business Analyst"]),
                 "Chicago, IL", "", rng.randint(76, 94), "applied", 8 + n, 3))

part = lambda points, reason: llm.PartScore(points=points, reason=reason)  # noqa: E731
req = lambda text, kind, status, why, hard=False: llm.Requirement(  # noqa: E731
    text=text, kind=kind, status=status, evidence=why, hard=hard)
FEATURED = llm.score_from_breakdown(llm.FitBreakdown(
    role_family=part(28, "Squarely one of your target roles: modeling data so other teams can use it."),
    experience_level=part(8, "Asks for 3+ years, and you have a little under that."),
    location=part(10, "Hybrid in Chicago, which is where you are."),
    pay=part(4, "The top of the range covers what you asked for."),
    company_stage=part(5, "Series A, the size you said you like."),
    requirements=[
        req("Strong SQL", "required", "met", "Acme Corp: built the reporting tables"),
        req("dbt or a similar modeling tool", "required", "met", "Acme Corp: moved reporting into dbt"),
        req("Python for data work", "required", "partly", "Acme Corp: a few export scripts"),
        req("Partnering with finance and sales", "required", "met", "Acme Corp: ran the metrics review"),
        req("Snowflake", "preferred", "met", "Acme Corp: main warehouse"),
        req("Looker", "preferred", "partly", "Tableau, which is close"),
    ],
    summary="A close match. The role models sales and finance data for the rest of the company, which is most of what "
            "you do now. The one soft spot is Looker, where you've used Tableau instead.",
    dealbreakers=[]))


def seed() -> None:
    db.init()
    rows = []
    for i, (company, title, place, pay, score, status, days, stage) in enumerate(JOBS):
        rows.append({"id": f"greenhouse:demo:{i}", "ats": "linkedin" if status == "manual_linkedin" else "greenhouse",
                     "board": "demo", "external_id": str(i), "company": company, "title": title, "location": place,
                     "remote": int("Remote" in place), "url": "https://example.com", "apply_url": "https://example.com",
                     "description": "A made-up posting.", "compensation": pay, "posted_at": ago(days), "status": status})
    bulk = [("filtered_out", 2104), ("screened_out", 163), ("rejected", 118), ("screen", 21), ("prefiltered", 6)]
    for status, count in bulk:
        for n in range(count):
            rows.append({"id": f"lever:{status}:{n}", "ats": "lever", "board": status, "external_id": str(n),
                         "company": f"Company {n}", "title": "Sample role", "apply_url": "https://example.com",
                         "status": status, "posted_at": ago(rng.uniform(1, 25))})
    db.insert_jobs(rows)
    with db.connect() as c:
        for i, (_, _, _, _, score, status, days, stage) in enumerate(JOBS):
            detail = dict(FEATURED) if i == 0 else {"score": score, "summary": "", "parts": {
                "company_stage": {"points": stage, "reason": ""}}, "strengths": [], "gaps": [], "requirements": []}
            detail["scored_at"] = ago(rng.uniform(0, 10))
            c.execute("UPDATE jobs SET score=?, score_json=? WHERE id=?",
                      (FEATURED["score"] if i == 0 else score, json.dumps(detail), f"greenhouse:demo:{i}"))
            if status == "applied":
                stage_now = rng.choice(["applied", "applied", "heard_back", "interviewing"])
                at = NOW - timedelta(days=rng.uniform(0, 13))
                c.execute("UPDATE jobs SET applied_at=?, track_stage=? WHERE id=?",
                          (at.isoformat(timespec="seconds"), stage_now, f"greenhouse:demo:{i}"))
                c.execute("INSERT INTO job_events (job_id, at, kind, detail) VALUES (?,?,'helper','Filled in your Chrome')",
                          (f"greenhouse:demo:{i}", (at - timedelta(minutes=rng.uniform(2, 5))).isoformat(timespec="seconds")))
            if status in ("ready", "needs_manual"):
                c.execute("INSERT INTO applications (job_id, started_at, finished_at, dry_run, outcome, artifacts_json, "
                          "answers_json) VALUES (?,?,?,1,?,?,?)", (f"greenhouse:demo:{i}", ago(0.4), ago(0.39),
                          "dry_run" if status == "ready" else "needs_manual", json.dumps({"claude_cost_usd": 0.11}), "[]"))
        for n in range(118):
            c.execute("UPDATE jobs SET score=?, score_json=? WHERE id=?",
                      (rng.randint(20, 68), json.dumps({"scored_at": ago(rng.uniform(0, 13))}), f"lever:rejected:{n}"))
        c.execute("INSERT INTO runs (started_at, finished_at, stats_json) VALUES (?,?,'{}')", (ago(0.12), ago(0.1)))
    db.add_spend(4.37)


if __name__ == "__main__":
    seed()
    import uvicorn

    from autoapply.web import app as web

    # Only the dashboard: no scheduled runs, mail checks, or backups.
    web.scheduler.start = lambda *a, **k: None
    uvicorn.run(web.app, host="127.0.0.1", port=int(os.environ.get("PORT") or 8821), log_level="warning")
