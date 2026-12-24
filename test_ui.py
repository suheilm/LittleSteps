from streamlit.testing.v1 import AppTest

import store as db


def test_ui(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "families.db")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    app = AppTest.from_file(str(db.ROOT / "app.py"), default_timeout=25).run()

    def brand_visible():
        assert any(
            "<h1>Little<span>Steps</span></h1>" in e.proto.body for e in app.get("html")
        )

    brand_visible()

    def click(label):
        next(b for b in app.button if b.label == label).click().run()
        assert not app.exception and not app.error

    assert not any("Aisha" in m.value for m in app.subheader)
    click("＋ Create profile")
    brand_visible()
    for i, text in [(0, "Sam"), (1, "Ali"), (3, "none")]:
        app.text_input[i].set_value(text)
    click("Save profile")
    code = app.code[0].value
    click("I’ve saved my code")
    click("Plan meals for three days")
    assert any("Day 3" in m.value for m in app.markdown), [
        m.value for m in app.markdown
    ]
    for view in ("Plans", "Milestones", "Memory", "Profile", "Chat"):
        app.radio[0].set_value(view).run()
        assert not app.exception
        brand_visible()
    app.chat_input[0].set_value("Find me chicken based meals").run()
    click("No thanks")
    assert not db.sql("select * from cases")
    app.chat_input[0].set_value("Find me chicken based meals").run()
    click("Ask a specialist")
    assert (
        db.sql("select question from cases")[0]["question"]
        == "Find me chicken based meals"
    )
    assert not any(b.label == "Specialist portal" for b in app.button)
    click("Sign out")

    def login(secret):
        app.text_input[0].set_value(secret)
        click("Sign in")

    login(code)
    assert not app.chat_input[0].disabled
    assert not app.chat_message
    assert any("1 pending" in e.label for e in app.expander)
    click("Plan meals for three days")
    app.chat_input[0].set_value(
        "My son is allergic to banana. Can you give something else?"
    ).run()
    assert (
        "Day 3" in app.markdown[-1].value
        and "Banana dosa" not in app.markdown[-1].value
    )
    assert db.account(db.sign_in(code))["allergies"] == "banana"
    click("Sign out")
    codes = (tmp_path / "demo-access.txt").read_text().splitlines()
    login(codes[0].split()[-1])
    assert not app.chat_input[0].disabled
    assert not app.text_area
    click("Sign out")
    login(codes[-1].split()[-1])
    brand_visible()
    app.text_area[0].set_value("Hello").run()
    click("Respond and resume")
    assert db.sql("select answer from cases")[0]["answer"] == "Hello"
    click("Sign out")
    login(code)
    assert not app.chat_message
    assert any(t.value == "Hello" for t in app.text)
