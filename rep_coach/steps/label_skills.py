"""Give every lesson and scorecard line a skill. Each different text is labelled once and saved."""

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

from pydantic import ConfigDict, create_model

from rep_coach.constant import (
    AI_AT_ONCE,
    ARCHIVED_LESSONS_FILE,
    CRITERIA_FILE,
    LESSON_LABELS_FILE,
    LESSONS_FILE,
    LINE_VOTES,
    NO_SKILL,
    SCORECARDS_FILE,
)
from rep_coach.helpers.files import load_json, read_saved, save_json
from rep_coach.helpers.logs import log
from rep_coach.helpers.text import criterion_parts, exact_match, lesson_text
from rep_coach.llms.client import ask_json
from rep_coach.llms.prompts import LABELLER
from rep_coach.week_data.company import skill_table


def label_model(skill_names):
    """The answer: a main and a second skill, each one of the given names or 'none'."""
    skill = Literal[tuple([*skill_names, NO_SKILL])]
    return create_model(
        "Label", __config__=ConfigDict(extra="forbid"), main=(skill, ...), second=(skill, ...)
    )


def majority(answers):
    """The answer more than half agree on, or 'none'."""
    answer, count = Counter(answers).most_common(1)[0]
    return answer if count > len(answers) / 2 else NO_SKILL


def label_text(text, kind, skill_names, ask, votes=1):
    """Find the skill a text is about: by its exact name if possible, else by asking the model.

    A scorecard line is always asked about, with several votes: "handles objections raised during the demo"
    names the demo but scores objections.

    Args:
        text: The lesson phrase or scorecard line.
        kind: What the text is, in words, for the prompt.
        skill_names: The company's skills.
        ask: The function that calls the API, or a fake one in tests.
        votes: How many times to ask.

    Returns:
        [main skill], [main skill, second skill], or [] when it is about no skill.
    """
    found = exact_match(text, skill_names)
    if len(found) == 1 and votes == 1:
        return found

    question = f"Skill names: {json.dumps(skill_names)}\n\n{kind}: <text>{text}</text>"
    answers = [ask(LABELLER, question, label_model(skill_names)) for _ in range(votes)]
    main = majority([answer.main for answer in answers])
    second = majority([answer.second for answer in answers])
    if main == NO_SKILL:
        return []
    return [main] if second in (NO_SKILL, main) else [main, second]


def label_new(saved, texts, path, label):
    """Label the texts we have not seen before, several at once, and save each answer.

    Args:
        saved: The saved labels. Its "texts" gets the new ones.
        texts: Every text of this week.
        path: Where labels are saved.
        label: The function that labels one text.
    """
    new = [text for text in dict.fromkeys(texts) if text not in saved["texts"]]
    with ThreadPoolExecutor(AI_AT_ONCE) as pool:
        for text, skills in zip(new, pool.map(label, new), strict=True):
            saved["texts"][text] = skills
            save_json(path, saved)


def label_lessons(data_folder, names, ask):
    """Label every lesson with its main skill. Each different text is labelled once and saved.

    Args:
        data_folder: The saved week.
        names: The company's skill names.
        ask: The function that calls the API.

    Returns:
        lesson id -> skill, or None.
    """
    path = data_folder.parent / LESSON_LABELS_FILE
    saved = load_json(path, {"texts": {}, "items": {}})
    lessons = read_saved(data_folder, LESSONS_FILE) + read_saved(data_folder, ARCHIVED_LESSONS_FILE)
    texts = {item["id"]: lesson_text(item) for item in lessons}
    label_new(saved, texts.values(), path, lambda text: label_text(text, "Lesson description", names, ask))
    for lesson_id, text in texts.items():
        saved["items"][lesson_id] = next(iter(saved["texts"][text]), None)
    save_json(path, saved)
    return saved["items"]


def label_scorecard_lines(data_folder, names, ask):
    """Label every scorecard line. Works like label_lessons, but with several votes.

    Returns:
        scorecard line -> {"weight", "skills"}.
    """
    path = data_folder.parent / CRITERIA_FILE
    saved = load_json(path, {"texts": {}, "criteria": {}})
    cards = read_saved(data_folder, SCORECARDS_FILE)
    lines = [line["criterion"] for card in cards for line in card["evaluation"]["evaluations"]]
    parts = {raw: criterion_parts(raw) for raw in dict.fromkeys(lines)}
    label_new(
        saved,
        [name for name, _ in parts.values()],
        path,
        lambda name: label_text(name, "Scorecard criterion", names, ask, LINE_VOTES),
    )
    for raw, (name, weight) in parts.items():
        saved["criteria"][raw] = {"weight": weight, "skills": saved["texts"][name]}
    save_json(path, saved)
    return saved["criteria"]


def warn_unlabelled(criteria):
    """Name the scorecard lines that got no skill, because their scores are not used."""
    unlabelled = [line for line, criterion in criteria.items() if not criterion["skills"]]
    if unlabelled:
        log.warning("criteria with no skill (their scores are not used): %s", unlabelled)


def label_skills(data_folder):
    """Label this week's lessons and scorecard lines, and save the labels next to the week.

    Args:
        data_folder: The saved week.
    """
    skill_names = list(skill_table(data_folder))
    label_lessons(data_folder, skill_names, ask_json)
    warn_unlabelled(label_scorecard_lines(data_folder, skill_names, ask_json))
