"""The Coach page: fill the gaps good-fit jobs keep asking about, add results to bullets, and watch
coverage change. The JSON routes under /api/coach serve the MCP server (`autoapply mcp`)."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from .. import coach, db, profile_store
from ..llm import LLMError
from ..pipeline import Pipeline
from .app import TEMPLATES, _ctx, require_auth

router = APIRouter(dependencies=[Depends(require_auth)])


def _back(msg: str, anchor: str = "") -> RedirectResponse:
    return RedirectResponse(f"/coach?msg={quote(msg)}{anchor}", status_code=303)


def _state() -> dict:
    p = profile_store.load()
    with db.connect() as conn:
        unlabeled = conn.execute("SELECT COUNT(*) FROM requirements r JOIN jobs j ON j.id = r.job_id WHERE j.score >= ? "
                                 "AND COALESCE(r.topic, '') = ''", (coach.MIN_SCORE,)).fetchone()[0]
    return {"coverage": coach.coverage(), "gaps": coach.gaps(), "filled": coach.filled(), "history": coach.history(),
            "weak": coach.weak_bullets(p), "unlabeled": unlabeled, "status": dict(coach.status), "p": p}


@router.get("/coach", response_class=HTMLResponse)
def coach_page(request: Request, msg: str = ""):
    coach.snapshot()
    return TEMPLATES.TemplateResponse(request, "coach.html", _ctx(request, msg=msg, **_state()))


@router.post("/coach/gap")
def gap_action(request: Request, topic: str = Form(...), action: str = Form(...), what: str = Form("")):
    if action in ("not_me", "later"):
        coach.set_gap(topic, action)
        return _back("Marked as not something you've done." if action == "not_me" else "Moved down the list for now.", "#gaps")
    if not what.strip():
        return _back("Write a sentence about what you did first.", "#gaps")
    pipeline = Pipeline(log=lambda m: None)
    suggestion, error = None, ""
    try:
        suggestion = pipeline.llm.suggest_addition(topic, what, "the jobs that ask for it")
    except (LLMError, AttributeError) as e:
        error = f"Couldn't draft wording ({e}); write it yourself below."
    return TEMPLATES.TemplateResponse(request, "coach_review.html", _ctx(
        request, topic=topic, what=what, s=suggestion, error=error, p=pipeline.profile,
        jobs=len(coach.jobs_for(topic))))


@router.post("/coach/gap/save")
def gap_save(topic: str = Form(...), kind: str = Form(...), text: str = Form(...), role_id: str = Form(""),
             skill_group: str = Form(""), what: str = Form(""), rescore: str = Form("")):
    text = text.strip()
    if not text:
        return _back("Nothing to add.", "#gaps")
    try:
        where = coach.add_to_profile(kind, text, role_id, skill_group, f"Coach: added for '{topic}'")
    except ValueError as e:
        return _back(str(e), "#gaps")
    coach.set_gap(topic, "filled", what, text)
    msg = f"Added to your {where}."
    jobs = coach.jobs_for(topic)
    if rescore and jobs and coach.run_in_background("rescore", lambda: coach.rescore(jobs, f"Added to {where}: {text}")):
        msg += f" Re-scoring the {len(jobs)} jobs that asked for it (about 1¢ each)."
    return _back(msg, "#done")


@router.post("/coach/bullet")
def bullet_result(request: Request, bullet_id: str = Form(...), result: str = Form("")):
    p = profile_store.load()
    text = p.all_bullets().get(bullet_id)
    if text is None:
        raise HTTPException(404)
    if not result.strip():
        coach.set_gap(f"bullet:{bullet_id}", "not_me")
        return _back("Okay, that bullet stays as it is.", "#results")
    new, error = "", ""
    try:
        new = Pipeline(log=lambda m: None).llm.add_result(text, result)
    except (LLMError, AttributeError) as e:
        error = str(e)
    return TEMPLATES.TemplateResponse(request, "coach_bullet.html", _ctx(
        request, bullet_id=bullet_id, old=text, new=new or text, result=result, error=error))


@router.post("/coach/bullet/skip")
def bullet_skip(bullet_id: str = Form(...)):
    coach.set_gap(f"bullet:{bullet_id}", "not_me")
    return _back("Okay, that bullet stays as it is.", "#results")


@router.post("/coach/bullet/save")
def bullet_save(bullet_id: str = Form(...), text: str = Form(...), result: str = Form("")):
    try:
        coach.set_bullet(bullet_id, text.strip(), f"Coach: added a result to {bullet_id}")
    except ValueError as e:
        return _back(str(e), "#results")
    coach.set_gap(f"bullet:{bullet_id}", "filled", result, text.strip())
    return _back("Saved. Use “Update open drafts” to put it into the applications you haven't sent.", "#results")


@router.post("/coach/topics")
def label_topics():
    llm = Pipeline(log=lambda m: None).llm
    started = coach.run_in_background("topics", lambda: f"Grouped {coach.label_missing_topics(llm)} requirements into topics.")
    return _back("Grouping requirements into topics (a few cents)…" if started else "Something else is running; try again soon.")


@router.post("/coach/drafts")
def update_drafts():
    started = coach.run_in_background("drafts", coach.refresh_drafts)
    return _back("Updating your open drafts (free, no Claude)…" if started else "Something else is running; try again soon.")


@router.get("/coach/status")
def coach_status():
    return dict(coach.status)


# ---------------------------------------------------------------- JSON for the MCP server

@router.get("/api/coach")
def api_coach():
    s = _state()
    p = s.pop("p")
    s["roles"] = [{"id": e.id, "where": f"{e.title} · {e.company}"} for e in p.experience] + \
                 [{"id": x.id, "where": f"Project · {x.name}"} for x in p.projects]
    return JSONResponse(s)


@router.get("/api/profile")
def api_profile():
    p = profile_store.load()
    return {"version": profile_store.current_version_id(), "bullets": p.all_bullets(),
            "summaries": [p.summary, *p.alternate_summaries], "facts": p.extra_facts,
            "skills": {g.name: g.items for g in p.skills}}


@router.post("/api/coach/gap")
async def api_gap(request: Request):
    body = await request.json()
    topic, status = str(body.get("topic", "")).strip(), str(body.get("status", "")).strip()
    if not topic or status not in ("filled", "not_me", "later"):
        raise HTTPException(400, "topic and a status of filled, not_me, or later are required")
    out = {"topic": topic, "status": status}
    if status == "filled":
        text = str(body.get("text", "")).strip()
        if not text:
            raise HTTPException(400, "filled needs the text to add")
        try:
            out["added_to"] = coach.add_to_profile(str(body.get("kind", "fact")), text, str(body.get("role_id", "")),
                                                   str(body.get("skill_group", "")), f"Coach (chat): added for '{topic}'")
        except ValueError as e:
            raise HTTPException(400, str(e))
        jobs = coach.jobs_for(topic)
        if body.get("rescore") and jobs:
            out["rescoring"] = coach.run_in_background("rescore", lambda: coach.rescore(jobs, f"Added: {text}")) and len(jobs)
    coach.set_gap(topic, status, str(body.get("answer", "")), str(body.get("text", "")))
    return out


@router.post("/api/coach/bullet")
async def api_bullet(request: Request):
    body = await request.json()
    bid, text = str(body.get("id", "")), str(body.get("text", "")).strip()
    if not text:
        raise HTTPException(400, "text is required")
    try:
        coach.set_bullet(bid, text, f"Coach (chat): edited {bid}")
    except ValueError as e:
        raise HTTPException(400, str(e))
    coach.set_gap(f"bullet:{bid}", "filled", str(body.get("answer", "")), text)
    return {"id": bid, "text": text}


@router.post("/api/coach/drafts")
def api_drafts():
    return {"started": coach.run_in_background("drafts", coach.refresh_drafts)}


@router.get("/api/coach/status")
def api_status():
    return dict(coach.status)
