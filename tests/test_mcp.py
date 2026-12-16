"""The MCP server, talking to the real dashboard routes through a test client."""

import json

import pytest

from fastapi.testclient import TestClient

from autoapply import db, mcp_server, profile_store
from autoapply.web.app import app


def call(calls, name, args=None, mid=1):
    out = mcp_server.handle({"jsonrpc": "2.0", "id": mid, "method": "tools/call",
                             "params": {"name": name, "arguments": args or {}}}, calls)
    return out["result"]



@pytest.fixture(autouse=True)
def own_database(tmp_path, monkeypatch):
    """These tests change the profile, so they get a database of their own."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

def test_handshake_and_tool_list():
    init = mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, {})
    assert init["result"]["capabilities"] == {"tools": {}} and "Never invent" in init["result"]["instructions"]
    assert mcp_server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, {}) is None
    names = {t["name"] for t in mcp_server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, {})["result"]["tools"]}
    assert {"get_coach", "fill_gap", "edit_bullet", "update_drafts"} <= names


def test_tools_change_the_profile_through_the_dashboard(monkeypatch):
    monkeypatch.delenv("DASHBOARD_PASSWORD", raising=False)
    db.init()
    calls = mcp_server._calls(TestClient(app))
    profile = json.loads(call(calls, "get_profile")["content"][0]["text"])
    assert profile["bullets"]
    res = call(calls, "fill_gap", {"topic": "mcp test topic", "text": "Ran weekly vendor reviews.", "kind": "fact"})
    assert not res["isError"] and "Ran weekly vendor reviews." in profile_store.load().extra_facts
    bid = next(iter(profile["bullets"]))
    assert not call(calls, "edit_bullet", {"id": bid, "text": "Edited from chat."})["isError"]
    assert profile_store.load().all_bullets()[bid] == "Edited from chat."
    bad = call(calls, "edit_bullet", {"id": "nope.9", "text": "x"})
    assert bad["isError"] and "No bullet" in bad["content"][0]["text"]
    assert "unknown" in mcp_server.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                                           "params": {"name": "zzz"}}, calls)["error"]["message"].lower()
    coach = json.loads(call(calls, "get_coach")["content"][0]["text"])
    assert {"coverage", "gaps", "weak", "roles"} <= set(coach)
