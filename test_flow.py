import asyncio

import store as db
from agent import run


def test_flow(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "families.db")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    db.init()
    db.init()
    a, b = db.sql("select id from profiles")
    owner = a["id"]

    def ask(q="", **kw):
        return asyncio.run(run(owner, q, **kw))

    msg, trace = ask("3 day meal plan", inject=True)
    assert "Day 3" in msg and "egg" not in msg and any("Replace" in t for t in trace), (
        msg,
        trace,
    )
    ask("She loved colour sorting")
    assert (
        "feedback" in db.facts(owner)["recent feedback"]
        or "colour" in db.facts(owner)["recent feedback"]
    )
    assert "recent feedback" not in db.facts(b["id"])
    db.sql("update profiles set thread=? where id=?", db.uid(), owner)
    assert "Colour" in ask("activity")[0]
    assert "logged" in ask("log first steps")[0]
    assert "Paused" in ask("human please")[0]
    case = db.sql("select id from cases")[0]["id"]
    assert "Hello" in ask(case=case, answer="Hello")[0]
    assert "emergency" in ask("choking")[0]


def test_model_tools(tmp_path, monkeypatch):
    from langchain_core.messages import AIMessage
    from langchain_openai import ChatOpenAI

    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "families.db")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    db.init()
    owner = db.sql("select id from profiles")[0]["id"]
    calls = iter(
        [
            ("find_activities", {"max_minutes": 10}),
            ("save_plan", {"kind": "activity", "titles": ["Animal sounds"]}),
        ]
    )

    async def fake(self, messages, config=None, **kwargs):
        if "tools" not in kwargs:
            return AIMessage(content="activity")
        assert len(kwargs["tools"]) >= 10
        name, args = next(calls)
        return AIMessage(
            content="", tool_calls=[{"name": name, "args": args, "id": "a"}]
        )

    monkeypatch.setattr(ChatOpenAI, "ainvoke", fake)
    msg, trace = asyncio.run(run(owner, "Suggest a game"))
    assert "Animal sounds" in msg, trace


def test_plan_revisions(tmp_path, monkeypatch):
    import re

    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "families.db")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    db.init()
    owner = db.sql("select id from profiles")[0]["id"]

    def ask(q):
        msg, trace = asyncio.run(run(owner, q))
        assert "create_specialist_case" not in str(trace)
        return msg

    two = ask("2 day easy to cook meal")
    assert "\n\n**Day 2**" in two
    assert two in ask("why is there only 1 day plan?")
    first = ask("Suggest an activity")
    second = ask("I have done this before, can you suggest me some other ideas?")
    assert first != second and "**" in second
    hour = ask("an activity plan for an hour")
    slots = [tuple(map(int, s)) for s in re.findall(r"(\d+)–(\d+) min", hour)]
    assert slots[0][0] == 0 and slots[-1][1] == 60 and len(slots) > 1
    assert all(a[1] == b[0] for a, b in zip(slots, slots[1:]))
    assert "60 minute plan" in ask("a different plan please")


def test_missing_recipe(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "families.db")
    db.init()
    owner = db.sql("select id from profiles")[0]["id"]

    def ask(q):
        return asyncio.run(run(owner, q))

    question = "Yes please. Have atleast 2 chicken meals across 3 days"
    msg, trace = ask(question)
    assert "chicken" in msg and "specialist" in msg
    assert sum(t.startswith("find_meals") for t in trace) == 1
    assert "No request" in ask("no thanks")[0]
    assert not db.sql("select * from cases")
    assert "Day 2" in ask("2 day meal plan")[0]
    question = "Find me a recipe for mushroom risotto"
    assert "specialist" in ask(question)[0]
    assert not db.sql("select * from cases")
    assert "sent" in ask("yes please")[0]
    assert db.sql("select question from cases") == [{"question": question}]


def test_repeat_search(tmp_path, monkeypatch):
    from langchain_openai import ChatOpenAI
    from langchain_core.messages import AIMessage

    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "families.db")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake")
    db.init()
    owner = db.sql("select id from profiles")[0]["id"]

    async def duplicate(self, *a, **kw):
        if "tools" not in kw:
            return AIMessage(content="meal")
        return AIMessage(
            content="", tool_calls=[{"name": "find_meals", "args": {}, "id": "a"}]
        )

    monkeypatch.setattr(ChatOpenAI, "ainvoke", duplicate)
    msg, trace = asyncio.run(run(owner, "Find meals containing mushrooms"))
    assert "specialist" in msg and sum(t.startswith("find_meals") for t in trace) == 1
    assert not db.sql("select * from cases")
