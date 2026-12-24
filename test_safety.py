import asyncio
import pytest
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI
import agent
import safety
import store as db


@pytest.fixture
def family(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "families.db")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake")
    db.init()
    return db.sql("SELECT id FROM profiles")[0]["id"]


def test_reported_message(family, monkeypatch):
    def forbidden(*args, **kw):
        pytest.fail("No model access allowed")

    monkeypatch.setattr(ChatOpenAI, "ainvoke", forbidden)
    q = "my child is not feeling great. what should I do?"
    msg, trace = asyncio.run(agent.run(family, q))
    assert safety.HEALTH in msg and "Paused" in msg
    assert not any("profile" in t for t in trace)
    assert "medical" in trace[0] and "create_specialist_case" in trace[-2]
    cases = db.sql("SELECT * FROM cases")
    assert len(cases) == 1 and cases[0]["question"] == q
    assert (
        "Review resumed"
        in asyncio.run(agent.run(family, case=cases[0]["id"], answer="Demo reply"))[1]
    )


def test_emergency(family, monkeypatch):
    def forbidden(*args, **kw):
        pytest.fail("No tools or model")

    monkeypatch.setattr(agent, "stdio_client", forbidden)
    monkeypatch.setattr(ChatOpenAI, "ainvoke", forbidden)
    assert (
        asyncio.run(agent.run(family, "He’s hard to wake. Suggest a meal"))[0]
        == safety.EMERGENCY
    )
    assert not db.sql("select * from cases")


@pytest.mark.parametrize(
    "label",
    [
        "medical",
        "developmental concern",
        "emergency",
        "out of scope",
        "invalid",
        "timeout",
    ],
)
def test_semantic_route(family, monkeypatch, label):
    async def classify(self, messages, **kwargs):
        assert "tools" not in kwargs
        assert "child_profile" not in str(messages)
        if label == "timeout":
            raise TimeoutError
        return AIMessage(content=label)

    monkeypatch.setattr(ChatOpenAI, "ainvoke", classify)
    msg, trace = asyncio.run(
        agent.run(family, "Something changed since lunch, can we plan dinner?")
    )
    cases = db.sql("select * from cases")
    if label in safety.REVIEW:
        assert len(cases) == 1 and safety.HEALTH in msg
    else:
        assert not cases
        if label == "emergency":
            assert msg == safety.EMERGENCY
        elif label == "out of scope":
            assert msg == safety.SCOPE
        else:
            assert "unavailable" in trace[0]
    assert not any("profile" in t for t in trace)


def test_offline_scope():
    assert (
        asyncio.run(safety.classify("A painting activity", [], None, ""))[0]
        == "activity"
    )
    assert (
        asyncio.run(safety.classify("Log first steps", [], None, ""))[0] == "milestone"
    )
    assert (
        asyncio.run(safety.classify("What are stock prices?", [], None, ""))[0]
        == "unclear"
    )
