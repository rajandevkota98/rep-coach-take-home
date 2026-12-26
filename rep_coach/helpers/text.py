"""Finds the useful part of the server's texts: skill phrases, skill names and scorecard weights."""

import html
import re

PHRASE = re.compile(r"(?:\bcovers|^A guided path on|You will be scored on) (.+?)\.(?:\s|$)")


def clean(text):
    """Strip HTML tags and extra spaces."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def phrase_of(description):
    """The skill phrase inside a lesson description, or None."""
    found = PHRASE.search(clean(description))
    return found and found.group(1)


def lesson_text(item):
    """The skill phrase if the description has one, else the whole description or title."""
    return phrase_of(item["description"]) or clean(item["description"]) or clean(item["title"])


def exact_match(text, skill_names):
    """Skill names found as whole words, longest first, without overlaps."""
    found, rest = [], text.lower()
    for name in sorted(skill_names, key=len, reverse=True):
        pattern = r"(?<!\w)" + re.escape(name.lower()) + r"(?!\w)"
        if re.search(pattern, rest):
            found.append(name)
            rest = re.sub(pattern, " ", rest)
    return found


def criterion_parts(raw):
    """'2. Goals and challenges (weight x2)' -> ('Goals and challenges', 2)."""
    weight = re.search(r"\(weight x(\d+)\)", raw)
    name = re.sub(r"^\d+\.\s*|\s*\(weight x\d+\)$", "", raw).strip()
    return name, int(weight.group(1)) if weight else 1
