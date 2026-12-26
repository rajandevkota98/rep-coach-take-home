"""Agent 1, the planner: a coach who keeps one plan per seller and orders lessons from the course picker."""

import json

from langchain_core.tools import tool

from rep_coach.agents.responses import Plan, Reply
from rep_coach.constant import AGENT_LINES_PER_SKILL, AGENT_LOWEST_LINES
from rep_coach.helpers.text import clean
from rep_coach.llms.client import run_agent
from rep_coach.llms.prompts import PLANNER


def planner_tools(week_data, profile):
    """The planner's read-only tools. They only ever see this seller's own data.

    The model reads the docstrings of the tools below, so changing them changes how it behaves.
    """
    observations = week_data["obs"].get(profile["user_id"], [])
    users = week_data["users"]

    def reviewer_of(observation):
        return users.get(observation.get("reviewer"), {})

    def as_line(observation):
        source, criterion = observation["group"]
        return {
            "evidence_id": observation["evidence_id"],
            "source": source,
            "line": criterion,
            "score_5": round(observation["value"] * 5, 1),
            "date": observation["started"][:10],
            "reviewer": reviewer_of(observation).get("full_name", "automatic"),
            "comment": clean(observation.get("comment", ""))[:200],
        }

    @tool
    def get_skill_lines(skill: str) -> dict:
        """This seller's scorecard lines for one skill (exact skill name), with evidence IDs. "newest" shows
        what happens on calls now, newest first. "lowest_older" shows the worst marks from before that."""
        rows = [row for row in observations if row["skill"] == skill]
        newest_first = sorted(rows, key=lambda row: row["started"], reverse=True)
        newest, older = newest_first[:AGENT_LINES_PER_SKILL], newest_first[AGENT_LINES_PER_SKILL:]
        lowest = sorted(older, key=lambda row: row["value"])[:AGENT_LOWEST_LINES]
        return {"newest": [as_line(row) for row in newest], "lowest_older": [as_line(row) for row in lowest]}

    @tool
    def get_manager_reviews(skill: str) -> list:
        """The newest reviews a sales manager wrote on this seller's calls for one skill, with comments.
        Managers review calls every week; this is their voice on what still goes wrong."""
        rows = [
            row
            for row in observations
            if row["skill"] == skill and reviewer_of(row).get("access_role") == "manager"
        ]
        newest_first = sorted(rows, key=lambda row: row["started"], reverse=True)
        return [as_line(row) for row in newest_first[:AGENT_LINES_PER_SKILL]]

    @tool
    def get_call_moments(skill: str) -> list:
        """Moments on this seller's newest calls where one skill went wrong, newest first: what the
        buyer said, what the seller answered, and what was missing."""
        return profile["moments"].get(skill, [])

    @tool
    def read_call(call_id: str) -> str:
        """The full transcript of one call, by a call_id from get_call_moments. Use it when a
        moment is unclear."""
        transcripts = {call["id"]: call["transcript"] for call in profile["calls"]}
        return transcripts.get(call_id, "not one of this seller's calls that we read")

    @tool
    def get_past_plan(week: int) -> list:
        """Your own plan for this seller from an earlier week. Empty when there is none."""
        return [entry for entry in profile["earlier_plans"] if entry["week"] == week]

    return [get_skill_lines, get_manager_reviews, get_call_moments, read_call, get_past_plan]


def first_message(week_data, profile):
    """Everything the planner sees before it uses a tool: the data first, then the task.

    The seller's name is left out, because the model guesses he or she from it.
    """
    data = {
        "week": week_data["week"],
        "rules": profile["rules"],
        "company_priorities": week_data["company"],
        "seller": {key: value for key, value in profile["facts"].items() if key != "name"},
        "last_plan": profile["earlier_plans"][-1] if profile["earlier_plans"] else None,
    }
    task = f"Write the week {week_data['week']} plan for this seller."
    return f"<seller_data>\n{json.dumps(data, indent=1)}\n</seller_data>\n\n{task}"


def write_plan(week_data, profile, model):
    """Write this week's plan. Returns (plan, conversation)."""
    messages = [("user", first_message(week_data, profile))]
    return run_agent(model, planner_tools(week_data, profile), PLANNER, messages, Plan)


def reply_to_picker(week_data, profile, messages, answer, model):
    """Continue the planner's conversation after "not found". Returns (reply, conversation)."""
    question = f"The course picker could not fill your order. Its answer:\n{json.dumps(answer)}"
    messages = [*messages, ("user", question)]
    return run_agent(model, planner_tools(week_data, profile), PLANNER, messages, Reply)
