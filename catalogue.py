"""Meal catalogue misses are a choice, never a pending review by default."""

import re

OFFER = "Meal catalogue · review offered"
ACCEPT = "Ask a specialist"
DECLINE = "No thanks"
PROMPT = "Would you like me to send this request to the demo specialist?"
YES = re.compile(
    r"(?:yes(?: please)?|please do|sure|ok(?:ay)?|go ahead|ask a specialist|escalate(?: it)?)(?: please)?",
    re.I,
)
NO = re.compile(
    r"(?:no(?: thanks| thank you)?|nope|cancel|skip|not now|don['’]?t escalate|no specialist)",
    re.I,
)


def reply(text):
    return re.sub(r"[,!.?]+", "", text.strip()).strip()


def meal_request(q):
    return bool(
        re.search(
            r"\b(?:meals?|recipes?|breakfast|lunch|dinner|snacks?|chicken|cook|dishes|food)\b",
            q,
            re.I,
        )
    )


def requested(q):
    """Narrow offline parsing. Avoid treating exclusions as required ingredients."""
    q = q.lower().strip(" .!?")
    if re.search(
        r"\b(no|not|avoid|without|exclude|except|instead|anything but|don't|dislikes?|or)\b|[- ]free\b",
        q,
    ):
        return ""
    if re.search(r"\b(?:likes?|loves?|hated|enjoyed|refused|remember|loved)\b", q):
        return ""
    match = re.search(
        r"\b(chicken|beef|lamb|salmon|fish|turkey|tofu|shrimp|prawn|pizza|biryani)\b", q
    )
    if match:
        return match[1]
    match = re.search(
        r"(?:recipes? (?:for|with)|(?:meals?|dishes) (?:with|using)|how (?:do i|to) (?:make|cook)) (.+)$",
        q,
    )
    if not match:
        match = re.search(r"\b([a-z]+)[ -]based (?:meals?|recipes?)", q)
    if not match:
        return ""
    return re.split(r"\s+(?:for|please|in|that|using)\b", match[1])[0].strip()


def matches(term, meals):
    words = set(re.findall(r"[a-z]+", term)) - {
        "a",
        "an",
        "the",
        "and",
        "some",
        "easy",
        "simple",
        "quick",
        "baby",
        "homemade",
    }
    return [
        m
        for group in meals.values()
        for m in group
        if words <= set(re.findall(r"[a-z]+", f"{m[0]} {m[1]}".lower()))
    ]
