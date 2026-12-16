"""The profile coach: what good-fit jobs ask for that your profile doesn't show yet, the bullets that
could show a result, and how that's changing over time (the Coach page and the MCP server)."""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timezone
from typing import Any

from . import db, profile_store

GOOD = (db.MATCHED, db.READY, db.NEEDS_MANUAL, db.HELD, db.APPLIED, db.MANUAL_LINKEDIN)
MIN_SCORE = 75
YEARS = re.compile(r"\b\d+\s*(?:-\s*\d+\s*)?\+?\s*(?:or more\s+)?years?\b", re.I)   # a years ask, not a skill to fill
RESULT = re.compile(r"\d|\b(?:saved|cut|reduced|increased|grew|doubled|halved|faster|fewer|more than|from \w+ to)\b", re.I)


def _good(min_score: int = MIN_SCORE) -> tuple[str, list[str]]:
    marks = ",".join("?" * len(GOOD))
    return f"j.score >= {int(min_score)} AND j.status IN ({marks})", list(GOOD)


def label_missing_topics(llm, limit: int = 3000, batch: int = 150) -> int:
    """Give the good-fit jobs' requirements a shared topic label where they don't have one yet."""
    with db.connect() as conn:
        where, args = _good()
        rows = conn.execute(f"SELECT r.job_id, r.n, r.text FROM requirements r JOIN jobs j ON j.id = r.job_id "
                            f"WHERE {where} AND COALESCE(r.topic, '') = '' LIMIT ?", (*args, limit)).fetchall()
    done = 0
    for i in range(0, len(rows), batch):
        part = rows[i:i + batch]
        labels = llm.label_topics([r["text"] for r in part])
        with db.connect() as conn:
            conn.executemany("UPDATE requirements SET topic=? WHERE job_id=? AND n=?",
                             [(db.topic_key(t), r["job_id"], r["n"]) for t, r in zip(labels, part) if t])
        done += sum(1 for t in labels if t)
    return done


def gaps(min_score: int = MIN_SCORE, limit: int = 40) -> list[dict[str, Any]]:
    """Topics good-fit jobs ask for that your profile doesn't fully show, most asked-for first."""
    with db.connect() as conn:
        where, args = _good(min_score)
        rows = conn.execute(
            f"SELECT r.topic, COUNT(DISTINCT r.job_id) AS jobs, SUM(r.kind='required') AS required, "
            f"SUM(r.hard) AS hard, SUM(r.status='partly') AS partly, GROUP_CONCAT(r.text, ' ¦ ') AS texts, "
            f"GROUP_CONCAT(DISTINCT j.company) AS companies, MAX(j.score) AS best "
            f"FROM requirements r JOIN jobs j ON j.id = r.job_id WHERE {where} AND r.status IN ('not_met', 'partly') "
            f"AND COALESCE(r.topic, '') != '' GROUP BY r.topic", args).fetchall()
        answered = {r["topic"]: dict(r) for r in conn.execute("SELECT * FROM gaps")}
    out = []
    for r in rows:
        g = answered.get(r["topic"], {})
        if g.get("status") in ("not_me", "filled"):
            continue
        texts = [t for t in dict.fromkeys((r["texts"] or "").split(" ¦ ")) if not YEARS.search(t)]
        if not texts:       # only asked as a number of years, which the coach can't fill
            continue
        out.append({"topic": r["topic"], "jobs": r["jobs"], "required": r["required"] or 0, "hard": bool(r["hard"]),
                    "partly": r["partly"] or 0, "examples": texts[:3], "companies": (r["companies"] or "").split(",")[:6],
                    "later": g.get("status") == "later",
                    "weight": (r["jobs"] + (r["required"] or 0)) * (0.5 if g.get("status") == "later" else 1)})
    out.sort(key=lambda g: (-g["weight"], g["topic"]))
    return out[:limit]


def filled() -> list[dict[str, Any]]:
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM gaps WHERE status IN ('filled', 'not_me') ORDER BY updated_at DESC")]


