import asyncio
import json
from datetime import date, timedelta

import streamlit as st
import presentation as ui

import store as db
import catalogue as cat
from provider import configured, check_connection
from agent import run
from planning import format_days

st.set_page_config(page_title="LittleSteps", page_icon="🌱", layout="centered")
db.init()
db.bootstrap_access()
state = st.session_state


def go(owner=None, page="Home"):
    state.owner = owner
    state.page = page
    st.rerun()


def form(owner=None):
    p = db.account(owner) if owner else {}
    with st.form("profile" + str(owner)):
        a, b = st.columns(2)
        parent = a.text_input("Parent name", p.get("parent", ""))
        child = b.text_input("Child name", p.get("child", ""))
        dob = a.date_input(
            "Date of birth",
            date.fromisoformat(p["dob"]) if p else date.today() - timedelta(days=900),
            min_value=date.today() - timedelta(days=2200),
            max_value=date.today(),
        )
        language = b.text_input("Language", p.get("language", "English"))
        allergies = st.text_input(
            "Known allergies",
            p.get("allergies", ""),
            placeholder="egg, peanut · enter none if confirmed",
        )
        diet = st.selectbox(
            "Diet",
            ["none", "vegetarian", "vegan", "halal"],
            index=["none", "vegetarian", "vegan", "halal"].index(p.get("diet", "none")),
        )
        if not owner:
            interests = st.text_input("Interests or family preferences (optional)")
        if st.form_submit_button("Save profile", type="primary"):
            if not all(x.strip() for x in (parent, child, allergies)):
                st.error("Enter both names and allergy information.")
            else:
                key = owner or db.uid()
                try:
                    code = db.save(
                        key,
                        {
                            "parent": parent.strip(),
                            "child": child.strip(),
                            "dob": dob.isoformat(),
                            "language": language,
                            "allergies": allergies.strip(),
                            "diet": diet,
                        },
                        register=not owner,
                    )
                    if code:
                        state.new_code = code
                    if not owner and interests:
                        db.remember(key, "interests", interests)
                    state.signed_in = key
                    go(key, "Chat")
                except ValueError as e:
                    st.error(str(e))


def execute(owner, **kwargs):
    try:
        with st.spinner("Working on your request…"):
            if "login_session" not in state:
                state.login_session = db.uid()
            asyncio.run(
                run(
                    owner,
                    session=state.login_session,
                    conversation=state.get("conversation"),
                    **kwargs,
                )
            )
    except Exception as exc:
        st.error(
            f"Could not complete the turn ({type(exc).__name__}). Check history and the review queue before retrying."
        )
        return
    st.rerun()


page = state.get("page", "Home")
owner = state.get("owner")
welcome = not state.get("signed_in") and page != "Create"
ui.brand(welcome)
disclaimer = "Demo for fictional families only · No medical or emergency services"


def sign_out(label="Sign out"):
    if st.button(
        label,
        icon=":material/logout:" if label == "Sign out" else ":material/arrow_back:",
        type="tertiary",
    ):
        state.clear()
        go()


if welcome:
    with st.container(horizontal_alignment="center"):
        with st.container(key="entry", width=460):
            ui.heading(
                "Welcome back", "Sign in to start a new conversation.", center=True
            )
            with st.form("login", clear_on_submit=True, border=False):
                code = st.text_input(
                    "Access code",
                    type="password",
                    placeholder="Enter your private code",
                )
                if st.form_submit_button("Sign in", type="primary", width="stretch"):
                    identity = db.sign_in(code)
                    if identity:
                        state.signed_in = identity
                        go(identity, "Portal" if identity == "specialist" else "Chat")
                    st.error("We couldn’t find that code. Check it and try again.")
            if st.button("＋ Create profile", width="stretch"):
                go(page="Create")
            ui.note("Specialists can use their review code here.")
        ui.note(disclaimer)
    st.stop()
if page == "Create":
    sign_out("Back to sign in")
    ui.heading(
        "Tell us about your family",
        "Use a fictional profile for a child aged 1 to 5. You can change these details later.",
    )
    form()
    ui.note(disclaimer)
    st.stop()
