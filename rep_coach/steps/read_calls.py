"""Fetch each seller's newest calls and let the AI note what went well and what went wrong."""

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

from pydantic import ConfigDict, Field, create_model

from rep_coach.constant import AI_AT_ONCE, READS_AT_ONCE
from rep_coach.helpers.errors import AiError, RepCoachError, describe
from rep_coach.helpers.files import load_json, read_saved, save_json
from rep_coach.helpers.logs import log
from rep_coach.llms.client import ask_json
from rep_coach.llms.prompts import CALL_READER
from rep_coach.llms.tracing import trace
from rep_coach.server.connection import on_server, together
from rep_coach.server.reads import call_read
from rep_coach.week_data.calls import call_file, choose_calls
from rep_coach.week_data.company import skill_lessons
from rep_coach.week_data.load_week import sellers_by_name


async def fetch_calls(session, week_data, calls):
    """Save each call's transcript in cache/calls/."""

    async def fetch(call):
        try:
            found = await call_read(session, "retrieve_calls", {"pk": call})
        except RepCoachError as err:
            log.warning("call %s not fetched: %s", call, describe(err))
            return
        row = {
            "id": call,
            "title": found["title"],
            "date": found["started"][:10],
            "seller": found["user"]["full_name"],
            "transcript": found["transcript"] or "",
        }
        save_json(call_file(week_data, call), row)

    await together(fetch, calls, READS_AT_ONCE)


def reading_model(skill_names):
    """The answer's shape. The skill can only be one of the given names."""
    strict = ConfigDict(extra="forbid")
    moment = create_model(
        "Moment",
        __config__=strict,
        buyer=(str, Field(description="The buyer's exact words, without time and name.")),
        seller=(str, Field(description="The seller's exact answer, without time and name.")),
        went_well=(bool, Field(description="True when the seller handled it well.")),
        missing=(
            str,
            Field(description="What the seller did not do, one short sentence. Empty if it went well."),
        ),
        skill=(Literal[tuple(skill_names)], Field(description="The one skill this moment needed most.")),
    )
    return create_model("Reading", __config__=strict, moments=(list[moment], ...))


def really_said(moment, call):
    """True when both quotes are in the transcript, and the seller is the one who said the answer."""
    lines = [line.partition("] ")[2].partition(": ") for line in call["transcript"].splitlines()]
    seller_words = [words for name, _, words in lines if name == call["seller"]]
    other_words = [words for name, _, words in lines if name != call["seller"]]
    return bool(moment["buyer"] and moment["seller"]) and (
        any(moment["buyer"] in words for words in other_words)
        and any(moment["seller"] in words for words in seller_words)
    )


def find_moments(call, skills, ask):
    """Find the moments on one call.

    Args:
        call: {"seller", "transcript", ...}.
        skills: skill -> what its lessons teach.
        ask: ask_json, or a fake one in tests.

    Returns:
        The moments whose quotes are really in the transcript.
    """
    question = {"skills": skills, "seller": call["seller"], "transcript": call["transcript"]}
    reading = ask(CALL_READER, json.dumps(question, ensure_ascii=False), reading_model(skills))
    return [moment for moment in reading.model_dump()["moments"] if really_said(moment, call)]


def read_and_save(week_data, call, skills, ask):
    """Let the AI read one saved call. A call it could not read is tried again next time."""
    path = call_file(week_data, call)
    saved = read_saved(path.parent, path.name)
    try:
        with trace(f"read call {call}", week_data):
            moments = find_moments(saved, skills, ask)
        save_json(path, saved | {"moments": moments})
    except AiError as err:
        log.warning("call %s not read: %s", call, describe(err))


def read_calls(week_data, only=None, ask=ask_json):
    """Fetch and read every call we need and don't have yet.

    Args:
        week_data: The shared data from load_week.
        only: Read only the calls of the sellers with these full names.
        ask: ask_json, or a fake one in tests.
    """
    sellers = [seller for seller in sellers_by_name(week_data, only) if seller["is_active"]]
    calls = [call for seller in sellers for call in choose_calls(week_data, seller["id"])]

    new = [call for call in calls if not call_file(week_data, call).exists()]
    if new:
        on_server(lambda session: fetch_calls(session, week_data, new))

    fetched = [call for call in calls if call_file(week_data, call).exists()]
    unread = [call for call in fetched if "moments" not in load_json(call_file(week_data, call), {})]
    skills = skill_lessons(week_data)
    with ThreadPoolExecutor(AI_AT_ONCE) as pool:
        list(pool.map(lambda call: read_and_save(week_data, call, skills, ask), unread))
    log.info("calls: %d needed, %d new, %d to read", len(calls), len(new), len(unread))