def coverage(min_score: int = MIN_SCORE) -> dict[str, Any]:
    """How much of what good-fit jobs require your profile shows (partly counts half)."""
    with db.connect() as conn:
        where, args = _good(min_score)
        r = conn.execute(
            f"SELECT COUNT(DISTINCT r.job_id) AS jobs, SUM(CASE r.status WHEN 'met' THEN 1.0 WHEN 'partly' THEN 0.5 "
            f"ELSE 0 END) AS got, COUNT(*) AS total FROM requirements r JOIN jobs j ON j.id = r.job_id "
            f"WHERE {where} AND r.kind = 'required'", args).fetchone()
    return {"jobs": r["jobs"] or 0, "coverage": (r["got"] or 0) / r["total"] if r["total"] else None}


def snapshot() -> None:
    """Record today's coverage, so the page can show it changing."""
    c = coverage()
    with db.connect() as conn:
        n_filled = conn.execute("SELECT COUNT(*) FROM gaps WHERE status='filled'").fetchone()[0]
    conn_day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with db.connect() as conn:
        conn.execute("INSERT INTO coach_progress (day, jobs, coverage, open_gaps, filled) VALUES (?,?,?,?,?) "
                     "ON CONFLICT(day) DO UPDATE SET jobs=excluded.jobs, coverage=excluded.coverage, "
                     "open_gaps=excluded.open_gaps, filled=excluded.filled",
                     (conn_day, c["jobs"], c["coverage"], len(gaps(limit=1000)), n_filled))


def history(days: int = 60) -> list[dict[str, Any]]:
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM (SELECT * FROM coach_progress ORDER BY day DESC LIMIT ?) ORDER BY day", (days,))]


def weak_bullets(profile=None) -> list[dict[str, Any]]:
    """Resume bullets with no result in them yet, most recent roles first."""
    p = profile or profile_store.load()
    with db.connect() as conn:
        skipped = {r[0][7:] for r in conn.execute("SELECT topic FROM gaps WHERE topic LIKE 'bullet:%' AND status != 'open'")}
    out = []
    for e in p.experience:
        if not e.on_resume:
            continue
        for bid, text in e.bullet_ids():
            if bid not in skipped and not RESULT.search(text) and not text.lower().startswith(("helped", "built a working demo")):
                out.append({"id": bid, "text": text, "where": f"{e.title} · {e.company}"})
    return out


def set_gap(topic: str, status: str, answer: str = "", added: str = "") -> None:
    with db.connect() as conn:
        conn.execute("INSERT INTO gaps (topic, status, answer, added, updated_at) VALUES (?,?,?,?,?) ON CONFLICT(topic) "
                     "DO UPDATE SET status=excluded.status, answer=COALESCE(NULLIF(excluded.answer, ''), gaps.answer), "
                     "added=COALESCE(NULLIF(excluded.added, ''), gaps.added), updated_at=excluded.updated_at",
                     (topic, status, answer, added, db.now()))


def add_to_profile(kind: str, text: str, role_id: str = "", skill_group: str = "", note: str = "") -> str:
    """Add a bullet, fact, or skill; returns where it went."""
    data = profile_store.load().model_dump()
    if kind == "bullet":
        target = next((x for x in data["experience"] + data["projects"] if x["id"] == role_id), None)
        if target is None:
            raise ValueError("Pick which job or project this belongs to.")
        target["bullets"].append(text)
        where = target.get("company") or target.get("name")
    elif kind == "skill":
        group = next((g for g in data["skills"] if g["name"].lower() == skill_group.strip().lower()), None)
        if group is None:
            group = {"name": skill_group.strip() or "Other", "items": []}
            data["skills"].append(group)
        if text not in group["items"]:
            group["items"].append(text)
        where = f"skills ({group['name']})"
    else:
        data["extra_facts"].append(text)
        where = "facts"
    profile_store.save(data, note or f"Added to {where}")
    return where


def set_bullet(bullet_id: str, text: str, note: str) -> None:
    data = profile_store.load().model_dump()
    role, _, key = bullet_id.partition(".")
    target = next((x for x in data["experience"] + data["projects"] if x["id"] == role), None)
    if target is None or not key.isdigit() or int(key) not in target["bullet_keys"]:
        raise ValueError(f"No bullet {bullet_id}")
    target["bullets"][target["bullet_keys"].index(int(key))] = text
    profile_store.save(data, note)


