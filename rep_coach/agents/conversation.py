"""Both agents for one seller, as a LangGraph loop:

    planner -> course picker -> found: done
                    ^  \\-> not found: planner replies -> accepts the offer: done
                    |                      |
                    +---- changed order ---+        (at most 3 orders)

The guard checks every answer. The baseline takes over when an agent fails."""

import operator
from dataclasses import dataclass
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from rep_coach.agents.baseline import baseline_picks, baseline_plan, baseline_trace, fill_week
from rep_coach.agents.course_picker import pick_lessons, with_habits
from rep_coach.agents.guard import check_order, check_picks, check_plan
from rep_coach.agents.planner import reply_to_picker, write_plan
from rep_coach.constant import MAX_ROUNDS
from rep_coach.helpers.errors import AiError, describe
from rep_coach.helpers.logs import log
from rep_coach.llms.client import chat_model, step_trace
from rep_coach.week_data.lessons import open_lessons, with_connected

RESULT_KEYS = ("planner", "picker", "plan", "lessons", "drops", "rounds", "replies", "trace")


@dataclass(frozen=True)
class Seller:
    """What the agents need to know, the same in every round."""

    week_data: dict
    profile: dict
    planner_model: object
    picker_model: object

    @property
    def name(self):
        return self.profile["facts"]["name"]


class State(TypedDict):
    """What changes while the agents work. LangGraph adds new items to the annotated lists."""

    plan: dict
    lessons: list
    done: bool
    planner: str
    picker: str
    planner_messages: list
    rounds: Annotated[list, operator.add]
    replies: Annotated[list, operator.add]
    drops: Annotated[list, operator.add]
    trace: Annotated[list, operator.add]


def planner_turn(seller):
    """The planner writes this week's plan. Without a usable plan, the baseline writes it."""
    profile = seller.profile
    messages, drops, trace = [], [], []
    try:
        answer, messages = write_plan(seller.week_data, profile, seller.planner_model)
        plan, drops = check_plan(answer, profile)
        trace = [step_trace("planner: plan", messages) | {"guard": drops}]
        source = "agent" if plan["problems"] or not profile["weak_skills"] else "baseline"
        if source == "baseline":
            drops.append("planner kept no problem with evidence")
    except AiError as err:
        log.warning("%s: planner failed, using baseline: %s", seller.name, describe(err))
        source = "baseline"

    if source == "baseline":
        plan, _ = check_plan(baseline_plan(profile), profile)
        trace.append(baseline_trace("planner", plan))
    return {"plan": plan, "drops": drops, "planner": source, "planner_messages": messages, "trace": trace}


def picker_turn(seller, state):
    """The course picker fills the order. The baseline picks when it finds nothing usable."""
    week_data, profile = seller.week_data, seller.profile
    order = state["plan"]["order"]
    lessons = open_lessons(week_data, profile, with_connected(week_data, order["skills"]))
    try:
        question = with_habits(week_data, order, state["plan"]["problems"])
        answer, messages = pick_lessons(week_data, profile, question, seller.picker_model)
        picks, filled, drops = check_picks(answer["picks"], order, lessons)
        found = filled and answer["found"]
        source, trace = "agent", [step_trace("course picker", messages) | {"guard": drops}]
    except AiError as err:
        log.warning("%s: picker failed, using baseline: %s", seller.name, describe(err))
        answer, picks, drops, trace = {"missing": ""}, [], [], []

    if not picks:
        own_lessons = [lesson for lesson in lessons if lesson["skill"] in order["skills"]]
        picks, _, _ = check_picks(baseline_picks(order, own_lessons), order, own_lessons)
        found, source = True, "baseline"
        trace.append(baseline_trace("course picker", picks))

    picks = fill_week(week_data, profile, picks)
    missing = "" if found else answer["missing"] or "; ".join(drops) or "too few lessons"
    return {
        "lessons": picks,
        "done": found,
        "picker": source,
        "rounds": [{"order": order, "found": found, "missing": missing, "picks": picks}],
        "drops": drops,
        "trace": trace,
    }


def reply_turn(seller, state):
    """The planner accepts the picker's offer or changes the order."""
    history = state["planner_messages"]
    try:
        answer, messages = reply_to_picker(
            seller.week_data, seller.profile, history, state["rounds"][-1], seller.planner_model
        )
    except AiError as err:
        log.warning("%s: planner took the offer: %s", seller.name, describe(err))
        return {"done": True}

    step = step_trace("planner: reply", messages, start=len(history))
    update = {"replies": [answer], "planner_messages": messages, "trace": [step]}
    if answer["accept_offer"]:
        return update | {"done": True}
    order, drops = check_order(answer["order"], seller.profile["rules"])
    step["guard"] = drops
    return update | {"plan": state["plan"] | {"order": order}, "drops": drops}


def after_picker(state):
    """Stop when the order is filled, or when nobody can change it any more."""
    nobody_to_ask = state["planner"] == "baseline"
    out_of_rounds = len(state["rounds"]) >= MAX_ROUNDS
    return END if state["done"] or nobody_to_ask or out_of_rounds else "reply"


def after_reply(state):
    """Stop when the planner accepted the offer."""
    return END if state["done"] else "picker"


def run_agents(week_data, profile, planner_model, picker_model):
    """Let the planner and the course picker work out one seller's week.

    Args:
        week_data: The shared data from load_week.
        profile: The seller, from build_profile.
        planner_model: The planner's model name, or a fake model in tests.
        picker_model: The course picker's model name, or a fake model in tests.

    Returns:
        A dict with the plan, the lessons, who made them, every round, what the guard dropped and the trace.
    """
    seller = Seller(week_data, profile, chat_model(planner_model), chat_model(picker_model))
    graph = StateGraph(State)
    graph.add_node("planner", lambda state: planner_turn(seller))
    graph.add_node("picker", lambda state: picker_turn(seller, state))
    graph.add_node("reply", lambda state: reply_turn(seller, state))
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "picker")
    graph.add_conditional_edges("picker", after_picker, ["reply", END])
    graph.add_conditional_edges("reply", after_reply, ["picker", END])
    state = graph.compile().invoke({})
    return {key: state[key] for key in RESULT_KEYS}
