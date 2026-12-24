import hashlib, secrets
import json
import os
import sqlite3
import uuid
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parent

HOME = Path(os.getenv("STEPS_HOME", ROOT / "local")).resolve()
HOME.mkdir(parents=True, exist_ok=True)
DB = HOME / "families.db"


def uid():
    return uuid.uuid4().hex


def age(dob):
    d = date.fromisoformat(dob)
    t = date.today()
    return (t.year - d.year) * 12 + t.month - d.month - (t.day < d.day)


def sql(query, *args):
    with sqlite3.connect(DB, timeout=10) as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute(query, args)]


def init():
    with sqlite3.connect(DB) as c:
        c.executescript("""
  CREATE TABLE IF NOT EXISTS access(owner TEXT PRIMARY KEY,digest TEXT UNIQUE NOT NULL);
  CREATE TABLE IF NOT EXISTS conversations(thread TEXT PRIMARY KEY, owner TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS chat(thread TEXT,role TEXT,body TEXT,trace TEXT);
  CREATE TABLE IF NOT EXISTS profiles(id TEXT PRIMARY KEY, body TEXT, thread TEXT);
  CREATE TABLE IF NOT EXISTS profile_versions(owner TEXT PRIMARY KEY, revision INTEGER NOT NULL);
  CREATE TRIGGER IF NOT EXISTS invalidate_profile AFTER UPDATE OF body ON profiles
  BEGIN
    INSERT INTO profile_versions VALUES (NEW.id,1)
    ON CONFLICT(owner) DO UPDATE SET revision=revision+1;
  END;
  CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, owner TEXT, kind TEXT, body TEXT, stamp TEXT DEFAULT CURRENT_TIMESTAMP);
  CREATE TABLE IF NOT EXISTS memories(owner TEXT, topic TEXT, fact TEXT, PRIMARY KEY(owner,topic));
  CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, owner TEXT, thread TEXT, question TEXT, reason TEXT, answer TEXT, stamp TEXT DEFAULT CURRENT_TIMESTAMP);
  CREATE TABLE IF NOT EXISTS setup(version INTEGER PRIMARY KEY);
  """)
        if c.execute("INSERT OR IGNORE INTO setup VALUES(1)").rowcount:
            for parent, child, years, allergy, interest in [
                ("Maya", "Aisha", 2, "egg", "animals"),
                ("Omar", "Adam", 4, "none", "dinosaurs"),
            ]:
                owner = uid()
                body = {
                    "parent": parent,
                    "child": child,
                    "dob": f"{date.today().year - years}-01-01",
                    "allergies": allergy,
                    "diet": "halal",
                    "language": "English",
                }
                c.execute(
                    "INSERT INTO profiles VALUES(?,?,?)",
                    (owner, json.dumps(body), uid()),
                )
                c.execute(
                    "INSERT INTO memories VALUES(?,?,?)", (owner, "interest", interest)
                )
                c.execute(
                    "INSERT INTO events(id,owner,kind,body) VALUES(?,?,?,?)",
                    (uid(), owner, "feedback", f"Enjoyed a book about {interest}"),
                )


def thread_metadata(owner):
    """Check freshness without reading or decoding the profile body."""
    return sql(
        """
        SELECT p.thread, COALESCE(v.revision,0) AS revision
        FROM profiles p LEFT JOIN profile_versions v ON v.owner=p.id
        WHERE p.id=?
    """,
        owner,
    )[0]


def child_age(owner):
    return age(
        sql("SELECT json_extract(body,'$.dob') AS dob FROM profiles WHERE id=?", owner)[
            0
        ]["dob"]
    )


def account(owner):
    r = sql("SELECT * FROM profiles WHERE id=?", owner)[0]
    return dict(json.loads(r["body"]), thread=r["thread"])


def save(owner, body, *, register=False):
    if not 12 <= age(body["dob"]) < 72:
        raise ValueError("Choose an age from 1 to 5 years.")
    with sqlite3.connect(DB) as c:
        if register:
            code = secrets.token_urlsafe(18)
            c.execute(
                "INSERT INTO access VALUES(?,?)",
                (owner, hashlib.sha256(code.encode()).hexdigest()),
            )
            c.execute(
                "INSERT INTO profiles VALUES(?,?,?)", (owner, json.dumps(body), uid())
            )
            return code
        c.execute("UPDATE profiles SET body=? WHERE id=?", (json.dumps(body), owner))


def event(owner, kind, body, key=None):
    sql(
        "INSERT OR IGNORE INTO events(id,owner,kind,body) VALUES(?,?,?,?)",
        key or uid(),
        owner,
        kind,
        body,
    )


def history(owner):
    return sql("SELECT * FROM events WHERE owner=? ORDER BY rowid DESC", owner)


def facts(owner):
    return {
        r["topic"]: r["fact"]
        for r in sql("SELECT * FROM memories WHERE owner=?", owner)
    }


def remember(owner, topic, fact):
    if fact.strip():
        sql(
            "INSERT OR REPLACE INTO memories VALUES(?,?,?)",
            owner,
            topic.lower().strip(),
            fact.strip(),
        )
    else:
        sql("DELETE FROM memories WHERE owner=? AND topic=?", owner, topic)


def sign_in(code):
    rows = sql(
        "SELECT owner FROM access WHERE digest=?",
        hashlib.sha256(code.strip().encode()).hexdigest(),
    )
    return rows[0]["owner"] if rows else None


def bootstrap_access():
    """Local operator migration. Never expose existing codes through Streamlit."""
    with sqlite3.connect(DB) as c:
        c.execute("BEGIN IMMEDIATE")
        rows = c.execute(
            "SELECT id,body FROM profiles WHERE id NOT IN (SELECT owner FROM access)"
        ).fetchall()
        missing = [(owner, json.loads(body)["child"]) for owner, body in rows]
        if not c.execute("SELECT 1 FROM access WHERE owner='specialist'").fetchone():
            missing.append(("specialist", "Specialist"))
        if not missing:
            return
        path = HOME / "demo-access.txt"
        with os.fdopen(
            os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a"
        ) as f:
            for owner, label in missing:
                code = secrets.token_urlsafe(18)
                c.execute(
                    "INSERT INTO access VALUES(?,?)",
                    (owner, hashlib.sha256(code.encode()).hexdigest()),
                )
                f.write(f"{label}  {code}\n")


def new_conversation(owner):
    thread = uid()
    sql("INSERT INTO conversations(thread,owner) VALUES(?,?)", thread, owner)
    return thread
