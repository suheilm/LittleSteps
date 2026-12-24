"""Parsing and scheduling shared by chat and the MCP plan validator."""

import re


def format_days(text):
    return re.sub(r"\n+(?=\*\*Day \d+\*\*)", "\n\n", text)


def duration(q):
    q = q.lower()
    if re.search(r"half (?:an? )?hour|half-hour", q):
        return 30
    hours = re.search(r"\b(\d+|an?|one|two)[ -]?(?:hours?|hrs?)\b", q)
    mins = re.search(r"\b(\d+)[ -]?(?:minutes?|mins?)\b", q)
    if not hours and not mins:
        return None
    h = hours[1] if hours else "0"
    return 60 * (int(h) if h.isdigit() else 2 if h == "two" else 1) + (
        int(mins[1]) if mins else 0
    )


def alternate(q):
    return bool(
        re.search(
            r"\b(another|different|other|else|instead|alternative\w*|already|again|done this|more ideas|new idea)\b",
            q.lower(),
        )
    )


def activity_request(q, last):
    q = q.lower()
    if re.search("activit|play|game", q):
        return True
    return last == "activity" and (alternate(q) or duration(q) is not None)


def schedule(choices, target, previous, score):
    # Prefer unseen activities. Use each once before cycling the limited catalogue.
    if not choices or not 1 <= target <= 120:
        return []
    pool = sorted(choices, key=lambda a: (f"**{a[2]}**" in previous, -score(a[2])))
    if len(pool) > 1 and all(f"**{a[2]}**" in previous for a in pool):
        pool.sort(key=lambda a: previous.find(f"**{a[2]}**"), reverse=True)
    result = []
    left = target
    while left:
        if not pool:
            pool = choices.copy()
        index = next((i for i, a in enumerate(pool) if a[1] <= left), 0)
        item = pool.pop(index)
        result.append(item[2])
        left -= min(left, item[1])
    return result
