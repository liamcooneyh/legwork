"""`autoapply mcp`: an MCP server, so you can work on your profile from a Claude chat.

It speaks MCP over stdin/stdout and talks to your dashboard (AUTOAPPLY_URL, with DASHBOARD_USER and
DASHBOARD_PASSWORD from .env), so everything it changes is versioned like an edit on the Profile page.
Add it to Claude Code with:  claude mcp add legwork -- /path/to/.venv/bin/autoapply mcp
"""

from __future__ import annotations

import json
import sys
from typing import Any, Callable

PROTOCOL = "2025-06-18"
INSTRUCTIONS = (
    "These tools edit the user's job-search profile, which every resume and application is built from. Work through "
    "gaps one at a time: show the gap and the jobs asking for it, ask what they actually did, then propose wording "
    "and save it only after they agree. Never invent experience, numbers, or results; if they haven't done it, mark "
    "it not_me. Bullets are plain and professional: what he did and, when there's a real one, the result, without "
    "exact counts nobody asked for. After several changes, offer update_drafts so unsent applications pick them up.")


def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


S = {"type": "string"}
TOOLS: list[dict[str, Any]] = [
    {"name": "get_coach", "description": "Coverage, the open gaps (most asked-for first, with example requirements and "
     "companies), bullets that have no result yet, what's been filled, and the role ids for adding bullets.",
     "inputSchema": _obj({}, [])},
    {"name": "get_profile", "description": "The profile as it is now: every bullet by id, the summaries, facts, and skills.",
     "inputSchema": _obj({}, [])},
    {"name": "fill_gap", "description": "Add what the user has done for a gap to their profile, as a resume bullet under "
     "a role, a skill, or a fact, and mark the gap filled. Only with wording the user agreed to.",
     "inputSchema": _obj({"topic": S, "text": S, "kind": {"type": "string", "enum": ["bullet", "skill", "fact"]},
                          "role_id": S, "skill_group": S, "answer": {**S, "description": "what the user said, in their words"},
                          "rescore": {"type": "boolean", "description": "re-score the jobs asking for it (about 1¢ each)"}},
                         ["topic", "text", "kind"])},
    {"name": "mark_gap", "description": "Mark a gap as something the user hasn't done (not_me) or wants to come back to (later).",
     "inputSchema": _obj({"topic": S, "status": {"type": "string", "enum": ["not_me", "later"]}}, ["topic", "status"])},
    {"name": "edit_bullet", "description": "Replace one resume bullet by its id (for example to add a result the user gave). "
     "Only with wording the user agreed to.",
     "inputSchema": _obj({"id": S, "text": S, "answer": S}, ["id", "text"])},
    {"name": "update_drafts", "description": "Put the current bullets and summaries into every unsent application. Free: no "
     "Claude calls. Runs in the background; check it with work_status.", "inputSchema": _obj({}, [])},
    {"name": "work_status", "description": "Progress of background work (re-scoring, updating drafts).", "inputSchema": _obj({}, [])},
]


def _calls(http) -> dict[str, Callable[[dict], Any]]:
    def get(path):
        r = http.get(path)
        r.raise_for_status()
        return r.json()

    def post(path, body=None):
        r = http.post(path, json=body or {})
        if r.status_code >= 400:
            raise ValueError(r.json().get("detail") if "json" in r.headers.get("content-type", "") else r.text[:300])
        return r.json()

    def coach(_):
        c = get("/api/coach")
        c["weak"] = c["weak"][:15]
        c["gaps"] = c["gaps"][:20]
        return c

    return {
        "get_coach": coach,
        "get_profile": lambda _: get("/api/profile"),
        "fill_gap": lambda a: post("/api/coach/gap", {**a, "status": "filled"}),
        "mark_gap": lambda a: post("/api/coach/gap", a),
        "edit_bullet": lambda a: post("/api/coach/bullet", a),
        "update_drafts": lambda _: post("/api/coach/drafts"),
        "work_status": lambda _: get("/api/coach/status"),
    }


def handle(msg: dict, calls: dict[str, Callable[[dict], Any]]) -> dict | None:
    """One JSON-RPC message in, its response out (None for notifications)."""
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:
        return None
    if method == "initialize":
        result = {"protocolVersion": (msg.get("params") or {}).get("protocolVersion") or PROTOCOL,
                  "capabilities": {"tools": {}}, "serverInfo": {"name": "legwork", "version": "1.0"},
                  "instructions": INSTRUCTIONS}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = msg.get("params") or {}
        fn = calls.get(params.get("name", ""))
        if fn is None:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"Unknown tool {params.get('name')}"}}
        try:
            out, error = fn(params.get("arguments") or {}), False
        except Exception as e:      # reported to the model as a tool error, not a crash
            out, error = f"{e.__class__.__name__}: {e}", True
        text = out if isinstance(out, str) else json.dumps(out, indent=1, default=str)
        result = {"content": [{"type": "text", "text": text}], "isError": error}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Unknown method {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def serve() -> None:
    from .helper import client

    calls = _calls(client())
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            reply = handle(json.loads(line), calls)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()
