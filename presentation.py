"""Shared visuals for the Streamlit family and reviewer views."""

from base64 import b64encode
from datetime import datetime, timezone
from html import escape
from pathlib import Path
import streamlit as st

ROOT = Path(__file__).resolve().parent


def brand(welcome=False):
    st.html(ROOT / "theme.css")
    art = b64encode((ROOT / "family.svg").read_bytes()).decode("ascii")
    tagline = (
        "<p>Meals, play and little milestones, at your family’s pace.</p>"
        if welcome
        else ""
    )
    st.html(f"""<div class="ls-brand {"ls-welcome" if welcome else ""}">
       <img alt="" src="data:image/svg+xml;base64,{art}">
       <h1>Little<span>Steps</span></h1>{tagline}</div>""")


def heading(title, subtitle="", *, label="", center=False):
    kicker = f'<div class="ls-eyebrow">{escape(label)}</div>' if label else ""
    sub = f"<p>{escape(subtitle)}</p>" if subtitle else ""
    st.html(
        f'<div class="ls-heading {"ls-center" if center else ""}">{kicker}<h2>{escape(title)}</h2>{sub}</div>'
    )


def family(child, parent, months):
    st.html(f"""<div class="ls-family"><div class="ls-eyebrow">Our family space</div>
    <h2>{escape(child)}</h2><p>{months} months · with {escape(parent)}</p></div>""")


def note(text):
    st.html(f'<div class="ls-note">{escape(text)}</div>')


def stamp(value):
    local = datetime.fromisoformat(value).replace(tzinfo=timezone.utc).astimezone()
    return local.strftime("%d %b %Y · %I:%M %p")


def checkpoint(month, example):
    st.html(
        f'<div class="ls-step"><b>{int(month)} months</b><span>{escape(example)}</span></div>'
    )


def record(kind, value):
    name = {
        "meal": "Meal plan",
        "activity": "Play plan",
        "milestone": "Family observation",
        "feedback": "Feedback",
    }[kind]
    st.html(f'<div class="ls-time">{name} &nbsp; · &nbsp; {stamp(value)}</div>')
