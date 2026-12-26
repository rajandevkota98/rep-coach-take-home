"""One small saved week with one seller, and models that answer from a script."""

import json
from datetime import datetime

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from openai import OpenAIError

from rep_coach.week_data.lessons import all_content, lesson_catalog

NOW = datetime.fromisoformat("2026-11-30T09:00:00-08:00")
LISTENING, DEMO = "Active Listening", "Demo"
MANAGER = {"manager_watch": "talking over the buyer", "manager_ask": "What did the buyer say?"}
SKILLS = {LISTENING: "s1", DEMO: "s2"}


def lesson(lesson_id, kind="asset", expiry=None, minutes=10):
    return {
        "id": lesson_id,
        "title": f"Lesson {lesson_id}",
        "content_type": kind,
        "expiry_date": expiry,
        "description": "<p>covers listening</p>",
        "estimated_duration": minutes,
    }


def obs(user, evidence_id, skill=LISTENING, value=0.2):
    return {
        "user_id": user,
        "skill": skill,
        "evidence_id": evidence_id,
        "value": value,
        "call": f"call-{evidence_id}",
        "group": ("Discovery", "Active listening"),
        "started": "2026-11-20T10:00:00-08:00",
        "comment": "",
    }


def make_week_data(folder, active=True, items=None):
    """Hugo is weak at listening. He may get one long course and four short lessons, all on listening."""
    items = items or [lesson("long", "course", minutes=60)] + [lesson(f"L{n}") for n in range(4)]
    (folder / "list_learning_content.json").write_text(json.dumps(items))
    for empty in (
        "archived_content",
        "list_tasks",
        "list_learning_content_progress",
        "list_roleplay_sessions",
    ):
        (folder / f"{empty}.json").write_text("[]")
    labels = {item["id"]: LISTENING for item in items}
    hugo = {"id": "hugo", "full_name": "Hugo", "is_active": active, "job_position": "AE", "manager_id": None}
    hugo |= {"start_date": "2024-01-01", "access_role": "standard"}
    priya = {"id": "priya", "full_name": "Priya", "access_role": "manager"}
    score = {"score": 0.2, "scored_calls": 5, "confidence": "high", "evidence": ["e1"]}
    return {
        "data_folder": folder,
        "week": 0,
        "now": NOW,
        "week_cap": 3,
        "users": {"hugo": hugo, "priya": priya},
        "skills": SKILLS,
        "scores": {"hugo": {LISTENING: score}},
        "obs": {"hugo": [obs("hugo", f"e{n}") for n in range(1, 6)]},
        "labels": labels,
        "catalog": lesson_catalog(folder, labels),
        "content": all_content(folder),
        "company": {skill: {"card_weight": 1, "manager_assigned": 0} for skill in SKILLS},
        "links": {skill: set() for skill in SKILLS},
        "starters": [DEMO],
        "me": "coach",
        "our_lessons": {},
        "track_record": {"lessons": {}, "types": {}},
    }


class FakeModel(GenericFakeChatModel):
    """Replies with the given messages in order. Tools are accepted and ignored."""

    def bind_tools(self, tools, **kwargs):
        return self


class BrokenModel(FakeModel):
    def _generate(self, *args, **kwargs):
        raise OpenAIError("down")


def says(*answers):
    """A model that gives these answers in turn, each a (tool name, arguments) pair."""
    calls = [
        AIMessage("", tool_calls=[{"id": f"c{n}", "name": name, "args": args}])
        for n, (name, args) in enumerate(answers)
    ]
    return FakeModel(messages=iter(calls))


def broken():
    return BrokenModel(messages=iter([]))


def order(skills=(LISTENING,)):
    return {"skills": list(skills), "why": "listen more"}


def plan(evidence=("e1",), skill=LISTENING, **order_details):
    problem = {"skill": skill, "evidence": list(evidence), "habit": "talks over the buyer"}
    problem |= {"watch": "Active listening", "next_move": "play back one answer"}
    details = {"goal": "listens well", "what_changed": "nothing yet", "problems": [problem]}
    return "Plan", details | {"order": order(**order_details), "check_next_week": "listening"} | MANAGER


def reply(accept, **order_details):
    return "Reply", {"accept_offer": accept, "order": order(**order_details), "reason": "it fits"}


def picks(*lesson_ids, found=True, missing=""):
    chosen = [{"lesson_id": lesson_id, "reason": "fits"} for lesson_id in lesson_ids]
    return "PickerAnswer", {"found": found, "picks": chosen, "missing": missing}
