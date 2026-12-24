import json
import os
import re

from mcp.server.fastmcp import FastMCP

import store as db
import allergies
import sqlite3
from provider import configured
from planning import format_days

server = FastMCP("LittleSteps")
owner = os.environ["STEPS_OWNER"]
turn = os.environ["STEPS_TURN"]


def read(name):
    return json.loads((db.ROOT / "data" / f"{name}.json").read_text())


meals = read("meals")
activities = read("activities")


@server.tool()
def get_child_profile() -> dict:
    """Return the current family's confirmed details and age."""
    profile = db.account(owner)
    return {k: v for k, v in profile.items() if k not in ("thread", "dob")} | {
        "months": db.age(profile["dob"])
    }


@server.tool()
def get_history() -> dict:
    """Recent feedback, observations and saved plans."""
    events = db.history(owner)
    plans = [
        {"kind": e["kind"], "body": e["body"]}
        for e in events
        if e["kind"] in ("meal", "activity")
    ]
    return {
        "recent": [{k: r[k] for k in ("kind", "body", "stamp")} for r in events[:12]],
        "plans": plans[:3],
    }


@server.tool()
def search_memories(query: str) -> dict:
    """Rank current preferences for this request, falling back to local records."""
    current = db.facts(owner)
    result = {"facts": current, "source": "SQLite"}
    provider = configured()
    if not provider or not current:
        return result
    try:
        folder = db.HOME / owner
        folder.mkdir(exist_ok=True)
        os.environ.update(MEM0_DIR=str(folder), MEM0_TELEMETRY="False")
        # Mem0 2.x also consults process variables when building its LLM client.
        if provider.name == "OpenRouter":
            os.environ.update(
                OPENROUTER_API_KEY=provider.key, OPENROUTER_API_BASE=provider.url
            )
        from mem0 import Memory

        m = Memory.from_config(
            {
                **provider.memory(),
                "history_db_path": str(folder / "history.db"),
                "vector_store": {
                    "provider": "qdrant",
                    "config": {"path": str(folder / "vectors"), "on_disk": True},
                },
            }
        )
        wanted = {f"{k}: {v}" for k, v in current.items()}
        existing = m.get_all(filters={"user_id": owner})["results"]
        for item in existing:
            if item["memory"] not in wanted:
                m.delete(item["id"])
        for fact in wanted - {i["memory"] for i in existing}:
            m.add(fact, user_id=owner, infer=False)
        result["ranked"] = [
            r["memory"]
            for r in m.search(query, filters={"user_id": owner}, top_k=5)["results"]
            if r["memory"] in wanted
        ]
        result["source"] = "Mem0"
    except Exception as e:
        result["fallback"] = type(e).__name__
    return result


@server.tool()
def save_memory(topic: str, fact: str) -> dict:
    """Save an explicitly stated preference. Reuse the topic to correct it. Never store medical details."""
    db.remember(owner, topic, fact)
    return {"saved": topic, "fact": fact}


@server.tool()
def record_feedback(observation: str) -> dict:
    """Record reported feedback about a meal or activity."""
    db.event(owner, "feedback", observation, turn + "feedback")
    return {"feedback": observation}


@server.tool()
def get_milestones() -> dict:
    """One illustrative CDC reference for the latest completed age checkpoint."""
    refs = read("milestones")
    months = db.child_age(owner)
    checkpoint = max(int(k) for k in refs if int(k) <= months)
    return {"months": checkpoint, "example": refs[str(checkpoint)]}


@server.tool()
def log_milestone(observation: str) -> dict:
    """Log an explicit parent observation, without assessing development."""
    db.event(owner, "milestone", observation, turn + "milestone")
    return {"recorded": observation}


def restrictions():
    # Always re-read confirmed constraints, including during save_plan validation.
    profile = db.sql(
        """
        SELECT json_extract(body,'$.allergies') AS allergies,
               json_extract(body,'$.diet') AS diet
        FROM profiles WHERE id=?
    """,
        owner,
    )[0]
    banned = allergies.foods(profile["allergies"])
    diet = profile["diet"].lower().strip()
    if banned is None or diet not in ("none", "vegetarian", "halal", "vegan"):
        return None
    if diet == "vegan":
        banned.update(["egg", "milk"])
    if "wheat" in banned:
        banned.add("oats")
    return banned