def jobs_for(topic: str, min_score: int = MIN_SCORE) -> list[str]:
    with db.connect() as conn:
        where, args = _good(min_score)
        return [r[0] for r in conn.execute(
            f"SELECT DISTINCT r.job_id FROM requirements r JOIN jobs j ON j.id = r.job_id WHERE {where} AND r.topic=? "
            f"AND r.status IN ('not_met', 'partly')", (*args, topic))]


# ---------------------------------------------------------------- background work, one at a time

_busy = threading.Lock()
status: dict[str, Any] = {"running": False, "what": "", "done": 0, "total": 0, "message": ""}


def run_in_background(what: str, work) -> bool:
    if not _busy.acquire(blocking=False):
        return False

    def go():
        status.update(running=True, what=what, done=0, total=0, message="")
        try:
            status["message"] = work() or "Done."
        except Exception as e:      # shown on the page; never kills the server
            status["message"] = f"Stopped: {e}"
        finally:
            status["running"] = False
            _busy.release()
    threading.Thread(target=go, name=f"coach-{what}", daemon=True).start()
    return True


def rescore(job_ids: list[str], change: str) -> str:
    from .pipeline import Pipeline

    p = Pipeline(log=lambda m: None)
    status["total"] = len(job_ids)
    moved = []
    for jid in job_ids:
        before = db.get_job(jid)["score"]
        try:
            p.score_one(jid, change=change)
        except Exception:
            continue
        after = db.get_job(jid)["score"]
        if before is not None and after is not None and after != before:
            moved.append(after - before)
        status["done"] += 1
    snapshot()
    return (f"Re-scored {status['done']} jobs" + (f"; {len(moved)} changed, by {sum(moved):+d} points in all." if moved
                                                   else "; none changed."))


def refresh_drafts() -> str:
    """Put your current bullets and summaries into every open draft, without Claude: each bullet is found
    by its id, so edits show up and removed bullets drop out. Resumes are re-rendered."""
    import difflib

    from .llm import TailoredResume
    from .pipeline import Pipeline, browser_session
    from .resume_render import render_resume
    from .settings import env

    pipeline = Pipeline(log=lambda m: None)
    p = profile_store.load()
    bullets, summaries = p.all_bullets(), [x for x in [p.summary, *p.alternate_summaries] if x.strip()]
    version = profile_store.current_version_id()
    with db.connect() as conn:
        jobs = [r[0] for r in conn.execute("SELECT id FROM jobs WHERE status IN (?, ?)", (db.READY, db.NEEDS_MANUAL))]
    status["total"] = len(jobs)
    changed = 0
    with browser_session(pipeline.cfg.apply.headless) as browser:
        for jid in jobs:
            a = db.latest_prepared(jid)
            status["done"] += 1
            if a is None:
                continue
            art = json.loads(a["artifacts_json"] or "{}")
            path = env.artifacts_dir / art.get("dir", "_none_") / "resume.json"
            if not path.is_file() or not art.get("resume"):
                continue
            r = json.loads(path.read_text())
            before = json.dumps(r, sort_keys=True)
            if r.get("summary") not in summaries and summaries:
                r["summary"] = (difflib.get_close_matches(r.get("summary", ""), summaries, n=1, cutoff=0) or summaries)[0]
            for sec in (*r.get("experience", []), *r.get("projects", [])):
                sec["bullets"] = [{**b, "text": bullets[b["source_ids"][0]], "source_ids": b["source_ids"][:1], "reverted": False}
                                  for b in sec.get("bullets", []) if b.get("source_ids") and b["source_ids"][0] in bullets]
            if json.dumps(r, sort_keys=True) == before:
                continue
            resume = TailoredResume.model_validate(r)
            render_resume(browser, p, resume, path.parent / art["resume"], pipeline.cfg.apply.paper)
            path.write_text(resume.model_dump_json(indent=1))
            art["profile_version"] = version
            with db.connect() as conn:
                conn.execute("UPDATE applications SET artifacts_json=? WHERE id=?", (json.dumps(art), a["id"]))
            db.record_draft(a["id"], json.loads(path.read_text()))
            changed += 1
    return f"Updated {changed} of {len(jobs)} open drafts with your current profile."
