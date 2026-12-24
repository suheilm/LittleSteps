import asyncio
import pytest
import allergies
import agent
import store as db


@pytest.mark.parametrize(
    "q",
    [
        "My son is not allergic to banana",
        "I am allergic to banana",
        "Is my son allergic to banana?",
        "My daughter might be allergic to milk",
        "My son is allergic to banana and something else",
        "What if my son is allergic to banana?",
        "My child is allergic to banana?",
    ],
)
def test_no_guessing(q):
    assert not allergies.disclosure(q)


def test_replan(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "families.db")
    db.init()
    a, b = [x["id"] for x in db.sql("select id from profiles order by rowid")]

    def ask(q):
        return asyncio.run(agent.run(a, q))

    assert "Banana dosa" in ask("three day meal plan")[0]
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")

    async def forbidden(*a, **kw):
        pytest.fail("Unexpected network call")

    from langchain_openai import ChatOpenAI

    monkeypatch.setattr(ChatOpenAI, "ainvoke", forbidden)
    q = "My son is allergic to banana. Can you give something else?"
    msg, trace = ask(q)
    assert "Day 3" in msg and "banana" not in msg.split("**Day 1**")[1].lower(), (
        msg,
        trace,
    )
    assert (
        "record_allergies" in trace[1]
        and "find_meals" in trace[2]
        and "save_plan" in trace[3]
    )
    assert db.account(a)["allergies"] == "egg, banana"
    ask(q)
    assert db.account(a)["allergies"] == "egg, banana"
    assert db.account(b)["allergies"] == "none"
    assert "Paused" in ask("My child is allergic to milk and has a rash")[0]
    assert db.account(a)["allergies"] == "egg, banana"
