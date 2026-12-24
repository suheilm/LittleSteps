"""Deterministic, add-only handling for explicit child food allergies."""

import json
import re
from pathlib import Path

MEALS = json.loads((Path(__file__).parent / "data/meals.json").read_text())
FOODS = {
    word
    for group in MEALS.values()
    for _, ingredients, _ in group
    for word in ingredients.split()
}
FOODS.update(
    {
        "peanut",
        "nut",
        "soy",
        "fish",
        "sesame",
        "shellfish",
        "almond",
        "cashew",
        "walnut",
        "chicken",
        "oat",
    }
)
ALIASES = {word + "s": word for word in FOODS if not word.endswith("s")}
ALIASES.update(
    {
        "oat": "oats",
        "dairy": "milk",
        "gluten": "wheat",
        "strawberries": "strawberry",
        "tomatoes": "tomato",
        "potatoes": "potato",
        "tree nuts": "nut",
        "sweet potato": "potato",
        "sweet potatoes": "potato",
    }
)
NONE = {
    "none",
    "no",
    "nil",
    "n/a",
    "none reported",
    "no allergies",
    "no known allergies",
    "no known food allergies",
}


def foods(text):
    text = text.lower().strip()
    if text in NONE:
        return set()
    items = set()
    for raw in re.split(r"\s*(?:,\s*(?:and\s+)?|\band\b|&|;)\s*", text):
        word = ALIASES.get(raw, raw)
        if word not in FOODS:
            return None
        items.add(word)
    return items


def disclosure(question, child=""):
    q = " ".join(question.lower().replace("’", "'").split())
    subject = r"(?:(?:my|our|the) (?:son|daughter|child|baby|toddler|kid|little one)|he|she|they)"
    if child and child.lower() not in {"i", "we", "you"}:
        subject = f"(?:{subject}|{re.escape(child.lower().strip())})"
    statement = re.split(
        r"[.!]+\s*|,?\s+(?=(?:so|please|can you|could you|give me|suggest|replace|update|change|make me|plan)\b)",
        q,
        1,
    )[0].strip(" ,")
    match = re.fullmatch(
        subject + r"(?: is| are|'s|'re) (?:also )?allergic to (.+)", statement
    )
    if not match:
        match = re.fullmatch(
            subject + r" (?:has|have) (?:an? |food )?allerg(?:y|ies) to (.+)", statement
        )
    if not match:
        match = re.fullmatch(
            subject + r" (?:has|have) (?:an? )?(.+?) allerg(?:y|ies)", statement
        )
    if not match or len(re.findall(r"allerg", q)) != 1:
        return None
    if re.search(
        r"\b(?:do not|don.t|never|maybe|possibly|might|unsure|think|not sure|hypothetical|kidding|mistake|ignore|actually not|no longer)\b",
        q,
    ):
        return None
    return foods(match[1])


def simple_request(question):
    """Skip remote classification only for an isolated statement or a plain plan revision."""
    parts = re.split(
        r"[.!]+\s*|,?\s+(?=(?:so|please|can you|could you|give me|suggest|replace|update|change|make me|plan)\b)",
        question.lower().strip(),
        1,
    )
    suffix = parts[1].strip(" .!?") if len(parts) > 1 else ""
    return not suffix or bool(
        re.fullmatch(
            r"(?:(?:so|please|can you|could you) )*(?:give|suggest|replace|update|change|make|provide|revise|plan) "
            r"(?:(?:me|us|a|an|new|the|different|updated|another|alternative|his|her|this|meal|three|two|one|[123]|day|for) )*"
            r"(?:something else|something different|plan|meals?|breakfast|lunch|dinner|it|alternative|options?)(?: please)?",
            suffix,
        )
    )


def replacement(question, previous, options):
    days = re.search(r"\b(\d+|one|two|three)[ -]*days?\b", question.lower())
    n = (
        int({"one": "1", "two": "2", "three": "3"}.get(days[1], days[1]))
        if days
        else max(1, previous.count("**Day "))
    )
    if not 1 <= n <= 3:
        return []
    old = re.findall(r"^- (?:Breakfast|Lunch|Dinner) · (.+?) \(", previous, re.M)
    titles = []
    for i in range(n * 3):
        choices = [m[0] for m in options[("breakfast", "lunch", "dinner")[i % 3]]]
        if not choices:
            return []
        preferred = old[i] if i < len(old) else None
        if preferred in choices:
            titles.append(preferred)
        else:
            titles.append(
                next(
                    (c for c in choices if c not in old and c not in titles),
                    next((c for c in choices if c not in titles), choices[0]),
                )
            )
    return titles
