"""Lessons: what exists, what a seller may still get, and the few that the course picker reads closely."""

import re
from collections import Counter, defaultdict
from datetime import datetime

from rep_coach.constant import (
    ARCHIVED_LESSONS_FILE,
    LESSONS_FILE,
    LONG_MINUTES,
    LONG_TYPES,
    PATTERN_FROM,
    SHORTLIST_SIZE,
    SKIP_TYPES,
)
from rep_coach.helpers.files import read_saved
from rep_coach.helpers.text import clean

MINUTES = re.compile(r"About (\d+) minutes", re.I)
COPY_MARKS = re.compile(r"^(Practice|Roleplay): | \(old\)$| - \d{4}$")


def minutes(item):
    """Trust the length in the description (roleplays, learning paths); there the field is often wrong."""
    found = MINUTES.search(clean(item.get("description") or ""))
    return int(found.group(1)) if found else item.get("estimated_duration") or 0


def plain_title(title):
    """'Practice: A pitch' and 'Roleplay: A pitch' are one lesson. So are 'Closing' and 'Closing (old)'."""
    return COPY_MARKS.sub("", title)


def title_and_type(item):
    """The server holds copies of one lesson under different IDs. This is the same for every copy."""
    return plain_title(item["title"]), item["content_type"]


def all_content(data_folder):
    """Lesson id -> (plain title, type), for everything on the server, archived lessons too."""
    items = read_saved(data_folder, LESSONS_FILE) + read_saved(data_folder, ARCHIVED_LESSONS_FILE)
    return {item["id"]: title_and_type(item) for item in items}


def lesson_catalog(data_folder, labels):
    """Live lessons that teach a skill (our main label). Feed posts never count."""
    lessons = []
    for item in read_saved(data_folder, LESSONS_FILE):
        skill = labels.get(item["id"])
        if item["content_type"] in SKIP_TYPES or not skill:
            continue
        lessons.append(
            {
                "id": item["id"],
                "title": item["title"],
                "type": item["content_type"],
                "skill": skill,
                "minutes": minutes(item),
                "about": clean(item.get("description") or ""),
                "expiry": item.get("expiry_date"),
            }
        )
    return lessons


def length(lesson):
    """ "short", "long", or "unclear" for a cheat sheet that claims to take an hour."""
    if lesson["minutes"] < LONG_MINUTES:
        return "short"
    return "long" if lesson["type"] in LONG_TYPES else "unclear"


def expired(lesson, now):
    """True when the lesson's end date has passed."""
    return bool(lesson["expiry"]) and datetime.fromisoformat(lesson["expiry"]) <= now


def overdue(task, now):
    """True when an unfinished lesson has reached its due date."""
    due = task.get("due_date")
    return not task["completed_at"] and bool(due) and datetime.fromisoformat(due) <= now


def candidates(week_data, profile, skill):
    """The lessons a seller may still get for one skill: not taken (nor a copy of it) and not expired.

    Args:
        week_data: The shared data from load_week.
        profile: The seller, from build_profile.
        skill: The skill to teach.
    """
    content = week_data["content"]
    had = {content[lesson_id] for lesson_id in profile["record"]["taken"] if lesson_id in content}
    kept = []
    current_version_first = sorted(week_data["catalog"], key=lambda lesson: len(lesson["title"]))
    for lesson in current_version_first:
        copy_key = content[lesson["id"]]
        if lesson["skill"] == skill and copy_key not in had and not expired(lesson, week_data["now"]):
            kept.append(lesson)
            had.add(copy_key)
    return kept


def open_lessons(week_data, profile, skills):
    """Every lesson the seller may still get for these skills, shortest first. Only short ones for a seller
    whose record says "only_short". "unfinished" marks a lesson they were given before and did not finish."""
    content, record = week_data["content"], profile["record"]
    sizes = ("short",) if record.get("only_short") else ("short", "long")
    unfinished = {content[lesson_id] for lesson_id in record.get("unfinished", ()) if lesson_id in content}
    lessons = [
        lesson | {"size": length(lesson), "unfinished": content[lesson["id"]] in unfinished}
        for skill in skills
        for lesson in candidates(week_data, profile, skill)
        if length(lesson) in sizes
    ]
    return sorted(lessons, key=lambda lesson: (lesson["minutes"], lesson["title"]))


def with_connected(week_data, skills):
    """The skills plus those that share a scorecard line with them: their lessons can train the same habit."""
    return [
        *skills,
        *sorted({other for skill in skills for other in week_data["links"][skill]} - set(skills)),
    ]


def words(text):
    """The different words of a text, without the short ones."""
    return set(re.findall(r"[a-z]{4,}", text.lower()))


def match_points(lessons, moments):
    """Lesson id -> how well its text fits what went wrong on the calls. Rare words count more."""
    problem = words(" ".join(f"{moment['buyer']} {moment['missing']}" for moment in moments))
    texts = {lesson["id"]: words(f"{lesson['title']} {lesson['about']}") for lesson in lessons}
    used = Counter(word for text in texts.values() for word in text)
    return {lesson_id: sum(1 / used[word] for word in text & problem) for lesson_id, text in texts.items()}


def finish_share(finishes, kind):
    """The share of this lesson type that the seller finishes, or a half when we saw too few."""
    seen = finishes.get(kind, {"finished": 0, "given": 0})
    return seen["finished"] / seen["given"] if seen["given"] >= PATTERN_FROM else 0.5


def shortlist(lessons, moments, finishes):
    """The best lessons for one skill: unfinished ones first, then the best of each type in turn.

    Args:
        lessons: Every open lesson for the skill, from open_lessons.
        moments: What went wrong on the seller's calls for this skill.
        finishes: What the seller finishes, from finishes_by_type.

    Returns:
        Up to SHORTLIST_SIZE lessons. The types this seller finishes most come first in every turn.
    """
    points = match_points(lessons, moments)
    by_type = defaultdict(list)
    for lesson in sorted(lessons, key=lambda lesson: -points[lesson["id"]]):
        by_type[lesson["type"]].append(lesson)
    turns = [(turn, lesson) for same_type in by_type.values() for turn, lesson in enumerate(same_type)]

    def order(row):
        turn, lesson = row
        return not lesson["unfinished"], turn, -finish_share(finishes, lesson["type"])

    return [lesson for _, lesson in sorted(turns, key=order)][:SHORTLIST_SIZE]