if state.get("signed_in") == "specialist":
    with st.sidebar:
        ui.heading("Review portal", label="LittleSteps")
        sign_out()
        st.caption(disclaimer)
    ui.heading(
        "Family requests",
        "Your reply will appear in the family’s original conversation.",
        label="Simulated specialist review",
    )
    cases = db.sql("SELECT * FROM cases ORDER BY rowid DESC")
    if not cases:
        st.info("No cases yet.")
    for c in cases:
        p = db.account(c["owner"])
        with st.expander(
            ("Resolved" if c["answer"] else "Pending")
            + " · "
            + p["child"]
            + " · "
            + ui.stamp(c["stamp"]),
            expanded=not c["answer"],
        ):
            st.write(f"{db.age(p['dob'])} months · {c['reason']}")
            st.markdown("**Parent’s question**")
            st.text(c["question"])
            st.caption("Recent family history")
            for item in db.history(c["owner"])[:3]:
                st.text(item["kind"] + " · " + item["body"])
            if c["answer"]:
                st.text(c["answer"])
            else:
                reply = st.text_area("Response", key=c["id"])
                if st.button(
                    "Respond and resume",
                    key="reply" + c["id"],
                    disabled=not reply.strip(),
                ):
                    execute(c["owner"], case=c["id"], answer=reply)
    st.stop()
if not owner or state.get("signed_in") != owner:
    state.clear()
    go()
if state.get("new_code"):
    st.info(
        "Save this private family code before signing out. You’ll need it to sign in again."
    )
    st.code(state.new_code, language=None)
    if st.button("I’ve saved my code"):
        del state.new_code
        st.rerun()
p = db.account(owner)
if "conversation" not in state:
    state.conversation = db.new_conversation(owner)
thread = state.conversation
pending = db.sql(
    "SELECT id FROM cases WHERE owner=? AND thread=? AND answer IS NULL", owner, thread
)
reviews = db.sql(
    "SELECT question,answer,stamp FROM cases WHERE owner=? ORDER BY rowid DESC", owner
)
with st.sidebar:
    ui.family(p["child"], p["parent"], db.age(p["dob"]))
    view = st.radio(
        "Family space",
        ["Chat", "Plans", "Milestones", "Memory", "Profile"],
        key="nav" + owner,
        label_visibility="collapsed",
    )
    st.divider()
    if view == "Chat" and st.button(
        "New conversation",
        icon=":material/add_comment:",
        width="stretch",
    ):
        state.conversation = db.new_conversation(owner)
        st.rerun()
    if reviews:
        waiting = sum(r["answer"] is None for r in reviews)
        with st.expander(f"Specialist requests · {waiting} pending"):
            for review in reviews:
                st.caption(ui.stamp(review["stamp"]))
                st.text(review["question"])
                st.text(review["answer"] or "Waiting for review")
    with st.expander("Demo settings", icon=":material/tune:"):
        provider = configured()
        st.caption(
            f"{provider.name} configured · {provider.model}"
            if provider
            else "Offline demo · limited English rules"
        )
        if provider and st.button(
            "Check connection",
            help="Uses credits for a synthetic tool call and embedding. No family details are sent.",
        ):
            with st.spinner("Testing chat and Mem0…"):
                problem = check_connection(provider)
            if problem:
                st.error(problem)
            else:
                st.success("Tool calling and Mem0 embeddings passed.")
        inject = st.toggle(
            "Test plan recovery", help="Reject the first plan draft for this turn."
        )

    sign_out()
    st.caption(disclaimer)

if view == "Profile":
    ui.heading(
        "Your family profile", "Keep your child’s details and dietary needs up to date."
    )
    form(owner)
