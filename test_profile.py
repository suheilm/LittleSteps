import asyncio
from collections import Counter
import agent
import store as db


def test_checkpoint_profile(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "families.db")
    db.init()
    a, b = [x["id"] for x in db.sql("select id from profiles")]
    calls = Counter()
    actual = agent.ClientSession.call_tool

    async def count(client, name, *args, **kwargs):
        calls[name] += 1
        return await actual(client, name, *args, **kwargs)

    monkeypatch.setattr(agent.ClientSession, "call_tool", count)

    def ask(owner=a, session="first"):
        return asyncio.run(agent.run(owner, "meal plan", session=session))

    assert "MCP" in ask()[1][1]
    msg, trace = ask()
    assert "reused" in trace[1] and calls["get_child_profile"] == 1
    assert calls["find_meals"] == 2 and "restrictions" in trace[-1]
    assert "MCP" in ask(b)[1][1]
    p = db.account(a)
    p.pop("thread")
    p["allergies"] = "banana"
    db.save(a, p)
    msg, trace = ask()
    assert "MCP" in trace[1] and "Banana dosa" not in msg
    db.sql("UPDATE profiles SET thread=? WHERE id=?", db.uid(), a)
    assert "MCP" in ask()[1][1]
    assert "MCP" in ask(session="second")[1][1]
    monkeypatch.setattr(agent, "PROFILE_TTL_SECONDS", 0)
    assert "MCP" in ask(session="second")[1][1]
    assert calls["get_child_profile"] == 6


def test_change_before_save(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "families.db")
    db.init()
    owner = db.sql("SELECT id FROM profiles")[0]["id"]
    actual = agent.ClientSession.call_tool

    async def change(client, name, *args, **kwargs):
        if name == "find_meals":
            result = await actual(client, name, *args, **kwargs)
            db.sql(
                "UPDATE profiles SET body=json_set(body,'$.allergies','banana') WHERE id=?",
                owner,
            )
            return result
        return await actual(client, name, *args, **kwargs)

    monkeypatch.setattr(agent.ClientSession, "call_tool", change)
    _, trace = asyncio.run(agent.run(owner, "meal plan"))
    assert any("Replace Banana dosa" in item for item in trace)
    assert not any(e["kind"] == "meal" for e in db.history(owner))