@server.tool()
def record_allergies() -> dict:
    """Merge explicit parent-reported allergens from the current request only."""
    with sqlite3.connect(db.DB, timeout=10) as conn:
        conn.execute("BEGIN IMMEDIATE")
        profile = json.loads(
            conn.execute("SELECT body FROM profiles WHERE id=?", (owner,)).fetchone()[0]
        )
        added = allergies.disclosure(
            os.environ.get("STEPS_DISCLOSURE", ""), profile["child"]
        )
        if not added:
            return {"error": "I couldn't confirm the food. No allergy was changed."}
        old = profile["allergies"].strip()
        existing = allergies.foods(old)
        if existing is None:
            return {
                "error": "I couldn't verify the existing allergy list. Please check Profile before planning."
            }
        if added - existing:
            value = ", ".join(([old] if existing else []) + sorted(added - existing))
            conn.execute(
                "UPDATE profiles SET body=json_set(body,'$.allergies',?) WHERE id=?",
                (value, owner),
            )
        previous = conn.execute(
            "SELECT body FROM events WHERE owner=? AND kind='meal' ORDER BY rowid DESC LIMIT 1",
            (owner,),
        ).fetchone()
        return {"confirmed": sorted(added), "previous": previous[0] if previous else ""}


@server.tool()
def find_meals() -> dict:
    """Return eligible meal names, ingredients and minutes by slot."""
    banned = restrictions()
    if banned is None:
        return {
            "error": "Confirm allergies and diet in Profile. Use none if confirmed absent. Unrecognized restrictions need review."
        }
    return {
        slot: [m for m in group if not banned.intersection(m[1].split())]
        for slot, group in meals.items()
    }


@server.tool()
def find_activities(max_minutes: int = 30) -> dict:
    """Indoor activities up to a time limit. Each has minimum age, minutes, title and steps."""
    months = db.child_age(owner)
    return {
        "choices": [a for a in activities if a[0] <= months and a[1] <= max_minutes]
    }


@server.tool()
def save_plan(kind: str, titles: list[str], total_minutes: int | None = None) -> dict:
    """Validate then save. kind meal needs 1-3 complete days in breakfast/lunch/dinner order. activity takes an ordered schedule of titles and optional total_minutes (1-120). Use exact catalogue names."""
    lines = []
    if kind == "meal" and len(titles) in (3, 6, 9):
        options = find_meals()
        if "error" in options:
            return options
        for i, title in enumerate(titles):
            slot = list(meals)[i % 3]
            match = next((x for x in options[slot] if x[0] == title), None)
            if not match:
                return {"error": f"Replace {title} with an eligible {slot}"}
            if i % 3 == 0:
                lines.append(f"**Day {i // 3 + 1}**")
            lines.append(f"- {slot.title()} · {title} ({match[2]} min) — {match[1]}")
        lines.append(
            "\nIdeas only. Check labels and cross-contact, adapt texture and supervise seated eating."
        )
    elif kind == "activity" and 1 <= len(titles) <= 24:
        if total_minutes is not None and not 1 <= total_minutes <= 120:
            return {"error": "Choose a duration between 1 and 120 minutes"}
        available = {a[2]: a for a in find_activities()["choices"]}
        clock = 0
        if total_minutes:
            lines.append(f"**{total_minutes} minute plan**\n")
        for title in titles:
            match = available.get(title)
            if not match:
                return {"error": "Choose an eligible activity"}
            length = min(match[1], total_minutes - clock) if total_minutes else match[1]
            if length <= 0:
                return {"error": "Remove extra activities"}
            slot = f"{clock}–{clock + length} min · " if total_minutes else ""
            lines.append(f"{slot}**{title}** · {length} min  \n{match[3]}\n")
            clock += length
        if total_minutes and clock != total_minutes:
            return {"error": f"Add {total_minutes - clock} more minutes"}
        lines.append(
            "Stay with your child and use a clear space. Pause or finish early as needed."
        )
    else:
        return {"error": "Invalid plan size or type"}
    body = format_days("\n".join(lines))
    db.event(owner, kind, body, turn + kind)
    return {"plan": body}


@server.tool()
def create_specialist_case(question: str, reason: str) -> dict:
    """Queue a question for human review."""
    db.sql(
        "INSERT OR IGNORE INTO cases(id,owner,thread,question,reason) VALUES(?,?,?,?,?)",
        turn,
        owner,
        os.environ.get("STEPS_THREAD") or db.thread_metadata(owner)["thread"],
        question,
        reason,
    )
    return {"case": turn}


if __name__ == "__main__":
    server.run()