elif view == "Memory":
    ui.heading(
        "What we remember",
        f"Keep the things that work for {p['child']} and change the ones that don’t.",
    )
    st.caption(
        "Edits change active preferences. History and past chat messages are separate."
    )
    for topic, fact in db.facts(owner).items():
        with st.form(owner + topic):
            value = st.text_input(topic.title(), fact)
            a, b = st.columns(2)
            update = a.form_submit_button("Update")
            remove = b.form_submit_button("Forget")
            if update or remove:
                db.remember(owner, topic, "" if remove else value)
                st.rerun()
    with st.form("new" + owner):
        topic = st.text_input("New topic")
        value = st.text_input("Preference")
        if st.form_submit_button("Remember") and topic.strip() and value.strip():
            db.remember(owner, topic, value)
            st.rerun()
    ui.heading("What worked", "Tell us in chat how a meal or activity went.")
    for r in db.history(owner):
        if r["kind"] == "feedback":
            with st.container(key="record_" + r["id"]):
                ui.record(r["kind"], r["stamp"])
                st.text(r["body"])
elif view in ["Plans", "Milestones"]:
    if view == "Milestones":
        ui.heading(
            "Little milestones",
            f"What has {p['child']} tried lately? Save a moment you want to remember.",
        )
        with st.container(key="checkpoints"):
            refs = json.loads((db.ROOT / "data/milestones.json").read_text())
            for k, v in refs.items():
                if int(k) <= db.age(p["dob"]):
                    ui.checkpoint(k, v)
            st.caption(
                "Selected [CDC examples](https://www.cdc.gov/act-early/milestones/) for conversation only. Discuss concerns with a clinician."
            )
        with st.form("log" + owner, clear_on_submit=True):
            note = st.text_input("What did you notice?")
            if st.form_submit_button("Log observation") and note.strip():
                db.event(owner, "milestone", note)
                st.rerun()
        kinds = ["milestone"]
    else:
        ui.heading(
            "Your saved plans",
            f"Meals and play ideas for {p['child']}, ready when you need them.",
        )
        st.caption(
            "Past plans reflect the restrictions at the time they were saved. Recheck ingredients after any allergy changes."
        )
        kinds = ["meal", "activity"]
    rows = [r for r in db.history(owner) if r["kind"] in kinds]
    if not rows:
        st.info(
            "Your first observation will appear here."
            if view == "Milestones"
            else "Ask for a meal or activity plan in Chat. Saved plans will appear here."
        )
    for r in rows:
        with st.container(key="record_" + r["id"]):
            ui.record(r["kind"], r["stamp"])
            st.markdown(format_days(r["body"]))
else:
    messages = db.sql("SELECT * FROM chat WHERE thread=? ORDER BY rowid", thread)
    question = None
    if not messages:
        ui.heading(
            f"Hello, {p['parent']}",
            f"What would make today a little easier for you and {p['child']}?",
            center=True,
        )
        with st.container(key="starters"):
            for prompt, icon in [
                ("Plan meals for three days", "restaurant"),
                ("Suggest a 10 minute activity", "toys"),
                ("Show a milestone example", "footprint"),
            ]:
                if st.button(prompt, icon=f":material/{icon}:", width="stretch"):
                    question = prompt
    else:
        ui.heading(f"Welcome back, {p['parent']}", label="Family chat")
    for row in messages:
        with st.chat_message(
            row["role"],
            avatar=":material/person:" if row["role"] == "user" else ":material/eco:",
        ):
            st.markdown(format_days(row["body"]))
            if row["trace"] != "[]":
                with st.expander("Agent activity", icon=":material/account_tree:"):
                    for i, t in enumerate(json.loads(row["trace"]), 1):
                        st.text(f"{i}. {t}")
    if messages and not pending and cat.OFFER in json.loads(messages[-1]["trace"]):
        yes, no = st.columns(2)
        if yes.button(cat.ACCEPT, type="primary"):
            question = cat.ACCEPT
        if no.button(cat.DECLINE):
            question = cat.DECLINE
    if pending:
        st.info(
            "Waiting for simulated review. Refresh after a reply. For emergencies, call local emergency services immediately."
        )
    typed = st.chat_input(
        "Ask about meals, activities or milestones…", disabled=bool(pending)
    )
    if (typed or question) and not pending:
        execute(owner, question=typed or question, inject=inject)
